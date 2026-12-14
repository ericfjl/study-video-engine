# -*- coding: utf-8 -*-
"""主动回忆（recall）与间隔复习排期的教学编排层。

教学设计先于画面：本模块只产出「怎么教」的确定性数据，不碰渲染。
输出的 recall_plan.json / review_schedule.json 是可校验、可复现的一等产物，
由 recall_render.py 逐帧执行，render.py 负责把它们写进 build_report / manifest。

三段式（检索练习）：
    prompt 提示 → think 停顿回想（静音）→ reveal 揭示核对
停顿段是核心：没有它，recall 就退化成跟读。默认 2.5s，与 profile 无关。

排期（间隔重复）：Day 1/2/4/7/14/30，每天按确定性轮转分配条目，
越靠后的复习日覆盖越全。排期只产出 JSON，不自动发视频（见 ADR-0007）。
"""
import hashlib
import json
import os

CONTRACT = 1
PHASES = ('prompt', 'think', 'reveal')
DEFAULT_SCHEDULE = [1, 2, 4, 7, 14, 30]

# 预览模式不联网，用固定估算时长代替真实语音时长
PREVIEW_DURATIONS = {'prompt': 1.2, 'reveal': 2.6}


def _clean(text):
    """朗读文本去换行，避免破坏 TTS 与缓存键。"""
    return str(text or '').replace('\n', ' ').replace('\r', ' ').strip()


def prompt_for(item, policy):
    """提示内容与是否朗读。绝不泄露答案 main。

    none         : 只给序号，不朗读（纯回想）
    first_letter : 首字母 + 下划线，不朗读（首字母线索）
    meaning      : 给释义并朗读，让学生回想主项（英语包最常用的反向回忆）
    """
    main = _clean(item.get('main'))
    meaning = _clean(item.get('meaning'))
    if policy == 'meaning' and meaning:
        return {'display': meaning, 'speak': meaning, 'read': True}
    if policy == 'first_letter' and main:
        head = main[0]
        return {'display': head + ' ' + '_' * min(6, max(1, len(main) - 1)),
                'speak': '', 'read': False}
    return {'display': '', 'speak': '', 'read': False}


def build_recall_plan(content, teaching, profile, item_order=None,
                      cue_durations=None):
    """生成三段式时间轴。

    cue_durations: {cue_key: seconds}，由 recall_render 在真实 TTS 后回填；
                    None 时用 PREVIEW_DURATIONS 估算（预览模式，不联网）。
    返回 dict，写盘由调用方负责（保证本模块纯函数、同输入同输出）。
    """
    items = list(content['items'])
    if item_order:
        items = [items[i] for i in item_order]
    rc = teaching['recall']
    policy = rc['hint_policy']
    prompt_s = float(rc['prompt_seconds'])
    reveal_s = float(rc['reveal_seconds'])
    lead = float(profile['timing']['lead'])
    tail = float(profile['timing']['tail'])
    gap = float(profile['timing']['gap'])
    vm, vz = profile['voice']['main'], profile['voice']['meaning']

    def dur(key, fallback):
        d = (cue_durations or {}).get(key)
        return float(d) if d and d > 0 else float(fallback)

    units = []
    cues = []
    t = lead
    for idx, item in enumerate(items):
        main = _clean(item.get('main'))
        hint = _clean(item.get('hint'))
        meaning = _clean(item.get('meaning'))
        speak_main = _clean(item.get('speak_main')) or main
        speak_meaning = _clean(item.get('speak_meaning')) or meaning
        pr = prompt_for(item, policy)

        # --- prompt: 提示（可能无语音）
        p_start = t
        p_dur = dur(f'{idx}:prompt', PREVIEW_DURATIONS['prompt']) if pr['read'] else 0.6
        if pr['read']:
            cues.append({'key': f'{idx}:prompt', 'at': round(t, 3),
                         'text': pr['speak'], 'voice': vz['voice'],
                         'rate': vz['rate'], 'pitch': vz.get('pitch', '+0Hz'),
                         'volume': vz.get('volume', '+0%')})
        p_end = t + p_dur

        # --- think: 停顿回想，静音（检索练习的关键）
        th_start = p_end
        th_end = th_start + prompt_s

        # --- reveal: 主项 + 释义，逐条朗读后留核对时间
        r_start = th_end
        k_main, k_mean = f'{idx}:main', f'{idx}:meaning'
        d_main = dur(k_main, PREVIEW_DURATIONS['reveal'] / 2)
        d_mean = dur(k_mean, PREVIEW_DURATIONS['reveal'] / 2)
        cues.append({'key': k_main, 'at': round(r_start, 3),
                     'text': speak_main, 'voice': vm['voice'],
                     'rate': vm['rate'], 'pitch': vm.get('pitch', '+0Hz'),
                     'volume': vm.get('volume', '+0%')})
        cues.append({'key': k_mean, 'at': round(r_start + d_main + 0.15, 3),
                     'text': speak_meaning, 'voice': vz['voice'],
                     'rate': vz['rate'], 'pitch': vz.get('pitch', '+0Hz'),
                     'volume': vz.get('volume', '+0%')})
        r_end = r_start + d_main + 0.15 + d_mean + reveal_s
        t = r_end + gap

        units.append({
            'index': idx,
            'main': main, 'hint': hint, 'meaning': meaning,
            'prompt_display': pr['display'],
            'prompt_read': pr['read'],
            'phases': [
                {'type': 'prompt', 'at': round(p_start, 3), 'duration': round(p_dur, 3)},
                {'type': 'think', 'at': round(th_start, 3), 'duration': round(prompt_s, 3)},
                {'type': 'reveal', 'at': round(r_start, 3), 'duration': round(r_end - r_start, 3)},
            ],
            'start': round(p_start, 3), 'end': round(r_end, 3),
        })

    total = t - gap + tail
    return {
        'contract': CONTRACT,
        'kind': 'recall_plan',
        'mode': 'recall',
        'hint_policy': policy,
        'prompt_seconds': prompt_s,
        'reveal_seconds': reveal_s,
        'items': len(units),
        'total_seconds': round(total, 3),
        'units': units,
        'cues': cues,
        'decorations': {'particles': 0, 'progress': False},
    }


def build_review_schedule(content, teaching, item_order=None):
    """间隔复习排期：Day 1/2/4/7/14/30，确定性轮转，不随机数。

    规则（可解释、可复现）：第 k 个复习日取「索引 % step == 0」的条目，
    step 随复习日递减 → 越往后覆盖越全；最后一天必然覆盖全部条目。
    只产出排期数据，不生成视频、不采集学生行为（ADR-0007 / ADR-0002）。
    """
    days = list(teaching['review_schedule'])
    n = len(content['items'])
    order = list(item_order) if item_order else list(range(n))
    out_days = []
    for k, day in enumerate(days):
        step = max(1, len(days) - k - 1)
        picked = [order[i] for i in range(len(order)) if i % step == 0] if k < len(days) - 1 else list(order)
        out_days.append({
            'day': day,
            'round': k + 1,
            'stride': step,
            'item_indices': picked,
            'item_count': len(picked),
            'suggestion': '用 recall 模式重跑这些条目（提示 → 回想 → 核对）',
        })
    return {
        'contract': CONTRACT,
        'kind': 'review_schedule',
        'schedule_days': days,
        'total_items': n,
        'order': order,
        'days': out_days,
        'privacy': '本地生成，不含学生身份与行为数据，不上传',
    }


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write('\n')
    return sha256_file(path)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()
