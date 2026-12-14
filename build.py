#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建期内联：把基座引擎塞进学科包，产出可单独安装、单独运行的自包含目录。

    python build.py --subject english --out ../dist/
    python build.py --all --out ../dist/ --zip
    python build.py --scaffold physics          # 生成新学科骨架

不是脚手架：产物里带着 engine/ 源码，且每条视频逐帧调用它。
基座自身不上架，上架的是这里的产物。
"""
import argparse
import json
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import manifest as manifest_mod  # noqa: E402

ENGINE_FILES = ('.py',)
COPY_DIRS = ('engine', 'scripts', 'schemas')
SUBJECT_FILES = ('SKILL.md', 'VENDOR.json')
CONTRACT = 1
ENGINE_VERSION = 'engine-v0.2.0'


def read_json(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        return json.load(f)


def copy_tree(src, dst, suffixes=None):
    os.makedirs(dst, exist_ok=True)
    n = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d != '__pycache__']
        rel = os.path.relpath(root, src)
        target = dst if rel == '.' else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for f in sorted(files):
            if suffixes and not f.endswith(suffixes):
                continue
            if f.endswith('.pyc'):
                continue
            shutil.copy2(os.path.join(root, f), os.path.join(target, f))
            n += 1
    return n


def build_subject(name, out_root, make_zip=False):
    src = os.path.join(ROOT, 'subjects', name)
    if not os.path.isdir(src):
        raise SystemExit(f'学科源码不存在: {src}（先用 --scaffold {name} 生成）')
    pkg = os.path.join(out_root, f'study-video-{name}')
    if os.path.isdir(pkg):
        shutil.rmtree(pkg)
    os.makedirs(pkg)

    counts = {}
    # 1) 引擎与工具：白名单复制，不把仓库其它目录带进包
    for d in COPY_DIRS:
        suffixes = ENGINE_FILES if d == 'engine' else None
        counts[d] = copy_tree(os.path.join(ROOT, d), os.path.join(pkg, d), suffixes)

    # 2) profile：该学科 + general 兜底
    os.makedirs(os.path.join(pkg, 'profiles'), exist_ok=True)
    profiles = [f'{name}.json', 'general.json']
    for f in profiles:
        s = os.path.join(ROOT, 'profiles', f)
        if os.path.isfile(s):
            shutil.copy2(s, os.path.join(pkg, 'profiles', f))
    counts['profiles'] = len(os.listdir(os.path.join(pkg, 'profiles')))

    # 3) 学科源码（SKILL.md / adapters / assets）
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d != '__pycache__']
        rel = os.path.relpath(root, src)
        target = pkg if rel == '.' else os.path.join(pkg, rel)
        os.makedirs(target, exist_ok=True)
        for f in sorted(files):
            if f in ('VENDOR.json',) or f.endswith('.pyc'):
                continue
            shutil.copy2(os.path.join(root, f), os.path.join(target, f))
    counts['subject_src'] = sum(len(fs) for _, _, fs in os.walk(src))

    # 4) assets 白名单（只放主题与模板数据，绝不放下载素材）
    os.makedirs(os.path.join(pkg, 'assets'), exist_ok=True)
    for f in ('theme_default.json', 'example_content.json', 'example_lesson.json',
              'example_lesson_recall.json', 'example_words.tsv'):
        shutil.copy2(os.path.join(ROOT, 'assets', f), os.path.join(pkg, 'assets', f))

    # 5) 版本锁：包内记录基座引擎哈希，供 verify_vendor.py 校验
    vendor = {
        'contract': CONTRACT,
        'engine_version': ENGINE_VERSION,
        'engine_hash': manifest_mod.sha256_dir(os.path.join(ROOT, 'engine')),
        'base_engine_hash': manifest_mod.sha256_dir(os.path.join(pkg, 'engine')),
        'subject': name,
        'note': '构建期内联产物；engine/ 为基座源码副本，运行时不依赖基座目录。',
    }
    with open(os.path.join(pkg, 'VENDOR.json'), 'w', encoding='utf-8') as f:
        json.dump(vendor, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write('\n')

    if make_zip:
        zp = pkg + '.zip'
        with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
            for r, ds, fs in os.walk(pkg):
                ds[:] = [d for d in ds if d != '__pycache__']
                for fn in sorted(fs):
                    full = os.path.join(r, fn)
                    z.write(full, os.path.join(os.path.basename(pkg),
                                               os.path.relpath(full, pkg)))
        print(f'[zip] {zp}')
    print(f'[build] {pkg}  ' + ' '.join(f'{k}={v}' for k, v in counts.items()))
    print(f'         engine_hash={vendor["engine_hash"][:16]}…')
    return pkg


def scaffold(name, out=None):
    base = os.path.join(ROOT, 'subjects', name)
    if out:
        base = os.path.abspath(out)
    if os.path.isdir(base) and os.listdir(base):
        raise SystemExit(f'目录已存在且非空: {base}')
    tpl = os.path.join(ROOT, 'templates', 'subject-skill')
    os.makedirs(os.path.join(base, 'adapters'), exist_ok=True)
    os.makedirs(os.path.join(base, 'assets'), exist_ok=True)

    subs = {'NAME': name, 'DISPLAY': name}
    for f, dest in (('SKILL.md.tmpl', 'SKILL.md'),
                    ('adapter.py.tmpl', os.path.join('adapters', f'{name}.py'))):
        s = open(os.path.join(tpl, f), encoding='utf-8').read()
        for k, v in subs.items():
            s = s.replace('{{' + k + '}}', v)
        open(os.path.join(base, dest), 'w', encoding='utf-8').write(s)

    p = read_json(os.path.join(ROOT, 'profiles', 'general.json'))
    p.update({'name': name, 'display_name': f'学习视频 · {name}',
              'derived_from': f'由 templates/subject-skill 生成，待按 {name} 学科调参并补来源',
              'adapter': {'name': name, 'validator': f'adapters.{name}'}})
    # 直接以 general 为底生成新 profile，保证结构符合 schema
    with open(os.path.join(ROOT, 'profiles', f'{name}.json'), 'w', encoding='utf-8') as f:
        json.dump(p, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write('\n')
    print(f'[scaffold] {base} + profiles/{name}.json')
    print('  下一步：调 profile 并写 derived_from → python conformance/run.py → build.py --subject ' + name)
    return base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--subject', default='')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--scaffold', default='')
    ap.add_argument('--out', default=os.path.join(ROOT, '..', 'dist'))
    ap.add_argument('--zip', action='store_true')
    args = ap.parse_args()

    if args.scaffold:
        scaffold(args.scaffold)
        return
    out_root = os.path.abspath(args.out)
    os.makedirs(out_root, exist_ok=True)
    if args.all:
        sk = read_json(os.path.join(ROOT, 'skills.json'))
        names = [s['name'].replace('study-video-', '') for s in sk['skills']
                 if s['role'] == 'subject' and s.get('status') != 'planned'
                 and os.path.isdir(os.path.join(ROOT, 'subjects', s['name'].replace('study-video-', '')))]
    elif args.subject:
        names = [args.subject]
    else:
        raise SystemExit('需指定 --subject / --all / --scaffold')
    for n in names:
        build_subject(n, out_root, args.zip)


if __name__ == '__main__':
    main()
