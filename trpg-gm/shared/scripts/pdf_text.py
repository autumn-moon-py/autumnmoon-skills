#!/usr/bin/env python3
"""统计并导出 PDF 文本层，用于判断走文本提取还是 pdf-converter 识图。

用法:
    python3 pdf_text.py <pdf> --stats
    python3 pdf_text.py <pdf> [--pages 1-20] [--clean] [--min-repeat 3] [--out FILE]

--stats        打印每页字符数、矢量绘图数、图片数与读法建议
--pages        页范围，如 1-20,35；缺省为全册
--clean        剔除跨页重复的页眉页脚与纯数字页码
--min-repeat   同文本同字号跨多少页出现即判为页眉页脚，默认 3
--out          写入文件；缺省打印到屏幕

输出行首带 [字号]，页与页之间为 ===== PAGE n =====。
"""

import argparse
import collections
import os
import re
import sys

import fitz

NUM_RE = re.compile(r'^[0-9]+$')


def parse_pages(spec, total):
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
    out = []
    for blk in page.get_text('dict')['blocks']:
        if blk.get('type') != 0:
            continue
        for line in blk['lines']:
            spans = [s for s in line['spans'] if s['text'].strip()]
            if spans:
                out.append(spans)
    return out


def line_info(spans):
    parts = []
    prev = None
    for s in spans:
        if prev is not None:
            gap = s['bbox'][0] - prev['bbox'][2]
            if gap > 1.0 and parts and not parts[-1].endswith(' ') and not s['text'].startswith(' '):
                parts.append(' ')
        parts.append(s['text'])
        prev = s
    text = ''.join(parts).strip()
    size = round(max(s['size'] for s in spans), 1)
    return text, size


def text_area_ratio(page, spans_per_line):
    area = 0.0
    for spans in spans_per_line:
        for s in spans:
            x0, y0, x1, y1 = s['bbox']
            area += max(0.0, x1 - x0) * max(0.0, y1 - y0)
    page_area = page.rect.width * page.rect.height
    return area / page_area if page_area else 0.0


def collect_repeats(doc, pages):
    seen = collections.defaultdict(set)
    for idx in pages:
        for spans in page_lines(doc[idx]):
            text, size = line_info(spans)
            if text:
                seen[(text, size)].add(idx)
    return seen


def is_noise(text, size, repeats, min_repeat):
    if NUM_RE.match(text) and len(text) <= 4:
        return True
    return len(repeats.get((text, size), ())) >= min_repeat


def cmd_stats(doc, pages):
    print('page\tchars\tdrawings\timages\ttext-area\t读法建议')
    for idx in pages:
        page = doc[idx]
        lines = page_lines(page)
        chars = len(page.get_text().strip())
        drawings = len(page.get_drawings())
        images = len(page.get_images())
        ratio = text_area_ratio(page, lines)
        if ratio >= 0.12 or chars >= 800:
            verdict = '文本层，可提取'
        elif chars < 120 and drawings < 150:
            verdict = '封面或空白'
        elif chars < 300 and drawings >= 200:
            verdict = '无文本层，用 pdf-converter'
        else:
            verdict = '混合，正文用 pdf-converter'
        print('{}\t{}\t{}\t{}\t{:.3f}\t{}'.format(idx + 1, chars, drawings, images, ratio, verdict))
    print('# text-area 是可提取文字占页面面积的比例：低于 0.12 时正文多半是矢量轮廓')


def cmd_dump(doc, pages, clean, min_repeat):
    repeats = collect_repeats(doc, pages) if clean else {}
    out = []
    for idx in pages:
        lines = page_lines(doc[idx])
        kept = []
        for spans in lines:
            text, size = line_info(spans)
            if not text:
                continue
            if clean and is_noise(text, size, repeats, min_repeat):
                continue
            kept.append('[{}] {}'.format(size, text))
        if kept:
            out.append('===== PAGE {} ====='.format(idx + 1))
            out.extend(kept)
    return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser(description='PDF 文本层统计与导出')
    ap.add_argument('pdf')
    ap.add_argument('--pages', default=None)
    ap.add_argument('--stats', action='store_true')
    ap.add_argument('--clean', action='store_true')
    ap.add_argument('--min-repeat', type=int, default=3)
    ap.add_argument('--out', default=None)
    args = ap.parse_args()

    if not os.path.exists(args.pdf):
        sys.exit('找不到 PDF: ' + args.pdf)

    doc = fitz.open(args.pdf)
    pages = parse_pages(args.pages, doc.page_count)

    if args.stats:
        cmd_stats(doc, pages)
        return

    text = cmd_dump(doc, pages, args.clean, args.min_repeat)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print('{}  行 {}'.format(args.out, text.count('\n')))
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
