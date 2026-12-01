# MetroFlow PostgreSQL B 阶段数据迁移与文件持久化

Member B 提供 SQLite 到 PostgreSQL 的迁移工具和持久文件存储。Mu Kaiyuan 于 2026-12-02 将其与 Member A 的 23 表 PostgreSQL 建库脚本整合，补充了源模式检查、分组和站对对账、批次原件完整性检查。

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

已有冻结快照时，先将 `METROFLOW_STATE` 设为与该快照对应的状态目录，再指定快照文件。状态目录下的 `sources/`、`cleaning/`、`reports/` 用于后续文件持久化。

```powershell
python -m postgres.B.cli --dry-run --snapshot-file "D:\path\to\snapshot.sqlite3"
```

迁移前逐项检查 SQLite 业务表名和列名。缺表、缺列、额外表或额外列都会列出差异并停止。若候选快照含 `cleaning_run`，须先与 A 商定该表、关联字段及文件的迁移映射。保留原快照供复核。旧版 16 表库需准备符合 23 表契约的工作副本。dry-run 还按批次、日期和有向站对核算源 OD 明细及日汇总，通过时报告状态为 `source_snapshot_validated`。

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

默认会从备份目录选取最近的 `metroflow-pre-postgres-*.sqlite3`。一次任务有多个快照时，用 `--snapshot-file` 显式指定首次迁移的文件，并与上次报告中的 SHA-256 核对。续跑会再次读取各表，用 `INSERT ... ON CONFLICT` 按主键更新已有行。首次迁移要求目标业务表为空。

## 5. 对账与结果

按 23 张表比较源端预期行数、迁移读取行数和目标行数。默认跳过的会话单独记入 `skipped_session_rows`，目标会话预期为 0。另做以下核对。

| 业务对象 | 核对粒度与结果 |
| --- | --- |
| 八张日期表 | 按各表的日期、批次和时段分组，检查行数及相关指标，进站量、出站量和 OD 客流各自比较 |
| 来源与版本 | 比较批次 ID、类型、演示标志、摘要及状态，核对版本 ID、名称、演示标志和完整的版本—类型—日期—批次映射 |
| 版本级汇总 | 对 `release_od_pair` 按版本、对 `release_peak_flow` 按版本和早晚高峰核对行数及客流 |
| OD 明细与日汇总 | 分别在源库与目标库按批次、日期、起点站和终点站核算 `od_flow` 与 `od_daily`，报告标明异常分区及站对数 |

默认报告位置为 `<state-parent>/exports/migration/migration-<UTC timestamp>.json`。分组中缺少或额外出现的日期、批次或映射也会触发对账差异。状态含义如下。

| 报告状态 | 含义 |
| --- | --- |
| `source_snapshot_validated` | dry-run 完成源端检查 |
| `files_persisted` | 文件模式完成持久化与检验 |
| `file_verification_failed` | 持久文件核验发现异常，工具在连接目标数据库前停止 |
| `failed_reconciliation` | 源端 OD 核算或迁移后的核对存在差异 |
| `partial_validation` | 数据库对账通过，运行时选择了 `--skip-files` 或 `--no-sequence-sync` |
| `passed` | 完整模式下文件验证通过、6 个序列已同步，且 `all_table_counts_match`、`all_daily_totals_match`、`all_od_pairs_match` 均为真 |
| `failed` | 程序遇到异常，`error` 字段给出具体原因，例如快照模式不匹配或指定的报告路径不存在 |

## 6. 持久文件

目录结构：

```text
<persistent-root>/
  objects/<sha-prefix>/<sha256>
  manifests/files.json
  .manifest.lock
```

清单记录文件类别、逻辑名、字节数、SHA-256、对象相对路径、关联批次及源路径。每个批次摘要都应对应 `<state-dir>/sources/` 中一个以该摘要命名、内容哈希相符的文件。缺少匹配原件时，验证错误 `missing_batch_source` 列出 SHA-256 及批次 ID。可用 `--report-source` 增加报告文件，显式指定的文件缺失会报错。工具也会收集 `cleaning/` 和 `reports/` 下的文件。
重建 `PersistentFileStore` 后执行：

```powershell
python -m postgres.B.verify_persistence "D:\projects\5003\runtime\durable"
```

独立验证检查 `manifests/files.json` 及其中的每个对象。缺清单报告 `missing_manifest`，缺对象、字节数或摘要不符也返回 `error`。批次是否拥有匹配原件由迁移 CLI 结合源库检查。

## 与 A/C 的边界

- A 负责 23 表 PostgreSQL Schema，本目录不复制或修改 A DDL。
- B 只迁移数据并保存文件，不改变前端字段或接口。
- C 负责 Python 查询层、连接池和事务。B 的输出是其数据合同。
- 数据迁移必须在 A 冻结后单独执行，不能与 A 建表混提。
