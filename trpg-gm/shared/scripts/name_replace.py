#!/usr/bin/env python3
"""按对照表批量替换译名，先报告命中再决定是否写回。

对照表格式（制表符或竖线分隔，每行两条）:
    旧译<TAB>新译
    旧译 | 新译

用法:
    python3 name_replace.py 译文.md 对照表.tsv
    python3 name_replace.py 译文.md 对照表.tsv --apply

默认只输出每条规则的命中次数与一处上下文，不写文件。
加 --apply 才写回。替换按旧译长度从长到短，避免短词先吃掉长词。
"""

import argparse
import re
import sys

LINE = re.compile(r'^(.+?)\s*(?:\t|\|)\s*(.+?)\s*$')


def load_map(path):
    pairs = []
    for line in open(path, encoding='utf-8'):
        line = line.rstrip('\n')
        if not line or line.startswith('#'):
            continue
        m = LINE.match(line)
        if m:
            old, new = m.group(1).strip(), m.group(2).strip()
            if old and new and old != new:
                pairs.append((old, new))
    pairs.sort(key=lambda x: -len(x[0]))
    return pairs


def context(text, word, width=14):
    i = text.find(word)
    if i < 0:
        return ''
    return text[max(0, i - width):i + len(word) + width].replace('\n', ' ')


def main():
    ap = argparse.ArgumentParser(description='译名批量替换')
    ap.add_argument('target')
    ap.add_argument('mapping')
    ap.add_argument('--apply', action='store_true', help='实际写回文件')
    args = ap.parse_args()

    text = open(args.target, encoding='utf-8').read()
    pairs = load_map(args.mapping)
    hits = []
    for old, new in pairs:
        n = text.count(old)
        if n:
            hits.append((n, old, new, context(text, old)))

    if not hits:
        print('没有命中')
        return

    for n, old, new, ctx in hits:
        print('{} 次  {} -> {}  …{}…'.format(n, old, new, ctx))
    print('规则 {} 条，命中 {} 条，合计 {} 处'.format(len(pairs), len(hits), sum(h[0] for h in hits)))

    if not args.apply:
        print('未写回。确认无误后加 --apply 重跑')
        return

    for _, old, new, _ in hits:
        text = text.replace(old, new)
    open(args.target, 'w', encoding='utf-8').write(text)
    print('已写回 {}'.format(args.target))


if __name__ == '__main__':
    main()
