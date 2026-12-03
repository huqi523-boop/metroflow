# MetroFlow A/B 向 C/D 的交付说明

交付日期：2026-12-03

本文件只记录 A、B 已经向 C、D 交付的内容、文件位置、数据状态和验证证据。
不包含 C、D 的后续任务、完成标准或交付要求。

## 1. 交付范围

| 项目 | 内容 |
| --- | --- |
| GitHub 仓库 | `https://github.com/huqi523-boop/metroflow` |
| A 交付分支 | `A` |
| A 交付提交 | `eb6ef99` |
| B 交付分支 | `B` |
| B 交付提交 | `364ed44` |
| 目标数据库 | 阿里云 RDS PostgreSQL 18.6 |
| 数据库名 | `metroflow` |
| Schema | `public` |
| 应用账号 | `metroflow_app` |

数据库密码、完整 DSN 和实例访问地址不进入 Git。这些运行凭据由项目负责人
通过受控渠道单独提供。

## 2. A 的交付

### 2.1 获取位置

A 的文件位于远端 `A` 分支的 `postgres/A/`：

```text
https://github.com/huqi523-boop/metroflow/tree/A/postgres/A
```

可以在已有仓库中只读取 A 分支：

```powershell
git fetch origin
git show origin/A:postgres/A/01_schema.sql
git show origin/A:postgres/A/DATA_DICTIONARY.md
```

### 2.2 文件和接收对象

| A 交付文件 | 接收对象 | 内容 |
| --- | --- | --- |
| `01_schema.sql` | C、D | 23 表 PostgreSQL DDL、主键、外键、唯一约束、CHECK、索引和 identity 列 |
| `02_verify_schema.sql` | C、D | 使用 `pg_catalog` 检查表、约束和索引的验证 SQL |
| `03_sync_sequences.sql` | C、D | 数据迁移后同步 6 个 identity 序列 |
| `install.py`、`install.bat` | D | 交互式连接 RDS 并执行建表与结构验证 |
| `requirements.txt` | C、D | A 交付脚本使用的 PostgreSQL Python 驱动依赖 |
| `DATA_DICTIONARY.md` | C | 23 表字段、类型、约束和关系说明 |
| `VALIDATION_REPORT.md` | C、D | 静态结构和真实 RDS 验证证据 |
| `docs/database_er.mmd` | C | 23 个实体、31 条关系的 ER 模型 |

### 2.3 已交付的数据库结构

| 结构 | 数量 |
| --- | ---: |
| 业务表 | 23 |
| 主键 | 23 |
| 外键 | 31 |
| 唯一约束 | 3 |
| CHECK 约束 | 37 |
| 二级索引 | 22 |
| identity 列 | 6 |
| ER 实体 | 23 |
| ER 关系 | 31 |

真实 RDS 中已观察到 23/23 张业务表。A 的验证结果为 PostgreSQL DDL 70 条语句
解析通过、A 契约测试 7/7 通过、项目完整测试 21/21 通过。

A 已明确保留以下 schema 语义：

- `public` Schema。
- 业务表名与 SQLite 应用模型一致。
- `rows`、`start`、`end`、`key`、`value`、`session` 等保留字使用正确标识符。
- `station_flow` 和 `od_flow` 使用可延迟的 batch-day 外键。
- identity 列允许迁移时写入显式 ID。
- `import_scope` 中未设置的日期边界使用 `NULL`。

DMS 浏览系统目录时可能出现 `permission denied for schema information_schema`。
该提示来自 DMS 元数据面板；A 的交付和验证脚本使用 `pg_catalog`，真实业务表数量
已经确认为 23。

## 3. B 的交付

### 3.1 获取位置

B 的代码位于 `B` 分支的 `postgres/B/`：

```text
https://github.com/huqi523-boop/metroflow/tree/B/postgres/B
```

当前本地 `mky` 分支与 `origin/B` 同步，提交为 `364ed44`。

### 3.2 文件、接收对象和用途

| B 交付文件 | 接收对象 | 内容 |
| --- | --- | --- |
| `schema_contract.py` | C | SQLite 与 PostgreSQL 的 23 表字段映射、类型转换、迁移顺序和 SQL |
| `cli.py` | C、D | 快照、迁移、续跑、逐表逐日对账和运行报告 |
| `file_store.py` | C、D | SHA-256 内容寻址、原子 manifest 和持久文件读取 |
| `verify_persistence.py` | D | 独立进程检查文件是否存在、大小一致和 SHA-256 一致 |
| `make_sample.py` | C、D | 生成单日或日期窗口的 23 表闭合 SQLite 样本 |
| `run_sample.ps1` | C | 连接 PostgreSQL 并迁移单日闭合样本 |
| `run_latest76.ps1` | B | 清空目标表后迁移最新 76 天；不是日常运行入口 |
| `resume_latest76.ps1` | B | 从中断检查点续跑最新 76 天迁移 |
| `README.md` | C、D | 迁移、续跑、对账和持久文件说明 |
| `VALIDATION_REPORT.md` | C、D | 正式迁移、逐日对账、持久文件和测试证据 |
| `.env.example` | C、D | PostgreSQL 连接和持久目录变量名称 |
| `requirements.txt` | C、D | `psycopg` 驱动依赖 |

### 3.3 已迁入 PostgreSQL 的数据

B 的正式范围为：

```text
2017-06-17 through 2017-08-31
```

迁移结果：

| 检查 | 结果 |
| --- | ---: |
| 迁入业务表 | 23/23 |
| `station_flow` | 2,341,104 行 |
| `od_flow` | 167,655,691 行 |
| `station_daily` | 22,952 行 |
| `od_daily` | 6,535,331 行 |
| `peak_daily` | 10,737,201 行 |
| `calendar` | 123 天 |
| 日期表逐日对账 | 655/655 通过 |
| `app_user` | 0 |
| `session` | 0 |

最终迁移报告状态：

```text
status = passed
completed_tables = 23
all_table_counts_match = true
all_daily_totals_match = true
```

正式迁移报告是运行产物，不在 Git 中。当前位置为：

```text
D:\projects\5003\runtime\exports\migration-latest76-target\migration-20261202T183916Z.json
```

### 3.4 已交付的文件持久化结果

B 已把 2 个源文件和 3 份报告写入持久文件根目录，共 5 个对象。清单记录的
总大小为 `12,320,243,735` 字节。

持久目录结构：

```text
<persistent-root>/
  objects/<sha-prefix>/<sha256>
  manifests/files.json
  .manifest.lock
```

当前运行产物位置：

```text
D:\projects\5003\runtime\durable
```

重启后的独立验证结果：

```text
status = ok
checked_files = 5
errors = []
```

5/5 个对象的存在性、大小和 SHA-256 均一致。

### 3.5 数据限制

最新 76 天窗口内包含两个论文标记的严重不完整日期：

```text
2017-06-27
2017-06-28
```

两天在源端和目标端一致，因此迁移对账通过；业务分析和展示中仍应标记或排除。

`app_user` 和 `session` 当前均为 0。`calendar` 保留完整 123 天，但客流事实和
发布日期范围仅为最新 76 天，不能把数据库中的日期维度误写为完整 123 天客流。

### 3.6 B 的验证证据

| B 验证项 | 结果 |
| --- | --- |
| B PostgreSQL 契约测试 | 7/7 通过 |
| 项目完整测试 | 21/21 通过 |
| 源快照快速检查 | `ok` |
| 源快照外键检查 | `ok` |
| 23 表计数对账 | 全部通过 |
| 8 张日期表逐日对账 | 655/655 通过 |
| 持久文件重启验证 | 5/5 通过 |

## 4. Git 与实际运行产物

| 内容 | 是否在 Git |
| --- | --- |
| A 的 DDL、验证脚本、数据字典和说明 | 是，`A` 分支 |
| B 的迁移、对账和持久化代码 | 是，`B` 分支 |
| SQLite 正式库、76 天快照和原始 CSV | 否 |
| PostgreSQL 数据库中的业务数据 | 否，位于 RDS |
| 迁移 JSON 报告 | 否，位于本机运行目录 |
| `runtime/durable` 持久文件和 manifest | 否，位于持久文件目录 |
| 数据库密码和完整 DSN | 否，不进入 Git |

因此，C/D 从 Git 获得的是模式和代码；数据库内容、迁移报告和持久文件由项目
负责人按受控渠道单独提供，不能通过重新运行清库迁移脚本代替交付文件。

## 5. 交付边界

- A 的交付结束于 PostgreSQL 表和结构验证，不包含应用查询层改造。
- B 的交付结束于最新 76 天数据迁移、对账和持久文件验证，不包含 Web 接口切换。
- A 和 B 都没有把 SQLite 应用直接改成 PostgreSQL 运行时实现。
- A 和 B 都没有向 Git 提交数据库密码、完整连接串、原始数据或持久文件对象。
- `run_latest76.ps1` 会清空 23 张 PostgreSQL 表，仅属于 B 的迁移操作记录，
  不是日常启动或部署脚本。
