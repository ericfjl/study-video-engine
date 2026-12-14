#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""整表高亮跟读 v2（跟随语音时长 · 响度标准化）。

相对旧版 make_study_video.py 的关键升级（来自实战验证的「紧凑大声全音标版」）：
  1. 可变时长排布：每条停留时间跟随该条真实语音长度，词与词之间只留固定小间隔，
     消除固定 per-card 造成的长段静音；画面高亮与音轨共用同一份时间戳。
  2. 响度标准化：整轨做 acompressor + loudnorm + alimiter，AAC 编码后再衰减，
     成片达到约 -14 LUFS / -0.93 dBTP（广告级响度、峰值安全、不削波）。
  3. 母语级标准 TTS：主项默认 en-US-AvaNeural（发音稳定），可选清晰 EQ + 慢速；
     释义默认 zh-CN-XiaoxiaoNeural，去尖锐、可提速，电平与主项等响。
  4. 音标补全：内置 fill_ipa.py 工具，缺音标时从课标词表 / 词典 API 补齐。

用法（完整流程，先合成音轨再跟随时长渲染画面）：
  python make_study_v2.py --input words.tsv --preset english \
      --title "850词表 · 前414词" --out final.mp4

分阶段（推荐大词表，便于复用缓存、失败续跑）：
  python make_study_v2.py --input words.tsv --stage audio --work-dir _v2work
  python make_study_v2.py --input words.tsv --stage video --work-dir _v2work --out final.mp4

只预览画面（不出音频）：
  python make_study_v2.py --input words.tsv --stage preview
"""
import argparse
import bisect
import hashlib
import json
import os
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_study_video as msv
import av_utils as av

SR = av.SR
W, H, FPS = msv.W, msv.H, msv.FPS

# v2 默认参数 —— 与用户确认满意的「紧凑大声全音标版」一致
DEF_EN_VOICE = 'en-US-AvaNeural'
DEF_EN_RATE = '-10%'
DEF_EN_TEMPO = 0.85
DEF_EN_DB = -12.0
DEF_EN_EQ = ('highpass=f=90,equalizer=f=3000:t=q:w=1:g=4,'
             'equalizer=f=6500:t=q:w=1:g=3,lowpass=9000')

DEF_ZH_VOICE = 'zh-CN-XiaoxiaoNeural'
DEF_ZH_RATE, DEF_ZH_PITCH, DEF_ZH_VOL = '-28%', '-30Hz', '-12%'
DEF_ZH_TEMPO = 1.8
DEF_ZH_DB = -12.0

DEF_GAP = 0.5           # 词与词之间的净间隔
DEF_LEAD_IN = 0.15      # 每卡起始到英文开始
DEF_GAP_EN_ZH = 0.25    # 英文到中文之间
DEF_LEAD, DEF_TAIL = 1.0, 1.0
DEF_BGM = 0.28
DEF_TARGET_LUFS = -11.0  # loudnorm 目标；实测成片约 -14 LUFS
DEF_TP = -1.5
DEF_MUX_GAIN = -1.5      # AAC 编码时衰减，防真峰值超标


def key(text, voice, rate, pitch='', vol=''):
    return hashlib.md5(f'{voice}|{rate}|{pitch}|{vol}|{text}'.encode('utf-8')).hexdigest()[:16]


def tempo(path, factor, af, cache_dir):
    """变速 + 可选 EQ，结果按参数内容寻址缓存。"""
    factor = round(factor, 3)
    k = hashlib.md5((os.path.abspath(path) + f'|{factor}|{af}').encode('utf-8')).hexdigest()[:16]
    out = os.path.join(cache_dir, f'tp_{k}.wav')
    if not (os.path.isfile(out) and os.path.getsize(out) > 1000):
        filt = f'atempo={factor}' + (',' + af if af else '')
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', path, '-af', filt,
                        '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', out], check=True)
    return out


def audio_duration(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', path], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except (ValueError, AttributeError):
        return 0.0


def norm_rms(a, target_db, peak_cap=0.98):
    r = np.sqrt(np.mean(a.astype(np.float64) ** 2))
    o = a.astype(np.float64) * (10 ** (target_db / 20.0) / r) if r > 1e-9 else a
    pk = np.max(np.abs(o))
    if pk > peak_cap:
        o *= peak_cap / pk
    return o


def write_wav(path, arr, sr=SR):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.clip(arr * 32767, -32768, 32767).astype('<i2').tobytes())


def tts_one(text, voice, path, rate, pitch='+0Hz', vol='+0%', retries=6):
    """单条 edge-tts 合成，指数退避重试；命中缓存直接返回。"""
    if os.path.isfile(path) and os.path.getsize(path) > 800:
        return path
    import asyncio
    import edge_tts

    async def do():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        for attempt in range(retries):
            try:
                await edge_tts.Communicate(text, voice, rate=rate,
                                           pitch=pitch, volume=vol).save(path)
                if os.path.isfile(path) and os.path.getsize(path) > 800:
                    return path
            except Exception as e:
                print(f'  retry {attempt + 1}: {e}', flush=True)
            await asyncio.sleep(min(5.0, 0.6 * (2 ** attempt)))
        raise RuntimeError(f'TTS failed: {text[:40]}')

    return asyncio.run(do())


def synth_cues(cards, en_voice, en_rate, zh_voice, zh_rate, zh_pitch, zh_vol,
               cache_dir, extra_caches, concurrency=3):
    """并行合成主项与释义语音，返回 (en_paths, zh_paths)。"""
    all_caches = [cache_dir] + list(extra_caches)
    en_paths = [None] * len(cards)
    zh_paths = [None] * len(cards)

    def find_cached(fname):
        for d in all_caches:
            p = os.path.join(d, fname)
            if os.path.isfile(p) and os.path.getsize(p) > 800:
                return p
        return None

    def do_en(i, card):
        text = msv.clean_speak(card['speak_main'])
        k = key(text, en_voice, en_rate)
        fname = f'en_{k}.mp3'
        hit = find_cached(fname) or find_cached(f'en_{i:03d}.mp3')
        if hit:
            return i, hit
        return i, tts_one(text, en_voice, os.path.join(cache_dir, fname), en_rate)

    def do_zh(i, card):
        text = msv.clean_speak(card['speak_meaning']) + '。'
        k = key(text, zh_voice, zh_rate, zh_pitch, zh_vol)
        fname = f'cue_{k}.mp3'
        hit = find_cached(fname)
        if hit:
            return i, hit
        return i, tts_one(text, zh_voice, os.path.join(cache_dir, fname),
                          zh_rate, zh_pitch, zh_vol)

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        futs = [ex.submit(do_en, i, c) for i, c in enumerate(cards)]
        for f in as_completed(futs):
            i, p = f.result()
            en_paths[i] = p
            if (i + 1) % 60 == 0:
                print(f'  EN {i + 1}/{len(cards)}', flush=True)
    print('主项语音完成', flush=True)

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        futs = [ex.submit(do_zh, i, c) for i, c in enumerate(cards)]
        for f in as_completed(futs):
            i, p = f.result()
            zh_paths[i] = p
            if (i + 1) % 60 == 0:
                print(f'  ZH {i + 1}/{len(cards)}', flush=True)
    print('释义语音完成', flush=True)
    return en_paths, zh_paths


def measure_durations(en_paths, zh_paths, work_dir, en_tempo, zh_tempo, en_eq,
                      gap, lead_in, gap_en_zh, mode='variable', per_card=4.5):
    """生成每卡时间戳。variable 模式跟随真实语音长度，消除词间空白。"""
    cache = os.path.join(work_dir, 'cache')
    os.makedirs(cache, exist_ok=True)

    def dur_for(path, factor, af):
        if not path:
            return 1.2
        return audio_duration(tempo(path, factor, af, cache))

    en_durs = [dur_for(p, en_tempo, en_eq) for p in en_paths]
    zh_durs = [dur_for(p, zh_tempo, '') for p in zh_paths]

    durs = []
    for ed, zd in zip(en_durs, zh_durs):
        if mode == 'variable':
            card = lead_in + ed + gap_en_zh + zd + gap
        else:
            card = per_card
        durs.append(round(card, 3))

    json.dump(durs, open(os.path.join(work_dir, 'card_durs.json'), 'w'), indent=0)
    total = DEF_LEAD + sum(durs) + DEF_TAIL
    print(f'时长模式={mode} 卡数={len(durs)} 总时长={total:.1f}s '
          f'({total / 60:.1f}min) 平均={sum(durs) / len(durs):.2f}s '
          f'最大={max(durs):.2f}s', flush=True)
    return durs, total, en_durs, zh_durs


def build_audio(cards, en_paths, zh_paths, durs, total, work_dir, args):
    """按时间戳拼接主项+释义，加 BGM，做响度标准化，输出最终 WAV。"""
    cache = os.path.join(work_dir, 'cache')
    starts = []
    acc = args.lead
    for d in durs:
        starts.append(acc)
        acc += d

    track = np.zeros(int(total * SR), dtype=np.float64)
    zh_factors = []
    max_end = 0.0
    for i, card in enumerate(cards):
        t = starts[i] + args.lead_in
        en = norm_rms(av.decode_audio(tempo(en_paths[i], args.en_tempo, args.en_eq, cache)),
                      args.en_db)
        en_len = len(en) / SR

        # 中文释义：variable 模式按真实长度；fixed 模式若窗口不够则动态提速
        zh_path = zh_paths[i]
        if args.mode == 'fixed':
            avail = args.per_card - args.lead_in - en_len - args.gap_en_zh - 0.20
            zf = max(args.zh_tempo, audio_duration(zh_path) / avail) if avail > 0.4 else args.zh_tempo
            zf = min(zf, 4.0)
        else:
            zf = args.zh_tempo
        zh_factors.append(zf)
        zh = norm_rms(av.decode_audio(tempo(zh_path, zf, '', cache)), args.zh_db)

        for audio in (en, zh):
            s0 = int(t * SR)
            s1 = min(len(track), s0 + len(audio))
            if s1 > s0:
                track[s0:s1] += audio[:s1 - s0]
            t += len(audio) / SR + args.gap_en_zh
        max_end = max(max_end, t)

    if not args.no_bgm:
        bgm = np.asarray(av.soft_bgm(total), dtype=np.float64) * args.bgm
        track += bgm[:len(track)]

    raw = os.path.join(work_dir, 'mixed_raw.wav')
    write_wav(raw, track)

    tight_wav = os.path.join(work_dir, 'audio_tight.wav')
    final_wav = os.path.join(work_dir, 'audio_final.wav')
    fade_out = max(0.0, total - 3.0)
    afilter = (
        f'acompressor=threshold=-20dB:ratio=2.5:knee=6dB:attack=15:release=180,'
        f'loudnorm=I={args.target_lufs}:TP={args.tp}:LRA=7,'
        f'alimiter=level=true:limit=0.95,'
        f'afade=t=in:st=0:d=2,afade=t=out:st={fade_out}:d=3'
    )
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', raw, '-af', afilter,
                    '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', tight_wav], check=True)

    # boost + 硬削峰：先把平均响度抬上来（loudnorm 后留有余量），再用 alimiter 削平尖峰。
    # 配合 mux 时的 --mux-gain 衰减，成片达到约 -14 LUFS / -0.93 dBTP（广告级、不削波）。
    boost_filter = (f'volume={args.boost_db}dB,'
                    f'alimiter=level=false:limit={args.boost_limit}:attack=1:release=10')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', tight_wav, '-af', boost_filter,
                    '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', final_wav], check=True)

    report = {
        'mode': f'v2-{args.mode}-duration',
        'title': args.title,
        'cards': len(cards),
        'duration': round(total, 2),
        'duration_mode': args.mode,
        'gap_between_cards': args.gap,
        'en_voice': args.en_voice, 'en_rate': args.en_rate,
        'en_tempo': args.en_tempo, 'en_db': args.en_db, 'en_eq': args.en_eq,
        'zh_voice': args.zh_voice, 'zh_rate': args.zh_rate,
        'zh_tempo': args.zh_tempo, 'zh_db': args.zh_db,
        'zh_tempo_max': round(max(zh_factors), 2),
        'bgm_gain': 0.0 if args.no_bgm else args.bgm,
        'target_lufs': args.target_lufs, 'true_peak_dbtp': args.tp,
        'boost_db': args.boost_db, 'boost_limit': args.boost_limit,
        'mux_gain_db': args.mux_gain,
        'lead': args.lead, 'tail': args.tail,
        'audio_wav': final_wav,
        'max_card_end': round(max_end, 2),
    }
    json.dump(report, open(os.path.join(work_dir, 'build_report_audio.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print(f'音轨完成: {final_wav}  中文最大提速={max(zh_factors):.2f}', flush=True)
    return final_wav, report


def render_video(cards, durs, total, work_dir, args, audio_wav):
    """按可变时间戳渲染画面并 mux 音轨。"""
    starts = []
    acc = args.lead
    for d in durs:
        starts.append(acc)
        acc += d

    ctx = {'bg': msv.make_bg(), 'particles': msv.make_particles(), 'duration': total}
    footer = msv.PRESETS.get(args.preset, msv.PRESETS['general']).get('footer', '')
    cmd = ['ffmpeg', '-y', '-f', 'rawvideo', '-vcodec', 'rawvideo',
           '-s', f'{W}x{H}', '-pix_fmt', 'rgb24', '-r', str(FPS), '-i', '-',
           '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
           '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
           os.path.join(work_dir, 'silent.mp4')]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = len(cards)
    total_frames = int(total * FPS)
    try:
        for fi in range(total_frames):
            t = fi / FPS
            cur = bisect.bisect_right(starts, t) - 1
            cur = max(0, min(n - 1, cur))
            # 令 lead=t-cur-0.5, per_card=1 → render_frame 内 idx=cur，精确高亮当前词
            img = msv.render_frame(ctx, t, cards, args.title,
                                   t - cur - 0.5, 1.0, footer)
            p.stdin.write(img.tobytes())
            if fi % 2400 == 0:
                print(f'  渲染 {fi}/{total_frames} 帧', flush=True)
    finally:
        p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError('画面渲染失败')

    subprocess.run(['ffmpeg', '-y', '-v', 'error',
                    '-i', os.path.join(work_dir, 'silent.mp4'), '-i', audio_wav,
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                    '-af', f'volume={args.mux_gain}dB',
                    '-c:a', 'aac', '-b:a', '192k', '-t', f'{total:.2f}',
                    '-movflags', '+faststart', args.out], check=True)
    print(f'成片完成: {args.out} ({os.path.getsize(args.out)} bytes)', flush=True)


def stage_preview(cards, args):
    os.makedirs(args.work_dir, exist_ok=True)
    ctx = {'bg': msv.make_bg(), 'particles': msv.make_particles(), 'duration': 10}
    footer = msv.PRESETS.get(args.preset, msv.PRESETS['general']).get('footer', '')
    n = len(cards)
    for k, i in enumerate([0, n // 2, n - 1]):
        img = msv.render_frame(ctx, 1.0, cards, args.title, 1.0 - i - 0.5, 1.0, footer)
        path = os.path.join(args.work_dir, f'preview_{k}.png')
        img.save(path)
        print('预览帧:', path, flush=True)


def build_parser():
    ap = argparse.ArgumentParser(description='整表高亮跟读 v2（跟随语音时长 + 响度标准化）')
    ap.add_argument('--input', required=True, help='词表 TSV')
    ap.add_argument('--out', default='study_v2.mp4', help='输出 MP4')
    ap.add_argument('--preset', default='english', choices=list(msv.PRESETS.keys()))
    ap.add_argument('--title', default='', help='标题（默认由 preset 生成）')
    ap.add_argument('--stage', default='all', choices=['all', 'audio', 'video', 'preview'],
                    help='all=全流程; audio=仅音轨; video=读缓存渲染画面; preview=预览帧')
    ap.add_argument('--work-dir', default='', help='中间产物目录（默认输出旁 _v2work）')
    ap.add_argument('--cache-dir', default='', help='语音缓存目录（默认 work-dir/cache）')
    ap.add_argument('--extra-cache', action='append', default=[],
                    help='额外只读缓存目录，可重复指定以复用历史语音')

    ap.add_argument('--en-voice', default=DEF_EN_VOICE)
    ap.add_argument('--en-rate', default=DEF_EN_RATE)
    ap.add_argument('--en-tempo', type=float, default=DEF_EN_TEMPO, help='主项变速，<1 更慢更清楚')
    ap.add_argument('--en-db', type=float, default=DEF_EN_DB, help='主项目标 RMS(dBFS)')
    ap.add_argument('--en-eq', default=DEF_EN_EQ, help='主项清晰度 EQ；传 "none" 关闭')
    ap.add_argument('--zh-voice', default=DEF_ZH_VOICE)
    ap.add_argument('--zh-rate', default=DEF_ZH_RATE)
    ap.add_argument('--zh-pitch', default=DEF_ZH_PITCH)
    ap.add_argument('--zh-vol', default=DEF_ZH_VOL)
    ap.add_argument('--zh-tempo', type=float, default=DEF_ZH_TEMPO, help='释义变速，>1 更快')
    ap.add_argument('--zh-db', type=float, default=DEF_ZH_DB, help='释义目标 RMS(dBFS)')

    ap.add_argument('--mode', default='variable', choices=['variable', 'fixed'],
                    help='variable=跟随语音长度消除空白; fixed=每卡固定秒数')
    ap.add_argument('--per-card', type=float, default=4.5, help='fixed 模式每卡秒数')
    ap.add_argument('--gap', type=float, default=DEF_GAP, help='词间净间隔秒数')
    ap.add_argument('--lead-in', type=float, default=DEF_LEAD_IN)
    ap.add_argument('--gap-en-zh', type=float, default=DEF_GAP_EN_ZH)
    ap.add_argument('--lead', type=float, default=DEF_LEAD)
    ap.add_argument('--tail', type=float, default=DEF_TAIL)

    ap.add_argument('--bgm', type=float, default=DEF_BGM)
    ap.add_argument('--no-bgm', action='store_true')
    ap.add_argument('--target-lufs', type=float, default=DEF_TARGET_LUFS)
    ap.add_argument('--tp', type=float, default=DEF_TP)
    ap.add_argument('--boost-db', type=float, default=2.5,
                    help='loudnorm 后再提升的平均响度 dB（默认 2.5）')
    ap.add_argument('--boost-limit', type=float, default=0.89,
                    help='boost 阶段硬削峰阈值（默认 0.89）')
    ap.add_argument('--mux-gain', type=float, default=DEF_MUX_GAIN)
    return ap


def main():
    ap = build_parser()
    args = ap.parse_args()
    if args.en_eq.lower() in ('none', 'off', '0', ''):
        args.en_eq = ''
    if not args.title:
        args.title = f'跟读 · {os.path.splitext(os.path.basename(args.input))[0]}'

    out_dir = os.path.dirname(os.path.abspath(args.out))
    args.work_dir = args.work_dir or os.path.join(out_dir, '_v2work')
    args.cache_dir = args.cache_dir or os.path.join(args.work_dir, 'cache')
    os.makedirs(args.work_dir, exist_ok=True)
    os.makedirs(args.cache_dir, exist_ok=True)

    cards = msv.load_cards(args.input)
    print(f'词表 {len(cards)} 条  带音标 {sum(1 for c in cards if c["hint"])}', flush=True)

    if args.stage == 'preview':
        stage_preview(cards, args)
        return

    durs_path = os.path.join(args.work_dir, 'card_durs.json')
    audio_wav = os.path.join(args.work_dir, 'audio_final.wav')

    if args.stage in ('all', 'audio'):
        en_paths, zh_paths = synth_cues(
            cards, args.en_voice, args.en_rate, args.zh_voice,
            args.zh_rate, args.zh_pitch, args.zh_vol,
            args.cache_dir, args.extra_cache)
        durs, total, _, _ = measure_durations(
            en_paths, zh_paths, args.work_dir, args.en_tempo, args.zh_tempo,
            args.en_eq, args.gap, args.lead_in, args.gap_en_zh, args.mode, args.per_card)
        final_wav, report = build_audio(cards, en_paths, zh_paths, durs, total, args.work_dir, args)
        json.dump({'durs': durs, 'total': total, 'report': report},
                  open(os.path.join(args.work_dir, 'state.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=2)
    else:  # video：读取已有音轨与时长
        state = json.load(open(os.path.join(args.work_dir, 'state.json'), encoding='utf-8'))
        durs, total = state['durs'], state['total']
        final_wav = audio_wav
        if not os.path.isfile(final_wav):
            raise RuntimeError(f'缺少音轨 {final_wav}，请先跑 --stage audio')

    if args.stage in ('all', 'video'):
        render_video(cards, durs, total, args.work_dir, args, final_wav)
        # 成片响度实测
        r = subprocess.run(['ffmpeg', '-hide_banner', '-i', args.out,
                            '-af', 'loudnorm=I=-11:TP=-1.5:LRA=7:print_format=json',
                            '-f', 'null', '-'], capture_output=True, text=True)
        import re
        mi = re.search(r'"input_i"\s*:\s*"([-0-9.]+)"', r.stderr)
        mt = re.search(r'"input_tp"\s*:\s*"([-0-9.]+)"', r.stderr)
        if mi:
            print(f'成片实测响度: {mi.group(1)} LUFS / {mt.group(1) if mt else "?"} dBTP', flush=True)


if __name__ == '__main__':
    main()
