# ms-ora-meta

**Oracle 数据库元数据管理工具集 —— 为 Spring Boot + Erupt 项目而生**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-blue.svg)](https://www.python.org/)

一套面向 Spring Boot + [Erupt Framework](https://github.com/erupts/erupt) 项目的 Oracle 数据库元数据管理命令行工具集。帮助开发者在拥有 **188+ 张表、8000+ 个字段** 的中大型项目中，完成元数据的提取、对比、修复和文档生成全流程自动化。

## 为什么你需要这个工具？

在使用 Erupt 框架开发企业级应用时，`COLUMN_METADATA` / `TABLE_METADATA` 是驱动前端动态渲染的核心配置。当数据库表结构频繁变更、Entity 类持续演进时，元数据表与真实状态的同步成为痛点：

- ❌ 手动维护元数据，字段过多容易遗漏
- ❌ Entity 注解与元数据不一致导致前端展示异常
- ❌ 字典关联（DICT_CODE）断裂，下拉框无数据
- ❌ 文档滞后于代码，数据库设计说明书更新困难

**ms-ora-meta** 将以上问题全部自动化解决。

## 核心工具

| 工具 | 功能 | 输入 | 输出 |
|------|------|------|------|
| `extract_meta.py` | 从 Oracle 提取表/字段元数据 | Oracle 连接 | JSON 元数据 |
| `fix_column_meta.py` | 精准增量修复 COLUMN_METADATA | Entity 源码 + Oracle 元数据 + CM CSV | SQL 修复脚本 |
| `fix_dict_code.py` | 修复枚举字典关联 | Entity 源码 + CM CSV | SQL 修复脚本 |
| `fix_manytoone.py` | 修复 @ManyToOne 外键关联 | Entity 源码 + CM CSV | SQL 修复脚本 |
| `compare_meta.py` | Entity vs CM 差异对比 | Entity 源码 + CM CSV | 差异报告 |
| `gen_sql_all.py` | 全量生成 UPDATE/INSERT SQL | Entity 源码 + CM/TM CSV | SQL 脚本 |
| `gen_table_doc.py` | 生成 Word 表结构文档 | CM/TM CSV | .docx 文档 |
| `gen_metadata_doc.py` | 生成字段级元数据 Word 文档 | CM/TM CSV + dict_code 修复 | .docx 文档 |
| `gen_design_doc.py` | 生成数据库设计详细信息文档 | CM/TM CSV | .docx 文档 |

## 快速开始

```bash
# 安装依赖
pip install python-docx

# 配置项目路径（编辑 tools/*.py 中的 CONFIG 区域）
# 然后运行你需要的工具：

# 对比 Entity 与元数据差异
python3 tools/compare_meta.py

# 生成增量修复 SQL
python3 tools/fix_column_meta.py

# 生成 Word 表结构文档
python3 tools/gen_table_doc.py
```

## 适用场景

- **Spring Boot + Oracle** 项目
- **Erupt Framework** 低代码平台
- `COLUMN_METADATA` / `TABLE_METADATA` 表驱动的配置系统
- 多表（50+ 表）数据库工程的文档自动化

## 技术栈

- Python 3.8+
- python-docx（Word 文档生成）
- Oracle ALL_TAB_COLUMNS（元数据来源）
- Java JPA/Hibernate 注解解析

## 项目作者

**文登星** — 全栈高级开发者，专注于中职教育信息化系统建设。

## License

MIT License — 详见 [LICENSE](LICENSE) 文件。
