#!/usr/bin/env python3
"""
Entity vs COLUMN_METADATA 字段对比脚本
========================================

比较代码实体类中的字段与字段元数据（COLUMN_METADATA）的差异：
  1. CM 中有但 Entity 中没有的字段
  2. Entity 中有但 CM 中没有的字段
"""

import json, csv, re, glob, os, sys
from collections import OrderedDict

# ============================================================
# 配置（根据项目修改）
# ============================================================
MODEL_DIR = 'msc-springboot3/msc2022/src/main/java/cn/com/pthink/msc/model'
COLUMN_META_CSV = 'workbuddy/COLUMN_METADATA_input.csv'

# ============================================================
# Java Entity 解析（与 fix_column_meta.py 相同逻辑）
# ============================================================
def resolve_column_name(field_block):
    jc = re.search(r'@JoinColumn\s*\([^)]*name\s*=\s*"([^"]+)"', field_block)
    if jc: return jc.group(1).strip()
    col = re.search(r'@Column\s*\([^)]*name\s*=\s*"([^"]+)"', field_block)
    if col: return col.group(1).strip()
    return None

def extract_erupt_field_info(field_block):
    info = {}
    sort_m = re.search(r'sort\s*=\s*(-?\d+)', field_block)
    if sort_m: info['sort'] = int(sort_m.group(1))
    ef_match = re.search(r'@EruptField\s*\(', field_block)
    if not ef_match: return info
    start = ef_match.end() - 1
    depth, end = 0, start
    for i in range(start, len(field_block)):
        if field_block[i] == '(': depth += 1
        elif field_block[i] == ')':
            depth -= 1
            if depth == 0: end = i + 1; break
    erupt_block = field_block[start:end]
    edit_title = re.search(r'edit\s*=\s*@Edit\s*\([^)]*title\s*=\s*"([^"]*)"', erupt_block)
    view_title = re.search(r'views\s*=\s*@View\s*\([^)]*title\s*=\s*"([^"]*)"', erupt_block)
    if edit_title: info['title'] = edit_title.group(1).strip()
    elif view_title: info['title'] = view_title.group(1).strip()
    type_m = re.search(r'type\s*=\s*EditType\.(\w+)', erupt_block)
    info['editType'] = type_m.group(1).strip() if type_m else 'INPUT'
    dict_m = re.search(r'fetchHandlerParams\s*=\s*"([^"]+)"', erupt_block)
    if dict_m:
        raw_param = dict_m.group(1).strip()
        if re.match(r'^[A-Za-z_]+\.[A-Za-z_]+$', raw_param): info['dictCode'] = raw_param
    info['notNull'] = bool(re.search(r'notNull\s*=\s*true', erupt_block))
    return info

def extract_field_annotations(content):
    fields = []
    lines = content.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        field_match = re.match(r'private\s+(\w+(?:<[\w\s.,]+>)?)\s+(\w+)\s*(?:=\s*[^;]+)?\s*;', line)
        if field_match:
            field_type, field_name = field_match.group(1), field_match.group(2)
            if field_name == 'serialVersionUID': i += 1; continue
            block_lines, k = [], i - 1
            while k >= 0:
                prev = lines[k].strip()
                if not prev:
                    k2, found = k - 1, False
                    while k2 >= 0:
                        above = lines[k2].strip()
                        if not above: k2 -= 1; continue
                        if above.startswith('@'): found = True
                        break
                    if not found: break
                    k -= 1; continue
                if re.match(r'(public|protected|private|class|interface|enum|@Override)\s', prev): break
                if prev.startswith('/**') or prev.startswith('*/'): break
                if prev.startswith('*') and not prev.startswith('*/'):
                    if re.match(r'\*\s*(@param|@return|@throws|@see|@deprecated)', prev): break
                    k -= 1; continue
                if (prev.startswith('@') or prev.startswith('//') or prev.startswith(')') or
                    prev.endswith(',') or prev.endswith('(') or re.match(r'\w+\s*=', prev)):
                    block_lines.insert(0, prev)
                elif prev.endswith(';'): break
                else: block_lines.insert(0, prev)
                k -= 1
            block_lines.append(line)
            block_text = '\n'.join(block_lines)
            erupt_info = {}
            if '@EruptField' in block_text: erupt_info = extract_erupt_field_info(block_text)
            fields.append({
                'javaField': field_name, 'javaType': field_type,
                'columnName': resolve_column_name(block_text),
                'isTransient': '@Transient' in block_text,
                'isManyToOne': '@ManyToOne' in block_text,
                'isOneToMany': '@OneToMany' in block_text,
                'hasEruptField': '@EruptField' in block_text,
                'eruptInfo': erupt_info,
            })
        i += 1
    return fields

def build_entity_mapping():
    mapping = {}
    for java_file in glob.glob(f'{MODEL_DIR}/**/*.java', recursive=True):
        if '/vo/' in java_file or '/valid/' in java_file or '/constant/' in java_file: continue
        try:
            with open(java_file, 'r', encoding='utf-8') as f: content = f.read()
        except: continue
        if '@Entity' not in content: continue
        tm = re.search(r'@Table\s*\(.*?name\s*=\s*"([^"]+)"', content, re.DOTALL)
        if tm: table_name = tm.group(1).strip().upper()
        else:
            cm = re.search(r'class\s+(\w+)', content)
            if not cm: continue
            class_name = cm.group(1)
            snake = re.sub(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', '_', class_name)
            table_name = snake.upper().replace('_ENTITY', '')
        file_basename = os.path.basename(java_file)
        is_view = 'View' in file_basename or 'Vo' in file_basename
        if table_name in mapping:
            existing_is_view = 'View' in os.path.basename(mapping[table_name])
            if is_view and not existing_is_view: continue
            if not is_view and existing_is_view: mapping[table_name] = java_file
            else:
                existing_count = len(re.findall(r'@EruptField', open(mapping[table_name]).read()))
                new_count = len(re.findall(r'@EruptField', content))
                if new_count > existing_count: mapping[table_name] = java_file
        else: mapping[table_name] = java_file
    return mapping

def build_entity_col_map(entity_fields):
    col_map = {}
    for ef in entity_fields:
        if ef['isTransient'] or ef['isOneToMany']: continue
        db_col = ef['columnName']
        if not db_col:
            db_col = re.sub(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', '_', ef['javaField']).upper()
        col_map[db_col.upper()] = ef
    return col_map

def load_column_metadata():
    cm = {}
    with open(COLUMN_META_CSV, 'r', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            tn = row['TABLE_NAME'].strip().upper()
            cn = row['COLUMN_NAME'].strip().upper()
            if tn not in cm: cm[tn] = {}
            cm[tn][cn] = dict(row)
    return cm

def main():
    print('加载 Entity 映射...')
    entity_mapping = build_entity_mapping()
    print(f'  找到 {len(entity_mapping)} 个 Entity')
    print('加载 COLUMN_METADATA...')
    cm_data = load_column_metadata()
    cm_tables = set(cm_data.keys())
    print(f'  找到 {len(cm_tables)} 张表的字段元数据')
    common_tables = sorted(cm_tables & set(entity_mapping.keys()))
    print(f'  交集表: {len(common_tables)} 张\n')

    in_cm_only, in_entity_only = [], []
    for table_name in common_tables:
        entity_fields = extract_field_annotations(open(entity_mapping[table_name]).read())
        entity_col_map = build_entity_col_map(entity_fields)
        entity_cols = set(entity_col_map.keys())
        cm_cols = set(cm_data[table_name].keys())

        # CM有但Entity无
        for col in sorted(cm_cols - entity_cols):
            cm_row = cm_data[table_name][col]
            in_cm_only.append({
                'table': table_name, 'column': col,
                'cm_comment': (cm_row.get('COLUMN_COMMENT') or '').strip(),
                'is_virtual': (cm_row.get('IS_VIRTUAL') or '0').strip() == '1',
                'dict_code': (cm_row.get('DICT_CODE') or '').strip(),
            })

        # Entity有但CM无
        for col in sorted(entity_cols - cm_cols):
            ef = entity_col_map[col]
            erupt = ef['eruptInfo']
            in_entity_only.append({
                'table': table_name, 'column': col,
                'java_field': ef['javaField'], 'java_type': ef['javaType'],
                'has_erupt': ef['hasEruptField'],
                'title': erupt.get('title', ''),
                'edit_type': erupt.get('editType', ''),
                'dict_code': erupt.get('dictCode', ''),
                'is_many_to_one': ef['isManyToOne'],
            })

    # 输出报告
    virtual_count = sum(1 for i in in_cm_only if i['is_virtual'])
    real_count = len(in_cm_only) - virtual_count
    has_erupt_count = sum(1 for i in in_entity_only if i['has_erupt'])
    m2o_count = sum(1 for i in in_entity_only if i['is_many_to_one'])

    print(f'{"="*60}')
    print(f'【差异1】CM有但Entity无: {len(in_cm_only)} 条（虚拟:{virtual_count}, 真实:{real_count}）')
    print(f'{"="*60}')
    for t, items in OrderedDict((i['table'], []) for i in in_cm_only).items():
        items = [i for i in in_cm_only if i['table'] == t]
        cols_str = ', '.join(i['column'] for i in items[:10])
        if len(items) > 10: cols_str += f' ...等{len(items)}个'
        print(f'  {t}: {len(items)} -> {cols_str}')

    print(f'\n{"="*60}')
    print(f'【差异2】Entity有但CM无: {len(in_entity_only)} 条（有@EruptField:{has_erupt_count}, @ManyToOne:{m2o_count}）')
    print(f'{"="*60}')
    for t, items in OrderedDict((i['table'], []) for i in in_entity_only).items():
        items = [i for i in in_entity_only if i['table'] == t]
        cols_str = ', '.join(i['column'] for i in items[:10])
        if len(items) > 10: cols_str += f' ...等{len(items)}个'
        print(f'  {t}: {len(items)} -> {cols_str}')

    print(f'\n{"="*60}')
    print(f'汇总: 对比 {len(common_tables)} 张表, CM多余 {real_count} 条, Entity缺少 {len(in_entity_only)} 条')
    print(f'{"="*60}')

if __name__ == '__main__':
    main()
