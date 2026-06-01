#!/usr/bin/env python3
"""
COLUMN_METADATA 精准修复脚本（增量对比模式）
============================================

策略（最小影响）:
  1. DELETE: COLUMN_METADATA中有但Oracle表中不存在的列 → 废弃字段清理
  2. INSERT: Oracle表中有但COLUMN_METADATA中没有的列 → 补充缺失字段
  3. UPDATE: 两边都有但DICT_CODE/JOIN_REMARK/DISPLAY_TYPE/ERUPT_FIELD与Entity不一致 → 修复字典/关联信息

数据来源:
  - Oracle ALL_TAB_COLUMNS (真实表结构)
  - Java Entity @EruptField 注解 (字典/关联/显示信息)
  - 现有 COLUMN_METADATA CSV (当前状态)
  - TABLE_METADATA CSV (目标表范围)
"""

import json, csv, re, glob, os
from datetime import datetime

# ============================================================
# 配置（根据项目修改以下路径）
# ============================================================
MODEL_DIR = 'msc-springboot3/msc2022/src/main/java/cn/com/pthink/msc/model'
ORACLE_META_FILE = 'workbuddy/oracle_meta/table_meta.json'
TABLE_META_CSV = 'workbuddy/TABLE_METADATA_input.csv'
COLUMN_META_CSV = 'workbuddy/COLUMN_METADATA_input.csv'
OUTPUT_SQL = 'workbuddy/fix_column_metadata.sql'

NOW = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
CURRENT_XND = '2024'
CURRENT_VERSION = '2024'

# ============================================================
# 1. 加载 Oracle 元数据
# ============================================================
def load_oracle_metadata():
    with open(ORACLE_META_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

def load_table_metadata():
    tables = {}
    with open(TABLE_META_CSV, 'r', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            tn = row['TABLE_NAME'].strip().upper()
            tables[tn] = {
                'TABLE_COMMENT': (row.get('TABLE_COMMENT', '') or '').strip(),
                'SORT_ORDER': (row.get('SORT_ORDER', '') or '').strip(),
                'TABLE_ID': (row.get('ID', '') or '').strip(),
                'VERSION': (row.get('VERSION', '') or CURRENT_VERSION).strip(),
                'XND': (row.get('XND', '') or CURRENT_XND).strip(),
            }
    return tables

def load_existing_column_metadata():
    existing = {}
    with open(COLUMN_META_CSV, 'r', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            tn = row['TABLE_NAME'].strip().upper()
            cn = row['COLUMN_NAME'].strip().upper()
            existing[(tn, cn)] = dict(row)
    return existing

# ============================================================
# Java Entity 注解解析
# ============================================================
def resolve_column_name(field_block):
    jc = re.search(r'@JoinColumn\s*\([^)]*name\s*=\s*"([^"]+)"', field_block)
    if jc: return jc.group(1).strip()
    col = re.search(r'@Column\s*\([^)]*name\s*=\s*"([^"]+)"', field_block)
    if col: return col.group(1).strip()
    return None

def is_transient_field(field_block):
    return '@Transient' in field_block

def extract_erupt_field_info(field_block):
    info = {}
    sort_m = re.search(r'sort\s*=\s*(-?\d+)', field_block)
    if sort_m: info['sort'] = int(sort_m.group(1))
    ef_match = re.search(r'@EruptField\s*\(', field_block)
    if not ef_match: return info
    start = ef_match.end() - 1
    depth = 0
    end = start
    for i in range(start, len(field_block)):
        if field_block[i] == '(': depth += 1
        elif field_block[i] == ')':
            depth -= 1
            if depth == 0: end = i + 1; break
    erupt_block = field_block[start:end]
    edit_title = re.search(r'edit\s*=\s*@Edit\s*\([^)]*title\s*=\s*"([^"]*)"', erupt_block)
    view_title = re.search(r'views\s*=\s*@View\s*\([^)]*title\s*=\s*"([^"]*)"', erupt_block)
    if not view_title:
        view_title = re.search(r'views\s*=\s*\{[^}]*@View\s*\([^)]*title\s*=\s*"([^"]*)"', erupt_block)
    if edit_title: info['title'] = edit_title.group(1).strip()
    elif view_title: info['title'] = view_title.group(1).strip()
    desc_m = re.search(r'desc\s*=\s*"([^"]*)"', erupt_block)
    if desc_m: info['desc'] = desc_m.group(1).strip()
    type_m = re.search(r'type\s*=\s*EditType\.(\w+)', erupt_block)
    edit_type = type_m.group(1).strip() if type_m else 'INPUT'
    info['editType'] = edit_type
    dict_m = re.search(r'fetchHandlerParams\s*=\s*"([^"]+)"', erupt_block)
    if dict_m:
        raw_param = dict_m.group(1).strip()
        if re.match(r'^[A-Za-z_]+\.[A-Za-z_]+$', raw_param):
            info['dictCode'] = raw_param
    if edit_type in ('REFERENCE_TABLE', 'REFERENCE_TREE', 'TAB_TABLE_REFER'):
        ref_m = re.search(r'referenceTableType\s*=\s*@ReferenceTableType\s*\([^)]*id\s*=\s*"([^"]*)"[^)]*label\s*=\s*"([^"]*)"', erupt_block)
        if ref_m: info['referenceTable'] = {'id': ref_m.group(1), 'label': ref_m.group(2)}
    info['notNull'] = bool(re.search(r'notNull\s*=\s*true', erupt_block))
    info['show'] = not bool(re.search(r'show\s*=\s*false', erupt_block))
    if edit_type == 'CHOICE':
        vl_matches = re.findall(r'@VL\s*\(\s*label\s*=\s*"([^"]*)"\s*,\s*value\s*=\s*"([^"]*)"', erupt_block)
        if vl_matches: info['choices'] = vl_matches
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
            block_lines = []
            k = i - 1
            while k >= 0:
                prev = lines[k].strip()
                if not prev:
                    k2 = k - 1; found_annotation_above = False
                    while k2 >= 0:
                        above = lines[k2].strip()
                        if not above: k2 -= 1; continue
                        if above.startswith('@'): found_annotation_above = True
                        break
                    if not found_annotation_above: break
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
            is_transient = '@Transient' in block_text
            is_many_to_one = '@ManyToOne' in block_text
            is_one_to_many = '@OneToMany' in block_text
            has_erupt_field = '@EruptField' in block_text
            col_name = resolve_column_name(block_text)
            erupt_info = {}
            if has_erupt_field: erupt_info = extract_erupt_field_info(block_text)
            fields.append({
                'javaField': field_name, 'javaType': field_type, 'columnName': col_name,
                'isTransient': is_transient, 'isManyToOne': is_many_to_one,
                'isOneToMany': is_one_to_many, 'hasEruptField': has_erupt_field,
                'eruptInfo': erupt_info, 'block': block_text,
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

def parse_entity_for_table(java_file_path):
    try:
        with open(java_file_path, 'r', encoding='utf-8') as f: content = f.read()
        return extract_field_annotations(content)
    except Exception as e: print(f'  ⚠️ 解析失败 {java_file_path}: {e}'); return []

def build_entity_col_map(entity_fields):
    col_map = {}
    for ef in entity_fields:
        if ef['isTransient'] or ef['isOneToMany']: continue
        db_col = ef['columnName']
        if not db_col:
            java_name = ef['javaField']
            db_col = re.sub(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', '_', java_name).upper()
        col_map[db_col.upper()] = ef
    return col_map

# ============================================================
# 显示类型映射
# ============================================================
DATA_TYPE_DISPLAY_MAP = {
    'CHOICE': '字典', 'TAGS': '多选标签', 'DATE': '日期', 'BOOLEAN': '布尔',
    'INPUT': '单行文本', 'TEXTAREA': '多行文本', 'ATTACHMENT': '附件',
    'REFERENCE_TABLE': '关联表', 'REFERENCE_TREE': '关联树',
    'TAB_TABLE_REFER': '关联表表格', 'NUMBER': '数字', 'CODE_EDITOR': '代码编辑器',
    'COMBINE': '组合', 'DIVIDE': '分割线', 'MAP': '地图', 'HTML_EDITOR': 'HTML编辑器',
}

SYSTEM_FIELD_TITLES = {
    'ID': 'ID', 'XXDM': '学校代码', 'ADD_USER': '创建人', 'ADD_TIME': '创建时间',
    'UP_USER': '更新人', 'UP_TIME': '更新时间', 'XND': '学年度', 'STATUS': '状态',
    'IS_DELETE': '是否删除',
}

def oracle_escape(s):
    if s is None: return ''
    return str(s).replace("'", "''")

def derive_metadata_from_entity(col_name, ef, col_comment=''):
    erupt_field = col_name.upper() if col_name else ''
    ei = ef.get('eruptInfo', {}) if ef else {}
    if ei.get('title'): field_title = ei['title']
    elif col_comment: field_title = col_comment
    elif col_name.upper() in SYSTEM_FIELD_TITLES: field_title = SYSTEM_FIELD_TITLES[col_name.upper()]
    else: field_title = col_name
    dict_code = ei.get('dictCode', '')
    edit_type = ei.get('editType', 'INPUT')
    if dict_code: display_type = '单行文本'
    elif edit_type == 'CHOICE' and not ei.get('choices'): display_type = '单行文本'
    else: display_type = DATA_TYPE_DISPLAY_MAP.get(edit_type, '单行文本')
    join_remark = ''
    if edit_type in ('REFERENCE_TABLE', 'REFERENCE_TREE', 'TAB_TABLE_REFER'):
        ref = ei.get('referenceTable', {})
        if ref: join_remark = f"{ref.get('id', '')}:{ref.get('label', '')}"
    if ef and ef.get('isManyToOne') and not join_remark: join_remark = ef['javaType']
    view_sort = ei.get('sort', None)
    is_display = '0' if not ei.get('show', True) else '1'
    business_required = '1' if ei.get('notNull', False) else '0'
    return {
        'field_title': field_title, 'display_type': display_type, 'dict_code': dict_code,
        'join_remark': join_remark, 'erupt_field': '', 'view_sort': view_sort,
        'is_display': is_display, 'business_required': business_required,
    }

def derive_metadata_no_entity(col_name, col_comment=''):
    if col_comment: field_title = col_comment
    elif col_name.upper() in SYSTEM_FIELD_TITLES: field_title = SYSTEM_FIELD_TITLES[col_name.upper()]
    else: field_title = col_name
    return {
        'field_title': field_title, 'display_type': '单行文本', 'dict_code': '',
        'join_remark': '', 'erupt_field': '', 'view_sort': None,
        'is_display': '1', 'business_required': '0',
    }

# ============================================================
# 生成修复 SQL
# ============================================================
def generate_fix_sql(oracle_data, table_meta, existing_cm, entity_mapping):
    oracle_columns = oracle_data['table_columns']
    output_sections = {'header': [], 'delete': [], 'insert': [], 'update': [], 'update_dict': [], 'stats': []}
    stats = {'delete_count': 0, 'insert_count': 0, 'update_count': 0, 'update_dict_count': 0,
             'skip_count': 0, 'delete_tables': set(), 'insert_tables': set(),
             'update_tables': set(), 'update_dict_tables': set(),
             'update_detail': {'dict_fixed': 0, 'join_fixed': 0, 'display_fixed': 0, 'erupt_fixed': 0, 'title_fixed': 0}}

    output_sections['header'].append(f"-- COLUMN_METADATA 精准修复脚本（增量对比模式）")
    output_sections['header'].append(f"-- 生成时间: {NOW}")
    output_sections['header'].append(f"-- 策略: DELETE废弃 / INSERT缺失 / UPDATE修复")

    target_tables = sorted(table_meta.keys())
    entity_loaded, entity_col_maps = {}, {}

    for table_name in target_tables:
        if table_name not in oracle_columns: continue
        oracle_cols = oracle_columns[table_name]
        oracle_col_names = {c['COLUMN_NAME'].upper() for c in oracle_cols}
        oracle_col_detail = {c['COLUMN_NAME'].upper(): c for c in oracle_cols}
        cm_cols = {cn for (tn, cn) in existing_cm if tn == table_name}
        tm = table_meta.get(table_name, {})
        table_comment, table_id = tm.get('TABLE_COMMENT', ''), tm.get('TABLE_ID', '')
        xnd, version = tm.get('XND', CURRENT_XND), tm.get('VERSION', CURRENT_VERSION)

        if table_name in entity_mapping and table_name not in entity_loaded:
            entity_loaded[table_name] = parse_entity_for_table(entity_mapping[table_name])
        elif table_name not in entity_mapping and table_name not in entity_loaded:
            entity_loaded[table_name] = []
        entity_fields = entity_loaded[table_name]
        col_map = build_entity_col_map(entity_fields)

        # Phase 1: DELETE
        stale_cols = cm_cols - oracle_col_names
        for cn in sorted(stale_cols):
            output_sections['delete'].append(
                f"DELETE FROM COLUMN_METADATA WHERE TABLE_NAME = '{oracle_escape(table_name)}' AND COLUMN_NAME = '{oracle_escape(cn)}';")
            stats['delete_count'] += 1; stats['delete_tables'].add(table_name)

        # Phase 2: INSERT
        missing_cols = oracle_col_names - cm_cols
        for cn in sorted(missing_cols):
            od = oracle_col_detail[cn]
            data_type, data_length = od['DATA_TYPE'], od['DATA_LENGTH']
            is_pk = '1' if od.get('IS_PK') else '0'
            col_comment = od.get('COLUMN_COMMENT') or ''
            ef = col_map.get(cn)
            if ef: md = derive_metadata_from_entity(cn, ef, col_comment)
            else: md = derive_metadata_no_entity(cn, col_comment)
            col_id = f"{table_name}_{cn}"
            view_sort_val = str(md['view_sort']) if md['view_sort'] is not None else 'NULL'
            sql = f"INSERT INTO COLUMN_METADATA (ID, TABLE_NAME, COLUMN_NAME, COLUMN_COMMENT, DATA_TYPE, DATA_LENGTH, IS_DB_PRIMARY_KEY, IS_BUSINESS_KEY, BUSINESS_REQUIRED, DICT_CODE, DISPLAY_TYPE, VIEW_SORT, IS_DISPLAY, IS_QUERY, IS_VIRTUAL, ERUPT_FIELD, JOIN_REMARK, CALCULATION_FORMULA, REGEX, DATETIME_FORMAT, TABLE_COMMENT, TABLE_ID, XND, VERSION, STATUS, IS_DELETE, ADD_USER, ADD_TIME) VALUES ('{oracle_escape(col_id)}', '{oracle_escape(table_name)}', '{oracle_escape(cn)}', '{oracle_escape(md['field_title'])}', '{oracle_escape(data_type)}', '{data_length}', '{is_pk}', '0', '{md['business_required']}', '{oracle_escape(md['dict_code'])}', '{oracle_escape(md['display_type'])}', {view_sort_val}, '{md['is_display']}', '0', '0', '{oracle_escape(md['erupt_field'])}', '{oracle_escape(md['join_remark'])}', '', '', '', '{oracle_escape(table_comment)}', '{oracle_escape(table_id)}', '{oracle_escape(xnd)}', '{oracle_escape(version)}', '0', '0', 'system', '{NOW}');"
            output_sections['insert'].append(sql)
            stats['insert_count'] += 1; stats['insert_tables'].add(table_name)

        # Phase 3: UPDATE
        common_cols = cm_cols & oracle_col_names
        for cn in common_cols:
            cm_row = existing_cm.get((table_name, cn))
            if not cm_row: continue
            od = oracle_col_detail.get(cn)
            col_comment = od.get('COLUMN_COMMENT', '') or '' if od else ''
            ef = col_map.get(cn)
            if not ef: continue
            md = derive_metadata_from_entity(cn, ef, col_comment)
            updates = []
            cur_dict = (cm_row.get('DICT_CODE') or '').strip()
            cur_join = (cm_row.get('JOIN_REMARK') or '').strip()
            cur_title = (cm_row.get('COLUMN_COMMENT') or '').strip()
            cur_biz_req = (cm_row.get('BUSINESS_REQUIRED') or '0').strip()

            if md['dict_code'] and (not cur_dict or cur_dict != md['dict_code']):
                cm_id = (cm_row.get('ID') or '').strip()
                sql = f"UPDATE COLUMN_METADATA SET DICT_CODE = '{oracle_escape(md['dict_code'])}' WHERE ID = '{oracle_escape(cm_id)}';"
                output_sections['update_dict'].append(sql)
                stats['update_dict_count'] += 1; stats['update_dict_tables'].add(table_name)
                stats['update_detail']['dict_fixed'] += 1
            if md['join_remark'] and (not cur_join or cur_join != md['join_remark']):
                updates.append(f"JOIN_REMARK = '{oracle_escape(md['join_remark'])}'")
                stats['update_detail']['join_fixed'] += 1
            if md['field_title'] and not cur_title and md['field_title'] != cn:
                updates.append(f"COLUMN_COMMENT = '{oracle_escape(md['field_title'])}'")
                stats['update_detail']['title_fixed'] += 1
            if md['business_required'] == '1' and cur_biz_req != '1':
                updates.append(f"BUSINESS_REQUIRED = '1'")
            if updates:
                set_clause = ', '.join(updates)
                cm_id = (cm_row.get('ID') or '').strip()
                sql = f"UPDATE COLUMN_METADATA SET {set_clause} WHERE ID = '{oracle_escape(cm_id)}';"
                output_sections['update'].append(sql)
                stats['update_count'] += 1; stats['update_tables'].add(table_name)
            else: stats['skip_count'] += 1

    output_sections['stats'].append(f"-- 修复统计: DELETE={stats['delete_count']} INSERT={stats['insert_count']} UPDATE={stats['update_count']} DICT={stats['update_dict_count']} SKIP={stats['skip_count']}")
    output_sections['stats'].append("COMMIT;")

    sql_parts = ['\n'.join(output_sections['header'])]
    for phase in ['delete', 'insert', 'update', 'update_dict', 'stats']:
        if output_sections[phase]: sql_parts.append('\n'.join(output_sections[phase]))
    return '\n'.join(sql_parts), stats

def main():
    print("=" * 60)
    print("COLUMN_METADATA 精准修复脚本（增量对比模式）")
    print("=" * 60)
    print("\n[1/5] 加载 Oracle 元数据...")
    oracle_data = load_oracle_metadata()
    print(f"  Oracle 表数: {len(oracle_data['tables'])}")
    print("\n[2/5] 加载 TABLE_METADATA...")
    table_meta = load_table_metadata()
    print(f"  目标表数: {len(table_meta)}")
    print("\n[3/5] 加载现有 COLUMN_METADATA...")
    existing_cm = load_existing_column_metadata()
    print(f"  现有记录数: {len(existing_cm)}")
    print("\n[4/5] 构建 Entity 映射...")
    entity_mapping = build_entity_mapping()
    print(f"  Entity 映射: {len(entity_mapping)} 个")
    print("\n[5/5] 生成修复 SQL...")
    sql, stats = generate_fix_sql(oracle_data, table_meta, existing_cm, entity_mapping)
    with open(OUTPUT_SQL, 'w', encoding='utf-8') as f: f.write(sql)
    print(f"  输出: {OUTPUT_SQL} ({os.path.getsize(OUTPUT_SQL) / 1024:.1f} KB)")
    print(f"\n修复统计: DELETE={stats['delete_count']} INSERT={stats['insert_count']} UPDATE={stats['update_count']} DICT={stats['update_dict_count']}")
    return sql, stats

if __name__ == '__main__':
    main()
