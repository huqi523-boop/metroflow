# MetroFlow API 接口说明

版本日期：2026-11-28

## 1. 基本约定

本地默认地址：

```text
http://127.0.0.1:8765
```

当前使用以下状态目录启动正式库：

```powershell
cd D:\projects\5003\metroflow
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
python app.py serve --no-demo --port 8765
```

请求约定：

- GET 接口返回 JSON；CSV 模板接口返回 `text/csv`。
- 所有写请求必须携带 `X-Metro-Request: 1`。
- 管理员接口使用 `metro_session` HttpOnly Cookie。
- 日期格式为 `YYYY-MM-DD`。
- 时间格式为 `HH:MM` 或 `HHMMSS`，一般必须落在 10 分钟边界。
- 管理请求 JSON 最大 64 KiB；上传文件最大 32 GiB。

通用错误：

```json
{"error": "错误说明"}
```

| HTTP 状态 | 含义 |
| ---: | --- |
| 200 | 成功 |
| 400 | 参数、数据或约束错误 |
| 401 | 未登录、会话失效或密码错误 |
| 403 | 缺少写请求校验头，或尚未设置管理员密码 |
| 404 | 页面或接口不存在 |
| 503 | 数据库暂时不可用 |

## 2. 公共查询接口

### 2.1 `GET /api/session`

查询当前会话。

响应：

```json
{
  "admin": false,
  "configured": true,
  "user": null
}
```

`configured` 表示系统是否已经设置管理员密码。

登录后 `user` 包含用户名、角色和能力列表。

### 2.2 `GET /api/catalog`

返回前端基础数据。

| 字段 | 说明 |
| --- | --- |
| `stations` | 302 个车站的 ID、名称和经纬度 |
| `edges` | 无向邻接关系 |
| `lines` | 14 条线路及车站数 |
| `station_lines` | 车站、线路和线路站序 |
| `transfer_stations` | 55 个多线路换乘站 |
| `calendar` | 日期与工作日标记 |
| `versions` | 发布版本及进出站、OD 覆盖范围 |
| `sources` | 数据、论文和 GitHub 来源 |

### 2.3 `GET /api/query`

综合客流统计接口。

参数：

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `version` | 是 | 发布版本 ID |
| `start` | 是 | 开始日期 |
| `end` | 是 | 结束日期 |
| `after` | 否 | 起始时刻，默认 `00:00` |
| `before` | 否 | 截止时刻，不含，默认 `24:00` |
| `type` | 否 | `all`、`work`、`off` |
| `station` | 否 | 车站 ID，`0` 表示全部 |
| `exclude` | 否 | `1` 表示排除论文标记的 6 个缺数日 |
| `od` | 否 | `1` 表示同时返回热门 OD |

响应：

| 字段 | 说明 |
| --- | --- |
| `trend` | 每日进站、出站和日期类型 |
| `profile` | 10 分钟时段的进站、出站汇总 |
| `ranking` | 车站排行 |
| `comparison` | 工作日与非工作日日均 |
| `od` | 热门有向 OD |
| `lineage` | 查询范围对应的批次与源文件 |
| `low_coverage` | 范围内论文标记的缺数日 |

示例：

```text
/api/query?version=1&start=2017-05-01&end=2017-08-31&after=00:00&before=24:00&type=all&station=0&od=1
```

### 2.4 `GET /api/peak`

早晚高峰双向 OD 分析。

参数：

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `version` | 是 | 发布版本 ID |
| `start` | 是 | 开始日期 |
| `end` | 是 | 结束日期 |
| `type` | 否 | `all`、`work`、`off` |
| `station` | 否 | 车站 ID，`0` 表示全部 |
| `exclude` | 否 | `1` 表示排除 6 个缺数日 |
| `morning_after` | 否 | 早高峰开始，默认 `07:00` |
| `morning_before` | 否 | 早高峰截止，默认 `09:00` |
| `evening_after` | 否 | 晚高峰开始，默认 `17:00` |
| `evening_before` | 否 | 晚高峰截止，默认 `19:00` |

每个高峰返回：

| 字段 | 说明 |
| --- | --- |
| `start`、`end` | 高峰时段 |
| `source` | `summary`、`daily` 或 `detail` |
| `total_trips` | 高峰总客流 |
| `station_count` | 有流量车站数 |
| `pair_count` | 双向站对数 |
| `top_pairs` | 双向合计最高的站对 |
| `imbalanced_pairs` | 方向差最大的站对 |
| `net_in`、`net_out` | 净流入、净流出车站 |

站对字段：

| 字段 | 说明 |
| --- | --- |
| `a_id`、`a_name` | 较小 ID 一侧车站 |
| `b_id`、`b_name` | 较大 ID 一侧车站 |
| `forward` | A 到 B |
| `reverse` | B 到 A |
| `total` | 双向合计 |
| `imbalance` | 两方向客流差 |

### 2.5 `GET /api/heatmap`

早晚高峰 OD 稀疏矩阵。

参数与 `/api/peak` 相同。

响应：

| 字段 | 说明 |
| --- | --- |
| `stations` | 按高峰总流量排序的 302 个车站 |
| `periods` | 早高峰、晚高峰矩阵 |
| `period.matrix` | 稀疏数组 `[出发站序号, 到达站序号, 客流]` |
| `period.max_trips` | 最大单格客流 |
| `period.nonzero_cells` | 非零有向单元数 |
| `period.source` | `summary`、`daily` 或 `detail` |

### 2.6 `GET /api/route`

计算两个车站之间换乘次数最少的路径。

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `from` | 是 | 起点车站 ID |
| `to` | 是 | 终点车站 ID |

响应字段：

| 字段 | 说明 |
| --- | --- |
| `hops` | 经过的站间区间数 |
| `transfers` | 换乘次数 |
| `stations` | 经过的车站 |
| `legs` | 按线路拆分的乘车区段 |

每个乘车区段包含 `line_id`、`line_name`、`color` 和该线路的站序列表。

```text
/api/route?from=112&to=263
```

### 2.7 `GET /api/template?kind=station|od`

下载 CSV 导入模板。

```text
/api/template?kind=station
/api/template?kind=od
```

## 3. 管理员接口

### 3.1 `POST /api/login`

请求头：

```text
Content-Type: application/json
X-Metro-Request: 1
```

请求体：

```json
{"username": "admin", "password": "管理员密码"}
```

成功响应：

```json
{"admin": true}
```

同时设置 HttpOnly、SameSite=Strict 的 `metro_session` Cookie，有效期 8 小时。

角色权限：

| 角色 | 导入 | 发布 | 线网维护 | 用户管理 |
| --- | --- | --- | --- | --- |
| `admin` | 是 | 是 | 是 | 是 |
| `operator` | 是 | 否 | 是 | 否 |
| `reviewer` | 否 | 是 | 否 | 否 |

### 3.2 `POST /api/logout`

要求管理员会话和 `X-Metro-Request: 1`。

响应：

```json
{"admin": false, "user": null}
```

### 3.3 `GET /api/batches`

要求管理员会话。返回：

- 最近导入批次。
- 站点编码别名。
- 最近 20 条线网维护日志。

未登录返回 401。

### 3.4 `GET /api/users` 与 `POST /api/users`

只有管理员可访问。

创建用户：

```json
{"username": "operator1", "password": "至少10位密码", "role": "operator"}
```

停用用户：

```json
{"action": "set_active", "id": 2, "active": false}
```

重置密码：

```json
{"action": "reset_password", "id": 2, "password": "新密码至少10位"}
```

### 3.5 `POST /api/import`

要求管理员会话和 `X-Metro-Request: 1`。

查询参数：

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `kind` | 是 | `station` 或 `od` |
| `source` | 是 | 来源说明或 DOI |
| `start` | 否 | 导入开始日期 |
| `end` | 否 | 导入结束日期 |

请求头：

```text
X-Filename: metroData_InOutFlow.csv
Content-Type: text/csv
```

请求体是原始 CSV、CSV.GZ 或 MetroFlow ZIP。成功或校验失败都会返回批次详情，包括 `status`、`rows`、`errors`、`issues` 和 `audit`。校验失败的批次不会保留事实数据。

### 3.6 `POST /api/publish`

要求管理员会话和 `X-Metro-Request: 1`。

```json
{
  "label": "MetroFlow Corrected Full 2017-05-01 to 2017-08-31",
  "batches": [1, 2]
}
```

响应：

```json
{"version": 1}
```

同一类型、同一日期出现重叠批次时，整个发布会回滚。

### 3.7 `POST /api/network`

要求管理员会话和 `X-Metro-Request: 1`。

车站维护：

```json
{"action": "station", "id": 112, "name": "Waihuanlu", "lon": 121.3885, "lat": 31.1230}
```

邻接维护：

```json
{"action": "edge", "a": 112, "b": 113}
{"action": "edge", "a": 112, "b": 113, "remove": true}
```

编码别名：

```json
{"action": "alias", "code": "external-112", "id": 112}
```

工作日日历：

```json
{"action": "calendar", "start": "2017-05-01", "end": "2017-05-01", "workday": 0}
```

响应：

```json
{"ok": true}
```

## 4. 查询数据来源优先级

为降低大数据量查询耗时：

- 完整发布日期范围使用 `release_od_pair` 和 `release_peak_flow`。
- 默认高峰时间但非完整版本范围使用 `peak_daily`。
- 自定义高峰时间使用 `od_flow` 明细。
- 完整日统计的车站趋势和排行使用 `station_daily`。
- 10 分钟时段分布使用 `station_flow` 明细。

性能基准：

```powershell
python -B tools/benchmark_queries.py --state "D:\projects\5003\runtime\formal" --version 1 --runs 3
```

## 5. 认证安全

- 密码使用 PBKDF2-SHA256，迭代 600,000 次。
- 数据库只保存盐和密码哈希。
- 会话 Cookie 保存随机令牌，数据库只保存令牌 SHA-256 哈希。
- 会话有效期 8 小时。
- 所有写请求都要求自定义校验头。
- 当前仅支持访客和单一管理员两种身份。
