#!/usr/bin/env python3
"""逐页比对两份 Markdown 的数字与符号多重集。

用法:
    python3 verify_numbers.py 基线.md 改写稿.md
    python3 verify_numbers.py 基线.md 改写稿.md --strict

用于审校或改写前后校验：只关心数字、骰式与符号有没有被动过。
页标记 <!-- pXXX --> 存在时按页比对，否则整篇比对。
有差异时退出码为 1；--strict 连顺序差异也报。
"""

import argparse
import re
import sys
from collections import Counter

TOKEN = re.compile(r'[0-9][0-9,\.]*|[★☆□■◎＊±]')
PAGE = re.compile(r'<!-- p(\d+) -->')


def split_pages(text):
    parts = re.split(r'(?=<!-- p\d+ -->)', text)
    pages = {}
    for part in parts:
        m = PAGE.match(part)
        if m:
            pages[int(m.group(1))] = part
    return pages


def tokens(text):
    return Counter(TOKEN.findall(text))


def main():
    ap = argparse.ArgumentParser(description='数字与符号多重集比对')
    ap.add_argument('base')
    ap.add_argument('target')
    ap.add_argument('--strict', action='store_true', help='同时比对出现顺序')
    args = ap.parse_args()

    base = open(args.base, encoding='utf-8').read()
    target = open(args.target, encoding='utf-8').read()

    bp, tp = split_pages(base), split_pages(target)
    if bp and tp:
        keys = sorted(set(bp) | set(tp))
        diffs = 0
        for key in keys:
            a, b = tokens(bp.get(key, '')), tokens(tp.get(key, ''))
            if a != b:
                diffs += 1
                print('p{} 基线多出 {}，改写稿多出 {}'.format(
                    key, dict(a - b), dict(b - a)))
        print('共 {} 页，差异页 {}'.format(len(keys), diffs))
        failed = diffs > 0
    else:
        a, b = tokens(base), tokens(target)
        if a == b:
            print('整篇数字与符号一致')
            failed = False
        else:
            print('基线多出 {}，改写稿多出 {}'.format(dict(a - b), dict(b - a)))
            failed = True

    if args.strict:
        sa = TOKEN.findall(base)
        sb = TOKEN.findall(target)
        if sa != sb:
            print('顺序或数量存在差异')
            failed = True

    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
