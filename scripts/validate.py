#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三层契约校验（不出片）。可写 validation.json 供 CI / conformance 使用。"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
import contract  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--content', required=True)
    ap.add_argument('--lesson', required=True)
    ap.add_argument('--profile', required=True)
    ap.add_argument('--out', default='', help='可选：写 validation.json')
    args = ap.parse_args()

    try:
        docs = contract.load_contract(args.content, args.lesson, args.profile)
        contract.fill_defaults(docs['lesson'], docs['profile'])
        result = {'ok': True, 'contract': contract.CONTRACT, 'errors': [],
                  'items': len(docs['content']['items']),
                  'profile': docs['profile']['name']}
        print('契约校验通过 | contract 1 | '
              f'{result["items"]} 条 | profile={result["profile"]}')
    except (ValueError, OSError) as e:
        result = {'ok': False, 'contract': contract.CONTRACT, 'errors': str(e).splitlines()}
        print('契约校验失败:', e, file=sys.stderr)

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
            f.write('\n')
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
