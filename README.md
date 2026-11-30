# MetroFlow 上海轨道交通客流与运营数据平台

基于 Python 标准库、SQLite 和浏览器原生 JavaScript 的数据库应用。支持客流总览、车站排行、早晚高峰双向 OD、OD 热力图、线路筛选、换乘路径、版本追溯和管理员导入维护。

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

## 当前数据

- 正式进出站：2017-05-01 至 2017-08-31，3,788,892 行，123 天。
- 正式 OD：2017-05-01 至 2017-08-31，267,318,222 行，123 天。
- 有向 OD 总客流：713,808,506。
- 302 个车站、349 条原始邻接、14 条历史线路、55 个换乘站。
- 默认早高峰 07:00 至 09:00，晚高峰 17:00 至 19:00。

正式库包含 22 张表，并通过 SQLite 完整性和外键检查。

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
