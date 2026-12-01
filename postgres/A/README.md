# MetroFlow PostgreSQL A 交付

本目录将当前应用的 23 表 SQLite 结构转换为 PostgreSQL 结构。

## 包含内容

- 23 张业务表
- 23 个主键
- 31 个外键
- 3 个唯一约束
- 37 个 CHECK 约束
- 22 个二级索引
- 6 个自增 ID
- 数据迁移后同步自增序列的脚本

## 在阿里云 DMS 中执行

先确认当前连接满足：

```text
数据库：metroflow
账号：metroflow_app
```

然后：

1. 打开 `01_schema.sql`。
2. 全选并复制全部内容。
3. 粘贴到 DMS SQL 窗口。
4. 点击“执行”。
5. 成功后执行 `02_verify_schema.sql`。

`01_schema.sql` 使用事务，任何建表错误都会整体回滚，不会留下半套结构。

迁移带显式 ID 的数据后，再执行 `03_sync_sequences.sql`。

## 与 SQLite 的语义变化

- 日期字段使用 PostgreSQL `date`。
- 创建时间使用 `timestamptz`。
- `import_scope.start/end` 改用 `NULL` 表示未设置边界。
- `batch.issues` 保留 `text`，并通过 CHECK 验证为合法 JSON。
- `session.expires` 使用 `bigint`，可保存 Unix 秒级时间。
