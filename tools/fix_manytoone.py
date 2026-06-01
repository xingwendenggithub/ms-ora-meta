#!/usr/bin/env python3
"""
扫描 @ManyToOne 关联字段，对比 COLUMN_METADATA CSV。
生成缺失 DICT_CODE / DISPLAY_TYPE 的修复 SQL。

用法: python fix_manytoone.py
输出: fix_manytoone_metadata.sql
"""

import csv, sys, io
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# ============================================================
# 配置（根据项目修改）
# ============================================================
CSV_PATH = 'data/COLUMN_METADATA.csv'
OUTPUT_DIR = 'output/'

# ============================================================
# @ManyToOne 映射: (源表名, FK字段名) -> 目标表名
# 格式: DICT_CODE = '{target_table}.{target_field}'
# 在这里填写你的项目关联关系
# ============================================================
MANYTOONE_MAPPINGS = [
    # ("YOUR_TABLE", "FK_COLUMN", "TARGET_TABLE"),
]

def main():
    mappings = list(dict.fromkeys(MANYTOONE_MAPPINGS))
    if not mappings:
        print("⚠️ 请先在 MANYTOONE_MAPPINGS 中填写关联关系")
        return

    col_meta = {}
    with open(CSV_PATH, 'r', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            tn = row.get('TABLE_NAME', '').strip()
            cn = row.get('COLUMN_NAME', '').strip()
            if tn and cn:
                col_meta[(tn.upper(), cn.upper())] = {
                    'id': row.get('ID', '').strip(),
                    'dict_code': row.get('DICT_CODE', '').strip(),
                    'display_type': row.get('DISPLAY_TYPE', '').strip(),
                    'column_comment': row.get('COLUMN_COMMENT', '').strip(),
                }
    print(f"COLUMN_METADATA 记录数: {len(col_meta)}")

    needs_fix, already_ok, not_found = [], [], []
    for table_name, col_name, target_table in mappings:
        key = (table_name.upper(), col_name.upper())
        if key not in col_meta:
            not_found.append((table_name, col_name, target_table))
            continue
        meta = col_meta[key]
        expected_dict = f"{target_table}.id"
        dict_ok = (meta['dict_code'].upper() == expected_dict.upper())
        display_ok = (meta['display_type'] == '关联表')
        if dict_ok and display_ok:
            already_ok.append(dict(table=table_name, col=col_name, target=target_table))
        else:
            needs_fix.append({
                'table': table_name, 'col': col_name, 'target': target_table,
                'current_dict': meta['dict_code'], 'expected_dict': expected_dict,
                'current_display': meta['display_type'], 'comment': meta['column_comment'],
                'id': meta['id'],
            })

    print(f"\n已正确: {len(already_ok)}, 需修复: {len(needs_fix)}, 未找到: {len(not_found)}")

    output_path = f"{OUTPUT_DIR}fix_manytoone_metadata.sql"
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(f"-- @ManyToOne 关联字段元数据修复 SQL\n")
        f.write(f"-- 总计: {len(needs_fix)} 条 UPDATE\n\n")
        for i, item in enumerate(needs_fix, 1):
            f.write(f"-- [{i}] {item['table']}.{item['col']} -> {item['target']}.id")
            if item['comment']: f.write(f"  ({item['comment']})")
            f.write(f"\nUPDATE COLUMN_METADATA SET DICT_CODE = '{item['expected_dict']}', DISPLAY_TYPE = '关联表' WHERE ID = '{item['id']}';\n\n")
    print(f"SQL 已生成: {output_path}")

if __name__ == '__main__':
    main()
