# Oracle B 阶段迁移与持久化验证报告

负责人：Member B

- 日期：2026-11-30
- 数据库基线：`huqi523-boop/metroflow` `origin/main` 提交 `d58a94e`

## 完成内容

- SQLite 一致性快照与 SHA-256 记录。
- 16 表基线字段契约校验。
- 按主外键依赖顺序迁移。
- 支持首次 INSERT 和中断后的主键 MERGE 恢复。
- 逐表行数对账。
- 6 个含业务日期表的分日行数和客流合计对账。
- 上传原件和报告的内容寻址持久化。
- 文件清单原子写入。
- 独立进程重启后文件和 SHA-256 验证。
- 默认跳过旧登录会话。
- 迁移后同步 Oracle 主键序列。

## 本地验证结果

已执行 B 阶段模块测试：

```text
test_date_and_null_boundary_conversion
test_merge_sql_keeps_reserved_column_names
test_persistent_store_survives_recreation
test_source_contract_and_daily_metrics
```

结果：4 项通过。

完整项目测试共 23 项通过。

使用 `runtime/test-state` 执行了真实 SQLite 快照和源端逐表、逐日统计：

- 快照大小：29,605,888 字节
- 快照 SHA-256：`a2ffcdac26af09db1d39a3ca63c585c4ef75097636c4bc8446230f30e606939f`
- 16 表字段契约全部匹配
- 6 个日期表生成逐日统计
- 旧 `SESSION` 采用跳过策略

该快照来自测试状态，不是正式生产迁移结果。

文件持久化测试：

- 持久化 6 个上传源文件和 1 个质量报告
- 每个对象使用 SHA-256 内容路径
- 批次摘要与 `batch_ids` 成功关联
- 新进程读取持久清单成功
- 重启验证结果：`status=ok`，`checked_files=7`，`errors=[]`

## 尚未完成

当前没有真实 Oracle 实例和服务凭据，因此以下操作尚未执行：

- 正式 9.4 GB SQLite 向 Oracle 的完整网络迁移
- 正式数据逐表、逐日目标端对账
- Oracle 目标表空库检查和首次 INSERT
- Oracle 中断恢复 MERGE 实测
- Oracle CLOB、DATE 和时区绑定的真实驱动验证
- 正式上传原件和报告复制到云端持久盘
- 服务重启后的云端文件恢复演练

因此 B 的代码和本地验证已完成，但正式迁移状态必须保持“等待 Oracle 环境”，不能标记为已迁移。

## 正式执行入口

```powershell
$env:METROFLOW_STATE = "D:\projects\5003\runtime\formal"
$env:METROFLOW_PERSIST_ROOT = "D:\projects\5003\runtime\durable"
$env:ORACLE_USER = "METROFLOW_APP"
$env:ORACLE_PASSWORD = "<由密码管理工具注入>"
$env:ORACLE_DSN = "<Oracle 服务名>"
python -m oracle.migration.cli --batch-size 5000
```

中断后：

```powershell
python -m oracle.migration.cli --batch-size 5000 --resume
```

重启后验证持久文件：

```powershell
python -m oracle.migration.verify_persistence "D:\projects\5003\runtime\durable"
```

## 交接条件

交给 C 和 D 时必须同时提供：

- 正式迁移 JSON 报告
- SQLite 快照 SHA-256
- Oracle 目标端逐表、逐日对账结果
- 持久文件清单 `manifests/files.json`
- 重启验证结果

任何一项未通过都不能进入应用切换阶段。
