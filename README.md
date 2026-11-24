# MetroFlow 上海轨道交通客流与运营数据平台

基于 Python 标准库、SQLite 和浏览器原生 JavaScript 的本地数据库应用。包含客流看板、站点排行、OD 分析、线网地图、版本追溯及管理员工作台。

## 启动

在 PowerShell 中运行。需要 Python 3.11 或更新版本，无第三方依赖。

```powershell
cd D:\DSC5003\metroflow
python app.py init-admin
python app.py serve
```

打开 [本地平台](http://127.0.0.1:8765/)。访客可以查询发布版本。管理员使用第一条 Python 命令设置的密码登录并管理数据。省略密码设置即可先以访客身份演示。服务仅监听本机地址。若端口已占用，使用 `python app.py serve --port 8766`。如需从空客流库启动，设置独立的 `METROFLOW_STATE` 目录并运行 `python app.py serve --no-demo`。

## 通过 Cloudflare 分享

固定访问地址为 [MetroFlow 上海地铁客流平台](https://metroflow-shanghai.huqi523.workers.dev)。

Cloudflare Workers 托管页面，并将 API 请求通过 Cloudflare Tunnel 转发到本机的 Python 服务。SQLite 数据库和原始文件保存在本机。老师和同学通过发布的 HTTPS 网址访问，演示期间电脑需要保持开机、联网并保持隧道运行。

在这台已完成 Cloudflare CLI 登录和客户端安装的电脑上，运行以下命令启动隧道并更新固定网址的接口入口。已有 PyCharm 服务会被复用，尚未启动服务时脚本会自动启动。

```powershell
powershell -ExecutionPolicy Bypass -File D:\DSC5003\metroflow\cloudflare\share.ps1
```

停止公网数据访问可运行以下命令。

```powershell
powershell -ExecutionPolicy Bypass -File D:\DSC5003\metroflow\cloudflare\stop-sharing.ps1
```

隧道重新启动后临时来源地址会变化，`share.ps1` 会重新发布接口配置，固定的 Workers 网址继续使用。运行日志位于 `cloudflare/logs/`。Cloudflare 提供页面托管和转发，数据查询仍由本机完成。

## 数据及导入

2026-11-21 已导入并发布正式数据。进出站覆盖 2017-05-01 至 2017-08-31，3,788,892 行。修正版 OD 覆盖 2017-05-15 至 2017-05-17，7,490,882 行。另保留了进出站单日和两周的审核批次。来源、SHA-256、行数和客流合计对账见 `data/import_quality_report.json`。

进出站 CSV 已核对 ZIP 成员 CRC32。完整 ZIP 下载中断，OD 从已收到的修正版数据流中截取完整的 5 月 15—17 日，未完成完整 OD 成员的 CRC 检查。两份 CSV 保存在 `data/`，原件另按 SHA-256 保存在 `instance/sources/`。版本页分别显示进出站和 OD 覆盖期。

- 初次启动写入官方仓库中的 302 个车站、邻接关系和 123 天工作日日历。默认创建明确标注的 14 天模拟客流版本，方便立即查看全流程界面。正式版本与模拟版本独立。
- 正式进出站和 OD 文件在 [Figshare 修正版](https://doi.org/10.6084/m9.figshare.33436675)。[备用官方下载入口](https://ndownloader.figshare.com/files/68207551) 提供 MetroFlow.zip。GitHub 提供处理代码及元数据。
- 界面中进入 **导入与维护 → 上传与质量检查**，选择进出站或 OD 类型、开始和结束日期。可以直接上传 MetroFlow.zip，程序按原始表头寻找对应 CSV。也可单独上传 CSV、CSV.GZ。默认导入 2017-05-15 至 2017-05-28，可改成其他日期。
- 原始下载包的实际表头使用 `inFlow/outFlow` 和 `originStation/destinationStation`，导入器同时兼容论文表格里的 `IF/OF` 和 `O-Station/D-Station`。
- 审核通过后记录导入范围内源文件与数据库的行数、客流合计及差值。重复导入相同文件及日期范围会返回已有批次，日期范围不同会创建新批次。
- 系统校验表头、日期、日历覆盖、10 分钟时段、站点匹配、非负整数客流及复合键重复。遇到异常时整批拒绝并记录总数及前 100 个示例。缺失站点编码可先添加别名，或修正文件，再重新上传。
- 勾选审核通过的进出站和 OD 批次，命名并发布。正式版本继承上一正式版本。同类型、同日期的新批次替换该日整天，因此补录时请为受影响日期提供完整当日记录。选中的批次之间如有同类型日期重叠，整个发布事务回滚。
- 论文标记了 2017-05-04、05-08、05-09、06-16、06-27、06-28 六个缺数日。筛选栏可排除这些日期。工作日与非工作日的日均以该类有数据的日期数为分母。

完整 OD 文件较大，建议用命令行导入。命令和网页使用同一套校验和发布逻辑。命令行管理依赖操作系统对项目和数据库目录的访问权限。为原始文件、数据库、WAL 及临时聚合预留足够磁盘空间。

```powershell
python app.py import station "D:\下载\实际进出站文件.csv"
python app.py import od "D:\下载\实际修正版OD文件.csv"
python app.py import station "D:\下载\MetroFlow.zip" --start 2017-05-15 --end 2017-05-28
python app.py import od "D:\下载\MetroFlow.zip" --start 2017-05-15 --end 2017-05-28
# 用上述两条命令返回的批次 ID 替换下面的 3、4。
python app.py publish "MetroFlow Corrected v1" 3 4
```

标准模板字段如下，日期接受 YYYY-MM-DD 或 YYYYMMDD，时间接受 HH:MM 或 HHMMSS。原始数据若有结束时刻会校验其与开始时刻相差 10 分钟。平台分析总客流，原件中其他字段随原件保留。

| 类型 | 统一模板表头 | 兼容的论文原始字段 |
| --- | --- | --- |
| 进出站 | date,start_time,station_id,entries,exits | Date,StartTime,Station,IF,OF |
| OD | date,start_time,origin_id,destination_id,trips | Date,StartTime,O-Station,D-Station,Flow |

## 数据库设计

| 表 | 用途 |
| --- | --- |
| `station`、`edge`、`alias`、`network_log` | 车站、无向邻接、编码映射、维护记录 |
| `calendar` | 日期及工作日类型。已发布日期的分类固定 |
| `batch`、`batch_day` | 源文件名、来源、SHA-256、审核状态和日期覆盖 |
| `station_flow`、`od_flow` | 10 分钟进出站和有向 OD 客流 |
| `od_daily` | 导入时生成的日粒度 OD 聚合，用于整日范围的热门站对查询 |
| `release`、`release_day` | 发布记录及按数据类型、日期映射到批次的版本快照 |
| `settings`、`session` | 管理员密码哈希与会话 |

查询使用版本分区主键定位批次，再用客流事实表以批次、日期和时段开头的复合主键限定范围。查询以一致读事务执行。写操作使用 SQLite 事务和 WAL，批次预检查失败回滚事实行，发布成功后才向查询端暴露新版。站名和拓扑显示当前目录，历史版本保留原客流与批次来源。

原始文件以 SHA-256 命名保存在 `instance/sources/`，数据库位于 `instance/metroflow.sqlite3`。历史版本的批次 ID 和 SHA-256 可在 **版本与溯源** 查询。

## 参考资料

- Sun, P., et al. (2025). *Human mobility datasets in the complex metro system of Shanghai*. Scientific Data, 12, 1061. [论文](https://doi.org/10.1038/s41597-025-05416-8)
- Ariza-Sun. *MetroFlow*. [代码与元数据](https://github.com/Ariza-Sun/MetroFlow)
- Sun, P., et al. (2026). *Human mobility datasets in the complex metro system of Shanghai: Corrected version*. [修正版数据](https://doi.org/10.6084/m9.figshare.33436675)
