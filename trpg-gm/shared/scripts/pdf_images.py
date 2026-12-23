#!/usr/bin/env python3
"""从 PDF 中筛出内文插图：列候选、出缩略图拼版、按人工定名导出。

用法:
    python3 pdf_images.py list  <pdf> [--min-bytes N]
    python3 pdf_images.py sheet <pdf> --out <jpg> [--xrefs 41,70,119] [--cols 5] [--thumb 300]
    python3 pdf_images.py save  <pdf> --map map.json --out-dir DIR

list   列出内文唯一图片（按放置尺寸从大到小）。跨多页重复、尺寸极小的条目多为
       页边框、六角格底纹、羊皮纸与装饰，默认过滤；用 --min-bytes 调整门槛。
sheet  生成缩略图拼版，每格标出 xref 与所在页，便于逐张判读内容。
save   按 JSON 映射 {"xref": "文件名.jpeg"} 导出并命名，文件名用内容名，
       形如 图-01.jpeg、插图-祭坛.jpeg。

典型流程: list 看候选 -> sheet 拼版判读 -> 人工定名 -> save 落盘。默认过滤小图、跨页重复的页边框与底纹。
"""

import argparse
import json
import os
import sys

import fitz

DECOR_BYTES = 3000


def scan(doc):
    """返回 {xref: {...}}，记录像素、放置尺寸、出现页与字节数。"""
    seen = {}
    for idx in range(doc.page_count):
        for info in doc[idx].get_image_info(xrefs=True):
            xref = info['xref']
            if not xref:
                continue
            box = info['bbox']
            rec = seen.setdefault(xref, {
                'w': info['width'], 'h': info['height'],
                'pages': [], 'place_w': 0.0, 'place_h': 0.0,
            })
            rec['pages'].append(idx + 1)
            rec['place_w'] = max(rec['place_w'], box[2] - box[0])
            rec['place_h'] = max(rec['place_h'], box[3] - box[1])
    for xref, rec in seen.items():
        rec['bytes'] = len(doc.extract_image(xref)['image'])
    return seen


def cmd_list(doc, args):
    seen = scan(doc)
    rows = []
    for xref, rec in seen.items():
        if rec['bytes'] < args.min_bytes:
            continue
        rows.append((xref, rec))
    rows.sort(key=lambda r: -r[1]['place_w'] * r[1]['place_h'])
    print('xref\tpx\tplaced\tnpages\tpages\tbytes')
    for xref, rec in rows:
        pages = ','.join(str(p) for p in rec['pages'][:6])
        print('{}\t{}x{}\t{}x{}\t{}\t{}\t{}'.format(
            xref, rec['w'], rec['h'], round(rec['place_w']), round(rec['place_h']),
            len(rec['pages']), pages, rec['bytes']))
    print('# 候选 {} 张（已滤掉 <{} 字节的装饰图）'.format(len(rows), args.min_bytes))


def cmd_sheet(doc, args):
    from io import BytesIO

    from PIL import Image, ImageDraw

    seen = scan(doc)
    if args.xrefs:
        candidates = [int(x) for x in args.xrefs.split(',')]
    else:
        candidates = [x for x, r in seen.items() if r['bytes'] >= args.min_bytes]
    candidates = [x for x in candidates if x in seen]
    candidates.sort(key=lambda x: (seen[x]['pages'][0], x))
    if not candidates:
        sys.exit('没有可拼版的图片')

    page_of = {x: seen[x]['pages'][0] for x in candidates}
    per_sheet = args.cols * args.rows
    for start in range(0, len(candidates), per_sheet):
        batch = candidates[start:start + per_sheet]
        rows = (len(batch) + args.cols - 1) // args.cols
        cell = args.thumb
        canvas = Image.new('RGB', (args.cols * cell, rows * (cell + 22)), 'white')
        draw = ImageDraw.Draw(canvas)
        for i, xref in enumerate(batch):
            img = Image.open(BytesIO(doc.extract_image(xref)['image'])).convert('RGB')
            img.thumbnail((cell - 8, cell - 8))
            r, c = divmod(i, args.cols)
            canvas.paste(img, (c * cell + (cell - img.width) // 2, r * (cell + 22) + 18))
            draw.text((c * cell + 4, r * (cell + 22) + 2),
                      '{} p{}'.format(xref, page_of[xref]), fill='red')
        index = start // per_sheet
        path = args.out if index == 0 else args.out.replace('.jpg', '_{}.jpg'.format(index))
        canvas.save(path, quality=80)
        print('{}  第 {} 批  {} 张'.format(path, index + 1, len(batch)))


def cmd_save(doc, args):
    with open(args.map, encoding='utf-8') as f:
        mapping = json.load(f)
    os.makedirs(args.out_dir, exist_ok=True)
    for key, name in mapping.items():
        data = doc.extract_image(int(key))['image']
        with open(os.path.join(args.out_dir, name), 'wb') as f:
            f.write(data)
    print('已导出 {} 张到 {}'.format(len(mapping), args.out_dir))


def main():
    ap = argparse.ArgumentParser(description='PDF 内文插图筛选与导出')
    sub = ap.add_subparsers(dest='cmd', required=True)

    def common(p):
        p.add_argument('pdf')
        p.add_argument('--min-bytes', type=int, default=DECOR_BYTES)

    p_list = sub.add_parser('list')
    common(p_list)
    p_list.set_defaults(func=cmd_list)

    p_sheet = sub.add_parser('sheet')
    common(p_sheet)
    p_sheet.add_argument('--out', required=True, help='输出 jpg 路径')
    p_sheet.add_argument('--xrefs', default=None, help='只拼这些 xref，逗号分隔')
    p_sheet.add_argument('--cols', type=int, default=5)
    p_sheet.add_argument('--rows', type=int, default=5)
    p_sheet.add_argument('--thumb', type=int, default=300)
    p_sheet.set_defaults(func=cmd_sheet)

    p_save = sub.add_parser('save')
    p_save.add_argument('pdf')
    p_save.add_argument('--map', required=True, help='JSON: {"xref": "文件名.jpeg"}')
    p_save.add_argument('--out-dir', required=True)
    p_save.set_defaults(func=cmd_save)

    args = ap.parse_args()
    if not os.path.exists(args.pdf):
        sys.exit('找不到 PDF: ' + args.pdf)
    doc = fitz.open(args.pdf)
    args.func(doc, args)


if __name__ == '__main__':
    main()
