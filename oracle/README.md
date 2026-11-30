# Oracle 阶段目录

Oracle 相关交付按负责人分为两个并列目录：

| 目录 | 负责人 | 内容 |
| --- | --- | --- |
| `A/` | Member A | 项目用户、安全连接、16 表 DDL、约束、索引、数据字典和结构验证 |
| `B/` | Member B | 数据迁移、逐表逐日对账、文件持久化和重启追溯 |

A 和 B 都以 `huqi523-boop/metroflow` 的 `origin/main` 提交 `d58a94e` 为 16 表模式基线。

## A 阶段入口

```text
oracle/A/README.md
```

## B 阶段入口

```text
oracle/B/README.md
```

B 的 Python 命令需要在仓库根目录执行：

```powershell
python -m oracle.B.cli --help
python -m oracle.B.verify_persistence --help
```
