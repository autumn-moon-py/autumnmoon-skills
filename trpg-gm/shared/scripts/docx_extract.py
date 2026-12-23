#!/usr/bin/env python3
"""把 docx 提取为 Markdown：按标题样式给层级、表格转 md 表、内嵌图片导出。

只用标准库（zipfile + xml），不依赖 python-docx。页眉页脚在独立的 header/footer
文件中，不进入正文，因此天然不会被提取；目录、版权、致谢等正文内容需在后续清洁中删。

用法:
    python3 docx_extract.py <docx> [--out ./提取.md] [--images ./图片] [--no-images]
"""

import argparse
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile

NS = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'rel': 'http://schemas.openxmlformats.org/package/2006/relationships',
}
W = '{%s}' % NS['w']
A = '{%s}' % NS['a']
R = '{%s}' % NS['r']
WP = '{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}'
REL_ATTR = '{%s}embed' % NS['r']


def load_styles(z):
    """返回 styleId -> 标题层级（1 起）的映射。"""
    levels = {}
    if 'word/styles.xml' not in z.namelist():
        return levels
    root = ET.fromstring(z.read('word/styles.xml'))
    for st in root.findall('.//w:style', NS):
        sid = st.get(W + 'styleId') or ''
        name_el = st.find('w:name', NS)
        name = (name_el.get(W + 'val') if name_el is not None else '') or ''
        lvl = None
        m = re.match(r'(?:heading|标题)\s*(\d)', name.strip(), re.I)
        if m:
            lvl = int(m.group(1))
        elif name.strip().lower() == 'title':
            lvl = 1
        if lvl is None:
            ol = st.find('.//w:pPr/w:outlineLvl', NS)
            if ol is not None and (ol.get(W + 'val') or '').isdigit():
                lvl = int(ol.get(W + 'val')) + 1
        if lvl:
            levels[sid] = min(lvl, 6)
    return levels


def load_rels(z):
    """返回 rId -> media 相对路径（word/...）的映射。"""
    rels = {}
    if 'word/_rels/document.xml.rels' not in z.namelist():
        return rels
    root = ET.fromstring(z.read('word/_rels/document.xml.rels'))
    for rel in root.findall('.//rel:Relationship', NS):
        rid = rel.get('Id')
        target = rel.get('Target') or ''
        if rid:
            rels[rid] = target
    return rels


def para_text(p, out_dir, img_dir, img_state, rels, z):
    """提取段落文本与内嵌图片引用。返回 (text, has_numbering)。"""
    parts = []
    for node in p.iter():
        tag = node.tag
        if tag == W + 't':
            parts.append(node.text or '')
        elif tag == W + 'tab':
            parts.append(' ')
        elif tag in (W + 'br', W + 'cr'):
            parts.append(' ')
        elif tag == A + 'blip':
            rid = node.get(REL_ATTR)
            target = rels.get(rid, '')
            if target:
                member = 'word/' + target.replace('\\', '/').lstrip('/')
                if member.startswith('word/../'):
                    member = member.replace('word/../', '')
                if member in z.namelist():
                    name = os.path.basename(member)
                    dst = os.path.join(img_dir, name)
                    if img_state['enabled']:
                        os.makedirs(img_dir, exist_ok=True)
                        with open(dst, 'wb') as f:
                            f.write(z.read(member))
                        relref = os.path.relpath(dst, out_dir).replace('\\', '/')
                        img_state['count'] += 1
                        parts.append('![{}]({})'.format(name, relref))
    text = re.sub(r'\s+', ' ', ''.join(parts)).strip()
    has_num = p.find('.//w:pPr/w:numPr', NS) is not None
    return text, has_num


def cell_text(tc):
    out = []
    for p in tc.findall('.//w:p', NS):
        t = ''.join(n.text or '' for n in p.iter() if n.tag == W + 't').strip()
        if t:
            out.append(t)
    return ' / '.join(out).replace('|', '\\|')


def table_md(tbl):
    rows = []
    for tr in tbl.findall('./w:tr', NS):
        cells = [cell_text(tc) for tc in tr.findall('./w:tc', NS)]
        if cells:
            rows.append(cells)
    if not rows:
        return ''
    width = max(len(r) for r in rows)
    rows = [r + [''] * (width - len(r)) for r in rows]
    lines = ['| ' + ' | '.join(rows[0]) + ' |', '| ' + ' | '.join(['---'] * width) + ' |']
    lines += ['| ' + ' | '.join(r) + ' |' for r in rows[1:]]
    return '\n'.join(lines)


def iter_blocks(el):
    """按文档顺序展开段落与表格，穿透 w:sdt 等容器。"""
    for child in el:
        if child.tag in (W + 'p', W + 'tbl'):
            yield child
        elif child.tag in (W + 'sdt', W + 'sdtContent', W + 'customXml'):
            yield from iter_blocks(child)
        else:
            yield from iter_blocks(child) if len(child) else iter(())


def main():
    ap = argparse.ArgumentParser(description='docx 转 Markdown（标题、表格、图片）')
    ap.add_argument('docx')
    ap.add_argument('--out', default='./提取.md')
    ap.add_argument('--images', default='./图片')
    ap.add_argument('--no-images', action='store_true', help='不导出内嵌图片，只在正文留占位')
    args = ap.parse_args()

    if not os.path.exists(args.docx):
        sys.exit('找不到文件: ' + args.docx)
    out_abs = os.path.abspath(args.out)
    out_dir = os.path.dirname(out_abs)
    img_dir = os.path.abspath(args.images)
    os.makedirs(out_dir, exist_ok=True)

    with zipfile.ZipFile(args.docx) as z:
        if 'word/document.xml' not in z.namelist():
            sys.exit('不是有效的 docx（缺 word/document.xml）')
        styles = load_styles(z)
        rels = load_rels(z)
        root = ET.fromstring(z.read('word/document.xml'))
        body = root.find('w:body', NS)
        if body is None:
            sys.exit('docx 没有正文')

        img_state = {'enabled': not args.no_images, 'count': 0}
        blocks, stats = [], {'headings': 0, 'tables': 0, 'paras': 0}
        for blk in iter_blocks(body):
            if blk.tag == W + 'tbl':
                md = table_md(blk)
                if md:
                    blocks.append(md)
                    stats['tables'] += 1
                continue
            ppr = blk.find('w:pPr', NS)
            sid = ''
            lvl = 0
            if ppr is not None:
                ps = ppr.find('w:pStyle', NS)
                if ps is not None:
                    sid = ps.get(W + 'val') or ''
                    lvl = styles.get(sid, 0)
                if not lvl:
                    ol = ppr.find('w:outlineLvl', NS)
                    if ol is not None and (ol.get(W + 'val') or '').isdigit():
                        lvl = min(int(ol.get(W + 'val')) + 1, 6)
            text, has_num = para_text(blk, out_dir, img_dir, img_state, rels, z)
            if not text:
                continue
            stats['paras'] += 1
            if lvl:
                blocks.append('{} {}'.format('#' * lvl, text))
                stats['headings'] += 1
            elif has_num:
                blocks.append('- ' + text)
            else:
                blocks.append(text)

    content = '\n\n'.join(blocks).rstrip() + '\n'
    content = re.sub(r'\n{3,}', '\n\n', content)
    with open(out_abs, 'w', encoding='utf-8') as f:
        f.write(content)
    print('完成: {}（段落 {}，标题 {}，表格 {}，图片 {}）'.format(
        out_abs, stats['paras'], stats['headings'], stats['tables'], img_state['count']))
    print('提示: 之后跑 md_clean.py 做机械清洁，并按 modules/extract.md 的内容取舍清单人工删声明类内容。')


if __name__ == '__main__':
    main()
