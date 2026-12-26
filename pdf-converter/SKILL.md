---
name: pdf-converter
description: "Extract PDFs and documents to Markdown/Word/HTML/LaTeX/text. Checks the PDF text layer first and extracts locally when it is readable; falls back to MinerU OCR for scanned files or broken font encodings. Also handles image-to-text OCR, Office formats (DOCX, PPTX, Excel) and 80+ languages. Use this skill when the user wants to convert, extract, read, parse, or summarize any PDF or document, including tables, formulas, scans, or 'what does this paper say' requests."
---

# Document to Markdown

Prefer the document's own text layer. Only send a file to MinerU when the text layer is missing (scans) or unrecoverable (broken font encodings). MinerU's Open API CLI needs no key for basic use.

## Language Rule

Reply to the user in the SAME language they use. This is non-negotiable.

## Core Workflow

Extraction is often just the first step. The typical flow is:

0. **Probe the text layer** — Check whether the PDF already contains machine-readable text (see "Step 0" below). Most PDFs do; extracting locally is faster, exact, and free of the API's size/auth limits. Only upload for OCR when the text layer is missing or broken.
1. **Extract** — Local text extraction when the layer is usable; otherwise `mineru-open-api`
2. **Read & Process** — Help the user with what they actually need

MinerU outputs raw Markdown — it doesn't interpret or restructure the content. If the user asks to "extract the tables", "summarize the paper", or "find the key findings", you need to read the output and do that work yourself. MinerU handles OCR and layout when the text layer is unusable; you handle the understanding.

Use `-o` to save to a file when the user wants persistent output (conversion, batch processing). Skip `-o` and read stdout directly when the content is consumed immediately (summarization, Q&A).

For example:
- "帮我把这个PDF转成markdown" → probe the text layer; extract locally if readable, otherwise MinerU with `-o`
- "提取这篇论文里的表格" → extract first, then read the output and pull out the tables
- "这篇论文讲了什么" → read the extracted text directly and summarize
- "把PDF里的参考文献整理出来" → extract, then parse the references section

### Step 0 — Probe the Text Layer First (Required)

Never upload a PDF for OCR before checking whether it already has text. Vectored PDFs are the norm; OCR only fixes scanned pages or broken font encodings.

```bash
python3 - <<'PY'
import fitz
d = fitz.open("report.pdf")
print("pages", d.page_count)
for i in (0, min(2, d.page_count - 1)):
    p = d[i]
    t = p.get_text().strip()
    print(i, "images:", len(p.get_images()), "textlen:", len(t), repr(t[:60]))
PY
```

Interpret the result:

| Probe result | Meaning | Do this |
|---|---|---|
| `textlen` in the hundreds+ and readable | Real text layer | Extract locally, do **not** call MinerU |
| `textlen` ~0 on text pages, images present | Scanned / image-only | MinerU OCR (`flash-extract`, or `extract --ocr` if >10 MB / >20 pages) |
| Text looks like `㠨䳋᳒䳔` / `���` | Font subset without `ToUnicode` (broken encoding) | Try local extraction first; if still garbled use the GID recovery below, OCR only as last resort |

Local extraction (exact characters, no upload, no size limit):

```bash
# option A: bundled text dump
python3 -c "import fitz;d=fitz.open('report.pdf');open('out.txt','w').write('\n\n'.join(p.get_text() for p in d))"
# option B: preserves rough layout
pdftotext -layout report.pdf out.txt
```

Then build the Markdown yourself: headings from font size/bold (`page.get_text("dict")`), tables via `page.find_tables()` (PyMuPDF 1.23+), and keep page order from `get_text("blocks")`.

### GID Recovery for Identity-H Fonts Without ToUnicode

If text decodes as CJK gibberish (typically `chr(gid)` output), the font is a subset with no `ToUnicode`/`cmap`. Many producers keep the original glyph IDs, so the text can be recovered exactly:

1. Inspect fonts: `page.get_fonts(full=True)` and `doc.xref_object(xref)`. `/Subtype /Type0` + `/Encoding /Identity-H` + no `/ToUnicode` is the broken case.
2. Identify the family (e.g. `MiSans-Normal`, `SourceHanSerifCN`, `Noto Sans CJK`) and obtain the same open-source font.
3. Build the map with fontTools — do **not** hand-roll a cmap parser (format 4 offset bugs silently corrupt results):

```python
from fontTools.ttLib import TTFont
f = TTFont("MiSans-Normal.ttf")
order = f.getGlyphOrder()
name2uni = {}
for u, name in f.getBestCmap().items():
    name2uni.setdefault(name, u)
g2u = {gid: name2uni[n] for gid, n in enumerate(order) if n in name2uni}
```

4. Decode spans from `page.get_text("rawdict")`: for these fonts PyMuPDF returns `ord(char)` == GID, so `chr(g2u[ord(ch)])` restores the real character. Keep ASCII range untouched (simple WinAnsi fonts decode correctly and share the same display name).
5. Verify against rendering: crop a line with `page.get_pixmap(clip=...)` and read it; numbers and punctuation are the first things GID maps get wrong. Cross-check every digit in stats, dates, and prices.

Fall back to MinerU OCR only if the font cannot be matched, or if the verified character accuracy is below what the task needs.

### Page Range Extraction Rule

When `--pages` is used with `-o` pointing to a **directory**, the CLI derives the output filename solely from the input file name. This means multiple page-range extracts of the same file will overwrite each other.

**CRITICAL**: You MUST avoid this by converting the output path to an **explicit file path** that includes the page range.

```bash
# ❌ WRONG — same file overwrites itself
mineru-open-api flash-extract report.pdf --pages 1-20  -o ./out/
mineru-open-api flash-extract report.pdf --pages 21-40 -o ./out/

# ✅ CORRECT — unique filenames per chunk
mineru-open-api flash-extract report.pdf --pages 1-20  -o ./out/report_p1-20.md
mineru-open-api flash-extract report.pdf --pages 21-40 -o ./out/report_p21-40.md
```

Whenever the user asks to split a document by page ranges (e.g., "extract pages 1-20", "split into chunks"), always generate `-o` as an exact file path with the `_p{range}` suffix.

| User says | You generate |
|---|---|
| "把 report.pdf 每20页拆分成多个文件" | `-o ./out/report_p1-20.md`, `-o ./out/report_p21-40.md`... |
| "extract pages 1-10 and 11-20" | `-o ./out/report_p1-10.md`, `-o ./out/report_p11-20.md` |

## Two Extraction Modes

Both modes are for files that actually need OCR or server-side layout analysis (see Step 0). If the PDF has a readable text layer, use local extraction instead of either mode.

### flash-extract — Fast, no auth

Best for quick reads. No API key, no setup.

```bash
mineru-open-api flash-extract report.pdf                               # to stdout (for immediate consumption)
mineru-open-api flash-extract report.pdf -o ./output/                  # save to file
mineru-open-api flash-extract report.pdf -o ./output/report_p1-10.md   # page range (explicit file path)
mineru-open-api flash-extract report.pdf -o ./output/ --language en    # language hint
mineru-open-api flash-extract https://example.com/paper.pdf            # URL input
```

**Supports:** PDF, images (PNG, JPG, WebP...), DOCX, PPTX, Excel (XLS, XLSX)
**Limits:** 10 MB / 20 pages per document
**Output:** Markdown only — images, tables, and formulas may become placeholders

Use flash-extract as the default for documents that need OCR, unless the user needs more.

### extract — Precision, auth required

Use when the user needs full-fidelity output: preserved images, accurate tables, LaTeX formulas, or non-Markdown formats. Requires a token via `mineru-open-api auth`.

```bash
mineru-open-api extract report.pdf                              # to stdout
mineru-open-api extract report.pdf -o ./out/                    # save with all assets
mineru-open-api extract report.pdf -o ./out/ -f md,docx         # multiple output formats
mineru-open-api extract report.pdf -o ./out/report_p1-20.md --pages 1-20  # page range (explicit file path)
mineru-open-api extract report.pdf -o ./out/ --ocr          # force OCR for scanned docs
mineru-open-api extract *.pdf -o ./results/                 # batch processing
mineru-open-api extract --list files.txt -o ./results/      # batch from file list
```

**Supports:** PDF, images, DOC, DOCX, PPT, PPTX, HTML
**Limits:** 200 MB / 600 pages per document
**Output formats:** `md`, `json`, `html`, `latex`, `docx` (comma-separated with `-f`)
**Features:** formula recognition (on by default), table recognition (on by default), OCR toggle, batch mode, model selection (`vlm`, `pipeline`, `html`)

If the user hasn't authenticated yet, guide them to run `mineru-open-api auth` first.

## When to Use Which

| Situation | Mode |
|---|---|
| PDF has a readable text layer (Step 0) | Local extraction — no MinerU call |
| "What does this PDF say?" | flash-extract |
| Quick summary or content scan | flash-extract |
| Need images/tables/formulas preserved | extract |
| Document > 10 MB or > 20 pages | extract (or local extraction if the text layer is good) |
| Batch converting multiple files | extract |
| Need DOCX/LaTeX/HTML output | extract |
| Scanned document needs OCR | extract with `--ocr` |

## Language Support

Default is `ch` (Chinese + English). Use `--language` to specify others. Common codes:

| Language | Code | Language | Code |
|---|---|---|---|
| Chinese + English | `ch` | Japanese | `japan` |
| English | `en` | Korean | `korean` |
| French | `fr` | Chinese Traditional | `chinese_cht` |
| German | `de` | Spanish | `es` |
| Russian | `ru` | Arabic | `ar` |
| Portuguese | `pt` | Hindi | `hi` |
| Italian | `it` | Vietnamese | `vi` |
| Thai | `th` | Turkish | `tr` |

80+ languages supported in total — use the PaddleOCR language code for any language not listed above.

## Data Flow

Local text-layer extraction never leaves the machine. The `flash-extract` and `extract` commands send the document to MinerU's API (mineru.net) for processing; this is a stateless API call with no persistent storage. MinerU is open-source by OpenDataLab (Shanghai AI Lab): https://github.com/opendatalab/MinerU

## Troubleshooting

- **Debug API requests:** Add `-v` flag to see HTTP request/response details (e.g., `mineru-open-api flash-extract report.pdf -v`)
- **Garbled text (`㠨䳋᳒䳔`) instead of Chinese:** the font subset has no `ToUnicode`. Do not jump to OCR — use "GID Recovery for Identity-H Fonts" above; only OCR if no matching font can be found.
- **CLI not found:** Install via one of:
  - `npm i -g mineru-open-api` (Node.js)
  - `uv tool install mineru-open-api` (Python/uv)
  - macOS/Linux: `curl -fsSL https://cdn-mineru.openxlab.org.cn/open-api-cli/install.sh | sh`
  - Windows: `irm https://cdn-mineru.openxlab.org.cn/open-api-cli/install.ps1 | iex`
- **Auth error on extract:** Run `mineru-open-api auth` to set up your token
- **Timeout on large files:** Increase with `--timeout 600` (seconds)
- **Wrong language output:** Set `--language` explicitly (e.g., `--language en` for English docs)
