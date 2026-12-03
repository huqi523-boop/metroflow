# MetroFlow 代码文件与仓库改动说明

本文档说明当前 MetroFlow 项目包含哪些代码和文件、完成了哪些功能，以及当前 `mky` 分支相对原始 `huqi523-boop/metroflow` 仓库做了哪些修改。

## 对比基线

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

## 验证结果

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

## 后续新增：PostgreSQL B 阶段

A 阶段的 PostgreSQL 23 表模式和报告在独立 `wm` 分支交付，不复制到 B 分支。
本分支只包含 Member B 的数据迁移和持久文件实现：

- `postgres/B/cli.py`：SQLite 快照、23 表迁移、断点续跑、逐表逐日对账和 JSON 报告。
- `postgres/B/schema_contract.py`：23 表字段映射、日期/时间转换和 PostgreSQL SQL。
- `postgres/B/file_store.py`：内容寻址文件持久化、SHA-256、原子清单和重启验证。
- `postgres/B/verify_persistence.py`：独立进程检查文件存在、大小和摘要。
- `postgres/B/make_sample.py`：生成单日、23 表闭合 SQLite 迁移样本。
- `postgres/B/run_sample.ps1`：交互式执行小样本 PostgreSQL 迁移。
- `postgres/B/README.md`：PostgreSQL 迁移、续跑和文件持久化操作说明。
- `postgres/B/VALIDATION_REPORT.md`：正式快照、持久文件和尚未实测项。
- `tests/test_migration_b.py`：B 的表映射、迁移顺序、SQL 和持久化测试。

B 使用当前 `schema.sql` 的 23 表模型，按父表到子表迁移，对 8 张日期表逐日比较，
迁移显式 ID 后同步 6 个 PostgreSQL identity 序列。现有
`docs/database_er.mmd` 的 23 个实体和 31 条关系保持不变。

B 的正式数据范围确定为最新 76 天（`2017-06-17` 至 `2017-08-31`）。真实 RDS
PostgreSQL 18.6 迁移结果为 `passed`，23 表计数和 655 个逐日对账项全部通过。
