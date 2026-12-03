# MetroFlow PostgreSQL B 阶段数据迁移与文件持久化

Member B 提供 SQLite 到 PostgreSQL 的日期窗口迁移、续跑工具和持久文件存储。Mu Kaiyuan（mky）在与 Wangmeng（WM）的整合分支中保留了 Member A 的建库脚本，并加强源模式、分组与站对对账、批次原件完整性和窗口汇总检查。

## 数据范围

- B 正式目标：最新 76 天，`2017-06-17` 至 `2017-08-31`
- 源端：23 表 SQLite 一致性快照
- 目标端：阿里云 RDS PostgreSQL
- 迁移映射：23 张表
- 迁移顺序：父表先于子表
- 逐日对账：8 张日期表
- 自增序列同步：6 个 identity 列
- 默认跳过活跃 `session`，避免把旧登录状态带入新数据库

**正式迁移记录。** Member B 于 2026-12-03 报告，76 天窗口数据已写入阿里云 RDS PostgreSQL 18.6 的 `metroflow.public`。当时的迁移报告返回 `passed`，共核对 23 张表、655 个逐日项目，另有 5 个持久文件通过摘要验证。快照大小为 5,924,245,504 字节，SHA-256 为 `ee571af97ab929fc746218021370153c9e2a24499741bf83d57d405345ecc895`。迁移范围包含 2 个批次、1 个发布版本。日历保留 123 天，进出站、OD 和发布日期覆盖 76 天，其中 2017-06-27、06-28 有已知缺数。[B 正式验证记录](VALIDATION_REPORT.md)

原始 JSON 存放于执行机器的 `D:\projects\5003\runtime\exports\migration-latest76-target\migration-20261202T183916Z.json`。该报告支持表计数和逐日指标结论。本文第 5 节的逐站对检查、来源与版本映射对账及窗口汇总调整属于整合版，仓库中的 76 天验证摘要未给出这些结果。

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

已有冻结快照时，先将 `METROFLOW_STATE` 设为与该快照对应的状态目录，再指定快照文件。状态目录下的 `sources/`、`cleaning/`、`reports/` 用于后续文件持久化。

```powershell
python -m postgres.B.cli --dry-run --snapshot-file "D:\path\to\snapshot.sqlite3"
```

迁移前逐项检查 SQLite 业务表名和列名。缺表、缺列、额外表或额外列都会列出差异并停止。若候选快照含 `cleaning_run`，须先与 A 商定该表、关联字段及文件的迁移映射。保留原快照供复核。旧版 16 表库需准备符合 23 表契约的工作副本。dry-run 还按批次、日期和有向站对核算源 OD 明细及日汇总，通过时报告状态为 `source_snapshot_validated`。

### 小样本

生成一天的小样本：

```powershell
python -m postgres.B.make_sample `
  --source "D:\projects\5003\runtime\formal\metroflow.sqlite3" `
  --output "D:\projects\5003\runtime\samples\metroflow-sample-2017-05-04.sqlite3" `
  --day 2017-05-04
```

小样本保留 23 表结构、基础维表、选中批次日以及当日的进出站和 OD 事实。当前生成器按窗口内的 `release_day` 映射重新汇总 `release_od_pair` 和 `release_peak_flow`，使热门站对和早晚高峰仅反映选定日期。生成后执行 `quick_check` 和 `foreign_key_check` 并写出同名 JSON 摘要。历史 76 天快照由直接复制全期版本汇总的旧生成器生成，使用其版本级榜单前，应先按窗口内日数据复核。

小样本应写入独立测试数据库。三个 PowerShell 包装脚本使用执行者机器上的固定路径和仓库下的 `.venv`。在其他机器上，按实际路径配置脚本或直接调用 CLI。

```powershell
powershell -ExecutionPolicy Bypass -File postgres\B\run_sample.ps1
```

包装脚本从提示输入主机和数据库。CLI 会优先使用已有的 `METROFLOW_PG_DSN`，使用提示输入时请先确认该变量为空。样本脚本默认连接 `postgres` 数据库，使用 `--resume --skip-files` 按主键写入。确认目标实例、数据库和状态目录后再执行。

最新 76 天窗口为：

```text
2017-06-17 through 2017-08-31
```

需要重新制作窗口快照时，选择独立的输出文件。

```powershell
python -m postgres.B.make_sample `
  --source "D:\projects\5003\runtime\formal\metroflow.sqlite3" `
  --output "D:\projects\5003\runtime\samples\metroflow-sample-latest76-2017-06-17-to-2017-08-31.sqlite3" `
  --days 76 `
  --end-day 2017-08-31
```

**仅在获准重建目标库时运行首传脚本。** `run_latest76.ps1` 检查报告目录中是否已有检查点，要求输入 `RESET`，随后调用 `--reset-target`，执行 `TRUNCATE ... RESTART IDENTITY CASCADE` 并提交，清空 23 张业务表、级联影响外部引用表，再开始上传。正式库已有 B 的交接结果，C/D 接入时应使用已有数据。三个包装脚本均带 `--skip-files`，在本整合版中，数据库对账成功时返回 `partial_validation`。文件验证可独立运行。

中断后使用原始窗口快照、目标库和报告目录，运行续跑脚本并输入 `RESUME`。脚本每批最多提交 2,000 行，并可多次重启 CLI。

```powershell
powershell -ExecutionPolicy Bypass -File postgres\B\resume_latest76.ps1
```

## 2. 配置 PostgreSQL

先在 A 的目标数据库中完成 23 表建表。推荐使用环境变量：

```powershell
$env:METROFLOW_PERSIST_ROOT = "D:\projects\5003\runtime\durable"
$env:METROFLOW_PG_DSN = "postgresql://metroflow_app@host:5432/metroflow?sslmode=require"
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

以下示例针对独立空目标库。将快照和报告目录设为本次任务的路径，并保留供续跑。若要在其他状态目录使用文件持久化，还须同步调整 `METROFLOW_STATE` 和 `METROFLOW_PERSIST_ROOT`。

```powershell
$snapshot = "D:\projects\5003\runtime\samples\metroflow-sample-latest76-2017-06-17-to-2017-08-31.sqlite3"
$reportDir = "D:\projects\5003\runtime\exports\migration-integrated-test"
python -m pip install -r postgres\B\requirements.txt
python -m postgres.B.cli --snapshot-file $snapshot --report-dir $reportDir --batch-size 5000
```

默认同时处理结构化数据和持久文件。只迁移数据库：

```powershell
python -m postgres.B.cli --snapshot-file $snapshot --report-dir $reportDir --batch-size 5000 --skip-files
```

只处理文件持久化：

```powershell
python -m postgres.B.cli --snapshot-file $snapshot --report-dir $reportDir --files-only
```

## 4. 中断后续跑

每批提交后，工具将该表的累计行数和最后主键写入报告目录的 `migration-checkpoint.json`。恢复时沿用同一冻结快照、同一目标和专用报告目录。

```powershell
python -m postgres.B.cli --snapshot-file $snapshot --report-dir $reportDir --batch-size 2000 --resume
```

检查点不会自动验证所有源端和目标端条件。运行前核对同一目标实例、数据库、schema、快照 SHA-256、会话策略（`--include-sessions`）和报告目录。工具对已完成且目标行数匹配的表跳过写入，部分完成的表从已提交的最后主键之后续写。新范围或新目标库使用新的报告目录。直接调用 CLI 的 `--reset-target` 不会弹出包装脚本的确认提示，恢复命令只用 `--resume`。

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
