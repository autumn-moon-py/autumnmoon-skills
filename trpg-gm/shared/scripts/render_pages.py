#!/usr/bin/env python3
"""逐页渲染 PDF，供核对版式。

仅在用户明确授权后使用。正文读稿交 pdf-converter 识图，渲染图不作读稿来源。
适合正文为矢量轮廓、文本层不可靠的 PDF；也用于核对表格与数值。

用法:
    python3 render_pages.py <pdf> [--pages 1-8] [--out-dir /tmp/trpg_gm_work]
                             [--zoom 2.5] [--crop left|right|top|bottom]
                             [--overlap 8] [--text]

    --pages    页范围，如 1-8,10；缺省为全册
    --crop     只渲染半栏或半页，配合双栏阅读
    --overlap  半栏裁切时向中线多留的点数，默认 8
    --text     不渲染，只打印可提取的文本层（标题、标签），用于搭标题骨架

产出 <stem>-p01.png，裁切时加 -L/-R/-T/-B 后缀。
"""

import argparse
import os
import sys

import fitz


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


def crop_rect(kind, rect, overlap):
    w, h = rect.width, rect.height
    if kind == 'left':
        return fitz.Rect(0, 0, w / 2 + overlap, h)
    if kind == 'right':
        return fitz.Rect(w / 2 - overlap, 0, w, h)
    if kind == 'top':
        return fitz.Rect(0, 0, w, h / 2 + overlap)
    if kind == 'bottom':
        return fitz.Rect(0, h / 2 - overlap, w, h)
    return rect


def main():
    ap = argparse.ArgumentParser(description='逐页渲染 PDF 页面')
    ap.add_argument('pdf')
    ap.add_argument('--pages', default=None)
    ap.add_argument('--out-dir', default='/tmp/trpg_gm_work')
    ap.add_argument('--zoom', type=float, default=2.5)
    ap.add_argument('--crop', choices=['left', 'right', 'top', 'bottom'], default=None)
    ap.add_argument('--overlap', type=float, default=8.0)
    ap.add_argument('--text', action='store_true')
    args = ap.parse_args()

    if not os.path.exists(args.pdf):
        sys.exit('找不到 PDF: ' + args.pdf)

    doc = fitz.open(args.pdf)
    pages = parse_pages(args.pages, doc.page_count)

    if args.text:
        for idx in pages:
            print('===== PAGE {} ====='.format(idx + 1))
            print(doc[idx].get_text('text', sort=True).strip())
        return

    os.makedirs(args.out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(args.pdf))[0]
    suffix = {'left': '-L', 'right': '-R', 'top': '-T', 'bottom': '-B'}.get(args.crop, '')

    for idx in pages:
        page = doc[idx]
        clip = crop_rect(args.crop, page.rect, args.overlap) if args.crop else None
        pix = page.get_pixmap(matrix=fitz.Matrix(args.zoom, args.zoom), clip=clip, alpha=False)
        path = os.path.join(args.out_dir, '{}-p{:02d}{}.png'.format(stem, idx + 1, suffix))
        pix.save(path)
        print(path)


if __name__ == '__main__':
    main()
