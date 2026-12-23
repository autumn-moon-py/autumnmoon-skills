#!/usr/bin/env python3
"""把清洁后的章节文本切成若干分节，供并行翻译或分次处理。

用法:
    python3 pdf_chunk.py <clean.txt> --out-dir DIR [--parts 4]
    python3 pdf_chunk.py <clean.txt> --out-dir DIR --ranges 1-654,655-1521,1522-2592

--parts N    按 `===== PAGE` 页边界均匀切成 N 份，尽量不切断小节
--ranges     显式给出行号区间（含两端），逗号分隔；与 --parts 二选一

产出 <stem>.part01.txt ...；每份开头保留其覆盖的 `===== PAGE n =====` 标记，
便于核对边界与回填。
"""

import argparse
import os
import sys


def page_boundaries(lines):
    return [i for i, l in enumerate(lines) if l.startswith('===== PAGE')]


def split_by_parts(lines, parts):
    bounds = page_boundaries(lines)
    if len(bounds) < parts:
        sys.exit('页边界不足，无法切成 {} 份'.format(parts))
    step = len(bounds) / float(parts)
    cuts = []
    for i in range(1, parts):
        idx = bounds[int(round(i * step))]
        while cuts and idx <= cuts[-1]:
            idx = bounds[min(bounds.index(idx) + 1, len(bounds) - 1)]
        cuts.append(idx)
    edges = [0] + cuts + [len(lines)]
    return [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]


def parse_ranges(spec, total):
    out = []
    for part in spec.split(','):
        part = part.strip()
        if not part:
            continue
        a, b = part.split('-', 1)
        out.append((max(int(a) - 1, 0), min(int(b), total)))
    return out


def main():
    ap = argparse.ArgumentParser(description='章节文本分节')
    ap.add_argument('clean_txt')
    ap.add_argument('--out-dir', default='/tmp/trpg_gm_work')
    ap.add_argument('--parts', type=int, default=None)
    ap.add_argument('--ranges', default=None, help='行号区间，如 1-654,655-1521')
    ap.add_argument('--prefix', default=None, help='输出前缀，默认取输入文件名')
    args = ap.parse_args()

    if not args.parts and not args.ranges:
        args.parts = 4
    if args.parts and args.ranges:
        sys.exit('--parts 与 --ranges 只能二选一')

    with open(args.clean_txt, encoding='utf-8') as f:
        lines = f.read().split('\n')

    if args.ranges:
        spans = parse_ranges(args.ranges, len(lines))
    else:
        spans = split_by_parts(lines, args.parts)

    stem = args.prefix or os.path.splitext(os.path.basename(args.clean_txt))[0]
    os.makedirs(args.out_dir, exist_ok=True)
    for i, (a, b) in enumerate(spans, 1):
        path = os.path.join(args.out_dir, '{}.part{:02d}.txt'.format(stem, i))
        with open(path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines[a:b]).strip('\n') + '\n')
        print('{}  行 {}-{}（{} 行）'.format(path, a + 1, b, b - a))

    print('共 {} 份，总计 {} 行'.format(len(spans), len(lines)))


if __name__ == '__main__':
    main()
