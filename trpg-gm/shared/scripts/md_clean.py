#!/usr/bin/env python3
"""提取稿的机械清洁与残留检查。

默认只检查不改文件；加 --apply 把可机械处理的噪声清掉并另存清洁稿。
只做确定性清理，不判断意义：声明、版权、目录等语义类删除按 modules/extract.md 人工取舍。

用法:
    python3 md_clean.py <文件.md>                 # 只报告
    python3 md_clean.py <文件.md> --apply         # 另存 <原名>.clean.md
    python3 md_clean.py <文件.md> --apply --out 清洁.md

机械清理:
    1. 去零宽字符与不换行空格，去行尾空白
    2. 删除独立成行的页码（12、- 12 -、第12页）
    3. 删除整行只有装饰符号的行（---、***、===、◆◆◆、分隔线等）
    4. 删除重复出现的短行（>= min-repeat 次、无句末标点、非标题与表格），通常是水印、页眉页脚
    5. 多个连续空行压成一个空行

保留检查（报告不自动删）:
    - 版权、授权、致谢、作者、更新记录、二维码、社区链接等声明类关键词
    - 目录式点引导行；空标题；标题层级跳跃；表格列数不齐；图片引用缺失；残留 HTML 标签
"""

import argparse
import collections
import os
import re
import sys

PAGE_NUM_RE = re.compile(r'^\s*(?:[-–—\s]*\d{1,4}[-–—\s]*|第\s*\d+\s*页)\s*$')
DECOR_RE = re.compile(r'^\s*[\-*_=~—–·•★☆※◆◇■□▲△▼▽○●♦→←\s]{3,}\s*$')
ZERO_WIDTH_RE = re.compile(r'[\u200b-\u200f\u202a-\u202e\u2060\ufeff]')
SUSPECT = re.compile(
    r'版权所有|All rights reserved|未经授权|禁止转载|免责声明|版权声明|作者简介|关于作者|'
    r'译者序|译者注|鸣谢|致谢|赞助|众筹|二维码|公众号|交流群|QQ群|Discord|Patreon|'
    r'B站|bilibili|微博|更新日志|更新记录|版本记录|修订记录|本模组仅供|仅供参与|不得用于商业',
    re.I)
TOC_RE = re.compile(r'(\.{4,}|…{2,}|-{4,})\s*\d+\s*$')
IMG_RE = re.compile(r'!\[[^\]]*\]\(([^)]+)\)')


def analyze(lines, min_repeat):
    """统计可机械清理的行。返回 (新行列表, 统计信息)。围栏代码块内保持原样。"""
    stats = collections.Counter()
    body = []
    in_code = False
    for raw in lines:
        line = ZERO_WIDTH_RE.sub('', raw).replace('\xa0', ' ').rstrip()
        if line.strip().startswith('```'):
            in_code = not in_code
            body.append((True, line))
            continue
        if in_code:
            body.append((True, line))
            continue
        if not line.strip():
            body.append((False, ''))
            continue
        s = line.strip()
        if PAGE_NUM_RE.match(s):
            stats['页码'] += 1
            continue
        if DECOR_RE.match(s):
            stats['装饰线'] += 1
            continue
        body.append((False, line))

    repeated = collections.Counter()
    for incode, line in body:
        s = line.strip()
        if incode or not s or s.startswith(('#', '|', '-', '*', '>')) or len(s) > 40:
            continue
        if re.search(r'[。！？；，、.!?;]', s):
            continue
        repeated[s] += 1
    drop = {s for s, n in repeated.items() if n >= min_repeat}
    cleaned = []
    for incode, line in body:
        if not incode and line.strip() and line.strip() in drop:
            stats['重复短行'] += 1
            continue
        cleaned.append(line)

    out, blanks = [], 0
    for line in cleaned:
        if line.strip() == '':
            blanks += 1
            if blanks > 1:
                stats['压缩空行'] += 1
                continue
        else:
            blanks = 0
        out.append(line)
    while out and out[0] == '':
        out.pop(0)
    while out and out[-1] == '':
        out.pop()
    return out, stats


def lint(lines, base_dir):
    issues = []
    prev_level = 0
    table_cols = None
    in_code = False
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith('```'):
            in_code = not in_code
            table_cols = None
            continue
        if in_code:
            continue
        if SUSPECT.search(s):
            issues.append((i, '声明类关键词', s[:60]))
        if TOC_RE.search(s):
            issues.append((i, '目录式点引导', s[:60]))
        m = re.match(r'^(#{1,6})\s*(.*)$', s)
        if m:
            lvl = len(m.group(1))
            if not m.group(2).strip():
                issues.append((i, '空标题', s[:60]))
            if prev_level and lvl > prev_level + 1:
                issues.append((i, '标题层级跳跃', '{} -> {}'.format(prev_level, lvl)))
            prev_level = lvl
        if s.startswith('|'):
            cols = s.count('|')
            if table_cols is None:
                table_cols = cols
            elif cols != table_cols:
                issues.append((i, '表格列数不齐', '{} 列 vs {} 列'.format(cols - 1, table_cols - 1)))
        else:
            table_cols = None
        for ref in IMG_RE.findall(s):
            if ref.startswith(('http://', 'https://', 'data:')):
                continue
            p = os.path.join(base_dir, ref)
            if not os.path.exists(p):
                issues.append((i, '图片引用缺失', ref))
        for tag in re.findall(r'</?(?:div|span|p|br|img|table|tr|td)[^>]*>', s, re.I):
            issues.append((i, '残留 HTML 标签', tag))
    return issues


def main():
    ap = argparse.ArgumentParser(description='提取稿机械清洁与残留检查')
    ap.add_argument('md')
    ap.add_argument('--apply', action='store_true', help='写出清洁稿，不覆盖原件')
    ap.add_argument('--out', default=None, help='清洁稿输出路径，默认 <原名>.clean.md')
    ap.add_argument('--min-repeat', type=int, default=3, help='短行重复达到该次数视为水印或页眉页脚')
    ap.add_argument('--no-lint', action='store_true', help='跳过残留检查')
    args = ap.parse_args()

    if not os.path.exists(args.md):
        sys.exit('找不到文件: ' + args.md)
    with open(args.md, encoding='utf-8') as f:
        lines = f.read().splitlines()

    cleaned, stats = analyze(lines, args.min_repeat)

    if args.apply:
        out = args.out
        if not out:
            stem, _ = os.path.splitext(args.md)
            out = stem + '.clean.md'
        with open(out, 'w', encoding='utf-8') as f:
            f.write('\n'.join(cleaned) + '\n')
        print('已写出清洁稿: ' + out)
    if stats:
        print('机械清理统计: ' + '，'.join('{} {} 处'.format(k, v) for k, v in stats.items()))

    issues = []
    if not args.no_lint:
        issues = lint(cleaned if args.apply else lines, os.path.dirname(os.path.abspath(args.md)))
        if issues:
            print('残留检查命中 {} 处（按 modules/extract.md 人工判断删留）:'.format(len(issues)))
            for ln, kind, detail in issues[:80]:
                print('  L{} [{}] {}'.format(ln, kind, detail))
            if len(issues) > 80:
                print('  …其余 {} 处省略'.format(len(issues) - 80))
        else:
            print('残留检查: 未命中')
    if not args.apply and not stats:
        print('未发现可机械清理项；如需写出清洁稿请加 --apply')
    return 1 if (issues and not args.apply) else 0


if __name__ == '__main__':
    sys.exit(main())
