# Oracle A 阶段验证报告

- 日期：2026-11-30
- 基线：当前应用 `schema.sql`（23 张业务表）
- 目标分支：`mky`

## 1. 完成范围

- 当前应用业务表数：23
- Oracle 建表 DDL：23 张
- 主键约束：23 个
- 外键约束：31 个
- 唯一约束：3 个
- CHECK 约束：37 个
- 二级索引：22 个
- 主键序列：5 个
- ID 触发器：5 个
- 项目用户创建脚本：1 个
- 安全连接检查脚本：1 个
- Oracle 约束冒烟测试：1 个
- ER 图：当前 `docs/database_er.mmd` 已覆盖 23 个实体和 31 条关系，无需新增重复文件
- Oracle 数据字典：1 份

## 2. 静态验证

已执行：

```powershell
python -B -m unittest tests.test_oracle_schema_contract -v
python -B -m py_compile oracle\A\connection_check.py oracle\A\smoke_test.py tests\test_oracle_schema_contract.py
python -B -m unittest discover -s tests -v
node --check static/app.js
node cloudflare/test.mjs
```

结果：

- Oracle 结构契约测试：8 项通过
- 项目完整测试：26 项通过
- Python 语法检查：通过
- `python-oracledb` 3.4.2 在隔离 `.venv` 中安装并成功导入
- 前端语法检查：通过
- Cloudflare 测试：通过

## 3. 未验证范围

当前没有实际 Oracle 实例和服务凭据，因此以下操作尚未执行：

- 在 OCI 创建或连接自治数据库
- 在真实数据库执行 `00_create_app_user.sql`
- 创建实际项目用户
- 在真实空 Schema 执行 23 表 DDL
- 校验 Oracle 编译器对全部 DDL 的接受结果
- 运行真实连接检查
- 运行真实约束冒烟测试
- 核对执行后的 23 表、31 外键、22 索引和 5 触发器

不得把本报告解释为“Oracle 数据库已经创建”或“脚本已在 Oracle 成功执行”。

## 4. 启动真实验证所需输入

- OCI 区域与自治数据库服务名
- 数据库版本
- Thin TLS 或 mTLS Wallet 连接方式
- 可创建用户和执行 DDL 的管理账户
- 为项目用户分配的表空间与配额
- B/C 对 `IMPORT_SCOPE` 空日期边界和保留字字段别名的确认

密码、私钥和 Wallet 必须由账号持有人通过受控环境注入，不写入 Git 或交给 AI。

## 5. 交给 B/C 的结论

- B 可以按 `STATION`、`CALENDAR`、`BATCH`、`RELEASE` 等父表优先顺序准备迁移。
- B 必须保留原始 ID；导入后运行 `05_sync_sequences.sql`。
- C 必须处理 `DATE`、`TIMESTAMP WITH TIME ZONE`、`CLOB` 和保留字字段的转换。
- `IMPORT_SCOPE` 使用 `NULL` 表示未设置的日期边界。
- A 交付已覆盖当前应用的线路、车站线路、日汇总、高峰、版本汇总和多用户权限表。
