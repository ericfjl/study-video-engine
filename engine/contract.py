# -*- coding: utf-8 -*-
"""三层契约的加载、校验与交叉一致性检查。

唯一权威定义：../schemas/*.schema.json 与 ../references/contract.md
"""
import json
import os

from jsonschema_lite import load_schema, validate

CONTRACT = 1
SCHEMA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'schemas')
SCHEMAS = {
    'content': 'content.schema.json',
    'lesson': 'lesson.schema.json',
    'profile': 'profile.schema.json',
    'manifest': 'manifest.schema.json',
}


def load_json(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        return json.load(f)


def validate_doc(kind, doc):
    """返回错误列表。schema 文件缺失视为引擎安装不完整，直接报错。"""
    path = os.path.join(SCHEMA_DIR, SCHEMAS[kind])
    if not os.path.isfile(path):
        return [f'{kind}: schema file missing at {path} (engine not self-contained)']
    return validate(doc, load_schema(path))


def load_contract(content_path, lesson_path, profile_path):
    """加载三层并做 cross-check。失败抛 ValueError（不静默降级）。"""
    docs = {
        'content': load_json(content_path),
        'lesson': load_json(lesson_path),
        'profile': load_json(profile_path),
    }
    errors = []
    for kind, doc in docs.items():
        errors.extend(validate_doc(kind, doc))
    if errors:
        raise ValueError('契约校验失败:\n  ' + '\n  '.join(errors))

    for kind, doc in docs.items():
        if doc.get('contract') != CONTRACT:
            errors.append(f'{kind}.contract: 期望 {CONTRACT}，得到 {doc.get("contract")}')

    c, p = docs['content'], docs['profile']
    if c['subject'] != p['name'] and p['name'] != 'general':
        errors.append(f'content.subject={c["subject"]} 与 profile.name={p["name"]} 不一致（general 除外）')

    if errors:
        raise ValueError('契约交叉检查失败:\n  ' + '\n  '.join(errors))
    docs['paths'] = {'content': content_path, 'lesson': lesson_path, 'profile': profile_path}
    return docs


def fill_defaults(lesson, profile):
    """显式给出契约默认值（不依赖 schema 的 default 隐式注入，保证可复现）。"""
    t = lesson.get('teaching', {})
    t.setdefault('order', 'given')
    t.setdefault('mode', 'highlight')
    seg = t.setdefault('segment', {})
    seg.setdefault('max_items', 120)
    seg.setdefault('max_seconds', 300)
    seg.setdefault('split', False)
    t.setdefault('review_schedule', [1, 2, 4, 7, 14, 30])
    recall = t.setdefault('recall', {})
    recall.setdefault('prompt_seconds', 2.5)
    recall.setdefault('reveal_seconds', 1.5)
    recall.setdefault('hint_policy', 'none')
    t.setdefault('difficulty', 'normal')

    timing = profile.setdefault('timing', {})
    timing.setdefault('mode', 'variable')
    timing.setdefault('gap', 0.5)
    timing.setdefault('lead_in', 0.15)
    timing.setdefault('gap_main_meaning', 0.25)
    timing.setdefault('lead', 1.0)
    timing.setdefault('tail', 1.0)
    timing.setdefault('per_card', 4.5)
    timing.setdefault('bgm', 0.28)

    loud = profile.setdefault('loudness', {})
    loud.setdefault('target_lufs', -11.0)
    loud.setdefault('tp', -1.5)
    loud.setdefault('boost_db', 2.5)
    loud.setdefault('boost_limit', 0.89)
    loud.setdefault('mux_gain', -1.5)

    theme = profile.setdefault('theme', {})
    theme.setdefault('particles', 0)
    theme.setdefault('progress', False)
    theme.setdefault('width', 720)
    theme.setdefault('height', 1280)
    theme.setdefault('fps', 24)

    for key in ('main', 'meaning'):
        v = profile['voice'][key]
        v.setdefault('tempo', 1.0)
        v.setdefault('target_db', -12.0)
        v.setdefault('rate', '-10%')
        v.setdefault('pitch', '+0Hz')
        v.setdefault('volume', '+0%')
        v.setdefault('eq', '')
    return lesson, profile
