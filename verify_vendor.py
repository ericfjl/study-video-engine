#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验构建出的学科包：engine 自包含、与基座源码一致、包名与 SKILL.md 对齐。

    python verify_vendor.py ../dist/study-video-english

基座修 bug 后若包没重建，哈希会不符 → 提示 build.py --all。
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import contract  # noqa: E402
import manifest as manifest_mod  # noqa: E402

REQUIRED = ('av_utils.py', 'make_study_video.py', 'make_study_v2.py', 'check_env.py',
            'contract.py', 'adapter.py', 'timeline.py', 'manifest.py', 'jsonschema_lite.py',
            'recall.py', 'recall_render.py')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('package', help='学科包目录（或 zip，需先解压）')
    ap.add_argument('--base', default=os.path.join(ROOT, 'engine'), help='基座 engine 目录')
    args = ap.parse_args()
    pkg = os.path.abspath(args.package)
    errors = []
    checks = []

    def ck(name, cond, detail=''):
        checks.append((name, bool(cond), detail))
        if not cond:
            errors.append(name + (': ' + detail if detail else ''))

    eng = os.path.join(pkg, 'engine')
    ck('engine/ 存在', os.path.isdir(eng))
    if os.path.isdir(eng):
        missing = [f for f in REQUIRED if not os.path.isfile(os.path.join(eng, f))]
        ck('engine 文件齐备', not missing, str(missing))
        ck('scripts/render.py 存在', os.path.isfile(os.path.join(pkg, 'scripts', 'render.py')))
        ck('schemas 齐备', all(os.path.isfile(os.path.join(pkg, 'schemas', n))
                               for n in contract.SCHEMAS.values()))
        vp = os.path.join(pkg, 'VENDOR.json')
        ck('VENDOR.json 存在', os.path.isfile(vp))
        if os.path.isfile(vp):
            v = json.load(open(vp, encoding='utf-8'))
            got = manifest_mod.sha256_dir(eng)
            ck('包内 engine 哈希与 VENDOR 一致', got == v.get('base_engine_hash'),
               f'{got[:12]} vs {str(v.get("base_engine_hash"))[:12]}')
            ck('包内 engine 与基座一致', got == manifest_mod.sha256_dir(args.base),
               '包是旧引擎构建的，请重跑 build.py --all')
            ck('contract 版本一致', v.get('contract') == contract.CONTRACT)
        name = os.path.basename(os.path.normpath(pkg))
        sk = os.path.join(pkg, 'SKILL.md')
        if os.path.isfile(sk):
            m = re.search(r'^name:\s*(\S+)', open(sk, encoding='utf-8').read(), re.M)
            ck('SKILL.md name 与目录名一致', bool(m) and m.group(1) == name,
               f'{name} vs {m.group(1) if m else "?"}')
        else:
            ck('SKILL.md 存在', False)
        pf = os.path.join(pkg, 'profiles')
        if os.path.isdir(pf):
            for f in os.listdir(pf):
                if f.endswith('.json'):
                    errs = contract.validate_doc('profile', json.load(open(os.path.join(pf, f), encoding='utf-8')))
                    ck(f'profile {f} 合规', not errs, str(errs))

    for name, ok, detail in checks:
        print(f'[{"OK" if ok else "FAIL"}] {name}' + (f' — {detail}' if detail and not ok else ''))
    print(f'\n{sum(1 for _, ok, _ in checks if ok)}/{len(checks)} checks'
          + ('  ✅' if not errors else '  ❌'))
    if errors:
        print('失败项:', '; '.join(errors))
    return 0 if not errors else 1


if __name__ == '__main__':
    sys.exit(main())
