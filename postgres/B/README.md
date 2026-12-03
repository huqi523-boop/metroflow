# MetroFlow PostgreSQL B 阶段数据迁移与文件持久化

本目录是 Member B 的独立交付，负责把现有 SQLite 数据迁入 A 已创建的
PostgreSQL 23 表模式，并持久保存上传原件、报告和可追溯清单。

## 数据范围

- B 正式目标：最新 76 天，`2017-06-17` 至 `2017-08-31`
- 源端：23 表 SQLite 一致性快照
- 目标端：阿里云 RDS PostgreSQL
- 迁移映射：23 张表
- 迁移顺序：父表先于子表
- 逐日对账：8 张日期表
- 自增序列同步：6 个 identity 列
- 默认跳过活跃 `session`，避免把旧登录状态带入新数据库

真实迁移状态：

```text
status = passed
23 表计数对账通过
8 张日期表逐日对账通过
```

最终报告：

```text
D:\projects\5003\runtime\exports\migration-latest76-target\migration-20261202T183916Z.json
```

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
| `make_sample.py` | 生成单日或日期窗口的 23 表闭合 SQLite 样本 |
| `run_sample.ps1` | 交互式连接 RDS 并迁移小样本 |
| `run_latest76.ps1` | 清空目标后迁移最新 76 天窗口 |
| `resume_latest76.ps1` | 跳过已完成表并从主键检查点续跑 |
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

### 小样本

生成一天的小样本：

```powershell
python -m postgres.B.make_sample `
  --source "D:\projects\5003\runtime\formal\metroflow.sqlite3" `
  --output "D:\projects\5003\runtime\samples\metroflow-sample-2017-05-04.sqlite3" `
  --day 2017-05-04 `
  --force
```

小样本保留 23 表结构、全部基础维表、选中批次日、单日进出站和 OD 事实，
并保留发布汇总表。生成后会执行 `quick_check` 和 `foreign_key_check`。

交互式迁移小样本到 PostgreSQL：

```powershell
powershell -ExecutionPolicy Bypass -File postgres\B\run_sample.ps1
```

脚本隐藏输入数据库密码，密码只存在于当前进程环境，不写入报告。

最新 76 天窗口为：

```text
2017-06-17 through 2017-08-31
```

生成并迁移：

```powershell
python -m postgres.B.make_sample `
  --source "D:\projects\5003\runtime\formal\metroflow.sqlite3" `
  --output "D:\projects\5003\runtime\samples\metroflow-sample-latest76-2017-06-17-to-2017-08-31.sqlite3" `
  --days 76 `
  --end-day 2017-08-31 `
  --force

powershell -ExecutionPolicy Bypass -File postgres\B\run_latest76.ps1
```

`run_latest76.ps1` 要求手工输入 `RESET`，随后清空 23 张表并写入窗口快照。
迁移中断后不要再次执行首传脚本，应运行：

```powershell
powershell -ExecutionPolicy Bypass -File postgres\B\resume_latest76.ps1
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
