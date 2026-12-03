# MetroFlow 上海轨道交通客流与运营数据平台

基于 Python 标准库、SQLite 和浏览器原生 JavaScript 的数据库应用。支持客流总览、车站排行、早晚高峰双向 OD、OD 热力图、线路筛选、换乘路径、版本追溯和管理员导入维护。

## Mu Kaiyuan 的 A、B 整合分支

整合负责人为 **Mu Kaiyuan（mky）and Wangmeng(WM)**。本分支基于组长的 `main@d58a94e`，合入 `A@eb6ef99` 和 `B@b2112f4`，保留 WM 的高峰、热力图、线路换乘、角色权限及查询优化。目标数据库为阿里云 RDS PostgreSQL。当前网页应用仍通过 SQLite 查询，切换到 RDS 需完成 C 的连接与查询适配。

| 来源或负责人 | 文件 | 用途及本次改动 |
| --- | --- | --- |
| WM 的应用扩展 | `app.py`、`database.py`、`schema.sql`、`static/`、`data/station_lines_2017.csv` | 展示客流、线路、换乘及权限。整合时修正热力图悬停提示，按站对显示已绘制的实际人次。 |
| A 分支 | [PostgreSQL 建库文件清单](postgres/A/README.md) | 创建和核验 23 张业务表、索引与约束，处理 6 个自增列。组员记录了真实 RDS 建表结果。[A 验证报告](postgres/A/VALIDATION_REPORT.md) |
| B 分支 | [PostgreSQL 迁移说明](postgres/B/README.md) | 按日期生成快照，将 SQLite 数据分批写入 PostgreSQL，并按已提交的主键保存续跑位置。组员记录了正式迁移及 5 个持久文件的复验结果。[B 验证报告](postgres/B/VALIDATION_REPORT.md) |
| Mu Kaiyuan 整合 | `postgres/B/schema_contract.py`、`postgres/B/cli.py` | 检查是否漏映射业务表或字段，按批次和日期核对客流、OD 站对与版本引用。 |
| Mu Kaiyuan 整合 | `postgres/B/file_store.py`、`tests/test_migration_b.py`、`tests/test_migration_reconciliation.py` | 对缺少清单、原件和数据对账差异增加验证，回归测试覆盖整合后的行为。 |

**12 月 3 日数据交接。** B 报告记录，2017-06-17 至 2017-08-31 共 76 天的客流事实已从 5,924,245,504 字节的窗口快照写入阿里云 RDS PostgreSQL 18.6。23 张表的行数核对通过，8 张日期表共 655 项逐日核对通过。运行所需的版本、数据范围、原件及报告交接见 [A、B 给 C、D 的说明](docs/HANDOFF_A_B_TO_C_D.md)。日历保留 123 天，6 月 27 日和 28 日的客流记录不完整。

在项目根目录运行 `python -B -m unittest discover -s tests -v`、`node --check static/app.js` 和 `node cloudflare/test.mjs` 可复查本地回归。完整的源库无需随分支提交。

**2026-12-02 整合验证。** 35 项 Python 测试、前端语法与 Cloudflare 代理测试通过。在临时本机 PostgreSQL 18.7（psycopg 3.3.9）上执行建库、结构核验与序列脚本，核得 23 表、31 个外键及 22 个二级索引。使用含 23 张非空表的独立 SQLite 样本，首次迁移及同一快照的 `--resume` 重跑均返回 `passed`，3 个持久文件通过复验。在另一独立本机库中，模拟 OD 写入失败，检查点保留前 12 张已提交表；解除测试约束后使用原快照续跑，23 表对账通过。正式快照的阿里云目标端对账及云端恢复仍待联测。

**2026-12-03 合入最新 B 后的验证。** 40 项 Python 测试全部通过。在独立的本机 PostgreSQL 18.7 测试库，取四天样本中的两天，OD 明细、版本 OD 汇总和版本高峰汇总都得到 18 人次。中断写入后使用同一快照续跑，23 表对账通过；再次续跑，OD 明细仍为 6 条。新生成的日期窗口会按窗口内的版本映射重算上述两张汇总表。B 的正式 RDS 报告记录的是合并前的迁移，线上两张汇总表与窗口内明细的一致性仍需单独核对。

## 项目目录

```text
D:\projects\5003\
├─ metroflow\           # 源代码、测试和文档
│  ├─ app.py
│  ├─ database.py
│  ├─ schema.sql
│  ├─ cloudflare\
│  ├─ data\             # 小型应用元数据
│  ├─ docs\             # 数据字典、API、测试和性能文档
│  ├─ static\           # 前端
│  ├─ tests\
│  └─ tools\            # 数据和性能工具
├─ runtime\
│  ├─ formal\           # 正式 SQLite 数据库和导入源文件
│  ├─ demo\             # 演示数据库
│  ├─ test-state\       # 测试数据库
│  ├─ screenshots\      # 页面验收截图
│  └─ archive\          # 重复文件归档
├─ datasets\
│  ├─ MetroFlow\        # 解压后的原始客流 CSV
│  └─ archives\         # 官方下载 ZIP
└─ documents\           # 作业和项目 Word 文档
```

正式数据库：

```text
D:\projects\5003\runtime\formal\metroflow.sqlite3
```

## 启动正式平台

```powershell
cd D:\projects\5003\metroflow
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
python app.py serve --no-demo --port 8765
```

浏览器打开：

```text
http://127.0.0.1:8765/
```

访客可以直接查看正式数据。管理员需要先执行：

```powershell
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
python app.py init-admin
```

命令会先询问管理员用户名，再设置至少 10 位密码。

## 完整 SQLite 源库数据

- 正式进出站：2017-05-01 至 2017-08-31，3,788,892 行，123 天。
- 正式 OD：2017-05-01 至 2017-08-31，267,318,222 行，123 天。
- 有向 OD 总客流：713,808,506。
- 302 个车站、349 条原始邻接、14 条历史线路、55 个换乘站。
- 默认早高峰 07:00 至 09:00，晚高峰 17:00 至 19:00。

12 月 1 日 B 的正式源端报告记录 23 张业务表及字段匹配，快照快速检查通过。

## 功能

- 客流总览：日趋势、10 分钟分布、工作日与非工作日对比。
- 车站排行：按进站与出站合计排序。
- OD 分析：热门有向站对、早晚高峰双向对比、方向差和净流向。
- OD 热力图：302×302 有向矩阵，支持悬停和车站高亮。
- 轨道线网：按线路筛选、查看所属线路和换乘站。
- 换乘路径：优先减少换乘次数，再减少乘坐站数。
- 版本溯源：查看批次、源文件、SHA-256 和版本日期映射。
- 导入维护：CSV、CSV.GZ、MetroFlow ZIP 校验、对账和发布。
- 多用户角色：管理员、数据操作员和发布审核员。

## 数据导入

原始数据不提交 GitHub：

```text
D:\projects\5003\datasets\MetroFlow\metroData_InOutFlow.csv
D:\projects\5003\datasets\MetroFlow\metroData_ODFlow_10.csv
D:\projects\5003\datasets\archives\MetroFlow.zip
```

命令行导入示例：

```powershell
python app.py import station "D:\projects\5003\datasets\MetroFlow\metroData_InOutFlow.csv"
python app.py import od "D:\projects\5003\datasets\MetroFlow\metroData_ODFlow_10.csv"
```

也可以上传官方 `MetroFlow.zip`。系统支持 `inFlow/outFlow`、`originStation/destinationStation` 和统一模板字段。

## 测试与性能

```powershell
cd D:\projects\5003\metroflow
python -B -m unittest discover -s tests -v
node --check static/app.js
node cloudflare/test.mjs
python -B tools/benchmark_queries.py --state "D:\projects\5003\runtime\formal" --version 1 --runs 3
```

正式数据完整范围查询中位耗时约 2.4 秒，早晚高峰接口约 1.3 秒，热力图接口约 0.6 秒。

## 文档

- `docs/MEMORY.md`：后续对话和接手成员的主记忆文档。
- `docs/DATA_DICTIONARY.md`：23 张表的字段、约束和关系。
- `docs/API.md`：全部查询和管理员接口。
- `docs/FORMAL_DATA_REGRESSION.md`：正式数据导入与完整性回归。
- `docs/PERFORMANCE.md`：索引、预聚合和查询性能。
- `docs/PEAK_ANALYSIS.md`：早晚高峰双向 OD。
- `docs/HEATMAP.md`：OD 热力图。
- `docs/LINE_TRANSFER.md`：历史线路和换乘路径。
- `docs/PROJECT_HANDOFF.md`：项目交接与后续任务。

## 数据来源

- [MetroFlow 作者仓库](https://github.com/Ariza-Sun/MetroFlow)
- [论文](https://doi.org/10.1038/s41597-025-05416-8)
- [修正版数据](https://doi.org/10.6084/m9.figshare.33436675)
