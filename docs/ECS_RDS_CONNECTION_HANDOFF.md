# MetroFlow：杭州 ECS 连接香港 RDS 故障交接

记录日期：2026-12-04（北京时间）  
状态：未解决；ECS 到 RDS 外网 TCP 5432 连接失败。

本文根据用户在远程服务器执行的命令结果、阿里云控制台截图及口头确认整理。整理者未登录 ECS 或 RDS 控制台，未实际修改云端配置。本文不包含密码。

## 1. 目标与范围

将 MetroFlow 的网页及 Python 后端部署到现有阿里云 ECS，由 ECS 连接现有 RDS，使网站不再依赖个人电脑。当前阻塞点是数据库网络连接；公网网站入口、HTTPS、进程常驻及开机自启尚未在本次排查中完成验收。

```text
最终：访客 → ECS 公网网站入口 → ECS 上的 Python 后端 → RDS PostgreSQL
当前：杭州 ECS → 香港 RDS 外网 TCP 5432 → 连接超时
```

此项目运行时使用 psycopg 连接 PostgreSQL，不依赖本地 SQLite。启动会先检查数据库；连接失败就退出。程序当前监听 `127.0.0.1:8765`，数据库打通后仍需配置网站公网入口。

## 2. 已知环境与地址

| 项目 | 已知值及依据 |
| --- | --- |
| 本地项目 | `D:\DSC5003\metroflow_v3\MetroFlow-RDS-EN` |
| ECS 项目目录 | `C:\Users\Administrator\Desktop\MetroFlow-RDS-EN`，来自终端截图 |
| ECS 地域 | 华东1（杭州），可用区 K，来自控制台截图 |
| ECS 操作系统 | Windows Server 2022 数据中心版 64 位中文版 |
| ECS 配置 | 2 vCPU、2 GiB，来自控制台截图 |
| ECS 公网 IP | `47.110.141.58`，来自控制台截图；尚未独立核实实际出网是否经过其他 NAT |
| ECS 私网 IP | `172.29.123.254` |
| Python | `C:\Program Files\Python313\python.exe`；裸命令 `python` 未加入 PATH |
| RDS 地域 | 中国香港，可用区 D |
| RDS 实例 ID | `pgm-j6cqjtw57e54k1s6` |
| RDS 实例名称 | `5003-metroflow` |
| RDS 外网域名 | `pgm-j6cqjtw57e54k1s6vo.pg.cnhk.rds.aliyuncs.com`，已由控制台截图确认 |
| RDS 外网端口 | `5432`，已由控制台截图确认 |
| 排查时域名解析 IP | `47.86.136.240`；这是数据库目标 IP，不是 ECS 出口 IP，不应写死到应用配置 |
| 数据库名 | `metroflow`，项目默认值 |
| 数据库账号 | `metroflow_app`，项目默认值；实际密码由数据库负责人另行提供 |
| 资源账号关系 | ECS 和 RDS 属于不同阿里云账号，用户已确认 |

跨账号、跨地域支持使用 RDS 外网连接，不能把“账号不同”直接认定为超时原因。阿里云控制台账号与 PostgreSQL 数据库账号是两套概念。

## 3. 故障现象与已完成排查

### 数据库检查及应用启动

```powershell
& "C:\Program Files\Python313\python.exe" tools/check_rds.py
& "C:\Program Files\Python313\python.exe" app.py serve --port 8765
```

关键报错：

```text
Connecting to RDS (read-only)...
psycopg.errors.ConnectionTimeout: connection timeout expired
MetroFlow could not start: connection timeout expired
```

Python 和 psycopg 已能加载。当前错误不能证明密码错误，尚未完成数据库认证。

### ECS TCP 连通测试

```powershell
Test-NetConnection -ComputerName pgm-j6cqjtw57e54k1s6vo.pg.cnhk.rds.aliyuncs.com -Port 5432
```

用户提供的结果：

```text
RemoteAddress     : 47.86.136.240
RemotePort        : 5432
SourceAddress     : 172.29.123.254
PingSucceeded     : True
PingReplyDetails  : 约 41–42 ms
TcpTestSucceeded  : False
```

DNS 解析和 Ping 成功不代表 PostgreSQL 端口可达。`SourceAddress` 是本地网卡地址，不能用它确定经 NAT 后的公网出口。

### 配置核对与对照实验

| 检查项 | 结果 | 证据及限制 |
| --- | --- | --- |
| RDS 外网地址和端口 | 与测试命令一致 | 控制台截图确认 |
| RDS IP 白名单 | 用户确认已加入 ECS 公网 IP | 未收到实际白名单列表截图；接手者应核实保存值、对应实例及生效情况 |
| ECS 安全组 | 仅绑定 1 个普通安全组；出方向无自定义规则 | 控制台截图确认；普通安全组默认允许出站 |
| Windows 防火墙 | Domain / Private / Public 全部 `Enabled=False`，默认出站 `Allow` | PowerShell 截图确认；未由本次排查关闭防火墙 |
| 其他安全软件、云防火墙、网络 ACL、NAT/路由 | 未核实 | 不能据普通安全组结果排除这些因素 |
| 组员电脑对相同域名、端口测试 | 用户报告 `TcpTestSucceeded=True` | 未取得组员完整输出、测试时间、解析目标 IP；应补齐用于对照 |
| 实际公网出口 IP 查询 | 未成功 | 访问 api.ipify.org 的 HTTPS 和 HTTP 均失败，不能据此断定所有外网不可达 |

公网 IP 查询曾出现：PowerShell“基础连接已经关闭：发送时发生错误”、curl HTTPS `(35) Recv failure: Connection was reset`、curl HTTP `(56) Recv failure: Connection was reset`。HTTP 测试已使用 `-4 --noproxy "*" --max-time 15`。不要继续把该单一网站作为数据库连通的判断依据。

当前结论：数据库目标端口至少对组员来源可达；故障集中于杭州 ECS 的访问路径、实际来源放行或其他网络控制。具体拦截点尚未确定，不能断言是哪一项导致。

## 4. 接手后的排查顺序

1. **核实 RDS 白名单实际条目。** 在上述 RDS 实例内确认 `47.110.141.58` 已保存且生效，保留已有组员条目。当前走外网，不应以 `172.29.123.254` 替代公网出口地址，更不应把数据库目标 `47.86.136.240` 当成客户端来源。
2. **核实 ECS 实际出网路径。** 检查公网 IP/EIP、NAT 网关、SNAT、路由及云防火墙配置。控制台绑定公网 IP 不足以证明所有目标都使用该地址出网；如经过其他出口，RDS 白名单须使用实际出口 IP。
3. **补齐同时段对照测试。** ECS 和组员电脑分别运行下方命令，保存时间、解析 IP、RemoteAddress、TcpTestSucceeded。确认是否测试同一目标，而非仅凭“True/False”比较。
4. **检查额外的网络策略。** 普通安全组与内置 Windows 防火墙已核对，继续检查云防火墙、网络 ACL、第三方安全软件及相关拦截记录。不要盲目新增 ECS 入站 5432，ECS 在此是数据库客户端。
5. **无法定位时提交阿里云工单。** 请 ECS 与 RDS 两个账号的负责人协作，提供实例信息和同一时段的对照证据，要求核查实际源地址、RDS 白名单生效情况及链路丢弃位置。

对照测试命令（分别在两台机器执行）：

```powershell
Get-Date -Format o
Resolve-DnsName pgm-j6cqjtw57e54k1s6vo.pg.cnhk.rds.aliyuncs.com -Type A
Test-NetConnection -ComputerName pgm-j6cqjtw57e54k1s6vo.pg.cnhk.rds.aliyuncs.com -Port 5432 -InformationLevel Detailed
```

目前没有证据表明重启 ECS、重装 Python、修改 SQL 或增加连接超时时间可以解决问题。不应为排查将 RDS 白名单放宽到 `0.0.0.0/0`。

## 5. 连通后的验证与启动

在 ECS 的同一个 PowerShell 窗口内执行，密码从数据库负责人安全获取，不写入本文或代码仓库：

```powershell
Set-Location "C:\Users\Administrator\Desktop\MetroFlow-RDS-EN"
$env:METROFLOW_DB_HOST = 'pgm-j6cqjtw57e54k1s6vo.pg.cnhk.rds.aliyuncs.com'
$env:METROFLOW_DB_PORT = '5432'
$env:METROFLOW_DB_NAME = 'metroflow'
$env:METROFLOW_DB_USER = 'metroflow_app'
$env:METROFLOW_DB_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'RDS password' -AsSecureString)).Password

& "C:\Program Files\Python313\python.exe" tools/check_rds.py
```

检查通过后再启动：

```powershell
& "C:\Program Files\Python313\python.exe" app.py serve --port 8765
```

在 ECS 内的浏览器打开 `http://127.0.0.1:8765/`。网络打通后若出现认证或权限报错，应单独处理，不要继续按 TCP 超时排查。当前窗口设置的环境变量不是持久化服务配置。

本次连接修复的验收条件：

- ECS `TcpTestSucceeded=True`。
- `tools/check_rds.py` 成功完成，并记录结果。
- 应用启动成功，ECS 内浏览器能读取目录及业务数据。
- 记录根因、最终改动及测试时间；没有扩大无关访问权限。

数据库连通不等于网站已公网部署完成。后续仍需网站反向代理/公网入口、HTTPS、后台常驻、开机自启及外部浏览器验收。

## 6. 阿里云工单模板

```text
杭州 ECS 连接香港 RDS PostgreSQL 外网 TCP 5432 超时，
组员电脑连接相同域名、端口测试成功。

ECS 公网 IP：47.110.141.58
ECS 私网 IP：172.29.123.254
RDS 实例 ID：pgm-j6cqjtw57e54k1s6
目标域名：pgm-j6cqjtw57e54k1s6vo.pg.cnhk.rds.aliyuncs.com
排查时解析 IP：47.86.136.240
目标端口：TCP 5432
ECS 与 RDS 属于不同账号、不同地域。

已核对：RDS 外网地址和端口正确；用户确认白名单已加入 ECS 公网 IP；
ECS 仅绑定一个普通安全组，出方向无自定义规则；
Windows 防火墙三个配置均未启用。
ECS Ping 成功，TCP 测试失败；组员 TCP 测试成功。

请核查 ECS 实际公网出口、RDS 白名单生效情况及网络拦截位置。
附件补充：双方测试时间和完整输出、实际白名单截图、相关实例信息。
```

## 7. 内网备选方案与资料

当前无需因跨账号而立即迁移资源。如果另选内网方案，最直接的部署方式是在 RDS 所属账号、香港地域、同一 VPC 内部署应用 ECS，使用 RDS 内网地址并放行 ECS 私网 IP。仅在另一个账号下新购香港 ECS，不会自动内网互通。

保留现有跨账号、跨地域资源并走私网，需要专门配置 VPC 互通等网络方案，可能产生费用，属于另一个实施任务；本次未创建此类资源。

- [阿里云：跨账号访问 RDS](https://help.aliyun.com/zh/rds/how-can-an-ecs-instance-access-an-rds-instance-that-is-under-another-account)
- [阿里云：RDS PostgreSQL 外网地址](https://help.aliyun.com/zh/rds/apsaradb-rds-for-postgresql/apply-for-or-release-a-public-endpoint-on-an-apsaradb-rds-for-postgresql-instance)
- [阿里云：数据库连接失败排查](https://help.aliyun.com/zh/rds/apsaradb-rds-for-postgresql/what-do-i-do-if-i-fail-to-connect-to-an-apsaradb-rds-instance)
- [阿里云：安全组规则和默认行为](https://help.aliyun.com/zh/ecs/user-guide/security-group-rules/)

接手人完成后请在本文追加：根因、修改项、验收输出、遗留事项及负责人。
