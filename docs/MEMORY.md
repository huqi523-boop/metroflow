# MetroFlow 项目记忆

## 0. 2026-12-03 当前权威状态

本节优先于下方 2026-11-28 的历史应用记录。后续对话先核对本节，再读取实际文件。

### 代码与 Git

- 主工作区：`D:\projects\5003\metroflow-team`
- 本地 B 分支：`mky`
- GitHub 分支已改名为 `A` 和 `B`
- B 当前上游：`origin/B`
- B 已上传提交：`f3812b9 Complete PostgreSQL data migration and file persistence`
- A 工作区：`D:\projects\5003\runtime\temp\oracle-a23-worktree`
- A 分支：本地 `wm`，远端 `origin/A`
- A 已上传提交：`eb6ef99 Record PostgreSQL RDS validation results`
- A 和 B 必须独立提交，不得把 A DDL 复制到 B 分支

### PostgreSQL 数据库

- 平台：阿里云 RDS PostgreSQL
- 实例规格：2 核 4GB
- 存储：50GB
- 数据库：`metroflow`
- Schema：`public`
- 用户：`metroflow_app`
- 23 张表和全部约束、索引已经创建
- DMS 当前默认 Schema 曾显示为 `information_schema`
- 查询前应执行 `SET search_path TO public;`
- 业务表位于 `metroflow.public`，不在 `information_schema`

### 一天小样本

- 日期：`2017-05-04`
- 本地样本：`D:\projects\5003\runtime\samples\metroflow-sample-2017-05-04.sqlite3`
- 样本大小：7,401,472 字节
- 样本 SHA-256：`a25453001fc1b3c92712fb194ca127852d31c85710778d2fb3498461e9f7e429`
- 外键检查：`ok`
- 快速检查：`ok`
- OD 明细：8,707 行
- 进出站明细：30,804 行
- 真实 PostgreSQL 小样本迁移报告：`status=passed`
- 23 表对账和 8 张日期表对账全部通过
- 小样本迁移报告：`D:\projects\5003\runtime\exports\migration-sample-target\migration-20261201T145050Z.json`
- 用户随后明确要求删除小样本；数据库中是否已执行清空，对话中没有最终确认结果

### 最新 76 天窗口

- B 的正式目标已确定为最新 76 天，不要求剩余 47 天
- 日期范围：`2017-06-17` 至 `2017-08-31`
- 快照路径：`D:\projects\5003\runtime\samples\metroflow-sample-latest76-2017-06-17-to-2017-08-31.sqlite3`
- 快照大小：5,924,245,504 字节
- 快照 SHA-256：`ee571af97ab929fc746218021370153c9e2a24499741bf83d57d405345ecc895`
- 快照快速检查：`ok`
- 快照外键检查：`ok`
- B dry-run：`source_snapshot_validated`
- 23 表字段契约通过
- 8 张日期表各覆盖 76 天
- `od_flow`：167,655,691 行
- `station_flow`：2,341,104 行
- `od_daily`：6,535,331 行
- `peak_daily`：10,737,201 行
- `batch_day`：152 行
- `release_day`：152 行
- PostgreSQL 目标迁移最终状态：`passed`
- 23/23 表计数对账通过
- 655/655 个逐日对账项通过
- 数据库 `metroflow.public`，PostgreSQL 18.6
- `od_flow` 最终 167,655,691 行
- 最后主键：`(2, 2017-08-31, 1370, 2057, 2020)`
- 最终报告：`D:\projects\5003\runtime\exports\migration-latest76-target\migration-20261202T183916Z.json`
- 迁移入口：`postgres/B/run_latest76.ps1`
- 该脚本要求输入 `RESET`，会先清空 23 表再导入
- 续跑入口：`postgres/B/resume_latest76.ps1`

### 正式数据与容量

- 正式 SQLite：`D:\projects\5003\runtime\formal\metroflow.sqlite3`
- 正式数据覆盖：2017-05-01 至 2017-08-31，共 123 个业务日期
- `batch_day` 有 246 行，因为每天包含 station 和 od 两个批次
- 完整 OD 明细：267,318,222 行
- 完整进出站明细：3,788,892 行
- 小样本 `od_flow total_size`：1856 kB
- 按样本每行占用推算，完整 `od_flow` 约 54.3GiB，即约 58.3GB
- 50GB 实例不足以安全迁移完整 123 天
- 最新 76 天 `od_flow` 预计约 34.1GiB，50GB 实例仍接近上限
- 全量建议至少 100GB 存储，最好 120GB 以上
- 2 核 4GB 处理完整 OD 数据性能不足

### 持久文件

- 持久根目录：`D:\projects\5003\runtime\durable`
- Manifest：`D:\projects\5003\runtime\durable\manifests\files.json`
- 持久对象：5
- 源文件：2
- 报告：3
- 总大小：12,320,243,735 字节
- 重启后 SHA-256 验证：`status=ok`，`checked_files=5`，`errors=[]`

### 当前 B 能力

- SQLite 备份 API 一致性快照
- 23 表父表到子表迁移
- 按表单次提交和检查点
- 中断后 `ON CONFLICT` 恢复
- 8 张日期表逐日对账
- 6 个 PostgreSQL identity 序列同步
- 内容寻址文件持久化
- 日期窗口样本生成
- 可选 `--reset-target` 清空目标后迁移

### 当前验证

- B PostgreSQL 契约测试：7/7 通过
- 完整项目回归：21/21 通过
- 最新 76 天 dry-run：通过
- 最新 76 天真实 PostgreSQL 迁移：通过
- 完整文件 SHA-256 验证：通过
- A 报告视觉与可达性验证：通过
- B 报告视觉与可达性验证：通过

### 当前下一步

1. 更新 B 最终 DOCX/PDF 报告，移除“目标写入待凭据”的旧状态。
2. 重新运行并记录最终测试和可达性检查。
3. 提交本地 B 代码与验证更新。
4. 将 B 分支单独推送到 GitHub。
5. 向 C/D 交接 `metroflow.public` 的 76 天数据范围和最终迁移报告。

### 安全边界

- 不把 PostgreSQL 密码、DSN、Wallet 或私钥写入仓库。
- 不把 `runtime`、SQLite、原始 12.3GB 文件或上传数据提交 GitHub。
- 不把 A DDL 复制进 B 分支。
- 未获得真实目标对账结果前，不得把 B 状态写成 `passed`。

最后更新：2026-11-28

本文件是后续对话和接手成员的首选上下文。开始新任务前，应先阅读本文件、`README.md` 和 `PROJECT_HANDOFF.md`，再核对实际文件与数据库。

## 1. 项目目标

MetroFlow 是 DSC5003 课程项目，主题为上海轨道交通历史客流与运营数据平台。核心要求包括：

- 关系数据库模式、主外键、唯一约束和数据检查。
- 客流数据导入、质量审核、对账和失败回滚。
- 不可变数据版本、批次来源和 SHA-256 追溯。
- 车站、工作日、OD、高峰、线路和换乘分析。
- 查询索引、预聚合、性能报告和权限控制。

数据是 2017 年 5 月 1 日至 8 月 31 日的历史静态数据，不是实时数据源。

## 2. 当前目录

工作区：

```text
D:\projects\5003
```

```text
D:\projects\5003\
├─ metroflow\       源码仓库内容
├─ runtime\
│  ├─ formal\       正式数据库和导入源文件
│  ├─ demo\         演示数据库
│  ├─ test-state\   自动化测试数据库
│  ├─ screenshots\  验收截图
│  ├─ temp\         临时文件
│  ├─ exports\      最终导出物
│  ├─ backups\      备份
│  └─ archive\      重复文件归档
├─ datasets\
│  ├─ MetroFlow\    解压后的原始 CSV
│  └─ archives\     MetroFlow.zip
└─ documents\       作业和项目 Word 文档
```

仓库源码：

```text
D:\projects\5003\metroflow
```

正式数据库：

```text
D:\projects\5003\runtime\formal\metroflow.sqlite3
```

原始文件：

```text
D:\projects\5003\datasets\MetroFlow\metroData_InOutFlow.csv
D:\projects\5003\datasets\MetroFlow\metroData_ODFlow_10.csv
D:\projects\5003\datasets\archives\MetroFlow.zip
```

## 3. 启动

```powershell
cd D:\projects\5003\metroflow
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
python app.py serve --no-demo --port 8765
```

浏览器打开：

```text
http://127.0.0.1:8765/
```

首次设置或重置管理员：

```powershell
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
python app.py init-admin
```

当前正式库没有预设用户或密码。不要猜测或写入新密码，除非用户明确要求并亲自提供凭据。

## 4. 技术栈

- Python 3.14.10。
- Python 标准库 HTTP 服务。
- SQLite，WAL 模式。
- 原生 HTML、CSS、JavaScript。
- Cloudflare Workers 页面和本机隧道转发。
- 无 Python 第三方依赖。

主要源码：

- `app.py`：HTTP 服务、查询、认证、角色权限、高峰、热力图、线路和换乘接口。
- `database.py`：数据库连接、初始化、导入、校验、汇总、发布和迁移。
- `schema.sql`：23 张表定义。
- `static/`：六个页面。
- `tests/test_integration.py`：14 项集成测试。
- `tools/benchmark_queries.py`：性能基准。
- `tools/build_line_catalog.py`：历史线路目录生成。

## 5. 正式数据

| 数据 | 数量 |
| --- | ---: |
| 覆盖日期 | 2017-05-01 至 2017-08-31 |
| 车站 | 302 |
| 原始无向邻接 | 349 |
| 历史线路 | 14 |
| 车站—线路关系 | 373 |
| 换乘站 | 55 |
| 进出站明细 | 3,788,892 行 |
| OD 明细 | 267,318,222 行 |
| 进出站总量 | 1,457,737,218 |
| OD 总客流 | 713,808,506 |
| `station_daily` | 37,146 行 |
| `od_daily` | 10,355,090 行 |
| `peak_daily` | 16,989,535 行 |
| `release_od_pair` | 90,901 行 |
| `release_peak_flow` | 181,679 行 |

正式数据源：

- Figshare 修正版 DOI：`10.6084/m9.figshare.33436675`
- ZIP MD5：`15e889b9738e5afdb03e34640eaf0694`
- 进出站 CSV SHA-256：`e4ebf0cd4ac0a1e3716916df52efc6764946279f58c14e8d0b115383a614e534`
- OD CSV SHA-256：`187bc43f681bd9ab36cc0e94676a6947077de7d8228fb6d710bd72afd02f55ed`

正式库已完成导入对账、`PRAGMA quick_check`、全量外键检查和汇总总量核对。

## 6. 数据库设计

23 张表：

- 线网：`station`、`metro_line`、`station_line`、`edge`、`alias`、`calendar`。
- 导入：`batch`、`batch_day`、`import_scope`、`import_audit`、`network_log`。
- 明细：`station_flow`、`od_flow`。
- 导入级汇总：`station_daily`、`od_daily`、`peak_daily`。
- 版本：`release`、`release_day`、`release_od_pair`、`release_peak_flow`。
- 安全：`settings`、`app_user`、`session`。

完整字段和约束见：

```text
D:\projects\5003\metroflow\docs\DATA_DICTIONARY.md
```

## 7. 已完成功能

- 客流总览：日趋势、10 分钟分布、工作日与非工作日对比。
- 车站排行。
- 热门有向 OD。
- 早晚高峰双向 OD：默认 07:00–09:00、17:00–19:00。
- 双向合计、方向差、净流入和净流出。
- 302×302 OD Canvas 热力图，支持悬停和点击高亮。
- 线路筛选。
- 站点所属线路和 55 个换乘站。
- 最少换乘路径：先最小化换乘次数，再最小化站数。
- 版本与源文件追溯。
- CSV、CSV.GZ 和 MetroFlow ZIP 导入。
- 质量检查、整批回滚、重复导入复用和对账。
- 版本继承、日期分区替换和重叠发布回滚。
- 管理员、数据操作员、发布审核员三种角色。

## 8. 权限

| 能力 | 管理员 | 数据操作员 | 发布审核员 |
| --- | --- | --- | --- |
| 导入 | 是 | 是 | 否 |
| 发布 | 是 | 否 | 是 |
| 线网维护 | 是 | 是 | 否 |
| 用户管理 | 是 | 否 | 否 |

密码使用 PBKDF2-SHA256，600,000 次迭代。Cookie 为 HttpOnly、SameSite=Strict，有效期 8 小时。数据库只保存令牌哈希。

## 9. 性能

正式数据基准：

- 单日综合查询中位数约 0.06 秒。
- 7 天综合查询中位数约 0.45 秒。
- 完整 123 天综合查询中位数约 2.4 秒。
- 单日高峰分析中位数约 0.8 秒。
- 7 天高峰分析中位数约 1.8 秒。
- 完整 123 天高峰分析中位数约 1.3 秒。
- 完整范围热力图生成中位数约 0.6 秒。

详细记录：

```text
D:\projects\5003\metroflow\docs\PERFORMANCE.md
D:\projects\5003\metroflow\docs\PEAK_ANALYSIS.md
D:\projects\5003\metroflow\docs\HEATMAP.md
```

## 10. 测试

```powershell
cd D:\projects\5003\metroflow
python -B -m unittest discover -s tests -v
node --check static/app.js
node cloudflare/test.mjs
```

最近结果：14 项自动化测试全部通过，前端语法和 Cloudflare 代理测试通过。

性能：

```powershell
python -B tools/benchmark_queries.py --state "D:\projects\5003\runtime\formal" --version 1 --runs 3
```

## 11. 历史线路数据

MetroFlow 原数据没有线路编号。线路信息来自：

```text
https://github.com/jeevanyue/SHMetro
```

`tools/build_line_catalog.py` 按经纬度将 2016 年历史线路记录匹配到 302 个 MetroFlow 车站。派生文件：

```text
D:\projects\5003\metroflow\data\station_lines_2017.csv
```

匹配覆盖全部 302 个车站。若更新线路数据，必须重新检查：

- 14 条线路是否仍覆盖全部车站。
- 55 个换乘站是否合理。
- 线路站序是否唯一。
- `from/to` 路径测试是否仍通过。

## 12. Git 与 GitHub

- GitHub 地址：`https://github.com/huqi523-boop/metroflow`
- 本地源码最初通过 ZIP 下载，没有 `.git` 元数据。
- 当前环境没有安装 Git。
- 用户明确要求暂停上传 GitHub。
- 尚未执行提交、推送或远端修改。

GitHub 不应包含：

- `runtime/`
- `datasets/`
- `documents/`
- SQLite、WAL、SHM。
- 原始 12.3 GB CSV。
- 1.13 GB 官方 ZIP。
- PostgreSQL/Oracle 凭据、密码、令牌或私钥。

## 13. 文件放置规则

- 源码和项目文档：`metroflow`。
- 临时文件：`runtime\temp`。
- 最终导出物：`runtime\exports`。
- 备份：`runtime\backups`。
- 页面截图：`runtime\screenshots`。
- 原始数据：`datasets`。
- 作业和参考资料：`documents`。

不要在工作区根目录堆放中间文件。

## 14. 重要风险

- 正式库和原始文件体积很大，复制前先检查磁盘空间。
- 导入 OD 全量数据耗时较长，可能产生巨大 WAL 和数据库增长。
- 启动或迁移期间不要让另一个服务同时写入同一数据库。
- 发布同类型同日期重叠批次会回滚。
- 已有日期的部分数据发布会替换当天整个分区；应导入完整日批次。
- 线路数据是外部历史数据派生结果，修改后必须重新验证。
- 当前不是实时系统，不接入实时客流。
- 当前仍使用单一 SQLite 数据库，不具备云端持续运行能力。

## 15. 已知待办

- 历史线网有效期，目前使用固定的 2017 年线路目录。
- 保存和重跑分析任务。
- 版本停用功能。
- Oracle 或其他云数据库迁移。
- 云端持续部署、备份恢复和并发验证。
- 最终课程验收矩阵、数据字典导出、演示材料和答辩材料。

## 16. 首选参考文件

```text
D:\projects\5003\README.md
D:\projects\5003\metroflow\README.md
D:\projects\5003\metroflow\docs\PROJECT_HANDOFF.md
D:\projects\5003\metroflow\docs\DATA_DICTIONARY.md
D:\projects\5003\metroflow\docs\API.md
D:\projects\5003\metroflow\docs\FORMAL_DATA_REGRESSION.md
D:\projects\5003\metroflow\docs\PERFORMANCE.md
D:\projects\5003\metroflow\docs\PEAK_ANALYSIS.md
D:\projects\5003\metroflow\docs\HEATMAP.md
D:\projects\5003\metroflow\docs\LINE_TRANSFER.md
```
