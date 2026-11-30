# MetroFlow 数据字典

版本日期：2026-11-28

正式数据库：`D:\projects\5003\runtime\formal\metroflow.sqlite3`

## 1. 总体说明

MetroFlow 使用 SQLite，业务表均使用 `STRICT` 类型约束。日期采用 ISO 格式 `YYYY-MM-DD`，时刻采用距离当天零点的分钟数：

- `0` 表示 `00:00`
- `360` 表示 `06:00`
- `540` 表示 `09:00`
- `1430` 表示 `23:50`

客流明细的时间粒度为 10 分钟。数据库通过主键、外键、联合主键、唯一约束和 `CHECK` 约束维护数据一致性。

当前正式库包含 23 张表：

| 分组 | 表 |
| --- | --- |
| 线网与日历 | `station`、`metro_line`、`station_line`、`edge`、`alias`、`calendar` |
| 导入与审计 | `batch`、`batch_day`、`import_scope`、`import_audit`、`network_log` |
| 客流明细 | `station_flow`、`od_flow` |
| 导入级汇总 | `station_daily`、`od_daily`、`peak_daily` |
| 版本与版本汇总 | `release`、`release_day`、`release_od_pair`、`release_peak_flow` |
| 安全与配置 | `settings`、`app_user`、`session` |

## 2. 关系概览

```mermaid
erDiagram
    station ||--o{ edge : "两端站点"
    station ||--o{ alias : "编码映射"
    batch ||--o{ batch_day : "日期分区"
    calendar ||--o{ batch_day : "工作日标记"
    batch_day ||--o{ station_flow : "明细"
    batch_day ||--o{ od_flow : "明细"
    batch_day ||--o{ station_daily : "日汇总"
    batch_day ||--o{ od_daily : "日汇总"
    batch_day ||--o{ peak_daily : "高峰日汇总"
    release ||--o{ release_day : "版本日期"
    release ||--o{ release_od_pair : "版本站对汇总"
    release ||--o{ release_peak_flow : "版本高峰汇总"
```

## 3. 线网与日历

### 3.1 `station`

车站基本资料与当前线网坐标。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK，`id > 0` | 统一车站 ID |
| `name` | TEXT | NOT NULL，非空 | 车站名称 |
| `lon` | REAL | NOT NULL，`-180..180` | 经度 |
| `lat` | REAL | NOT NULL，`-90..90` | 纬度 |

### 3.2 `edge`

车站间无向邻接关系。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `a` | INTEGER | PK，FK `station.id` | 较小站 ID |
| `b` | INTEGER | PK，FK `station.id` | 较大站 ID |

联合主键为 `(a,b)`，并限制 `a < b`，避免同一无向边出现两次。

### 3.3 `metro_line`

历史线路目录。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK，`> 0` | 线路编号 |
| `name` | TEXT | NOT NULL | 线路名称 |
| `color` | TEXT | NOT NULL | 展示颜色 |

### 3.4 `station_line`

车站所属线路及线路中的站序。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `station_id` | INTEGER | PK，FK `station.id` | 车站 ID |
| `line_id` | INTEGER | PK，FK `metro_line.id` | 线路编号 |
| `station_order` | INTEGER | NOT NULL，`> 0` | 线路站序 |

联合主键为 `(station_id,line_id)`，并约束 `(line_id,station_order)` 唯一。一个车站绑定多条线路时表示换乘站。

### 3.5 `alias`

外部数据的站点编码到统一站点 ID 的映射。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `code` | TEXT | PK | 外部站点编码 |
| `station_id` | INTEGER | NOT NULL，FK `station.id` | 统一车站 ID |

### 3.6 `calendar`

日期与工作日分类。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `day` | TEXT | PK | ISO 日期 |
| `workday` | INTEGER | NOT NULL，`0` 或 `1` | `1` 工作日，`0` 非工作日 |

## 4. 导入与审计

### 4.1 `batch`

每次数据导入的批次记录。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK | 批次 ID |
| `kind` | TEXT | NOT NULL，`station` 或 `od` | 数据类型 |
| `filename` | TEXT | NOT NULL | 原始文件名 |
| `source` | TEXT | NOT NULL | 来源描述或 DOI |
| `sha256` | TEXT | NOT NULL | 原始文件 SHA-256 |
| `demo` | INTEGER | NOT NULL，`0` 或 `1` | 是否演示数据 |
| `status` | TEXT | NOT NULL，`ready` 或 `rejected` | 校验状态 |
| `rows` | INTEGER | NOT NULL，非负 | 成功入库行数 |
| `errors` | INTEGER | NOT NULL，非负 | 异常数量 |
| `issues` | TEXT | NOT NULL | 异常示例 JSON |
| `created` | TEXT | 默认当前时间 | 创建时间 |

### 4.2 `batch_day`

批次内的日期分区。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `batch` | INTEGER | PK，FK `batch.id` | 批次 ID |
| `day` | TEXT | PK，FK `calendar.day` | 日期 |
| `rows` | INTEGER | NOT NULL，`> 0` | 当日行数 |

### 4.3 `import_scope`

用户请求的导入日期范围。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `batch` | INTEGER | PK，FK `batch.id` | 批次 ID |
| `start` | TEXT | NOT NULL | 请求开始日期，可为空字符串 |
| `end` | TEXT | NOT NULL | 请求结束日期，可为空字符串 |

### 4.4 `import_audit`

源文件与数据库之间的行数、客流总量对账。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `batch` | INTEGER | PK，FK `batch.id` | 批次 ID |
| `source_rows` | INTEGER | NOT NULL | 源文件有效行数 |
| `stored_rows` | INTEGER | NOT NULL | 数据库行数 |
| `source_total` | INTEGER | NOT NULL | 源文件客流合计 |
| `stored_total` | INTEGER | NOT NULL | 数据库客流合计 |

### 4.5 `network_log`

线网维护操作日志。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK | 日志 ID |
| `detail` | TEXT | NOT NULL | 操作内容 JSON |
| `created` | TEXT | 默认当前时间 | 操作时间 |

## 5. 客流明细

### 5.1 `station_flow`

每站每 10 分钟的进出站客流。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `batch` | INTEGER | PK；联合 FK `batch_day` | 批次 ID |
| `day` | TEXT | PK；联合 FK `batch_day` | 日期 |
| `minute` | INTEGER | PK；`0..1430` 且能被 10 整除 | 时段开始分钟 |
| `station_id` | INTEGER | PK，FK `station.id` | 车站 ID |
| `entries` | INTEGER | NOT NULL，非负 | 进站量 |
| `exits` | INTEGER | NOT NULL，非负 | 出站量 |

主键为 `(batch, day, minute, station_id)`。

### 5.2 `od_flow`

每 10 分钟的有向起终点客流。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `batch` | INTEGER | PK；联合 FK `batch_day` | 批次 ID |
| `day` | TEXT | PK；联合 FK `batch_day` | 日期 |
| `minute` | INTEGER | PK；10 分钟边界 | 时段开始分钟 |
| `origin` | INTEGER | PK，FK `station.id` | 出发站 |
| `destination` | INTEGER | PK，FK `station.id` | 到达站 |
| `trips` | INTEGER | NOT NULL，非负 | 出行量 |

主键为 `(batch, day, minute, origin, destination)`。方向相反的两条记录分别存储。

## 6. 导入级汇总

### 6.1 `station_daily`

车站每日进出站汇总，在进出站导入对账成功后生成。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `batch` | INTEGER | PK；联合 FK `batch_day` | 批次 ID |
| `day` | TEXT | PK；联合 FK `batch_day` | 日期 |
| `station_id` | INTEGER | PK，FK `station.id` | 车站 ID |
| `entries` | INTEGER | NOT NULL，非负 | 日进站合计 |
| `exits` | INTEGER | NOT NULL，非负 | 日出站合计 |

### 6.2 `od_daily`

每日有向站对 OD 汇总，用于整日范围的站对查询。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `batch` | INTEGER | PK；联合 FK `batch_day` | 批次 ID |
| `day` | TEXT | PK；联合 FK `batch_day` | 日期 |
| `origin` | INTEGER | PK，FK `station.id` | 出发站 |
| `destination` | INTEGER | PK，FK `station.id` | 到达站 |
| `trips` | INTEGER | NOT NULL，非负 | 日出行量 |

### 6.3 `peak_daily`

每日早晚高峰有向站对汇总。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `batch` | INTEGER | PK；联合 FK `batch_day` | 批次 ID |
| `day` | TEXT | PK；联合 FK `batch_day` | 日期 |
| `period` | TEXT | PK，`morning` 或 `evening` | 高峰类型 |
| `origin` | INTEGER | PK，FK `station.id` | 出发站 |
| `destination` | INTEGER | PK，FK `station.id` | 到达站 |
| `trips` | INTEGER | NOT NULL，非负 | 高峰出行量 |

默认早高峰为 `07:00..09:00`，晚高峰为 `17:00..19:00`，均不含结束时刻。

## 7. 版本与版本汇总

### 7.1 `release`

不可变发布版本。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK | 版本 ID |
| `label` | TEXT | NOT NULL，UNIQUE，非空 | 版本名称 |
| `demo` | INTEGER | NOT NULL，`0` 或 `1` | 是否演示环境 |
| `created` | TEXT | 默认当前时间 | 发布时间 |

### 7.2 `release_day`

版本、数据类型与日期的批次映射。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `release_id` | INTEGER | PK，FK `release.id` | 版本 ID |
| `kind` | TEXT | PK，`station` 或 `od` | 数据类型 |
| `day` | TEXT | PK | 日期 |
| `batch` | INTEGER | NOT NULL；联合 FK `batch_day` | 分区使用的批次 |

查询时先通过该表选择一个版本在每一天使用的批次，避免重叠批次重复相加。

### 7.3 `release_od_pair`

版本完整范围内的有向站对 OD 汇总。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `release_id` | INTEGER | PK，FK `release.id` | 版本 ID |
| `origin` | INTEGER | PK，FK `station.id` | 出发站 |
| `destination` | INTEGER | PK，FK `station.id` | 到达站 |
| `trips` | INTEGER | NOT NULL，非负 | 版本出行量 |

### 7.4 `release_peak_flow`

版本完整范围内的早晚高峰有向站对汇总。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `release_id` | INTEGER | PK，FK `release.id` | 版本 ID |
| `period` | TEXT | PK，`morning` 或 `evening` | 高峰类型 |
| `origin` | INTEGER | PK，FK `station.id` | 出发站 |
| `destination` | INTEGER | PK，FK `station.id` | 到达站 |
| `trips` | INTEGER | NOT NULL，非负 | 版本高峰出行量 |

## 8. 安全与配置

### 8.1 `settings`

键值配置。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `key` | TEXT | PK | 配置键 |
| `value` | TEXT | NOT NULL | 配置值 |

当前使用：

- `admin`：管理员密码盐与 PBKDF2-SHA256 哈希。
- `derived_summaries_v1`：基础汇总迁移标记。
- `peak_daily_v1`：日期级高峰汇总迁移标记。
- `peak_summaries_v1`：版本级高峰汇总迁移标记。

### 8.2 `app_user`

管理员、数据操作员和发布审核员账号。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | INTEGER | PK | 用户 ID |
| `username` | TEXT | NOT NULL，UNIQUE | 登录用户名 |
| `password` | TEXT | NOT NULL | 密码盐和 PBKDF2-SHA256 哈希 |
| `role` | TEXT | `admin`、`operator` 或 `reviewer` | 角色 |
| `active` | INTEGER | `0` 或 `1` | 是否启用 |
| `created` | TEXT | 默认当前时间 | 创建时间 |

### 8.3 `session`

管理员会话。

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `token` | TEXT | PK | 会话令牌的 SHA-256 哈希 |
| `user_id` | INTEGER | FK `app_user.id` | 会话所属用户 |
| `expires` | INTEGER | NOT NULL | Unix 过期时间 |

## 9. 当前正式数据

| 数据 | 数量 |
| --- | ---: |
| 车站 | 302 |
| 线路 | 14 |
| 车站—线路关系 | 373 |
| 换乘站 | 55 |
| 无向邻接 | 349 |
| 日历 | 123 天 |
| 导入批次 | 2 |
| 发布版本 | 1 |
| 版本日期分区 | 246 |
| `station_flow` | 3,788,892 |
| `od_flow` | 267,318,222 |
| `station_daily` | 37,146 |
| `od_daily` | 10,355,090 |
| `peak_daily` | 16,989,535 |
| `release_od_pair` | 90,901 |
| `release_peak_flow` | 181,679 |

详细导入、完整性和性能证据见：

- `FORMAL_DATA_REGRESSION.md`
- `PERFORMANCE.md`
- `PEAK_ANALYSIS.md`
- `HEATMAP.md`
- `LINE_TRANSFER.md`
