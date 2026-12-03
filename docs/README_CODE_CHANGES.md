# MetroFlow 代码文件与仓库改动说明

前半部分记录 `mky` 分支早期应用改动及当时的验证。文末记录 Member A、Member B 的 PostgreSQL 交付，以及 Mu Kaiyuan（mky）和 Wangmeng（WM）的整合贡献。

## 早期应用版本的对比基线

- 原仓库及基线分支：`huqi523-boop/metroflow` 的 `main`
- 原仓库基线提交：`d58a94e Initial commit: MetroFlow Shanghai metro platform`
- 改动目标分支：同一仓库的 `mky`
- 原仓库文件数：29
- 当前分支原有文件数：43
- 原仓库与当前分支的内容差异：28 个路径
- 差异统计：新增 4197 行，删除 440 行

Git 分支是在原仓库内容之上增加提交，不会把未修改文件复制成第二份。当前分支可以还原完整项目，同时保留原仓库的提交历史。

## 完成内容概览

### 数据库与数据模型

- 数据库由原仓库的 16 张表扩展到 23 张表。
- 新增线路、车站线路关系、高峰汇总、版本 OD 汇总和多用户权限相关表。
- 保留主键、外键、唯一约束、检查约束和事务回滚机制。
- 正式数据覆盖 2017-05-01 至 2017-08-31。
- 正式数据包含 302 个车站、123 天、3,788,892 行进出站明细和 267,318,222 行 OD 明细。
- 新增 `station_daily`、`release_od_pair`、`peak_daily` 和 `release_peak_flow` 派生汇总表。

### 查询与接口

- 完善日期、日历类型、车站、起止时刻和数据版本筛选。
- 新增早晚高峰双向 OD 分析接口 `/api/peak`。
- 新增 302×302 有向 OD 热力图接口 `/api/heatmap`。
- 新增历史线路和最少换乘路径接口 `/api/route`。
- 新增多用户管理接口 `/api/users`。
- 完整 123 天查询由约 17.76 秒优化到约 2.34 秒。

### 前端页面

- 保留客流总览、车站排行、OD 分析、轨道线网、版本与溯源、导入与维护六个页面。
- 起止时刻从“更多筛选”中移出，固定显示在筛选区第二行。
- 增加早高峰、晚高峰双向站对比较、方向差和净流向。
- 增加 Canvas OD 热力图、悬停详情和车站高亮。
- 增加线路筛选、车站所属线路和两站换乘路径。
- 增加管理员、数据操作员和发布审核员的角色界面。

### 测试、性能与文档

- 增加 14 项集成测试，覆盖初始化、导入、回滚、发布、认证、权限、高峰、热力图、线路和查询筛选。
- 增加查询性能基准工具。
- 增加历史线路目录生成工具。
- 补充数据字典、API、性能、高峰、热力图、换乘、正式数据回归和项目交接文档。

## 文件改动清单

状态说明：

- `A`：新增文件
- `M`：修改原文件
- `R`：移动或重命名文件
- `D`：删除重复文件

| 状态 | 文件 | 说明 |
| --- | --- | --- |
| A | `.gitattributes` | 统一 Git 文本文件换行规则 |
| M | `.gitignore` | 增加 SQLite、WAL、缓存、原始数据和环境文件排除规则 |
| M | `README.md` | 更新目录结构、正式数据、功能、测试和文档说明 |
| M | `app.py` | 增加高峰、热力图、线路路径、多用户角色及对应 API |
| M | `database.py` | 增加汇总表迁移、高峰聚合、版本汇总和用户权限支持 |
| M | `schema.sql` | 数据库由 16 张表扩展到 23 张表 |
| R | `MetaData/shanghai_weatherHourly.csv` → `data/reference/MetaData/shanghai_weatherHourly.csv` | 内容未变，移动到统一参考资料目录 |
| R | `MetaData/workday_calendar.csv` → `data/reference/MetaData/workday_calendar.csv` | 内容未变，移动到统一参考资料目录 |
| A | `data/station_lines_2016_source.csv` | 历史线路原始匹配数据 |
| A | `data/station_lines_2017.csv` | 生成的 2017 年车站与线路关系 |
| M | `static/app.js` | 增加高峰分析、热力图、线路换乘、用户管理及交互逻辑 |
| M | `static/index.html` | 增加高级筛选和时段筛选控件 |
| M | `static/style.css` | 增加热力图、线路、角色和时段筛选样式 |
| D | `stationInfo.csv` | 删除根目录重复文件，保留 `data/stationInfo.csv` |
| A | `tests/test_integration.py` | 14 项数据库、接口、导入、权限和分析功能集成测试 |
| A | `tools/benchmark_queries.py` | 单日、7 天和完整日期范围的查询性能基准 |
| A | `tools/build_line_catalog.py` | 根据历史线路来源生成车站线路目录 |
| A | `docs/API.md` | 查询、高峰、热力图、线路和管理员接口说明 |
| A | `docs/BASELINE.md` | 可复现基线、启动和页面验证记录 |
| A | `docs/DATA_DICTIONARY.md` | 23 张表字段、约束和关系说明 |
| A | `docs/FORMAL_DATA_REGRESSION.md` | 正式数据导入、对账和完整性回归结果 |
| A | `docs/HEATMAP.md` | OD 热力图数据来源、接口和性能说明 |
| A | `docs/LINE_TRANSFER.md` | 历史线路、换乘站和路径算法说明 |
| A | `docs/MEMORY.md` | 后续开发使用的主项目记忆 |
| A | `docs/PEAK_ANALYSIS.md` | 早晚高峰双向 OD 和汇总表说明 |
| A | `docs/PERFORMANCE.md` | 索引、预聚合、查询计划及优化前后结果 |
| R | `PROJECT_HANDOFF.md` → `docs/PROJECT_HANDOFF.md` | 移入文档目录并更新当前项目状态 |
| R | `database_er.mmd` → `docs/database_er.mmd` | 移入文档目录并扩展为当前数据库 ER 图 |
| A | `docs/README_CODE_CHANGES.md` | 本文档，代码文件和仓库改动总清单 |

## 原仓库中保持不变的内容

以下文件在原仓库中已经存在，本次没有修改，也不需要重复上传：

- `cloudflare/.gitignore`
- `cloudflare/build.mjs`
- `cloudflare/cloudflare.config.ts`
- `cloudflare/deployment.json`
- `cloudflare/fixed-headers.txt`
- `cloudflare/package-lock.json`
- `cloudflare/package.json`
- `cloudflare/proxy.mjs`
- `cloudflare/share.ps1`
- `cloudflare/start-sharing.ps1`
- `cloudflare/stop-sharing.ps1`
- `cloudflare/test.mjs`
- `data/import_quality_report.json`
- `data/stationInfo.csv`
- `data/workday_calendar.csv`
- `static/_headers`

## 未上传的运行数据

以下内容不属于源码，不进入 GitHub 仓库：

- `runtime/formal/metroflow.sqlite3`
- `runtime` 下的演示数据库、测试数据库、截图和缓存
- `datasets` 下的原始 CSV 和 ZIP
- `documents` 下的作业文档
- `instance/`、`__pycache__/`、`*.pyc`
- `*.sqlite3`、`*.sqlite3-wal`、`*.sqlite3-shm`
- 管理员密码、登录会话、令牌和 `.env` 文件

重新下载仓库后可直接运行源码，默认会在 `instance/` 中创建演示数据库。正式数据没有上传，因此演示数据范围与本地正式库不同。

## 早期应用版本的验证结果

```powershell
python -B -m unittest discover -s tests -v
node --check static/app.js
node cloudflare/test.mjs
```

- Python 集成测试：14 项通过
- 前端 JavaScript 语法检查：通过
- Cloudflare 静态托管、代理、Cookie、来源校验和离线响应测试：通过

## 查看与原仓库的差异

克隆仓库后可以运行：

```powershell
git checkout mky
git diff --name-status origin/main..origin/mky
git diff --stat origin/main..origin/mky
```

第一条命令列出新增、修改、移动和删除的文件；第二条命令显示每个文件的增删行数。


## PostgreSQL A、B 交付与本次整合

Mu Kaiyuan（mky）与 Wangmeng（WM）的整合分支为 `mky-ab-integration`。其中保留 WM 的应用查询优化、高峰分析、热力图、线路换乘与角色权限。Mu Kaiyuan 整合了 Member A 的建库交付（`A@eb6ef99`）和 Member B 的迁移工具（初版 `B@f3812b9`），于 2026-12-03 合入 B 的 76 天验收与 C/D 交接（`B@b2112f4`）。两部分共用 23 表模式，目标为阿里云 RDS PostgreSQL。

| 原交付 | 文件 | 用途 |
| --- | --- | --- |
| Member A | `postgres/A/01_schema.sql` | 建立 23 张表、23 个主键、31 个外键、3 个唯一约束、37 个 CHECK 和 22 个二级索引 |
| Member A | `postgres/A/02_verify_schema.sql`、`03_sync_sequences.sql` | 查询系统目录核查结构。导入显式 ID 后校准 6 个自增序列 |
| Member A | `postgres/A/install.py`、`install.bat`、`requirements.txt` | 连接目标实例、执行 DDL。提供 Windows 启动入口及驱动依赖 |
| Member A | `postgres/A/README.md`、`DATA_DICTIONARY.md`、`VALIDATION_REPORT.md` | 建库操作、字段与约束、真实 RDS 验收记录。23 个实体和 31 条关系见 `docs/database_er.mmd` |
| Member B | `postgres/B/cli.py` | 建立或复用一致性快照、转移 23 表、续跑、校准序列、对账并输出 JSON |
| Member B | `postgres/B/schema_contract.py` | 定义表和字段映射、转换日期及时间、生成 PostgreSQL 插入及冲突更新语句 |
| Member B | `postgres/B/file_store.py`、`verify_persistence.py` | 按摘要存储文件、原子更新清单、在独立进程中复核文件大小和摘要 |
| Member B | `postgres/B/make_sample.py` | 提取单日或多日窗口，生成 SQLite 快照及大小、摘要和完整性检查记录 |
| Member B | `postgres/B/run_sample.ps1`、`run_latest76.ps1`、`resume_latest76.ps1` | 迁移独立单日样本、重置后首传 76 天窗口、从已提交的主键续跑 |
| Member B | `docs/HANDOFF_A_B_TO_C_D.md` | 向 C、D 交接数据库结构、实际日期范围、文件清单和运行边界 |
| Member B | `postgres/B/README.md`、`VALIDATION_REPORT.md`、`.env.example`、`requirements.txt` | 执行方法、正式 RDS 迁移与持久文件验证记录、环境变量及驱动依赖 |
| 测试 | `tests/test_postgres_schema_contract.py`、`tests/test_migration_b.py` | 分别检查 A 的建库契约，以及 B 的映射、迁移顺序、数据核对和文件验证 |

**Mu Kaiyuan 本次整合的改动**

- 将两条分支的 PostgreSQL 文件与测试放在同一应用基线上。B 在迁移前逐项核对 23 张源业务表及其列。遇到未映射的表或字段会列出差异并停止，例如含 `cleaning_run` 的另一份快照。B 保留空会话用户 ID，时间戳统一转换为 UTC。
- 在 B 的逐表、逐日对账基础上，增加按批次、日期和高峰时段的分组，核对版本日期映射及来源摘要。SQLite 和 PostgreSQL 分别核算每批、每日、每个有向站对的 OD 明细与日汇总，报告保留异常分区。
- 文件阶段核对每个批次对应的原件以及持久清单。标识原件的文件名和实际内容均须匹配批次 SHA-256。缺失或损坏会阻断完整迁移。仅核对数据库或跳过序列同步时，报告标记 `partial_validation`。

- 当前窗口生成器按选定日期重建 `release_od_pair` 和 `release_peak_flow`。使用历史正式库的版本级榜单前，先按其 `release_day` 映射和窗口内日汇总复核。

**验证记录**　Member A 记录了 2026-12-01 在 RDS 看到 23 张业务表。Member B 于 2026-12-03 报告将 2017-06-17 至 2017-08-31 的 76 天客流迁入 RDS PostgreSQL 18.6（`metroflow.public`），23 表计数、8 张日期表共 655 项逐日对账通过，5 个持久文件通过 SHA-256 核验。日历维表含 123 天，事实与发布日期覆盖 76 天，涉及 2 个批次、1 个发布版本。6 月 27、28 日存在已知缺数。仓库里的正式验证摘要记录当时工具的 `passed`。整合版新增的逐站对检查和窗口版本汇总需单独核对。[A 建库记录](../postgres/A/VALIDATION_REPORT.md) · [B 正式迁移记录](../postgres/B/VALIDATION_REPORT.md) · [B 迁移指南](../postgres/B/README.md)

**整合版的本机样本验证**　PostgreSQL 18.7 上，从含 4 天客流的测试库提取中间 2 天，窗口内 OD 明细、版本 OD 和高峰汇总均为 18 人次。在 OD 表第 4 行模拟写入失败，使用原快照、目标和报告目录恢复后，23 表核对及 3 个持久文件验证通过。同样参数再次执行也通过了核对。
