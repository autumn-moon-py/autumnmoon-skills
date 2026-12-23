#!/usr/bin/env python3
"""按字号层级从 PDF 文字层提取带标题标记的正文，并输出清洁稿。

适合排版规整、字号层级明显的长篇文档（规则书、设定集）。字号本身不写死，
脚本按全文正文字号（加权中位数）的相对比例判层级。

用法:
    python3 pdf_extract.py <pdf> [--out-dir DIR] [--stem NAME]
                           [--pages 1-20,35-40] [--min-repeat 3]
                           [--drop-small] [--keep-repeats]

产出（默认写入 --out-dir，缺省 /tmp/trpg_gm_work）:
    <stem>.raw.txt    逐页原文，行首带 <字号|字体> 标注，页间有 ===== PAGE n =====
    <stem>.clean.md   清洁后的 Markdown 正文，标题用 # / ## / ### 标出

清洁规则:
    - 纯数字或「第N页」形式的短行（页码）予以剔除
    - 同一文本同一字号跨 >= min-repeat 页重复出现，判为页眉页脚并剔除（--keep-repeats 关闭）
    - --drop-small 时，字号小于正文 0.7 倍的小字注音、注脚一并剔除（默认保留）
    - 其余行保留原文；跨页断句、错字仍需人工合并与修正
"""

import argparse
import collections
import os
import re
import sys

try:
    import fitz
except ImportError:
    sys.exit('缺少 pymupdf，请先执行: pip install pymupdf')

PAGE_NUM_RE = re.compile(r'^(?:[-–—\s]*\d{1,4}[-–—\s]*|第\s*\d+\s*页)$')


def parse_pages(spec, total):
    """把 '1-20,35' 解析成 0 基页号列表；spec 为空返回全部页。"""
    if not spec:
        return list(range(total))
    pages = []
    for part in spec.split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            pages.extend(range(int(a) - 1, int(b)))
        else:
            pages.append(int(part) - 1)
    return [p for p in pages if 0 <= p < total]


def page_lines(page):
    """返回页面每行的 span 列表，跳过纯空白行与非文本块。"""
    out = []
    for blk in page.get_text('dict')['blocks']:
        if blk.get('type') != 0:
            continue
        for line in blk.get('lines', []):
            spans = [s for s in line['spans'] if s.get('text', '').strip()]
            if spans:
                out.append(spans)
    return out


def body_size(doc, pages):
    """按字符数加权求正文字号（加权中位数）。"""
    weighted = []
    for idx in pages:
        for spans in page_lines(doc[idx]):
            for s in spans:
                weighted.append((s['size'], len(s['text'].strip())))
    if not weighted:
        return 12.0
    weighted.sort()
    half = sum(n for _, n in weighted) / 2.0
    acc = 0
    for size, n in weighted:
        acc += n
        if acc >= half:
            return size
    return weighted[-1][0]


def collect_repeats(doc, pages):
    """统计每段文本（带字号）出现过的页号，用于识别页眉页脚。"""
    seen = collections.defaultdict(set)
    for idx in pages:
        for spans in page_lines(doc[idx]):
            text = ''.join(s['text'] for s in spans).strip()
            size = round(max(s['size'] for s in spans))
            if text:
                seen[(text, size)].add(idx)
    return seen


def is_noise(spans, repeats, min_repeat, body, drop_small):
    text = ''.join(s['text'] for s in spans).strip()
    size = max(s['size'] for s in spans)
    if PAGE_NUM_RE.match(text) and len(text) <= 8:
        return True
    if drop_small and size < body * 0.7:
        return True
    if min_repeat and len(repeats.get((text, round(size)), ())) >= min_repeat:
        return True
    return False


def level_prefix(spans, body):
    """按与正文字号的比例给出标题标记。"""
    size = max(s['size'] for s in spans)
    if size >= body * 1.75:
        return '# '
    if size >= body * 1.35:
        return '## '
    if size >= body * 1.12:
        return '### '
    return ''


def render(doc, pages, repeats, min_repeat, body, drop_small, clean):
    out = []
    for idx in pages:
        lines = page_lines(doc[idx])
        kept = []
        for spans in lines:
            if clean and is_noise(spans, repeats, min_repeat, body, drop_small):
                continue
            text = ''.join(s['text'] for s in spans).strip()
            if not text:
                continue
            if clean:
                kept.append(level_prefix(spans, body) + text)
            else:
                size = max(s['size'] for s in spans)
                font = spans[0].get('font', '')
                kept.append('<{:.1f}|{}>{}'.format(size, font, text))
        if kept:
            if not clean:
                out.append('===== PAGE {} ====='.format(idx + 1))
            out.extend(kept)
    return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser(description='按字号层级提取 PDF 文字层并输出清洁稿')
    ap.add_argument('pdf')
    ap.add_argument('--out-dir', default='/tmp/trpg_gm_work')
    ap.add_argument('--stem', default=None, help='输出文件名前缀，默认取 PDF 文件名')
    ap.add_argument('--pages', default=None, help='页范围，如 1-20,35；缺省为全书')
    ap.add_argument('--min-repeat', type=int, default=3, help='同文本同字号跨多少页重复即视为页眉页脚；0 关闭')
    ap.add_argument('--drop-small', action='store_true', help='剔除小于正文 0.7 倍的小字注音与注脚')
    ap.add_argument('--keep-repeats', action='store_true', help='不剔除重复行，仅在 raw 里保留原文')
    args = ap.parse_args()

    if not os.path.exists(args.pdf):
        sys.exit('找不到 PDF: ' + args.pdf)
    stem = args.stem or os.path.splitext(os.path.basename(args.pdf))[0]
    os.makedirs(args.out_dir, exist_ok=True)

    doc = fitz.open(args.pdf)
    pages = parse_pages(args.pages, doc.page_count)
    body = body_size(doc, pages)
    repeats = collect_repeats(doc, pages)
    min_repeat = 0 if args.keep_repeats else args.min_repeat

    raw = render(doc, pages, repeats, min_repeat, body, args.drop_small, clean=False)
    clean = render(doc, pages, repeats, min_repeat, body, args.drop_small, clean=True)

    raw_path = os.path.join(args.out_dir, stem + '.raw.txt')
    clean_path = os.path.join(args.out_dir, stem + '.clean.md')
    with open(raw_path, 'w', encoding='utf-8') as f:
        f.write(raw)
    with open(clean_path, 'w', encoding='utf-8') as f:
        f.write(clean)

    headings = sum(1 for l in clean.splitlines() if l.startswith('#'))
    print('页数 {} 页，估计正文字号 {:.1f}pt，识别标题 {} 行'.format(len(pages), body, headings))
    print('raw   {} 行  {}'.format(raw.count('\n'), raw_path))
    print('clean {} 行  {}'.format(clean.count('\n'), clean_path))


if __name__ == '__main__':
    main()
