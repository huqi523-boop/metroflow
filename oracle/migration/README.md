# Oracle B 阶段数据迁移与文件持久化

负责人：Member B

本目录实现 B 成员的数据迁移和持久文件交付。数据库范围严格对应 A 的 `origin/main` 16 表 Oracle 基线。

## 已实现内容

- 使用 SQLite backup API 创建一致性数据库快照。
- 校验源数据库具备 16 表迁移所需的全部字段。
- 按父表到子表顺序迁移数据。
- 支持首次 INSERT 和中断后的幂等 `--resume` MERGE。
- 默认跳过活跃 `SESSION`，避免把旧登录会话带到 Oracle。
- 迁移后同步 4 个 Oracle 主键序列。
- 逐表对账源端、写入和目标行数。
- 对 `CALENDAR`、`BATCH_DAY`、`STATION_FLOW`、`OD_FLOW`、`OD_DAILY` 和 `RELEASE_DAY` 逐日对账。
- 将 `state/sources` 上传原件和报告复制到持久根目录。
- 持久对象按 SHA-256 内容寻址，并以原子替换方式写入。
- 生成 `manifests/files.json`，记录文件类别、摘要、大小、相对路径和关联批次。
- 提供重启后的清单和文件哈希验证命令。
- 生成独立 JSON 迁移报告，包含快照、逐表结果、逐日结果和文件持久化结果。

## 数据前置条件

```text
<state-dir>/metroflow.sqlite3
<state-dir>/sources/
```

默认报告来源包括：

```text
data/import_quality_report.json
<state-dir>/*report*.json
<state-dir>/*quality*.json
<state-dir>/*cleaning*.json
<state-dir>/*verification*.json
<state-dir>/reports/
```

可以通过 `--report-source` 添加其他受控报告。

## 临时源端核对

不连接 Oracle，仅冻结 SQLite 快照并计算逐表、逐日源端统计：

```powershell
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
python -m oracle.migration.cli --dry-run
```

该模式不会复制大文件，也不会修改 Oracle。

## 完整迁移

先在 A 的空 Oracle Schema 执行建表和索引脚本，再配置 `ORACLE_USER`、`ORACLE_PASSWORD`、`ORACLE_DSN`，然后运行：

```powershell
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
$env:METROFLOW_PERSIST_ROOT = "D:\projects\5003\runtime\durable"
python -m oracle.migration.cli --batch-size 5000
```

首次运行要求目标表为空。若迁移中断，保留已写入数据并使用：

```powershell
python -m oracle.migration.cli --batch-size 5000 --resume
```

`--resume` 使用主键 MERGE，不会重复追加相同事实。

默认不迁移旧登录会话：

```text
active SESSION rows are skipped by policy
```

如确需迁移，使用 `--include-sessions`。

## 文件持久化目录

```text
<persistent-root>/
  objects/
    ab/
      abcdef... <-- SHA-256 object
  manifests/
    files.json
  .manifest.lock
```

`files.json` 中的每条记录包含：

```text
sha256
object_key
relative_path
category
logical_name
size
batch_ids
original_path
persisted_at
```

文件先写入临时对象，完成 `fsync` 后再原子移动到最终 SHA-256 路径；清单也通过临时文件加原子替换写入。

## 重启后验证

```powershell
python -m oracle.migration.verify_persistence "D:\projects\5003\runtime\durable"
```

验证包括：

- 清单可读取
- 每个对象存在
- 文件大小一致
- SHA-256 一致
- 清单没有重复逻辑对象

## 迁移输出

```text
<state-parent>/backups/metroflow-pre-oracle-*.sqlite3
<state-parent>/exports/migration/migration-*.json
```

JSON 报告记录：

- 源库快照路径、大小和 SHA-256
- 每表源行数、迁移行数和目标行数
- 每个按日对账表的日期、行数、客流合计
- 文件持久化清单及校验结果
- 整体 `passed` / `failed_reconciliation` 状态

## 与应用的集成边界

本阶段提供可执行迁移和持久化模块，不替换当前 Python SQLite 访问层。C 接入 Oracle 时，应在新上传流程中调用 `PersistentFileStore.persist()`，再把返回的 SHA-256 和相对路径与批次关联。这样重启服务后仍能从持久清单恢复原件和报告。

## 当前验证状态

- SQLite 快照、字段映射、逐表与逐日统计逻辑：本地可测试
- 持久文件写入、清单生成和重启验证：本地可测试
- Oracle 实际迁移和对账：等待真实 A 环境及 B/C 约定

未连接 Oracle 时不得把结果标记为迁移完成。
