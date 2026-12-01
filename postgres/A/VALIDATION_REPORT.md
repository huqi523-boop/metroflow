# PostgreSQL A 验证报告

- 日期：2026-12-01
- 目标：阿里云 RDS PostgreSQL
- 基线：当前应用 `schema.sql`（23 表）
- 分支：`wm`

## 1. 静态验证

| 项目 | 结果 |
| --- | --- |
| PostgreSQL 语法解析 | 70 条语句解析通过 |
| 业务表 | 23 |
| 主键 | 23 |
| 外键 | 31 |
| 唯一约束 | 3 |
| CHECK 约束 | 37 |
| 二级索引 | 22 |
| 自增 ID | 6 |
| Oracle 专用语法残留 | 0 |
| 受限 `information_schema` 依赖 | 0 |
| PostgreSQL A 契约测试 | 7/7 通过 |
| 项目完整测试 | 21/21 通过 |

表名与当前 `schema.sql` 的 23 张表逐项一致。ER 关系仍由
`docs/database_er.mmd` 描述，共 23 个实体和 31 条关系。

## 2. 真实 RDS 执行

真实执行入口为：

```text
postgres/A/install.bat
```

验收标准：

```text
Database: postgres
MetroFlow tables: 23/23
```

截至本报告生成时，尚未记录包含实际 PostgreSQL 版本、数据库地址类型、
SSL 模式和成功输出的最终执行证据，因此不把真实 RDS 建库标记为已完成。

## 3. 后续步骤

1. 执行 `install.bat` 或手工执行 `01_schema.sql`。
2. 执行 `02_verify_schema.sql`。
3. 保存脱敏后的实际输出。
4. 迁移显式 ID 后执行 `03_sync_sequences.sql`。

不要在 DMS 中混用已移除的 Oracle DDL。
