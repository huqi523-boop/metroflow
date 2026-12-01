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

2026-12-01 已在阿里云 RDS PostgreSQL 中观察到 23 张业务表，真实建表通过。
当前未记录实际 PostgreSQL 小版本、连接地址类型和 SSL 模式，这些信息仍需在
最终提交前补充。

DMS 在浏览数据库元数据时仍可能提示：

```text
permission denied for schema information_schema
```

该错误由 DMS 元数据面板读取系统 Schema 产生，不由 A 的建表脚本产生。项目脚本和
验证脚本均不依赖 `information_schema`；业务表数量为 23 时，不影响本次建表结果。

## 3. 后续步骤

1. 保存 RDS 实例版本、地域、地址类型和 SSL 模式的脱敏记录。
2. A 阶段冻结后，由 B 单独执行数据迁移。
3. 迁移显式 ID 后执行 `03_sync_sequences.sql`。
4. 不要为了消除 DMS 元数据警告而修改业务表。

不要在 DMS 中混用已移除的 Oracle DDL。
