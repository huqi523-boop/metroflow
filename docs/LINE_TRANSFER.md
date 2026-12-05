# MetroFlow 线路与换乘分析

验证日期：2026-11-28

## 历史线路数据

MetroFlow 原始数据只提供车站邻接关系，不含线路编号。线路目录使用 2016 年公开上海地铁项目：

```text
https://github.com/jeevanyue/SHMetro
```

原始文件保存为 `data/station_lines_2016_source.csv`。`tools/build_line_catalog.py` 按经纬度把历史线路记录匹配到 MetroFlow 的 302 个车站。

匹配规则：

- 寻找最近的历史站点坐标。
- 收集与最近距离相差不超过约 11 米的历史线路记录。
- 同一车站可绑定多条线路，形成换乘站。
- 按历史线路站序生成铁路相邻关系，不直接使用原邻接图中的跨线近距离连接做路径规划。

## 数据结果

| 项目 | 数量 |
| --- | ---: |
| 线路 | 14 |
| 车站—线路关系 | 373 |
| 换乘站 | 55 |

线路为 1、2、3、4、5、6、7、8、9、10、11、12、13、16 号线，与 2017 年 5 至 8 月上海地铁网络一致。

派生文件：

```text
data/station_lines_2017.csv
```

数据库表：

- `metro_line`：线路名称和展示颜色。
- `station_line`：车站、线路和线路站序。

## 页面功能

线网页面新增：

- 按线路筛选地图。
- 查看站点所属线路。
- 标记换乘站。
- 选择起点和终点计算最少换乘路径。
- 按线路拆分显示乘车区段。

路径算法以 `(换乘次数, 站间区间数)` 为成本，先减少换乘，再减少乘坐站数。

## 验证示例

`Waihuanlu` 至 `Pudong International Airport`：

- 全程 29 站。
- 1 次换乘。
- 1 号线：Waihuanlu 至 People's Square，11 站。
- 2 号线：People's Square 至 Pudong International Airport，18 站。

`Sijing` 至 `People's Square`：

- 全程 14 站。
- 1 次换乘。
- 9 号线至 Xujiahui，换乘 1 号线至 People's Square。

## 接口

```text
GET /api/route?from=112&to=263
```

线路和车站关系包含在 `GET /api/catalog` 的 `lines`、`station_lines` 和 `transfer_stations` 字段中。

自动化测试共 13 项，覆盖线路数量、车站线路关系、换乘站数量、同线路径、跨线路径和无效站点。
