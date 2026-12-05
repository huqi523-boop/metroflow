# MetroFlow PostgreSQL A 交付

本目录是 Member A 的 PostgreSQL 建库与表结构转换交付，独立于 Member B
的数据迁移目录。

## 文件

| 文件 | 用途 |
| --- | --- |
| `01_schema.sql` | 创建 23 张表、主键、外键、唯一约束、CHECK 和 22 个二级索引 |
| `02_verify_schema.sql` | 使用 `pg_catalog` 检查表、约束和索引 |
| `03_sync_sequences.sql` | 数据迁移后同步 6 个自增序列 |
| `install.py` | 交互式安全连接并执行建表脚本 |
| `install.bat` | Windows 一键安装入口 |
| `requirements.txt` | Python PostgreSQL 驱动 |
| `DATA_DICTIONARY.md` | 23 表字段、类型、约束和关系说明 |
| `VALIDATION_REPORT.md` | 静态测试和真实 RDS 待验收项 |

## 推荐执行

双击 `install.bat`，按提示输入 RDS 地址和数据库凭据。默认值：

```text
端口：5432
数据库：postgres
账号：metroflow_app
SSL：prefer
```

脚本只写入 `public` Schema，成功时显示：

```text
MetroFlow tables: 23/23
```

2026-12-01 已在真实 RDS PostgreSQL 中观察到 23 张业务表。DMS 查看系统目录时
可能另外提示 `information_schema` 权限不足；该提示来自 DMS 元数据功能，不是
建表脚本错误。

## DMS 手工执行

如果使用 DMS，请按以下顺序执行：

1. `01_schema.sql`
2. `02_verify_schema.sql`

`01_schema.sql` 使用事务，建表失败会整体回滚。不要把它和 Oracle 脚本混用。

迁移带显式 ID 的数据后，再执行 `03_sync_sequences.sql`。

## 结构

- 23 张业务表
- 23 个主键
- 31 个外键
- 3 个唯一约束
- 37 个 CHECK
- 22 个二级索引
- 6 个自增 ID

当前 `docs/database_er.mmd` 已覆盖 23 个实体和 31 条关系，不重复创建 ER 文件。
