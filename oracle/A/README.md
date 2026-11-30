# MetroFlow Oracle A 阶段交付

本目录是 A 成员“Oracle 建库与表结构转换”的交付。结构基线以仓库实际文件为准：

```text
huqi523-boop/metroflow
origin/main
d58a94e
schema.sql
```

仓库基线的 `schema.sql` 实际包含 **16 张表**。执行手册中的“17 张表”不是仓库基线，本交付不额外创建 `cleaning_run`。

## 当前状态

- Oracle DDL、约束、索引、序号和触发器脚本：已完成
- Oracle ER 图：原仓库 `origin/main:database_er.mmd` 已覆盖 16 表及全部关系，无需修改或新增
- Oracle 数据字典：已完成
- 项目用户与安全连接脚本：已完成
- 最小约束测试脚本：已完成
- 本地静态结构测试：已执行
- 真实 Oracle 实例建库和连接：尚未执行

当前没有获得实际 Oracle 实例、DSN、Wallet 或项目账号，因此不能声称脚本已在真实数据库运行。凭据不得写入仓库；实际执行由账号持有人在受控环境中完成。

## 目录

| 文件 | 用途 |
| --- | --- |
| `00_create_app_user.sql` | 由 DBA 创建非 DBA 项目用户和受限 Profile |
| `01_schema.sql` | 创建 16 张表、主外键、唯一约束和 CHECK 约束 |
| `02_sequences_triggers.sql` | 创建 ID 序列和兼容显式 ID 导入的触发器 |
| `03_indexes.sql` | 创建主要查询和外键访问索引 |
| `04_verify_schema.sql` | 校验 16 表、13 个二级索引、4 个序列和 4 个触发器 |
| `05_sync_sequences.sql` | 迁移显式 ID 后同步序列，避免后续主键冲突 |
| `connection_check.py` | 从环境变量安全连接并检查表数量 |
| `smoke_test.py` | 插入闭合最小样本，验证约束并全部回滚 |
| `DATA_DICTIONARY.md` | 16 张表的字段、类型、约束和用途 |
| `VALIDATION_REPORT.md` | 已完成验证、未验证项和 B/C 交接结论 |
| `.env.example` | 连接变量名和占位值，不含真实凭据 |

## 执行顺序

### 1. 由 DBA 创建项目用户

在工作区外的受控 SQLcl/SQL*Plus 会话中执行：

```text
@00_create_app_user.sql
```

脚本会交互式要求用户名、表空间、配额和隐藏密码。最终用户只获得：

- `CREATE SESSION`
- `CREATE TABLE`
- `CREATE SEQUENCE`
- `CREATE TRIGGER`

不会获得 `DBA`、`SYSDBA` 或 `UNLIMITED TABLESPACE`。

### 2. 使用项目用户创建结构

```text
CONNECT METROFLOW_APP@your_service_name
@01_schema.sql
@02_sequences_triggers.sql
@03_indexes.sql
@04_verify_schema.sql
```

DDL 应在空模式中执行。Oracle DDL 会隐式提交，不能假设失败后自动整体回滚；失败时必须根据已创建对象清单修复或重建测试用户。

### 3. 配置连接

复制 `.env.example` 中的变量名到受控环境，不使用真实密码作为示例：

```powershell
$env:ORACLE_USER = "METROFLOW_APP"
$env:ORACLE_PASSWORD = "<由密码管理工具注入>"
$env:ORACLE_DSN = "<自治数据库服务名>"
python -m pip install -r oracle/A/requirements.txt
python oracle/A/connection_check.py --expect-tables 16
```

如使用带密码的 mTLS Wallet，再设置：

```text
ORACLE_CONFIG_DIR
ORACLE_WALLET_DIR
ORACLE_WALLET_PASSWORD
```

不要把 Wallet、私钥、密码或完整连接字符串提交到 Git。`ORACLE_USER` 不得配置为数据库管理员账号。

### 4. 验证约束

在隔离的测试 Schema 中运行：

```powershell
python oracle/A/smoke_test.py
```

脚本覆盖 16 张表的闭合样本，并验证：

- `EDGE.A < EDGE.B`
- 客流不能为负
- 无效车站外键失败
- 时间必须位于 10 分钟边界
- 最后执行 `ROLLBACK`，不保留测试数据

B 完成显式 ID 数据迁移后运行：

```text
@05_sync_sequences.sql
```

## SQLite 到 Oracle 的类型约定

| SQLite | Oracle | 约定 |
| --- | --- | --- |
| `INTEGER` ID | `NUMBER(10,0)` | 保留原 ID，允许迁移显式写入 |
| 客流计数 | `NUMBER(12,0)` | 非负整数 |
| 来源/入库合计 | `NUMBER(18,0)` | 非负整数 |
| 分钟 | `NUMBER(4,0)` | `0..1430` 且能被 10 整除 |
| ISO 日期文本 | `DATE` | Python 读取为 `datetime.date` |
| 审计时间文本 | `TIMESTAMP(6) WITH TIME ZONE` | 保留时区语义 |
| 普通文本 | `VARCHAR2(..., CHAR)` | 按字符而非字节限制 |
| JSON 错误示例 | `CLOB` | `BATCH.ISSUES` 使用 `IS JSON` 校验 |
| 长日志文本 | `CLOB` | `NETWORK_LOG.DETAIL` |
| 坐标 | `NUMBER(12,9)` / `NUMBER(11,9)` | 避免浮点精度漂移 |

## B/C 必须遵守的接口约定

1. Oracle 空字符串等同 `NULL`。`IMPORT_SCOPE` 的起止边界在新模式中允许为 `NULL`，表示“未设置该边界”；不得把空字符串继续当作非空值。
2. `BATCH."ROWS"`、`BATCH_DAY."ROWS"`、`IMPORT_SCOPE."START"`、`IMPORT_SCOPE."END"` 和 `"SESSION"` 是 Oracle 保留字或关键字相关标识符，因此使用双引号。C 的 SQL 必须保持引号或通过别名转换。
3. B 迁移时可以写入原 `ID`。迁移结束后必须执行 `05_sync_sequences.sql`。
4. C 从 Oracle 读取的日期、时区和 `CLOB` 类型必须在 JSON 序列化前转换；不能把不可序列化的数据库对象直接返回前端。
5. 事实表插入继续使用延迟约束：先写 `BATCH_DAY`，同一事务内即可写入 `STATION_FLOW` 和 `OD_FLOW`。
6. Oracle 不会像 SQLite 一样自动为外键列建索引；本目录已显式创建主要访问索引。

## 与当前 `mky` 扩展表的区别

当前 `mky` 分支的 SQLite `schema.sql` 还包含线路、线路站点、日汇总、高峰、版本汇总和多用户表。这些表不属于用户指定的仓库 `origin/main` 基线，本 A 交付没有自行加入。待仓库基线正式升级后，再新增对应 Oracle 迁移。

## ER 图处理

原仓库已经有 `database_er.mmd`。核对结果如下：

- 原仓库 ER 图：16 个实体
- 原仓库 ER 图：18 条关系
- Oracle 基线：相同 16 个实体
- Oracle 基线：相同 18 条关系

Oracle 转换只调整物理类型和保留字标识符，不改变实体关系，因此不重复交付新的 ER 文件。数据库结构仍以仓库 `origin/main:database_er.mmd` 为准。

## 交付验收

空 Schema 成功执行 `01` 至 `03` 后，应满足：

| 项目 | 预期 |
| --- | ---: |
| 业务表 | 16 |
| 二级索引 | 13 |
| 主键生成序列 | 4 |
| ID 触发器 | 4 |
| 管理员权限 | 无 |

真实 Oracle 环境执行前，以上状态统一标记为“脚本已准备，未连接验证”。
