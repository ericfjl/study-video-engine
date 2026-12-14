# -*- coding: utf-8 -*-
"""可复现清单：输入哈希、引擎版本与源码哈希、解析参数、输出哈希与响度。

同一组输入重跑，output.sha256 必须一致。这是「确定性」从口号变成可验证凭证的地方。
"""
import hashlib
import json
import os
from datetime import datetime, timezone

CONTRACT = 1


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def sha256_dir(path, suffixes=('.py', '.json')):
    """目录源码哈希：vendored 引擎与基座一致性校验用。"""
    h = hashlib.sha256()
    if not os.path.isdir(path):
        return ''
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d != '__pycache__']
        for name in sorted(files):
            if not name.endswith(suffixes):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, path).replace(os.sep, '/')
            h.update(rel.encode('utf-8'))
            h.update(sha256_file(full).encode('ascii'))
    return h.hexdigest()


def build(engine_version, engine_dir, docs, plan, output_path, loudness=None,
          teaching_outputs=None):
    out = {
        'contract': CONTRACT,
        'engine_version': engine_version,
        'engine_hash': sha256_dir(engine_dir),
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'inputs': {
            'content': sha256_file(docs['paths']['content']),
            'lesson': sha256_file(docs['paths']['lesson']),
            'profile': sha256_file(docs['paths']['profile']),
        },
        'resolved': {
            'items': plan['item_count'],
            'mode': plan['mode'],
            'scenes': plan['scenes'],
            'voices': {k: docs['profile']['voice'][k]['voice'] for k in ('main', 'meaning')},
            'theme': docs['profile']['theme'],
        },
        'output': {'path': os.path.basename(output_path), 'sha256': '', 'bytes': 0},
        'usage': {'enabled': bool(docs['profile'].get('usage', {}).get('enabled', False))},
    }
    if teaching_outputs:
        out['teaching_outputs'] = teaching_outputs
    if os.path.isfile(output_path):
        out['output'].update({
            'sha256': sha256_file(output_path),
            'bytes': os.path.getsize(output_path),
        })
    if loudness:
        out['output'].update({k: v for k, v in loudness.items() if v is not None})
    return out


def write(manifest, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'manifest.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write('\n')
    return path
