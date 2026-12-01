# PostgreSQL B 阶段迁移与持久化验证报告

负责人：Member B

- 日期：2026-12-01
- 目标数据库：阿里云 RDS PostgreSQL
- 源基线：当前 23 表 SQLite 应用模式
- 目标模式：23 表 PostgreSQL Schema，由 A 在 `wm` 独立交付

## 1. 完成范围

- 创建 SQLite 一致性快照并记录 SHA-256。
- 校验 23 张源表及全部迁移字段。
- 按父表到子表的顺序迁移。
- 支持首次 INSERT、中断后 `ON CONFLICT` upsert 和逐表检查点。
- 默认跳过活跃 `session`。
- 逐表比较源行数、读取行数和目标行数。
- 对 8 张日期表逐日比较行数和业务聚合量。
- 迁移后同步 6 个 PostgreSQL identity 序列。
- 将上传原件和报告写入内容寻址持久目录。
- 记录文件大小、SHA-256、关联批次和 manifest。
- 通过独立进程重新验证持久文件。

## 2. 23 表正式快照 dry-run

使用 `runtime/formal/metroflow.sqlite3` 运行只读 dry-run，未连接 PostgreSQL，
未执行任何目标端写入。

| 项目 | 结果 |
| --- | --- |
| 源快照大小 | 9,437,163,520 字节 |
| 源快照 SHA-256 | `ee434ab4f9fb514cb0e56e42fc880c5f151be7ec6a69fec21f035583032cda7c` |
| 快照快速检查 | `ok` |
| 源业务表 | 23/23 字段契约匹配 |
| 日期表 | 8 张 |
| 每张日期表覆盖天数 | 123 |
| 活跃会话 | 0，默认跳过 |
| dry-run 状态 | `source_snapshot_validated` |

关键行数：

| 表 | 源行数 |
| --- | ---: |
| `station` | 302 |
| `metro_line` | 14 |
| `station_line` | 373 |
| `edge` | 349 |
| `station_flow` | 3,788,892 |
| `station_daily` | 37,146 |
| `od_flow` | 267,318,222 |
| `od_daily` | 10,355,090 |
| `peak_daily` | 16,989,535 |
| `release_day` | 246 |
| `release_od_pair` | 90,901 |
| `release_peak_flow` | 181,679 |

8 张逐日对账表：

```text
calendar, batch_day, station_flow, station_daily,
od_flow, od_daily, peak_daily, release_day
```

### 2.1 单日小样本

从正式快照生成 `2017-05-04` 的闭合小样本：

| 项目 | 结果 |
| --- | --- |
| 样本大小 | 7,401,472 字节 |
| 样本 SHA-256 | `a25453001fc1b3c92712fb194ca127852d31c85710778d2fb3498461e9f7e429` |
| 源表结构 | 23/23 |
| 外键检查 | `ok` |
| 快速检查 | `ok` |
| `station_flow` | 30,804 |
| `od_flow` | 8,707 |
| `station_daily` | 302 |
| `od_daily` | 3,102 |
| `peak_daily` | 1,981 |
| dry-run 状态 | `source_snapshot_validated` |

## 3. 文件持久化

正式持久目录的独立验证结果：

- 清单对象：4
- 持久文件总大小：12,319,975,747 字节
- 源文件：2
- 报告：2
- 重启后状态：`ok`
- 检查文件：4/4
- 错误：0

每个对象均按 SHA-256 内容寻址保存。验证会检查对象存在、文件大小和完整摘要。

## 4. 本地测试

B PostgreSQL 契约测试：

```text
date and null conversion: passed
parent-before-child order: passed
PostgreSQL reserved identifiers: passed
23-table source contract: passed
persistent store survives recreation: passed
```

B 迁移模块：5/5 通过。

完整项目回归测试：19/19 通过。

## 5. 尚未执行

当前没有向 B 提供真实 PostgreSQL 登录凭据，因此以下操作尚未标记为完成：

- 9.4GB 源快照向 PostgreSQL 的完整网络迁移
- 真实目标端首次 INSERT
- 中断后 upsert 续跑实测
- PostgreSQL `date`、`timestamptz` 和长文本绑定的真实 RDS 验证
- PostgreSQL 目标端 23 表逐表对账
- PostgreSQL 目标端 8 张日期表逐日对账

小样本现在已具备真实目标端迁移入口 `postgres/B/run_sample.ps1`，但仍需数据库密码。

因此正式迁移状态保持“代码与源端验证完成，目标写入待凭据”，不能标记为
`passed`。

## 6. 正式执行

```powershell
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
$env:METROFLOW_PERSIST_ROOT = "D:\projects\5003\runtime\durable"
$env:METROFLOW_PG_DSN = "postgresql://metroflow_app@host:5432/postgres?sslmode=require"

python -m pip install -r postgres\B\requirements.txt
python -m postgres.B.cli --batch-size 5000
```

中断后：

```powershell
python -m postgres.B.cli --batch-size 5000 --resume
```

持久文件复验：

```powershell
python -m postgres.B.verify_persistence "D:\projects\5003\runtime\durable"
```

## 7. 交接

向 C/D 交接时必须同时提供：

- 最终迁移 JSON 报告
- 迁移检查点
- 源快照 SHA-256
- PostgreSQL 目标表数和对账结果
- 持久文件 manifest
- 重启验证输出

任何一项未通过，都不能把迁移状态改为 `passed`。
