# 脚本

十二个脚本都在 `shared/scripts/`，全部通用，不含任何项目的专属假设与固定路径。解释器优先 `/opt/miniconda3/bin/python3`，缺则 `python3`；PDF 相关需要 `pymupdf` 与 `Pillow`（`pip install pymupdf pillow`）；`docx_extract.py` 与 `md_clean.py` 只用标准库。中间产物放 `/tmp/trpg_gm_work`。

## 提取

- `pdf_text.py <pdf> --stats`：探测文本层，打印每页字符数、矢量绘图数、图片数与读法建议。`--clean` 导出时剔页眉页脚与页码，`--min-repeat` 调灵敏度。先跑它决定能否直接提取。
- `pdf_extract_md.py <pdf> --out 提取.md --images 图片`：文字层转 Markdown 并导出内嵌图片（模组、短篇默认用它）。自动判断单双栏、拼回跨页句、剔页码与小字注音（`--keep-small` 保留）；返回码 2 表示没有可用文字层，转 pdf-converter 的 OCR。
- `pdf_extract.py <pdf> --out-dir DIR`：按字号相对比例给标题层级，产出 `.raw.txt` 与 `.clean.md`（长篇规则书用）。`--min-repeat`、`--drop-small`、`--keep-repeats` 控制页眉页脚与小字清理。
- `docx_extract.py <docx> --out 提取.md --images 图片`：docx 转 Markdown，按标题样式标层级、表格转 md 表、导出内嵌图片；页眉页脚天然不进正文。
- `pdf_chunk.py <clean.txt> --out-dir DIR --parts N`（或 `--ranges 1-654,655-1521`）：按页边界切分，供分段翻译或子代理分段。
- `pdf_images.py list <pdf>` / `sheet <pdf> --out 拼版.jpg` / `save <pdf> --map 映射.json --out-dir 目录`：列候选、出缩略图拼版判读、按人工定名导出；默认过滤小图与跨页重复的页边框底纹。

## 清洁与核对

- `md_clean.py <文件.md> [--apply]`：提取稿的机械清洁与残留检查。默认只报告；`--apply` 另存 `<原名>.clean.md`，清页码、装饰线、重复短行与水印，压空行；报告会标出版权、目录、空标题、表格列数、缺图、残留 HTML 等人工判断项。用法见 `modules/extract.md`。
- `render_pages.py <pdf> [--pages 1-8] [--crop left|right] [--text]`：渲染整页或半栏，只用于核对版式与数值，需用户授权才用，不作读稿来源。
- `verify_numbers.py 基线.md 改写稿.md [--strict]`：按页比对数字与符号多重集，用于润色或审校前后的数值回归；有差异退出码 1。
- `dup_scan.py 文件.md --min-len 30 --threshold 0.78`：扫描完全重复句与高相似段落。
- `glossary_check.py --project 项目表.md [--global 全局表.md] [--strict]`：检查两层术语表的精确同名、英文重复、表格列数；不给 `--global` 只查项目表。
- `name_replace.py 文件.md 对照.tsv [--apply]`：按对照表批量改译名，默认只报命中次数与上下文，加 `--apply` 才写回；对照表每行 `旧译<TAB>新译`。
