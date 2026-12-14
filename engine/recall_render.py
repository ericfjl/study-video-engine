#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recall 三段式渲染：把 recall_plan.json 逐帧执行成 recall.mp4。

复用已验证引擎的字体、配色、音频解码与响度链，但不复用整表 render_frame
（那是跟读画面，recall 是「遮挡答案 → 停顿 → 揭示」的另一种画面）。
遵守 scene_types.md 一致性约束：无粒子、无进度条、无无关 BGM，只有
「画面文字 + 语音」双通道；停顿段是教学信号，不是装饰进度条。

两遍时间轴：先按估算时长取出 cue 列表 → 合成并实测每条语音 → 用真实时长
回填精确 plan。缓存键内容寻址，同输入重跑字节一致。
"""
import asyncio
import bisect
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

import av_utils as av
import make_study_video as msv
import recall

W, H, FPS = msv.W, msv.H, msv.FPS
SR = av.SR


def cache_key(cue):
    raw = '|'.join(str(cue.get(k, '')) for k in
                   ('text', 'voice', 'rate', 'pitch', 'volume')).encode('utf-8')
    return hashlib.md5(raw).hexdigest()[:16]


async def _tts_all(cues, cache_dir, retries=5, concurrency=4):
    try:
        import edge_tts
    except ImportError:
        raise RuntimeError('recall 渲染需要 edge-tts；预览模式 --preview 不联网')
    os.makedirs(cache_dir, exist_ok=True)
    sem = asyncio.Semaphore(concurrency)

    async def one(cue):
        path = os.path.join(cache_dir, f'recall_{cache_key(cue)}.mp3')
        if os.path.isfile(path) and os.path.getsize(path) > 800:
            return cue['key'], path
        last = 'unknown'
        for attempt in range(retries):
            try:
                async with sem:
                    await edge_tts.Communicate(cue['text'], cue['voice'],
                                               rate=cue['rate'],
                                               pitch=cue.get('pitch', '+0Hz'),
                                               volume=cue.get('volume', '+0%')).save(path)
                if os.path.isfile(path) and os.path.getsize(path) > 800:
                    return cue['key'], path
                last = 'empty output'
            except Exception as e:  # noqa: BLE001
                last = f'{type(e).__name__}: {e}'
                try:
                    if os.path.isfile(path):
                        os.remove(path)
                except OSError:
                    pass
            await asyncio.sleep(min(4.0, 0.5 * (2 ** attempt)))
        raise RuntimeError(f'TTS failed: {cue["text"][:30]} ({last})')

    return dict(await asyncio.gather(*[one(c) for c in cues]))


def synth_and_measure(cues, cache_dir):
    """返回 {cue_key: seconds} 与 {cue_key: mp3路径}。"""
    paths = asyncio.run(_tts_all(cues, cache_dir))
    durs = {k: av.probe_duration(p) for k, p in paths.items()}
    return durs, paths


def build_audio(plan, paths, work_dir, loudness):
    """按精确 at 放置语音，不压缩（recall 的静音停顿是教学设计，不能被动过）。"""
    total = plan['total_seconds']
    n = max(1, int(total * SR))
    track = np.zeros(n + SR, dtype=np.float64)
    for cue in plan['cues']:
        p = paths.get(cue['key'])
        a = av.decode_audio(p, SR)
        if a.size == 0:
            continue
        s0 = int(round(cue['at'] * SR))
        s1 = min(len(track), s0 + len(a))
        if s1 > s0:
            track[s0:s1] += a[:s1 - s0]
    # tanh 软限幅，与 av_utils.mix_timeline 一致
    track = np.tanh(track * 1.05) * 0.95
    raw = os.path.join(work_dir, 'recall_raw.wav')
    tight = os.path.join(work_dir, 'recall_tight.wav')
    final_wav = os.path.join(work_dir, 'recall_audio.wav')
    av.write_wav(track[:n], raw, SR)

    l = loudness
    af = (f'acompressor=threshold=-20dB:ratio=2.5:knee=6dB:attack=15:release=180,'
          f'loudnorm=I={l["target_lufs"]}:TP={l["tp"]}:LRA=7,'
          f'alimiter=level=true:limit=0.95,'
          f'afade=t=in:st=0:d=1,afade=t=out:st={max(0.0, total - 2.0)}:d=2')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', raw, '-af', af,
                    '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', tight], check=True)
    boost = (f'volume={l["boost_db"]}dB,'
             f'alimiter=level=false:limit={l["boost_limit"]}:attack=1:release=10')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', tight, '-af', boost,
                    '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', final_wav], check=True)
    return final_wav


def draw_frame(ctx, unit, phase, plan, labels):
    """三态画面。reveal 才出现答案，prompt/think 一律不泄露 main。"""
    img = ctx['bg'].copy()
    d = ImageDraw.Draw(img, 'RGBA')
    idx = unit['index']
    total = plan['items']

    msv.paste_text(img, labels.get('recall_title', '主动回忆练习'), (W / 2, 56), 30, 'cyan')
    msv.paste_text(img, f'第 {idx + 1} / {total} 条', (W / 2, 100), 22, 'muted')

    gold, panel, white, purple = (msv.COLORS['gold'], msv.COLORS['panel'],
                                  msv.COLORS['white'], msv.COLORS['purple'])
    if phase['type'] == 'reveal':
        msv.paste_text(img, '核对答案', (W / 2, 150), 26, 'green')
        d.rounded_rectangle([60, 200, W - 60, 520], radius=28,
                            fill=(*panel, 220), outline=(*gold, 255), width=3)
        msv.paste_text(img, unit['main'], (W / 2, 280),
                       msv.fit_size(unit['main'], 92, W - 160), 'gold', stroke=1)
        if unit['hint']:
            msv.paste_text(img, unit['hint'], (W / 2, 380),
                           msv.fit_size(unit['hint'], 38, W - 160), 'purple')
        if unit['meaning']:
            msv.paste_text(img, unit['meaning'], (W / 2, 460),
                           msv.fit_size(unit['meaning'], 46, W - 160), 'white')
    else:
        tag = '听提示' if phase['type'] == 'prompt' else '想一想…'
        msv.paste_text(img, tag, (W / 2, 170), 34, 'green' if phase['type'] == 'prompt' else 'gold')
        d.rounded_rectangle([60, 230, W - 60, 520], radius=28,
                            fill=(*panel, 205), outline=(*purple, 190), width=2)
        pd = unit['prompt_display']
        if pd:
            msv.paste_text(img, pd, (W / 2, 350),
                           msv.fit_size(pd, 76, W - 160), 'white', stroke=1)
        else:
            msv.paste_text(img, '？', (W / 2, 350), 110, 'gold')
        if phase['type'] == 'think':
            msv.paste_text(img, f'回想 {plan["prompt_seconds"]:g} 秒', (W / 2, 470), 26, 'muted')
        else:
            msv.paste_text(img, '回想它的说法', (W / 2, 470), 26, 'muted')

    msv.paste_text(img, '提示 → 回想 → 核对', (W / 2, 1244), 20, 'muted')
    return img.convert('RGB')


def phase_lookup(plan, t):
    """返回 (unit, phase)；落在尾部留白时归于最后一段。"""
    units = plan['units']
    starts = [u['start'] for u in units]
    i = max(0, min(len(units) - 1, bisect.bisect_right(starts, t) - 1))
    u = units[i]
    ats = [p['at'] for p in u['phases']]
    j = max(0, min(2, bisect.bisect_right(ats, t) - 1))
    return u, u['phases'][j]


def render_video(plan, work_dir, out_path, audio_wav, labels, mux_gain):
    ctx = {'bg': msv.make_bg()}
    total = plan['total_seconds']
    frames = int(total * FPS)
    silent = os.path.join(work_dir, 'recall_silent.mp4')
    cmd = ['ffmpeg', '-y', '-f', 'rawvideo', '-vcodec', 'rawvideo',
           '-s', f'{W}x{H}', '-pix_fmt', 'rgb24', '-r', str(FPS), '-i', '-',
           '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
           '-pix_fmt', 'yuv420p', '-movflags', '+faststart', silent]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        for fi in range(frames):
            t = fi / FPS
            u, ph = phase_lookup(plan, t)
            p.stdin.write(draw_frame(ctx, u, ph, plan, labels).tobytes())
    finally:
        p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError('recall 画面渲染失败')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', silent, '-i', audio_wav,
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                    '-af', f'volume={mux_gain}dB',
                    '-c:a', 'aac', '-b:a', '192k', '-t', f'{total:.2f}',
                    '-movflags', '+faststart', out_path], check=True)
    return out_path


def render_preview(plan, work_dir, labels):
    """只出 3 张预览帧（prompt / think / reveal），不联网、不出 mp4。"""
    os.makedirs(work_dir, exist_ok=True)
    ctx = {'bg': msv.make_bg()}
    u = plan['units'][0]
    paths = []
    for k, ph in enumerate(u['phases']):
        path = os.path.join(work_dir, f'recall_preview_{k + 1}_{ph["type"]}.png')
        draw_frame(ctx, u, ph, plan, labels).save(path)
        paths.append(path)
    return paths


def run(content, teaching, profile, out_dir, preview=False, item_order=None):
    """生成 recall_plan.json / review_schedule.json，preview 或 recall.mp4。

    返回 dict：产物路径、哈希、单元数、总时长，供 render.py 写进 report/manifest。
    """
    work_dir = os.path.join(out_dir, '_work', 'recall')
    os.makedirs(work_dir, exist_ok=True)
    labels = profile.get('labels', {})

    # 第 1 遍：估算时间轴，拿到 cue 列表
    draft = recall.build_recall_plan(content, teaching, profile, item_order)
    if preview:
        plan = draft
        paths = render_preview(plan, work_dir, labels)
    else:
        durs, paths_dict = synth_and_measure(draft['cues'],
                                             os.path.join(work_dir, 'cache'))
        # 第 2 遍：真实语音时长回填，得到精确且可复现的时间轴
        plan = recall.build_recall_plan(content, teaching, profile,
                                        item_order, cue_durations=durs)
        audio = build_audio(plan, paths_dict, work_dir, profile['loudness'])
        render_video(plan, work_dir, os.path.join(out_dir, 'recall.mp4'),
                     audio, labels, profile['loudness']['mux_gain'])
        paths = [os.path.join(out_dir, 'recall.mp4')]

    plan_path = os.path.join(out_dir, 'recall_plan.json')
    sched_path = os.path.join(out_dir, 'review_schedule.json')
    schedule = recall.build_review_schedule(content, teaching, item_order)
    hp = recall.write_json(plan_path, plan)
    hs = recall.write_json(sched_path, schedule)

    return {
        'preview': preview,
        'plan_path': plan_path,
        'schedule_path': sched_path,
        'recall_plan_sha256': hp,
        'review_schedule_sha256': hs,
        'units': plan['items'],
        'total_seconds': plan['total_seconds'],
        'cues': len(plan['cues']),
        'think_seconds': teaching['recall']['prompt_seconds'],
        'hint_policy': teaching['recall']['hint_policy'],
        'review_days': schedule['schedule_days'],
        'outputs': [os.path.basename(p) for p in paths],
        'decorations': plan['decorations'],
    }
