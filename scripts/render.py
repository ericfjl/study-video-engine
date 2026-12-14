#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""唯一入口：三层契约 → 校验 → 教学计划 → 参数翻译 → 出片 + 可复现清单。

用法：
  python scripts/render.py --content c.json --lesson l.json --profile p.json --out out/
  python scripts/render.py ... --preview       # 只出 3 张预览帧，不耗 TTS
  python scripts/render.py ... --stage audio   # 分阶段（大词表续跑）
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, 'engine')
sys.path.insert(0, ENGINE)

import adapter  # noqa: E402
import contract  # noqa: E402
import manifest as manifest_mod  # noqa: E402
import recall_render  # noqa: E402
import timeline  # noqa: E402

V2 = os.path.join(ENGINE, 'make_study_v2.py')
ENGINE_VERSION = 'engine-v0.2.0'


def build_command(tsv, final, stage, docs, work_dir):
    p = docs['profile']
    c = docs['content']
    vm, vz = p['voice']['main'], p['voice']['meaning']
    t, loud = p['timing'], p['loudness']
    labels = p.get('labels', {})
    title = labels.get('title') or c['title']

    # 一律用 --key=value：rate/pitch/db/gain 常以 '-' 开头，
    # 拆成两个 argv 会被 argparse 误判为选项（实测 -10% 触发 expected one argument）。
    opts = {
        'input': tsv, 'out': final,
        'preset': adapter.resolve_preset(p),
        'title': title,
        'stage': stage,
        'work-dir': work_dir,
        'cache-dir': os.path.join(work_dir, 'cache'),
        'en-voice': vm['voice'], 'en-rate': vm['rate'],
        'en-tempo': vm['tempo'], 'en-db': vm['target_db'],
        'en-eq': vm.get('eq') or 'none',
        'zh-voice': vz['voice'], 'zh-rate': vz['rate'],
        'zh-pitch': vz['pitch'], 'zh-vol': vz['volume'],
        'zh-tempo': vz['tempo'], 'zh-db': vz['target_db'],
        'mode': t['mode'], 'per-card': t['per_card'],
        'gap': t['gap'], 'lead-in': t['lead_in'],
        'gap-en-zh': t['gap_main_meaning'],
        'lead': t['lead'], 'tail': t['tail'],
        'bgm': t['bgm'],
        'target-lufs': loud['target_lufs'], 'tp': loud['tp'],
        'boost-db': loud['boost_db'], 'boost-limit': loud['boost_limit'],
        'mux-gain': loud['mux_gain'],
    }
    return [sys.executable, V2] + [f'--{k}={v}' for k, v in opts.items()]


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write('\n')


def main():
    ap = argparse.ArgumentParser(description='study-video-engine 单一渲染入口')
    ap.add_argument('--content', required=True)
    ap.add_argument('--lesson', required=True)
    ap.add_argument('--profile', required=True)
    ap.add_argument('--out', required=True, help='输出目录')
    ap.add_argument('--stage', default='all', choices=['all', 'audio', 'video', 'preview'])
    ap.add_argument('--preview', action='store_true', help='等价于 --stage preview')
    ap.add_argument('--engine-version', default=ENGINE_VERSION)
    args = ap.parse_args()

    docs = contract.load_contract(args.content, args.lesson, args.profile)
    contract.fill_defaults(docs['lesson'], docs['profile'])

    out = os.path.abspath(args.out)
    work_dir = os.path.join(out, '_work')
    os.makedirs(work_dir, exist_ok=True)
    tsv = os.path.join(work_dir, 'content.tsv')
    # 教学编排层给出索引序列，跟读片 / 回忆片 / 复习排期共用同一顺序
    order = adapter.order_indices(docs['content']['items'], docs['lesson']['teaching'])
    n = adapter.to_tsv(docs['content'], docs['lesson']['teaching'], tsv)

    plan = timeline.build_plan(docs['lesson'], n)
    warns = timeline.warnings(plan)
    stage = 'preview' if args.preview else args.stage
    final = os.path.join(out, 'final.mp4')
    recall_active = plan['recall_active'] and stage in ('all', 'preview')
    # recall 模式只出回忆片；mixed 模式 = 跟读片 + 回忆片
    run_main = plan['mode'] != 'recall'

    cmd = build_command(tsv, final, stage, docs, work_dir)
    print(f'[engine] {n} 条 · mode={plan["mode"]} · scenes={" → ".join(plan["scenes"])}', flush=True)
    for w in warns:
        print('[warn] ' + w, flush=True)
    if plan['recall_active'] and not recall_active:
        print('[warn] 分阶段模式（audio/video）跳过 recall 段，用 --stage all 补齐', flush=True)
    if run_main:
        rc = subprocess.run(cmd, cwd=ENGINE).returncode
        if rc != 0:
            raise SystemExit(f'渲染失败 (exit {rc})')

    recall_info = None
    if recall_active:
        recall_info = recall_render.run(docs['content'], docs['lesson']['teaching'],
                                      docs['profile'], out,
                                      preview=(stage == 'preview'),
                                      item_order=order)
        print(f'[recall] {recall_info["units"]} 单元 · {recall_info["cues"]} cue · '
              f'停顿 {recall_info["think_seconds"]}s · 排期 {recall_info["review_days"]}',
              flush=True)

    primary = final if run_main else os.path.join(out, 'recall.mp4')
    # 只把稳定指纹写进 manifest（不含绝对路径、不含时间戳）
    mf_outputs = None
    if recall_info:
        mf_outputs = {k: recall_info[k] for k in
                      ('recall_plan_sha256', 'review_schedule_sha256', 'units',
                       'cues', 'think_seconds', 'hint_policy', 'review_days', 'outputs')}

    report = {
        'contract': contract.CONTRACT,
        'engine_version': args.engine_version,
        'stage': stage,
        'plan': plan,
        'warnings': warns,
        'profile_name': docs['profile']['name'],
        'derived_from': docs['profile'].get('derived_from', ''),
        'resolved': {
            'preset': adapter.resolve_preset(docs['profile']),
            'voice': {k: docs['profile']['voice'][k] for k in ('main', 'meaning')},
            'timing': docs['profile']['timing'],
            'loudness': docs['profile']['loudness'],
            'theme': docs['profile']['theme'],
        },
        'output': os.path.basename(primary),
    }
    if recall_info:
        report['teaching_outputs'] = recall_info
    write_json(os.path.join(out, 'build_report.json'), report)

    mf = manifest_mod.build(args.engine_version, ENGINE, docs, plan, primary,
                            teaching_outputs=mf_outputs)
    errs = contract.validate_doc('manifest', mf)
    if errs:
        raise SystemExit('manifest 不符合契约: ' + '; '.join(errs))
    manifest_mod.write(mf, out)
    print(f'[done] {out} (stage={stage})', flush=True)
    print(f'[manifest] {mf["output"]["sha256"] or "(预览模式无成片)"}', flush=True)


if __name__ == '__main__':
    main()
