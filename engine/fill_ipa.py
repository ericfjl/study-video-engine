#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词表音标补全工具。

为 TSV 词表中缺少 hint（第 2 列）的条目补音标，来源依次为：
  1. 本地课标词表（制表符分隔：单词<TAB>音标<TAB>释义），如 words_505.txt
  2. 免费词典 API dictionaryapi.dev（需联网，含并发限流退避）
  3. 手动覆盖表（纠正 API 返回的不准确音标）

只填补空白，不覆盖已有音标；会把词表备份为 *.noipa_backup.tsv。

用法：
  python fill_ipa.py --input words.tsv
  python fill_ipa.py --input words.tsv --ipa-source words_505.txt --workers 4
  python fill_ipa.py --input words.tsv --fix south=saʊθ act=ækt
"""
import argparse
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed


def clean_ipa(s):
    """规范音标文本：去斜杠、点号，统一近似符号。"""
    return (s.strip().strip('/').strip('[]')
            .replace('.', '').replace('ɹ', 'r').replace('ɡ', 'g')
            .replace('ˑ', 'ː'))


def load_local_ipa(paths):
    table = {}
    for p in paths:
        if not p or not os.path.isfile(p):
            continue
        with open(p, encoding='utf-8-sig', errors='replace') as f:
            for line in f:
                cols = line.rstrip('\n').split('\t')
                if len(cols) >= 2 and cols[0].strip() and cols[1].strip():
                    table.setdefault(cols[0].strip().lower(), clean_ipa(cols[1]))
    return table


def fetch_api(word, retries=6):
    url = 'https://api.dictionaryapi.dev/api/v2/entries/en/' + urllib.parse.quote(word)
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            data = json.load(urllib.request.urlopen(req, timeout=20))
            for entry in data:
                for ph in entry.get('phonetics', []):
                    text = ph.get('text') or ''
                    if text.strip('/[]'):
                        return clean_ipa(text)
            return ''
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(2.5 * (attempt + 1))
                continue
            time.sleep(1)
        except Exception:
            time.sleep(1.5)
    return ''


def parse_fix(items):
    fix = {}
    for it in items or []:
        if '=' in it:
            w, p = it.split('=', 1)
            fix[w.strip()] = clean_ipa(p)
    return fix


def main():
    ap = argparse.ArgumentParser(description='补全 TSV 词表音标')
    ap.add_argument('--input', required=True, help='词表 TSV')
    ap.add_argument('--ipa-source', action='append', default=[],
                    help='本地课标词表，可重复指定（优先于 API）')
    ap.add_argument('--workers', type=int, default=4, help='API 并发数，遇限流自动退避')
    ap.add_argument('--fix', action='append', default=[], help='手动覆盖 word=ipa，可重复')
    ap.add_argument('--cache', default='', help='抓取结果缓存 JSON（默认词表旁 ipa_fetched.json）')
    ap.add_argument('--dry-run', action='store_true', help='只报告不写文件')
    args = ap.parse_args()

    cache = args.cache or os.path.join(os.path.dirname(os.path.abspath(args.input)),
                                       'ipa_fetched.json')
    local = load_local_ipa(args.ipa_source)
    fix = parse_fix(args.fix)

    rows = []
    with open(args.input, encoding='utf-8-sig') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line.strip() or line.startswith('#'):
                rows.append([line])
            else:
                rows.append(line.split('\t'))

    missing = [r for r in rows if len(r) >= 2 and (not r[1].strip() or r[1].strip() == '//')]
    words = sorted({r[0].strip() for r in missing})
    print(f'总条目 {sum(1 for r in rows if len(r) >= 3)}  缺音标 {len(missing)}  '
          f'待抓单词 {len(words)}', flush=True)

    cache_data = {}
    if os.path.isfile(cache):
        cache_data = json.load(open(cache, encoding='utf-8'))
    # 应用本地词表与手动覆盖
    for w in words:
        lw = w.lower()
        if lw in local:
            cache_data[w] = local[lw]
        elif w in fix:
            cache_data[w] = fix[w]
    for w, p in fix.items():
        cache_data[w] = p

    todo = [w for w in words if not cache_data.get(w)]
    if todo:
        print(f'从词典 API 抓取 {len(todo)} 个（并发 {args.workers}）...', flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(fetch_api, w): w for w in todo}
            for n, f in enumerate(as_completed(futs), 1):
                w = futs[f]
                cache_data[w] = f.result()
                if n % 50 == 0:
                    print(f'  {n}/{len(todo)}', flush=True)
        json.dump(cache_data, open(cache, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    still = [w for w in words if not cache_data.get(w) or cache_data[w].startswith('ERR')]
    if still:
        print(f'仍缺 {len(still)} 个: {still[:30]}', flush=True)
        print('  提示：用 --fix word=ipa 手动补齐后重跑', flush=True)

    if not args.dry_run:
        backup = args.input + '.noipa_backup.tsv'
        if not os.path.isfile(backup):
            shutil.copy2(args.input, backup)
        filled = 0
        for r in rows:
            if len(r) >= 2 and (not r[1].strip() or r[1].strip() == '//'):
                p = cache_data.get(r[0].strip(), '')
                if p and not p.startswith('ERR'):
                    r[1] = '/' + p + '/'
                    filled += 1
        with open(args.input, 'w', encoding='utf-8') as f:
            for r in rows:
                f.write('\t'.join(r) + '\n')
        print(f'已补 {filled} 个音标 → {args.input}', flush=True)
        print(f'原表备份 → {backup}', flush=True)
    else:
        print('dry-run：未写文件', flush=True)


if __name__ == '__main__':
    main()
