#!/usr/bin/env python3
"""PDF 文字层提取：文字层转 Markdown，同时导出内嵌图片。

适合正文在文字层的文档；无文字层或扫描件不要用本脚本，改用 pdf-converter 的 OCR。

用法:
    python3 pdf_extract_md.py <pdf> --out ./提取.md --images ./图片
依赖:
    pip install pymupdf
返回码:
    0 成功；2 未检测到可用文字层（请改用 pdf-converter 的 extract --ocr 提取）
"""
import argparse
import os
import re
import sys

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        sys.exit("缺少 pymupdf，请先执行: pip install pymupdf")

PAGE_NUM_RE = re.compile(r"^\s*\d+\s*$")
PARA_START_RE = re.compile(r"^\s*(?:[◇◆▼▽▲★☆※＊・【]|\d+[.．]|[①-⑩]|[<>＞＜])")
HEADING_RE = re.compile(
    r"^(?:【[^】]+】$|[◇＊★▲]|\d+[.．]|[>＞]|・\d+\s*月某日|[①-⑩].{0,12}$|◆[^…]{0,12}$)"
)
SENT_END_RE = re.compile(r"[。．.!?！？」』）)]$")


def page_lines(page, keep_small):
    """返回页面文本行 [(bbox, text)]，默认剔除字号明显偏小的小字注音或注脚。"""
    data = page.get_text("dict")
    sized, raw_lines = [], []
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
            if spans:
                sized.extend((s["size"], len(s["text"].strip())) for s in spans)
                raw_lines.append((line["bbox"], spans))
    if not sized:
        return []
    sized.sort()
    target, acc, body = sum(n for _, n in sized) / 2, 0, sized[-1][0]
    for size, n in sized:
        acc += n
        if acc >= target:
            body = size
            break
    small_limit = body * 0.72
    out = []
    for bbox, spans in raw_lines:
        text = "".join(
            s["text"] for s in spans if keep_small or s["size"] >= small_limit
        ).strip()
        if text:
            out.append((bbox, text))
    return out


def is_two_column(lines, width):
    left = right = spanning = 0
    for (x0, _, x1, _), _ in lines:
        if x0 < width * 0.44 and x1 > width * 0.56:
            spanning += 1
        elif x1 <= width * 0.56:
            left += 1
        elif x0 >= width * 0.44:
            right += 1
    total = left + right + spanning
    return total > 0 and left >= 4 and right >= 4 and spanning / total < 0.15


def smart_join(a, b):
    a, b = a.rstrip(), b.lstrip()
    if not a:
        return b
    if not b:
        return a
    if re.search(r"[A-Za-z0-9]$", a) and re.match(r"[A-Za-z0-9]", b):
        return a + " " + b
    return a + b


def merge_paragraphs(items):
    """items: [(y0, y1, kind, text)]，合并同段折行，输出段落列表。"""
    out, buf, prev_y1, prev_h, buf_heading = [], [], None, 0, False
    for y0, y1, kind, text in items:
        if kind == "image":
            if buf:
                out.append("".join(buf).strip())
                buf = []
            out.append(text)
            prev_y1, buf_heading = None, False
            continue
        if PAGE_NUM_RE.match(text):
            continue
        h = max(y1 - y0, 1)
        heading = bool(HEADING_RE.match(text))
        if buf:
            gap = y0 - prev_y1 if prev_y1 is not None else 0
            if buf_heading or heading or gap > max(prev_h, h) * 1.2 or PARA_START_RE.match(text):
                out.append("".join(buf).strip())
                buf = []
        if buf:
            buf[-1] = smart_join(buf[-1], text)
        else:
            buf, buf_heading = [text.strip()], heading
        prev_y1, prev_h = y1, h
    if buf:
        out.append("".join(buf).strip())
    return [p for p in out if p]


def join_boundary(all_paras, paras):
    """跨栏、跨页拼接：仅当上一段未收句且新一栏/页的首段是续行时拼回同一段。"""
    if not paras:
        return
    if (all_paras and not SENT_END_RE.search(all_paras[-1])
            and not HEADING_RE.match(all_paras[-1])
            and not all_paras[-1].startswith("![")
            and not paras[0].startswith("![")
            and not HEADING_RE.match(paras[0])
            and not PARA_START_RE.match(paras[0])):
        all_paras[-1] = smart_join(all_paras[-1], paras[0])
        all_paras.extend(paras[1:])
    else:
        all_paras.extend(paras)


def extract_images(doc, page, page_no, img_dir, out_dir, min_px):
    """导出页面内嵌图片，返回 [(bbox, markdown_ref)]。"""
    marks = []
    infos = [i for i in page.get_image_info(xrefs=True) if i.get("xref", 0) > 0]
    for idx, info in enumerate(infos, 1):
        pix = doc.extract_image(info["xref"])
        if pix["width"] < min_px or pix["height"] < min_px:
            continue
        os.makedirs(img_dir, exist_ok=True)
        fname = f"p{page_no}_{idx}.{pix['ext']}"
        fpath = os.path.join(img_dir, fname)
        with open(fpath, "wb") as f:
            f.write(pix["image"])
        try:
            rel = os.path.relpath(fpath, out_dir).replace("\\", "/")
        except ValueError:
            rel = fpath.replace("\\", "/")
        marks.append((tuple(info["bbox"]), f"![p{page_no}-{idx}]({rel})"))
    return marks


def main():
    ap = argparse.ArgumentParser(description="PDF 文字层提取为 Markdown，并导出内嵌图片")
    ap.add_argument("pdf")
    ap.add_argument("--out", default="./提取.md", help="输出 Markdown 路径")
    ap.add_argument("--images", default="./图片", help="图片输出目录")
    ap.add_argument("--min-chars", type=int, default=50, help="判定有文字层的最低每页字符数")
    ap.add_argument("--min-image-px", type=int, default=32, help="忽略小于该边长的图片")
    ap.add_argument("--keep-small", action="store_true", help="保留小字注音或注脚")
    args = ap.parse_args()

    doc = pymupdf.open(args.pdf)
    out_dir = os.path.dirname(os.path.abspath(args.out))
    img_dir = os.path.abspath(args.images)
    os.makedirs(out_dir, exist_ok=True)

    pages, char_total = [], 0
    for pno, page in enumerate(doc, 1):
        lines = page_lines(page, args.keep_small)
        char_total += sum(len(t.replace(" ", "")) for _, t in lines)
        width = page.rect.width
        two_col = is_two_column(lines, width)
        page_images = extract_images(doc, page, pno, img_dir, out_dir, args.min_image_px)

        buckets = {"F": [], "L": [], "R": []}
        for bbox, text in lines:
            key = "L" if (not two_col or (bbox[0] + bbox[2]) / 2 <= width / 2) else "R"
            buckets[key].append((bbox[1], bbox[3], "text", text))
        for bbox, ref in page_images:
            if not two_col:
                key = "L"
            elif bbox[0] < width * 0.44 and bbox[2] > width * 0.56:
                key = "F"
            else:
                key = "L" if (bbox[0] + bbox[2]) / 2 <= width / 2 else "R"
            buckets[key].append((bbox[1], bbox[3], "image", ref))

        order = ("F", "L", "R") if two_col else ("L",)
        for key in order:
            if buckets[key]:
                join_boundary(pages, merge_paragraphs(sorted(buckets[key], key=lambda x: (x[0], x[1]))))

    if char_total < args.min_chars * doc.page_count:
        print(f"未检测到可用文字层（平均每页 {char_total / doc.page_count:.0f} 字），"
              f"请改用 pdf-converter 的 extract --ocr 提取。", file=sys.stderr)
        return 2

    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n\n".join(pages).rstrip() + "\n")
    print(f"完成: {args.out}（{doc.page_count} 页，{len(pages)} 段）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
