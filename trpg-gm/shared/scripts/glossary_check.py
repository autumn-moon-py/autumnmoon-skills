#!/usr/bin/env python3
"""检查全局术语表与项目对照表的重复、同形异义和表格结构问题。

用法:
    python3 glossary_check.py --project <项目对照.md>
    python3 glossary_check.py --global <全局表.md> --project <项目对照.md>
    python3 glossary_check.py --project <项目对照.md> --strict

默认只检查项目表；项目有作品级全局表时用 --global 指定。--strict
把同形异义与中文重名警告也视为错误。
"""

import argparse
import os
import re
import sys
from collections import defaultdict

DEFAULT_GLOBAL = None
KEY_HEADERS = ('英文', '原词', '拉丁')


def parse_tables(path):
    lines = open(path, encoding='utf-8').read().split('\n')
    section = ''
    tables = []
    cur = None
    for i, line in enumerate(lines, 1):
        if line.startswith('## '):
            section = line[3:].strip()
        if line.startswith('|'):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if cur is None:
                cur = {'section': section, 'header': cells, 'rows': [], 'line': i}
            elif all(re.fullmatch(r':?-{3,}:?', c) for c in cells):
                continue
            else:
                cur['rows'].append((i, cells))
        elif cur is not None:
            tables.append(cur)
            cur = None
    if cur is not None:
        tables.append(cur)
    return tables


def norm(text):
    return re.sub(r'\s+', ' ', text.strip().lower())


def base(text):
    return re.sub(r'（[^）]*）|\([^)]*\)', '', text).strip()


def load_glossary(path):
    entries = []
    problems = []
    for table in parse_tables(path):
        header = table['header']
        if not header or header[0] not in KEY_HEADERS:
            continue
        key_idx = next(i for i, h in enumerate(header) if h in KEY_HEADERS)
        zh_idx = header.index('中文') if '中文' in header else (
            header.index('中文表头') if '中文表头' in header else 1)
        for line_no, cells in table['rows']:
            if len(cells) != len(header):
                problems.append('第{}行列数为{}，表头为{}列'.format(line_no, len(cells), len(header)))
                continue
            entries.append({
                'line': line_no,
                'section': table['section'],
                'key': cells[key_idx],
                'zh': cells[zh_idx],
                'note': cells[-1],
            })
    return entries, problems


def duplicates(entries, field):
    seen = defaultdict(list)
    for e in entries:
        seen[norm(e[field]) if field == 'key' else e[field]].append(e)
    return {k: v for k, v in seen.items() if len(v) > 1 and k}


def main():
    ap = argparse.ArgumentParser(description='术语表重复检查')
    ap.add_argument('--global', dest='global_path', default=DEFAULT_GLOBAL)
    ap.add_argument('--project', required=True)
    ap.add_argument('--strict', action='store_true')
    args = ap.parse_args()

    for p in [x for x in (args.global_path, args.project) if x]:
        if not os.path.exists(p):
            sys.exit('找不到文件: ' + p)

    if args.global_path:
        global_entries, global_problems = load_glossary(args.global_path)
    else:
        global_entries, global_problems = [], []
    project_entries, project_problems = load_glossary(args.project)
    errors = list(global_problems) + list(project_problems)

    global_keys = {norm(e['key']) for e in global_entries}
    global_base = {base(norm(e['key'])) for e in global_entries}

    exact = [e for e in project_entries if norm(e['key']) in global_keys]
    if exact:
        errors.append('项目表与全局表精确同名 {} 条: {}'.format(
            len(exact), '、'.join(e['key'] for e in exact)))

    homonyms = [
        e for e in project_entries
        if norm(e['key']) not in global_keys and base(norm(e['key'])) in global_base
    ]
    warnings = []
    if homonyms:
        warnings.append('同形异义待确认 {} 条: {}'.format(
            len(homonyms), '、'.join('{}（{}）'.format(e['key'], e['zh']) for e in homonyms)))

    for name, entries in (('全局表', global_entries), ('项目表', project_entries)):
        dup_en = duplicates(entries, 'key')
        if dup_en:
            errors.append('{}英文重复: {}'.format(name, '、'.join(dup_en.keys())))
        dup_zh = duplicates(entries, 'zh')
        if dup_zh:
            warnings.append('{}中文重名: {}'.format(
                name, '、'.join('{}x{}'.format(k, len(v)) for k, v in dup_zh.items())))

    print('全局表 {} 条，项目表 {} 条'.format(len(global_entries), len(project_entries)))
    for w in warnings:
        print('[警告] ' + w)
    for e in errors:
        print('[错误] ' + e)

    failed = bool(errors) or (args.strict and bool(warnings))
    if failed:
        print('[未通过] 修正后再交付')
        sys.exit(1)
    print('[通过] 无精确同名，无英文重复，表格列数一致')


if __name__ == '__main__':
    main()
