#!/usr/bin/env python3
"""扫描译文里重复出现的句子与高相似段落。

用法:
    python3 dup_scan.py <文件.md> [更多文件...]
    python3 dup_scan.py <文件.md> --min-len 12 --threshold 0.75

只统计正文段落，跳过标题、表格、图片、页标记与引用块。
输出两节：完全重复的句子、相似度超过阈值的段落对。
判定与合并规则见 references/deduplication.md。
"""

import argparse
import difflib
import re
import sys
from collections import defaultdict

SKIP_PREFIX = ('#', '|', '![', '<!--', '>')


def load_paragraphs(lines):
    """返回 (句子位置表, 段落列表)。位置为 1 起始的行号。"""
    sentences = defaultdict(list)
    paras = []
    buf = []
    start = 0
    for idx, line in enumerate(lines, 1):
        text = line.strip()
        if text and not text.startswith(SKIP_PREFIX):
            if not buf:
                start = idx
            buf.append(text)
            continue
        if buf:
            paras.append((start, ' '.join(buf)))
            buf = []
    if buf:
        paras.append((start, ' '.join(buf)))

    for start, text in paras:
        for sentence in re.split(r'(?<=[。！？])', text):
            sentence = sentence.strip()
            if sentence:
                sentences[sentence].append(start)
    return sentences, paras


def scan(path, min_len, threshold):
    lines = open(path, encoding='utf-8').read().split('\n')
    sentences, paras = load_paragraphs(lines)

    repeated = [
        (places, sentence)
        for sentence, places in sentences.items()
        if len(places) > 1 and len(sentence) >= min_len
    ]
    repeated.sort(key=lambda x: (-len(x[0]), -len(x[1])))

    pairs = []
    for i in range(len(paras)):
        for j in range(i + 1, len(paras)):
            a, b = paras[i][1], paras[j][1]
            if len(a) < min_len or len(b) < min_len:
                continue
            ratio = difflib.SequenceMatcher(None, a, b).ratio()
            if ratio >= threshold:
                pairs.append((round(ratio, 2), paras[i][0], paras[j][0], a, b))
    pairs.sort(reverse=True)

    print('== {}'.format(path))
    print('段落 {}，完全重复句 {} 组，相似段落 {} 组（阈值 {}）'.format(
        len(paras), len(repeated), len(pairs), threshold))

    print('\n-- 重复句')
    for places, sentence in repeated:
        print('{} {}'.format(places, sentence))
    if not repeated:
        print('无')

    print('\n-- 相似段落')
    for ratio, la, lb, a, b in pairs:
        print('{} p{} / p{}'.format(ratio, la, lb))
        print('  A: {}'.format(a[:90]))
        print('  B: {}'.format(b[:90]))
    if not pairs:
        print('无')
    return len(repeated) + len(pairs)


def main():
    ap = argparse.ArgumentParser(description='译文重复内容扫描')
    ap.add_argument('files', nargs='+')
    ap.add_argument('--min-len', type=int, default=14)
    ap.add_argument('--threshold', type=float, default=0.7)
    args = ap.parse_args()

    total = 0
    for path in args.files:
        total += scan(path, args.min_len, args.threshold)
        print()
    sys.exit(0 if total else 0)


if __name__ == '__main__':
    main()
