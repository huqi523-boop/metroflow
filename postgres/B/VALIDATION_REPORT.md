# PostgreSQL B 阶段迁移与持久化验证报告

负责人：Member B

- 日期：2026-12-03
- B 正式范围：最新 76 天，`2017-06-17` 至 `2017-08-31`
- 目标：阿里云 RDS PostgreSQL 18.6
- 数据库：`metroflow`
- Schema：`public`
- 用户：`metroflow_app`

## 1. 完成结论

最终迁移报告状态：

```text
status = passed
completed_tables = 23
all_table_counts_match = true
all_daily_totals_match = true
```

23 张业务表全部写入成功。8 张日期表共生成 655 个逐日对账项，全部通过。

最终报告：

```text
D:\projects\5003\runtime\exports\migration-latest76-target\migration-20261202T183916Z.json
```

## 2. 正式源快照

- 源：`D:\projects\5003\runtime\formal\metroflow.sqlite3`
- B 窗口快照：23 表闭合 SQLite 数据库
- 快照大小：5,924,245,504 字节
- 快照 SHA-256：`ee571af97ab929fc746218021370153c9e2a24499741bf83d57d405345ecc895`
- 快速检查：`ok`
- 外键检查：`ok`
- 业务日期：76 天

快照路径：

```text
D:\projects\5003\runtime\samples\metroflow-sample-latest76-2017-06-17-to-2017-08-31.sqlite3
```

## 3. PostgreSQL 迁移结果

| 表 | 目标行数 |
| --- | ---: |
| `station` | 302 |
| `metro_line` | 14 |
| `edge` | 349 |
| `station_line` | 373 |
| `alias` | 0 |
| `calendar` | 123 |
| `batch` | 2 |
| `batch_day` | 152 |
| `import_scope` | 2 |
| `import_audit` | 2 |
| `station_flow` | 2,341,104 |
| `station_daily` | 22,952 |
| `od_flow` | 167,655,691 |
| `od_daily` | 6,535,331 |
| `peak_daily` | 10,737,201 |
| `release` | 1 |
| `release_day` | 152 |
| `release_od_pair` | 90,901 |
| `release_peak_flow` | 181,679 |
| `settings` | 3 |
| `app_user` | 0 |
| `session` | 0 |
| `network_log` | 0 |

`calendar` 保留完整 123 天业务日历；客流事实和发布日期范围为最新76天。

## 4. 逐日对账

逐日比较表：

```text
calendar
batch_day
station_flow
station_daily
od_flow
od_daily
peak_daily
release_day
```

对账项：

- 总对账项：655
- 通过：655
- 失败：0
- `calendar`：123 天
- 其他日期表：各76天

比较指标包括行数、`rows`、进出站量和 OD 客流量。

## 5. 续跑与恢复

实际迁移过程验证了：

- 每2,000行提交一次
- 每批提交后保存最后主键
- 连接中断后自动重连
- 从最后主键继续
- 已完成表按目标行数验证后跳过
- 最后一轮从 `88,491,000` 行继续到 `167,655,691` 行

最终 `od_flow` 最后主键：

```text
(2, 2017-08-31, 1370, 2057, 2020)
```

## 6. 文件持久化

- 持久根目录：`D:\projects\5003\runtime\durable`
- 清单：`manifests/files.json`
- 持久对象：5
- 源文件：2
- 报告：3
- 总大小：12,320,243,735 字节
- 全量 SHA-256 验证：`status=ok`
- 检查文件：5/5
- 错误：0

最新成功迁移报告已经加入持久清单。

## 7. 数据质量限制

B 范围包含两个论文标记的严重缺数日：

```text
2017-06-27
2017-06-28
```

这些日期在源端和目标端一致，因此迁移对账通过，但业务分析时应标记为不完整日期或排除。

## 8. 测试

B PostgreSQL 契约测试：7/7 通过。

测试覆盖：

- 23 表源端字段契约
- 父表先于子表
- 日期和 NULL 边界转换
- PostgreSQL 保留标识符
- 主键续跑 SQL
- 日期窗口选择
- 持久文件重启验证

## 9. 范围与边界

- B 的正式目标确定为最新76天，不再要求剩余47天。
- A 的模式和 DDL 不复制到 B 分支。
- C 负责 Python PostgreSQL 访问层、连接池和接口。
- D 负责服务器部署、守护进程、日志和持久目录。
- 任何新的数据范围变更必须重新生成快照、清空目标并重新对账。
