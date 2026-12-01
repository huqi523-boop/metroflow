# MetroFlow PostgreSQL B 阶段数据迁移与文件持久化

本目录是 Member B 的独立交付，负责把现有 SQLite 数据迁入 A 已创建的
PostgreSQL 23 表模式，并持久保存上传原件、报告和可追溯清单。

## 数据范围

- 源端：23 表 SQLite 数据库或一致性快照
- 目标端：阿里云 RDS PostgreSQL
- 迁移映射：23 张表
- 迁移顺序：父表先于子表
- 逐日对账：8 张日期表
- 自增序列同步：6 个 identity 列
- 默认跳过活跃 `session`，避免把旧登录状态带入新数据库

逐日对账表：

```text
calendar
batch_day
station_flow
station_daily
od_flow
od_daily
peak_daily
release_day
```

## 文件

| 文件 | 用途 |
| --- | --- |
| `cli.py` | 快照、迁移、续跑、逐表逐日对账和报告 |
| `schema_contract.py` | 23 表列映射、类型转换和 PostgreSQL SQL |
| `file_store.py` | 内容寻址文件持久化、SHA-256 和 manifest |
| `verify_persistence.py` | 重启后验证文件存在、大小和摘要 |
| `.env.example` | PostgreSQL 和持久目录变量模板 |
| `requirements.txt` | `psycopg` 驱动 |

## 1. 准备源快照

只创建 SQLite 一致性快照并计算源端统计，不连接 PostgreSQL：

```powershell
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
python -m postgres.B.cli --dry-run
```

也可以直接指定已经验证过的快照：

```powershell
python -m postgres.B.cli --dry-run --snapshot-file "D:\path\to\snapshot.sqlite3"
```

## 2. 配置 PostgreSQL

先在 A 的目标数据库中完成 23 表建表。推荐使用环境变量：

```powershell
$env:METROFLOW_PERSIST_ROOT = "D:\projects\5003\runtime\durable"
$env:METROFLOW_PG_DSN = "postgresql://metroflow_app@host:5432/postgres?sslmode=require"
```

也可以使用分项变量：

```text
PGHOST
PGPORT
PGDATABASE
PGUSER
PGPASSWORD
PGSSLMODE
```

密码只通过受控环境变量或密码管理工具提供，不写入报告。

## 3. 首次迁移

```powershell
python -m pip install -r postgres\B\requirements.txt
python -m postgres.B.cli --batch-size 5000
```

默认同时处理结构化数据和持久文件。只迁移数据库：

```powershell
python -m postgres.B.cli --batch-size 5000 --skip-files
```

只处理文件持久化：

```powershell
python -m postgres.B.cli --files-only
```

## 4. 中断后续跑

迁移按表提交，并在报告目录持续写入
`migration-checkpoint.json`。中断后执行：

```powershell
python -m postgres.B.cli --batch-size 5000 --resume
```

`--resume` 默认复用 `backups` 中最新的
`metroflow-pre-postgres-*.sqlite3`，并使用 `INSERT ... ON CONFLICT` 保证重复行可安全更新。

## 5. 对账与结果

每张表比较：

- 源行数
- 实际读取行数
- 目标行数

日期表还按天比较：

- 行数
- 业务聚合量，例如 `entries`、`exits`、`trips`、`rows`

目标端存在源端没有的日期也会被识别为失败。

最终 JSON 报告写入：

```text
<state-parent>/exports/migration/migration-<UTC timestamp>.json
```

只有以下两项都为真时才标记 `passed`：

```text
all_table_counts_match
all_daily_totals_match
```

## 6. 持久文件

目录结构：

```text
<persistent-root>/
  objects/<sha-prefix>/<sha256>
  manifests/files.json
  .manifest.lock
```

每个文件记录类别、逻辑名称、大小、SHA-256、相对对象路径、关联批次和原始路径。
重建 `PersistentFileStore` 后执行：

```powershell
python -m postgres.B.verify_persistence "D:\projects\5003\runtime\durable"
```

只要文件缺失、大小或摘要不一致，验证状态就不是 `ok`。

## 与 A/C 的边界

- A 负责 23 表 PostgreSQL Schema，本目录不复制或修改 A DDL。
- B 只迁移数据并保存文件，不改变前端字段或接口。
- C 负责 Python 查询层、连接池和事务；B 的输出是其数据合同。
- 数据迁移必须在 A 冻结后单独执行，不能与 A 建表混提。
