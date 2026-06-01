#!/usr/bin/env python3
"""
全量生成数据库表结构 Word 文档。
用法: python3 gen_table_doc.py
前置条件: 从 Oracle 导出 TABLE_METADATA + COLUMN_METADATA + SYS_DICT_GROUP CSV
"""

import csv
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

# ============================================================
# 配置（根据项目修改）
# ============================================================
COLUMN_META_CSV = 'data/COLUMN_METADATA.csv'
TABLE_META_CSV = 'data/TABLE_METADATA.csv'
DICT_CSV = 'data/SYS_DICT_GROUP.csv'
OUTPUT_DOCX = 'output/表结构文档.docx'

SUM_PREFIXES = ['SUM', 'SUM1', 'SUM2']

def load_dict_map():
    m = {}
    with open(DICT_CSV, 'r', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            code = (row.get('CODE') or '').strip()
            name = (row.get('NAME') or '').strip()
            if code: m[code] = name
    return m

def set_table_border(table):
    tbl = table._tbl
    tblPr = tbl.tblPr if tbl.tblPr is not None else parse_xml(f'<w:tblPr {nsdecls("w")}/>')
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="auto"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="auto"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="auto"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="auto"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="auto"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="auto"/>'
        f'</w:tblBorders>')
    tblPr.append(borders)

def data_type_display(data_type, data_length):
    dt = (data_type or '').strip()
    dl = (data_length or '').strip()
    if not dt: return ''
    if dt.upper() in ('VARCHAR2', 'VARCHAR', 'CHAR', 'NVARCHAR2', 'NCHAR', 'RAW'):
        return f'{dt}({dl})' if dl else dt
    if dt.upper() == 'NUMBER':
        if dl:
            parts = dl.split(',')
            if len(parts) == 2 and parts[1] != '0': return f'{dt}({parts[0]},{parts[1]})'
            return f'{dt}({parts[0]})' if parts[0] else dt
        return dt
    return dt

def set_cell_text(cell, text, bold=False, font_size=Pt(9), alignment=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ''
    p = cell.paragraphs[0]
    p.alignment = alignment
    run = p.add_run(str(text) if text else '')
    run.font.size = font_size
    run.font.name = '宋体'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    run.bold = bold
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)

def add_styled_heading(doc, text, level=2, bold=False):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        run.font.name = '微软雅黑'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
        if bold: run.bold = True
    return h

def build_data():
    with open(TABLE_META_CSV, 'r', encoding='utf-8') as f: tm_rows = list(csv.DictReader(f))
    with open(COLUMN_META_CSV, 'r', encoding='utf-8') as f: cm_rows = list(csv.DictReader(f))
    cm_by_table = {}
    for r in cm_rows:
        tn = (r.get('TABLE_NAME') or '').strip()
        if tn not in cm_by_table: cm_by_table[tn] = []
        cm_by_table[tn].append(r)
    normal_tables, sum_tables = [], []
    for r in tm_rows:
        tn = (r.get('TABLE_NAME') or '').strip()
        if not tn: continue
        if any(tn.startswith(p) for p in SUM_PREFIXES): sum_tables.append(r)
        else: normal_tables.append(r)
    normal_tables.sort(key=lambda r: r.get('SORT_ORDER') or r.get('ID', ''))
    sum_tables.sort(key=lambda r: r.get('SORT_ORDER') or r.get('ID', ''))
    return normal_tables + sum_tables, cm_by_table

def get_table_cn(table_comment, table_name):
    parts = [p.strip() for p in (table_comment or '').split('-') if p.strip()]
    return parts[-1] if parts else table_name

def add_table_section(doc, table_cn, table_name, columns, dict_map, seq_num):
    num = str(seq_num)
    add_styled_heading(doc, f'III {num} {table_cn}（{table_name}）', level=2)
    add_styled_heading(doc, f'III {num}.1 {table_cn}的字段清单', level=3, bold=True)
    real_columns = [c for c in columns if (c.get('IS_VIRTUAL') or '0') != '1']
    pk_cols = [c for c in real_columns if (c.get('IS_DB_PRIMARY_KEY') or '0') == '1']
    non_pk_cols = [c for c in real_columns if (c.get('IS_DB_PRIMARY_KEY') or '0') != '1']
    non_pk_cols.sort(key=lambda c: float(c.get('VIEW_SORT') or '0'))
    real_columns = pk_cols + non_pk_cols
    if not real_columns: return

    headers = ['代码', '名称', '数据类型', '是否必填', '是否主键', '枚举表']
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_border(table)
    for ci, header in enumerate(headers):
        set_cell_text(table.rows[0].cells[ci], header, bold=True, font_size=Pt(9), alignment=WD_ALIGN_PARAGRAPH.CENTER)

    for col in real_columns:
        row = table.add_row()
        col_name = (col.get('COLUMN_NAME') or '').strip()
        col_comment = (col.get('COLUMN_COMMENT') or '').strip()
        if col_comment.lower() == 'null' or not col_comment: col_comment = ''
        dt_display = data_type_display(col.get('DATA_TYPE'), col.get('DATA_LENGTH'))
        is_pk = (col.get('IS_DB_PRIMARY_KEY') or '0').strip()
        biz_required = (col.get('BUSINESS_REQUIRED') or '0').strip()
        dict_code = (col.get('DICT_CODE') or '').strip()
        required_display = 'TRUE' if biz_required == '1' else 'FALSE'
        pk_display = 'TRUE' if is_pk == '1' else 'FALSE'
        if dict_code:
            if 'SELECT' in dict_code.upper() or 'FROM' in dict_code.upper(): enum_display = ''
            else:
                name = dict_map.get(dict_code, '')
                enum_display = f'{dict_code} {name}' if name else dict_code
        else: enum_display = ''
        for ci, val in enumerate([col_name, col_comment, dt_display, required_display, pk_display, enum_display]):
            set_cell_text(row.cells[ci], val, font_size=Pt(8.5))
    col_widths = [Cm(3.5), Cm(4.0), Cm(2.8), Cm(1.5), Cm(1.5), Cm(4.0)]
    for row in table.rows:
        for ci, width in enumerate(col_widths): row.cells[ci].width = width

def main():
    print('加载字典映射...')
    dict_map = load_dict_map()
    print(f'已加载 {len(dict_map)} 条字典映射')
    print('构建表数据...')
    all_tables, cm_by_table = build_data()
    print(f'共 {len(all_tables)} 张表')
    doc = Document()
    style = doc.styles['Normal']
    style.font.name = '宋体'; style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    for section in doc.sections:
        section.top_margin = Cm(2.54); section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(2.0); section.right_margin = Cm(2.0)
    add_styled_heading(doc, 'III 数据库详细设计信息', level=1)
    for seq, t in enumerate(all_tables, 1):
        tn = t.get('TABLE_NAME', ''); tc = t.get('TABLE_COMMENT', '')
        table_cn = get_table_cn(tc, tn)
        columns = cm_by_table.get(tn, [])
        add_table_section(doc, table_cn, tn, columns, dict_map, seq)
        print(f'  [III {seq}] {tn} ({table_cn}) - {len(columns)} 字段')
    doc.save(OUTPUT_DOCX)
    print(f'\n文档已生成: {OUTPUT_DOCX}')

if __name__ == '__main__':
    main()
