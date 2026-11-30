# MetroFlow 项目交接

状态核对日期为 2026-11-23。当前工作区为 `D:\projects\5003`，应用目录为 `D:\projects\5003\metroflow`，正式运行数据位于 `D:\projects\5003\runtime\formal`。本文件提供接续所需的状态和入口。

### 2026-11-28 数据与高峰分析进展

- 修正版完整 OD 已从 `metroData_ODFlow_10.csv` 导入独立正式库，覆盖 2017-05-01 至 08-31，共 267,318,222 行，总客流 713,808,506。
- 正式库当前位于 `D:\projects\5003\runtime\formal\metroflow.sqlite3`，包含 23 张表；数据库完整性、外键和导入对账均通过。
- 新增 `station_daily`、`release_od_pair`、`peak_daily` 和 `release_peak_flow` 派生汇总表。完整 123 天综合查询从约 17.8 秒降至约 2.3 至 2.8 秒。
- 新增 `/api/peak` 和 OD 页面的早晚高峰双向分析，默认早高峰 07:00 至 09:00、晚高峰 17:00 至 19:00，支持自定义时段、工作日和车站筛选。
- 新增 `/api/heatmap` 和 Canvas OD 热力图，支持早晚高峰切换、悬停查看和点击车站高亮。
- 新增 2017 年历史线路目录、线路筛选、站点所属线路和 `/api/route` 最少换乘路径。
- 新增多用户角色：管理员、数据操作员、发布审核员，以及用户创建、停用和重置密码接口。
- 自动化测试 14 项全部通过；详细结果见 `FORMAL_DATA_REGRESSION.md`、`PERFORMANCE.md`、`PEAK_ANALYSIS.md`、`HEATMAP.md` 和 `LINE_TRANSFER.md`。

### 2026-11-24 状态复核

- 只读核对实际 SQLite：16 张表、302 站、349 条邻接、123 天日历；`station_flow` 4,682,208 行、`od_flow` 7,989,254 行、`od_daily` 271,482 行，数据库 387.82 MiB，与下文记录一致。`PRAGMA quick_check` 返回 `ok`。
- 6 个批次均为 `ready` 且错误数为 0；版本 3 的真实进出站覆盖 2017-05-01 至 08-31，真实 OD 覆盖 2017-05-15 至 05-17。现存 `import_audit` 的源端/入库行数及合计一致；本次没有重新扫描原始 CSV。
- Python 3.14.6、Node v24.18.0 可用；Python 两个主模块语法检查、`node --check static/app.js` 和 `node cloudflare/test.mjs` 均通过。
- 核对时本机 8765 端口连接被拒绝，未查到 Python/cloudflared 进程。`runtime.json` 和 `deployment.json` 仍为 11 月 23 日记录，不能作为当前在线的证据。本次未启动服务、重建隧道、重新部署或验证公网可用性。
- 完整 OD CSV 仍在应用根目录（12,102,430,926 字节）；全日期核验和全量导入仍待完成。主应用仍使用 SQLite，未发现 Oracle 连接实现。工作目录仍未初始化 Git。
- 本轮任务为状态核对，未指定后续开发模块；原有待办继续保留。

## 用户目标与当前进度

项目主题为上海轨道交通客流与运营数据平台，核心要求包括关系数据库约束、数据导入和质量检查、版本发布、站点与 OD 分析、线网维护、权限与来源追溯。

目前已有可运行平台和 Cloudflare 固定公网网址。当前 SQLite 与 Python 后端运行在用户电脑上，Cloudflare 托管网页并通过隧道转发 API。用户曾要求停止进一步部署操作，确认网站已可打开。之后询问持续运行及 Oracle 云数据库迁移的后续工作，尚未开始 Oracle 迁移。

Oracle 方向的目标架构为 Cloudflare 网页入口、云服务器 Python 后端、Oracle 云数据库和持久化文件存储。新对话应根据用户指定的模块继续实现。

## 当前技术与文件

| 路径 | 内容 |
| --- | --- |
| `app.py` | Python 标准库 HTTP 服务、查询 SQL、管理员登录、线网维护及 CLI |
| `database.py` | SQLite 连接、官方元数据初始化、CSV/ZIP 解析、日期截取、质量检查、对账与发布事务 |
| `schema.sql` | 16 张表的定义，含主外键、联合主键、CHECK 和唯一约束 |
| `docs/database_er.mmd` | 当前表结构的 Mermaid ER 图，后续改表时更新 |
| `static/index.html` | 页面框架和筛选表单 |
| `static/app.js` | 六个页面、图表、地图、上传和版本管理 |
| `static/style.css` | 紫色主题、响应式布局 |
| `static/_headers` | Cloudflare 静态页面响应头与 CSP |
| `instance/metroflow.sqlite3` | 当前真实运行的 SQLite 数据库 |
| `instance/sources/` | 按 SHA-256 命名的原始导入文件 |
| `data/import_quality_report.json` | 2026-11-21 导入与验证记录 |
| `README.md` | 启动、导入、数据规则、Cloudflare 分享说明 |

Python 版本要求为 3.11 及以上。已使用的本机解释器为 `D:\Anaconda\python.exe`，版本 3.14.6。本地 Python 应用使用标准库。Cloudflare 发布工具另有 Node/npm 依赖。

当前代码主要集中在 `app.py` 和 `database.py`，后续团队分工尚未对应为独立 Python 模块。

## 数据来源和真实覆盖

官方来源如下。

- [MetroFlow 作者仓库](https://github.com/Ariza-Sun/MetroFlow)
- [论文及字段说明](https://doi.org/10.1038/s41597-025-05416-8)
- [Figshare 修正版](https://doi.org/10.6084/m9.figshare.33436675)
- [修正版 ZIP 备用官方下载入口](https://ndownloader.figshare.com/files/68207551)

官方采样期为 2017-05-01 至 2017-08-31，302 个站点，10 分钟粒度，每天 06:00 至 23:00 共 102 个时段。

| 批次 ID | 数据 | 覆盖 | 行数 |
| --- | --- | --- | --- |
| 1 | 模拟进出站 | 2017-05-01 至 2017-05-14 | 431,256 |
| 2 | 模拟 OD | 2017-05-01 至 2017-05-14 | 498,372 |
| 3 | 真实进出站单日验证 | 2017-05-15 | 30,804 |
| 4 | 真实进出站两周验证 | 2017-05-15 至 2017-05-28 | 431,256 |
| 5 | 真实进出站完整采样期 | 2017-05-01 至 2017-08-31 | 3,788,892 |
| 6 | 修正版真实 OD | 2017-05-15 至 2017-05-17 | 7,490,882 |

发布版本 1 为模拟数据。版本 2 包含完整采样期真实进出站。最新版本 3 继承版本 2，并加入真实 OD 三天。各版本的进出站和 OD 覆盖期分别展示。

2026-11-23 数据库核对结果如下。

- 302 个车站、349 条无向邻接连接、123 天官方工作日日历。
- `station_flow` 共 4,682,208 行，包含模拟和单日、两周、完整采样期批次。
- `od_flow` 共 7,989,254 行，包含模拟与真实批次。
- `od_daily` 共 271,482 行。
- 数据库约 387.8 MiB。表内所有批次行数包含重叠日期，当前版本查询通过分区映射选择相应批次。

真实进出站的源文件与入库客流合计均为 1,457,737,218 人次，真实三天 OD 合计均为 21,052,714 人次。源文件与入库行数也已对账。

最初下载完整 ZIP 时连接中断。进出站 CSV 已核对 ZIP 成员 CRC32，三天 OD 从已收到的数据流截取完整日期，完整 OD 成员 CRC 当时尚未校验。详情见质量报告。

用户后来在应用根目录放入了完整的 `metroData_ODFlow_10.csv`，约 12.1 GB，以及 `metroData_InOutFlow.csv`、`stationInfo.csv` 和 `MetaData/`。完整 OD CSV 的全部日期校验和全量入库仍待处理。已导入的三天 OD 子集保存在 `data/metroData_ODFlow_20170515_20170517.csv`。

原始实际字段包含 `inFlow/outFlow`、`originStation/destinationStation`，导入器也兼容论文表头 `IF/OF`、`O-Station/D-Station` 和平台统一模板。

论文标记的严重缺数日为 2017-05-04、05-08、05-09、06-16、06-27、06-28，页面支持排除。工作日分类使用官方日历。

## 数据模型与版本规则

当前 16 张表如下。

| 表 | 用途 |
| --- | --- |
| `station`、`edge`、`alias` | 车站、无向邻接、来源编码匹配 |
| `calendar` | 日期与工作日标记 |
| `batch`、`batch_day` | 导入文件、来源、SHA-256、审核结果和日期分区 |
| `import_scope`、`import_audit` | 请求导入日期范围与行数、客流合计对账 |
| `station_flow`、`od_flow` | 10 分钟明细 |
| `od_daily` | 整日 OD 查询使用的预聚合 |
| `release`、`release_day` | 版本和版本日期分区映射 |
| `settings`、`session` | 单一管理员密码哈希、会话 |
| `network_log` | 线网维护记录 |

版本按数据环境、类型和自然日维护。发布继承上一同环境版本，同类型同日期的新批次替换该日整天数据。多个新批次存在同类型日期重叠时，发布事务回滚。已发布旧版本可继续查询。

审核发现异常时整批回滚事实记录，保留异常总数及前 100 条示例。相同文件和相同导入日期范围可复用已通过批次。调整导入范围会创建新批次。

站名和拓扑目前展示当前目录，历史客流按发布版本隔离。线路、线路车站、独立时间段、历史有效期、换乘、用户角色和分析任务等表仍待实现。

## 已有功能与待完善范围

已有六个页面分别为客流总览、车站排行、OD 分析、轨道线网、版本与溯源、导入与维护。

已有日期、时段、车站、工作日类型和版本筛选，进出站趋势、日均对比、热门有向 OD，CSV/CSV.GZ/MetroFlow ZIP 上传、审核、对账和发布，以及站点、邻接、编码别名、日历维护。

地图叠加 OpenStreetMap 在线底图，支持缩放、拖动、站名按比例显示、点击选站和下拉定位。站名沿用数据集英文名称。

当前权限为访客与单一管理员。密码使用哈希保存，管理员可通过 `init-admin` 交互命令设置。用户此前已设置过密码，本文件保留设置方式，凭据由用户管理。终端输入密码时字符隐藏。

待完成的课程范围包括历史线网有效期、保存与重跑分析任务、版本停用、迁移脚本、总结与答辩材料。早晚高峰双向 OD、热力图、线路筛选、换乘路径和多用户角色已完成。

第三方研究仓库有 `station_lines_2017.csv`，但抽查发现港城路被标为 6 和 10 号线，10 号线关系属于 2020 年。历史线路数据需要逐项核对时间和站点 ID。

## 运行与验证

在 PowerShell 中运行。

```powershell
cd D:\projects\5003\metroflow
python app.py serve
# 首次设置或重置管理员密码
python app.py init-admin
# 按日期导入
python app.py import station "实际文件.csv" --start 2017-05-15 --end 2017-05-28
python app.py import od "实际文件.csv" --start 2017-05-15 --end 2017-05-17
# 批次 ID 按实际结果填写
python app.py publish "版本名称" 批次ID
```

本机入口为 `http://127.0.0.1:8765/`。PyCharm 使用脚本 `app.py`、参数 `serve`、工作目录 `D:\projects\5003\metroflow`。正式运行设置 `METROFLOW_STATE=D:\projects\5003\runtime\formal`。

已有核验覆盖官方数据行数和客流对账、原始字段、ZIP 导入、日期截取、重复导入、异常回滚、权限、版本隔离、站点和 OD 查询，以及六个前端页面的渲染逻辑。大部分测试通过临时脚本执行，仓库内持续保留的自动测试是 Cloudflare 代理测试。

相关常用检查如下。

```powershell
python -m py_compile app.py database.py
node --check static/app.js
cd cloudflare
npm test
```

## Cloudflare 发布状态

固定网址为 [MetroFlow](https://metroflow-shanghai.huqi523.workers.dev)。

Cloudflare Workers 服务名为 `metroflow-shanghai`。页面作为静态资源发布，`/api/*` 由 `cloudflare/proxy.mjs` 通过 Quick Tunnel 转发到本机 Python。当前架构要求用户电脑开机、联网、Python 服务和 cloudflared 运行。

| 文件 | 用途 |
| --- | --- |
| `cloudflare/cloudflare.config.ts` | Worker 名称、账号、静态资源和隧道来源绑定 |
| `cloudflare/proxy.mjs` | API 转发、来源检查、Secure Cookie、离线提示 |
| `cloudflare/build.mjs` | 使用官方 Build Output 工具生成预构建输出 |
| `cloudflare/share.ps1` | 启动分享并重新发布接口来源 |
| `cloudflare/start-sharing.ps1` | 复用或启动本机服务，后台启动 cloudflared |
| `cloudflare/stop-sharing.ps1` | 停止自己记录的隧道进程 |
| `cloudflare/runtime.json` | 当前隧道 URL、PID 和启动时间，运行时生成 |
| `cloudflare/deployment.json` | 最近线上发布和验证结果 |
| `cloudflare/logs/` | 隧道和自动启动后端的日志 |

启动分享与停止分享分别运行以下命令。

```powershell
powershell -ExecutionPolicy Bypass -File D:\projects\5003\metroflow\cloudflare\share.ps1
powershell -ExecutionPolicy Bypass -File D:\projects\5003\metroflow\cloudflare\stop-sharing.ps1
```

Quick Tunnel 重启会变更来源地址，`share.ps1` 会重新发布 Worker 的来源绑定。Cloudflare CLI 已安装在 `cloudflare/node_modules`，命令为 `node node_modules/cf/bin/cf`。发布脚本使用 `cf deploy --prebuilt --mode production`。

CLI 的 OAuth 登录由 cf 自己维护。此前 Cloudflare MCP 更新授权后曾提示需要重新认证，使用时以当前工具状态为准。Cloudflare skills 已安装在 `C:\Users\HW\.agents\skills`。

2026-11-23 已验证固定网址的首页、302 站点、真实客流、20 个热门 OD、管理员登录和退出。默认 Python urllib/curl 请求可能遇到 Cloudflare 1010 浏览器完整性检查，使用浏览器请求头后验证成功。Codex 内置打开浏览器工具曾返回 Invalid app tool request，完成验证依赖公网 HTTP 请求。

此前尝试 D1 整包导入遇到 D1_RESET_DO，随后用户选择本地数据库加 Cloudflare 分享。D1 名称为 `metroflow-shanghai`，ID 为 `6b26b23a-626b-4806-bab6-ae191f6b7210`，最后检查大小约 12 KB。当前发布通过本机数据库查询。旧的 D1 迁移脚本及导出构建文件已清理，今后使用 D1 前先重新核对其状态。

## Oracle 持续运行方向

用户最近讨论的下一阶段为 Oracle 云数据库和持续运行的网站。需要推进以下工作。

1. 创建 Oracle 自治数据库与项目专用用户，验证 TLS/Wallet 和 Python 连接池。
2. 制作 Oracle 建表、索引和迁移脚本，转换现有 16 张表的数据类型、自增主键和约束。
3. 替换 SQLite 专用的 `PRAGMA`、`BEGIN IMMEDIATE`、`ON CONFLICT`、`LIMIT`、`lastrowid` 和参数绑定，验证事务与异常处理。
4. 按单日、两周、现有完整范围迁移并做行数及客流总量对账。
5. 将 Python 后端部署到云服务器，配置进程守护、自动重启、健康检查和日志。
6. 为上传原件和报告配置持久化云磁盘或对象存储。
7. 更新 Cloudflare 的来源限制与绑定，使接口连接云端稳定入口，并验证电脑关机后的访问。
8. 完成备份恢复、登录保护、上传限制、并发和查询性能检查。

免费额度和可用性需要在实施时重新核对。此前查到 Oracle 免费自治数据库每库 20 GB、最多 30 个并发会话，闲置 7 天会停止，长期停止可能回收。OCI 免费计算实例有容量和闲置回收限制。Cloudflare D1 免费额度此前为单库 500 MB、每日读取 500 万行和写入 10 万行。网站尚未配置 Oracle 连接。

## 六人固定分工

| 成员 | 持续职责 |
| --- | --- |
| A | 数据库结构、约束、版本、历史线网、索引和数据库文档 |
| B | 清洗、上传校验、批量导入、数据正确性和事务测试 |
| C | 站点客流、线路和趋势查询、统一接口、分析任务 |
| D | OD、双向高峰、统计接口、查询优化和性能测试 |
| E | 系统框架、登录权限、公共组件和联调 |
| F | 图表、管理员页面、部署、文档和演示材料 |

计划为三阶段，依次推进固定数据查询系统、管理员维护与版本管理、历史线网和分析任务及测试交付。当前实现已覆盖前两阶段的部分功能，验收应逐项核对待办。

## 新对话接续方法

新对话可直接引用本文件并指定一个任务，例如 Oracle 建表脚本、Python 连接改造、数据迁移、部署或测试。先核对代码与数据库状态，再执行该任务。完成后补充结果、验证方式和下一步。

多个对话同时工作时，优先分配不同文件。数据库结构与迁移脚本由一个对话统一维护，共享的 `app.py`、`database.py` 和全局前端文件需要协调修改。当前工作区此前检查时尚未初始化为 Git 仓库，使用分支或 worktree 前先确认现状。
