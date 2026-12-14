# -*- coding: utf-8 -*-
"""lesson.json → 教学计划（场景序列、分段、复习排期、回忆参数）。

教学设计先于画面：这里输出的是「怎么教」，render.py 才把它翻译成渲染参数。
"""
DEFAULT_SEQUENCES = {
    'highlight': ['intro', 'list_highlight', 'outro'],
    'recall': ['intro', 'recall', 'outro'],
    'mixed': ['intro', 'list_highlight', 'recall', 'outro'],
}
IMPLEMENTED = {'intro', 'list_highlight', 'card', 'outro', 'recall'}


def build_plan(lesson, item_count):
    t = lesson['teaching']
    scenes = [s['type'] for s in lesson.get('scenes', [])] or DEFAULT_SEQUENCES[t['mode']]
    seg = t['segment']
    per_segment = seg['max_items']
    count = max(1, -(-item_count // per_segment))
    plan = {
        'mode': t['mode'],
        'order': t.get('order', 'given'),
        'scenes': scenes,
        'item_count': item_count,
        'segment': {
            'max_items': per_segment,
            'max_seconds': seg['max_seconds'],
            'split': seg['split'],
            'planned_segments': count,
        },
        'review_schedule': t['review_schedule'],
        'recall': t['recall'],
        'difficulty': t.get('difficulty', 'normal'),
        'recall_active': 'recall' in scenes,
        'review_days': len(t['review_schedule']),
        'unimplemented_scenes': [s for s in scenes if s not in IMPLEMENTED],
    }
    return plan


def warnings(plan):
    out = []
    if plan['unimplemented_scenes']:
        out.append('场景尚未实现（契约已就位，随学科包开发）: '
                   + ', '.join(plan['unimplemented_scenes']))
    if plan['recall_active']:
        out.append('recall 段会额外产出 recall.mp4 / recall_plan.json / '
                   'review_schedule.json；排期只生成数据，不自动发视频')
    if plan['segment']['planned_segments'] > 1 and not plan['segment']['split']:
        out.append(f"共 {plan['segment']['planned_segments']} 段，但未开 segment.split；"
                   '建议开启分集或调大 max_items')
    if plan['item_count'] > 200:
        out.append('超过 200 条，整表字号会被压到约 13px，建议分集')
    return out
