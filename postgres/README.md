# PostgreSQL 初始化

本目录暂时只负责连接阿里云 RDS PostgreSQL，并创建：

- 项目账号：`metroflow_app`
- 项目数据库：`metroflow`

它不会创建业务表，也不会迁移数据。

## 运行

在仓库根目录执行：

```powershell
py -3 -m pip install -r postgres\requirements.txt
py -3 postgres\bootstrap.py
```

脚本会交互式要求以下信息：

- RDS 地址
- 端口，默认 `5432`
- SSL 模式，默认 `prefer`
- 管理数据库，默认 `postgres`
- RDS 管理账号和密码
- 项目账号密码

密码通过隐藏输入读取，不写入文件。本机 IP 必须已经加入 RDS 白名单。
