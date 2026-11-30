# MetroFlow Oracle 数据字典

- 版本：A 阶段初稿
- 基线：仓库当前应用的 `schema.sql`（23 表模式），独立于 Member B 数据迁移交付
- 业务表：23
时区：应用业务日期按 Asia/Shanghai 解释；审计时间使用 Oracle `TIMESTAMP WITH TIME ZONE`

## 1. Oracle 类型与标识符约定

- 表名和普通字段名使用不带引号的大写 Oracle 标识符，Python 中可按大小写不敏感方式访问。
- `"SESSION"`、`"ROWS"`、`"START"`、`"END"` 使用双引号，因为它们是 Oracle 关键字相关标识符。
- SQLite 的 `TEXT` 不直接照搬；短文本使用 `VARCHAR2(..., CHAR)`，长 JSON 和日志使用 `CLOB`。
- SQLite ISO 日期文本转换为 Oracle `DATE`。接口层由 C 转换为 `YYYY-MM-DD`。
- SQLite 空字符串在 Oracle 中会变成 `NULL`；`IMPORT_SCOPE` 的空边界因此明确表示为 `NULL`。
- 主键值由 B 迁移时显式保留；新数据由序列和触发器生成。

## 2. 表目录

| 表 | 用途 |
| --- | --- |
| `STATION` | 车站资料和坐标 |
| `METRO_LINE` | 2017 年历史线路目录 |
| `STATION_LINE` | 车站所属线路及线路站序 |
| `EDGE` | 无向邻接关系 |
| `ALIAS` | 来源编码映射 |
| `CALENDAR` | 业务日期和工作日类型 |
| `BATCH` | 导入批次和审核结果 |
| `BATCH_DAY` | 批次内日期分区 |
| `IMPORT_SCOPE` | 请求导入范围 |
| `IMPORT_AUDIT` | 源端与入库对账 |
| `STATION_FLOW` | 车站 10 分钟进出站明细 |
| `STATION_DAILY` | 车站日进出站汇总 |
| `OD_FLOW` | 有向 10 分钟 OD 明细 |
| `OD_DAILY` | 有向站点日 OD 汇总 |
| `PEAK_DAILY` | 早晚高峰有向站对日汇总 |
| `RELEASE` | 发布版本 |
| `RELEASE_DAY` | 版本日期分区 |
| `RELEASE_OD_PAIR` | 版本完整范围的有向站对 OD 汇总 |
| `RELEASE_PEAK_FLOW` | 版本完整范围的早晚高峰有向站对汇总 |
| `SETTINGS` | 应用配置 |
| `APP_USER` | 管理员、数据操作员和发布审核员账号 |
| `"SESSION"` | 管理员会话 |
| `NETWORK_LOG` | 线网维护日志 |

## 3. 线网与日历

### 3.1 `STATION`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `ID` | `NUMBER(10,0)` | PK，`>0` | 统一车站 ID |
| `NAME` | `VARCHAR2(200 CHAR)` | NOT NULL，非空 | 车站名称 |
| `LON` | `NUMBER(12,9)` | NOT NULL，`-180..180` | 经度 |
| `LAT` | `NUMBER(11,9)` | NOT NULL，`-90..90` | 纬度 |

### 3.2 `EDGE`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `A` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 较小端车站 |
| `B` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 较大端车站 |

联合主键 `(A,B)`；`CHECK (A < B)` 防止无向边重复。

### 3.3 `ALIAS`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `CODE` | `VARCHAR2(128 CHAR)` | PK | 来源站点编码 |
| `STATION_ID` | `NUMBER(10,0)` | NOT NULL，FK `STATION.ID` | 统一车站 ID |

### 3.4 `CALENDAR`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `DAY` | `DATE` | PK | 业务日期 |
| `WORKDAY` | `NUMBER(1,0)` | NOT NULL，`0/1` | `1` 工作日，`0` 非工作日 |

## 4. 导入、批次与对账

### 4.1 `BATCH`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `ID` | `NUMBER(10,0)` | PK | 批次 ID |
| `KIND` | `VARCHAR2(10 CHAR)` | NOT NULL，`station/od` | 数据类型 |
| `FILENAME` | `VARCHAR2(512 CHAR)` | NOT NULL | 原始文件名 |
| `SOURCE` | `VARCHAR2(1000 CHAR)` | NOT NULL | 来源描述或 DOI |
| `SHA256` | `CHAR(64 CHAR)` | NOT NULL，十六进制 SHA-256 | 原件摘要 |
| `DEMO` | `NUMBER(1,0)` | NOT NULL，`0/1` | 是否演示数据 |
| `STATUS` | `VARCHAR2(10 CHAR)` | NOT NULL，`ready/rejected` | 审核状态 |
| `"ROWS"` | `NUMBER(12,0)` | NOT NULL，`>=0` | 成功入库行数 |
| `ERRORS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 错误数 |
| `ISSUES` | `CLOB` | NOT NULL，`IS JSON` | 错误示例 JSON |
| `CREATED` | `TIMESTAMP(6) WITH TIME ZONE` | NOT NULL，默认系统时间 | 创建时间 |

### 4.2 `BATCH_DAY`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `BATCH` | `NUMBER(10,0)` | PK，FK `BATCH.ID` | 批次 ID |
| `DAY` | `DATE` | PK，FK `CALENDAR.DAY` | 日期 |
| `"ROWS"` | `NUMBER(12,0)` | NOT NULL，`>0` | 当日行数 |

### 4.3 `IMPORT_SCOPE`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `BATCH` | `NUMBER(10,0)` | PK，FK `BATCH.ID` | 批次 ID |
| `"START"` | `DATE` | 可空 | 请求开始日期；`NULL` 表示未设置 |
| `"END"` | `DATE` | 可空 | 请求结束日期；`NULL` 表示未设置 |

允许一端为空；非空端点必须满足 `"START" <= "END"`。这是为处理 Oracle 空字符串即 `NULL` 而明确的接口契约。

### 4.4 `IMPORT_AUDIT`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `BATCH` | `NUMBER(10,0)` | PK，FK `BATCH.ID` | 批次 ID |
| `SOURCE_ROWS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 源文件有效行数 |
| `STORED_ROWS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 数据库行数 |
| `SOURCE_TOTAL` | `NUMBER(18,0)` | NOT NULL，`>=0` | 源文件客流合计 |
| `STORED_TOTAL` | `NUMBER(18,0)` | NOT NULL，`>=0` | 入库客流合计 |

## 5. 客流事实与日汇总

### 5.1 `STATION_FLOW`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `BATCH` | `NUMBER(10,0)` | PK，联合 FK `BATCH_DAY` | 批次 ID |
| `DAY` | `DATE` | PK，联合 FK `BATCH_DAY` | 日期 |
| `MINUTE` | `NUMBER(4,0)` | PK，`0..1430`，10 分钟边界 | 时段开始分钟 |
| `STATION_ID` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 车站 ID |
| `ENTRIES` | `NUMBER(12,0)` | NOT NULL，`>=0` | 进站客流 |
| `EXITS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 出站客流 |

批次日期外键为 `DEFERRABLE INITIALLY DEFERRED`，支持同一事务先写事实再完成父级检查。

### 5.2 `OD_FLOW`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `BATCH` | `NUMBER(10,0)` | PK，联合 FK `BATCH_DAY` | 批次 ID |
| `DAY` | `DATE` | PK，联合 FK `BATCH_DAY` | 日期 |
| `MINUTE` | `NUMBER(4,0)` | PK，10 分钟边界 | 时段开始分钟 |
| `ORIGIN` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 出发站 |
| `DESTINATION` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 到达站 |
| `TRIPS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 有向出行量 |

`A→B` 和 `B→A` 分开存储；缺失站对不自动补零。

### 5.3 `OD_DAILY`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `BATCH` | `NUMBER(10,0)` | PK，联合 FK `BATCH_DAY` | 批次 ID |
| `DAY` | `DATE` | PK，联合 FK `BATCH_DAY` | 日期 |
| `ORIGIN` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 出发站 |
| `DESTINATION` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 到达站 |
| `TRIPS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 日有向出行量 |

## 6. 发布版本

### 6.1 `RELEASE`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `ID` | `NUMBER(10,0)` | PK | 版本 ID |
| `LABEL` | `VARCHAR2(200 CHAR)` | NOT NULL，UNIQUE，非空 | 版本名称 |
| `DEMO` | `NUMBER(1,0)` | NOT NULL，`0/1` | 是否演示环境 |
| `CREATED` | `TIMESTAMP(6) WITH TIME ZONE` | NOT NULL，默认系统时间 | 创建时间 |

### 6.2 `RELEASE_DAY`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `RELEASE_ID` | `NUMBER(10,0)` | PK，FK `RELEASE.ID` | 版本 ID |
| `KIND` | `VARCHAR2(10 CHAR)` | PK，`station/od` | 数据类型 |
| `DAY` | `DATE` | PK | 日期 |
| `BATCH` | `NUMBER(10,0)` | NOT NULL，联合 FK `BATCH_DAY` | 当天使用的批次 |

查询先通过本表定位某版本每日对应批次，避免重叠批次重复累计。

## 7. 配置、安全与日志

### 7.1 `SETTINGS`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `"KEY"` | `VARCHAR2(128 CHAR)` | PK | 配置键 |
| `"VALUE"` | `VARCHAR2(4000 CHAR)` | NOT NULL | 配置值或哈希 |

### 7.2 `"SESSION"`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `TOKEN` | `VARCHAR2(64 CHAR)` | PK，长度 64 | 会话令牌 SHA-256 哈希 |
| `USER_ID` | `NUMBER(10,0)` | 可空，FK `APP_USER.ID` | 会话所属用户 |
| `EXPIRES` | `NUMBER(10,0)` | NOT NULL，`>0` | Unix 过期秒数 |

### 7.3 `NETWORK_LOG`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `ID` | `NUMBER(10,0)` | PK | 日志 ID |
| `DETAIL` | `CLOB` | NOT NULL | 维护记录 |
| `CREATED` | `TIMESTAMP(6) WITH TIME ZONE` | NOT NULL，默认系统时间 | 创建时间 |

## 8. 应用扩展表

### 8.1 `METRO_LINE`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `ID` | `NUMBER(10,0)` | PK，`>0` | 历史线路编号 |
| `NAME` | `VARCHAR2(100 CHAR)` | NOT NULL | 线路名称 |
| `COLOR` | `VARCHAR2(20 CHAR)` | NOT NULL | 展示颜色 |

### 8.2 `STATION_LINE`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `STATION_ID` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 车站 ID |
| `LINE_ID` | `NUMBER(10,0)` | PK，FK `METRO_LINE.ID` | 线路 ID |
| `STATION_ORDER` | `NUMBER(6,0)` | NOT NULL，`>0` | 线路内站序 |

联合主键 `(STATION_ID,LINE_ID)`；唯一约束 `(LINE_ID,STATION_ORDER)` 保证同一线路站序不重复。

### 8.3 `STATION_DAILY`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `BATCH` | `NUMBER(10,0)` | PK，联合 FK `BATCH_DAY` | 批次 ID |
| `DAY` | `DATE` | PK，联合 FK `BATCH_DAY` | 日期 |
| `STATION_ID` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 车站 ID |
| `ENTRIES` | `NUMBER(12,0)` | NOT NULL，`>=0` | 日进站客流 |
| `EXITS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 日出站客流 |

### 8.4 `PEAK_DAILY`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `BATCH` | `NUMBER(10,0)` | PK，联合 FK `BATCH_DAY` | 批次 ID |
| `DAY` | `DATE` | PK，联合 FK `BATCH_DAY` | 日期 |
| `PERIOD` | `VARCHAR2(10 CHAR)` | PK，`morning/evening` | 高峰类型 |
| `ORIGIN` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 出发站 |
| `DESTINATION` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 到达站 |
| `TRIPS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 高峰出行量 |

### 8.5 `RELEASE_OD_PAIR`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `RELEASE_ID` | `NUMBER(10,0)` | PK，FK `RELEASE.ID` | 版本 ID |
| `ORIGIN` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 出发站 |
| `DESTINATION` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 到达站 |
| `TRIPS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 版本有向出行量 |

### 8.6 `RELEASE_PEAK_FLOW`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `RELEASE_ID` | `NUMBER(10,0)` | PK，FK `RELEASE.ID` | 版本 ID |
| `PERIOD` | `VARCHAR2(10 CHAR)` | PK，`morning/evening` | 高峰类型 |
| `ORIGIN` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 出发站 |
| `DESTINATION` | `NUMBER(10,0)` | PK，FK `STATION.ID` | 到达站 |
| `TRIPS` | `NUMBER(12,0)` | NOT NULL，`>=0` | 版本高峰出行量 |

### 8.7 `APP_USER`

| 字段 | Oracle 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `ID` | `NUMBER(10,0)` | PK | 用户 ID |
| `USERNAME` | `VARCHAR2(100 CHAR)` | NOT NULL，UNIQUE，非空 | 登录用户名 |
| `PASSWORD` | `VARCHAR2(512 CHAR)` | NOT NULL | PBKDF2 密码哈希 |
| `ROLE` | `VARCHAR2(20 CHAR)` | NOT NULL，`admin/operator/reviewer` | 用户角色 |
| `ACTIVE` | `NUMBER(1,0)` | NOT NULL，`0/1` | 是否启用 |
| `CREATED` | `TIMESTAMP(6) WITH TIME ZONE` | NOT NULL，默认系统时间 | 创建时间 |

`"SESSION"` 通过 `USER_ID` 外键关联 `APP_USER`。

## 9. 索引

| 索引 | 表 | 字段 |
| --- | --- | --- |
| `IDX_CALENDAR_WORKDAY` | `CALENDAR` | `WORKDAY, DAY` |
| `IDX_BATCH_KIND_STATUS` | `BATCH` | `KIND, STATUS, DEMO` |
| `IDX_BATCH_DAY_DAY` | `BATCH_DAY` | `DAY, BATCH` |
| `IDX_EDGE_B` | `EDGE` | `B` |
| `IDX_ALIAS_STATION` | `ALIAS` | `STATION_ID` |
| `IDX_STATION_FLOW_STATION` | `STATION_FLOW` | `STATION_ID, BATCH, DAY, MINUTE` |
| `IDX_STATION_DAILY_STATION` | `STATION_DAILY` | `DAY, STATION_ID, BATCH` |
| `IDX_OD_FLOW_ORIGIN` | `OD_FLOW` | `ORIGIN, BATCH, DAY, MINUTE, DESTINATION` |
| `IDX_OD_FLOW_DESTINATION` | `OD_FLOW` | `DESTINATION, BATCH, DAY, MINUTE, ORIGIN` |
| `IDX_OD_DAILY_ORIGIN` | `OD_DAILY` | `ORIGIN, BATCH, DAY, DESTINATION` |
| `IDX_OD_DAILY_DESTINATION` | `OD_DAILY` | `DESTINATION, BATCH, DAY, ORIGIN` |
| `IDX_PEAK_DAILY_ORIGIN` | `PEAK_DAILY` | `PERIOD, ORIGIN, BATCH, DAY, DESTINATION` |
| `IDX_PEAK_DAILY_DESTINATION` | `PEAK_DAILY` | `PERIOD, DESTINATION, BATCH, DAY, ORIGIN` |
| `IDX_RELEASE_DAY_BATCH` | `RELEASE_DAY` | `BATCH, DAY` |
| `IDX_RELEASE_OD_ORIGIN` | `RELEASE_OD_PAIR` | `RELEASE_ID, ORIGIN, DESTINATION` |
| `IDX_RELEASE_OD_DESTINATION` | `RELEASE_OD_PAIR` | `RELEASE_ID, DESTINATION, ORIGIN` |
| `IDX_RELEASE_PEAK_ORIGIN` | `RELEASE_PEAK_FLOW` | `RELEASE_ID, PERIOD, ORIGIN, DESTINATION` |
| `IDX_RELEASE_PEAK_DESTINATION` | `RELEASE_PEAK_FLOW` | `RELEASE_ID, PERIOD, DESTINATION, ORIGIN` |
| `IDX_APP_USER_ROLE` | `APP_USER` | `ROLE, ACTIVE` |
| `IDX_SESSION_EXPIRES` | `"SESSION"` | `EXPIRES` |
| `IDX_SESSION_USER` | `"SESSION"` | `USER_ID, EXPIRES` |
| `IDX_NETWORK_LOG_CREATED` | `NETWORK_LOG` | `CREATED` |

## 10. 主键生成

| 序列 | 表 | 规则 |
| --- | --- | --- |
| `SEQ_STATION` | `STATION` | 仅在新站未提供 ID 时生成 |
| `SEQ_BATCH` | `BATCH` | 新导入批次生成 |
| `SEQ_RELEASE` | `RELEASE` | 新版本生成 |
| `SEQ_APP_USER` | `APP_USER` | 新用户生成 |
| `SEQ_NETWORK_LOG` | `NETWORK_LOG` | 新维护日志生成 |

迁移保留显式 ID。B 完成迁移后执行 `05_sync_sequences.sql`，避免新 ID 与历史 ID 冲突。
