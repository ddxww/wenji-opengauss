# 问迹后端启动与联调

后端用 Python 3.13.5、Flask 3.1.3。在 Windows 上通过 JPype 1.7.1 加载 openGauss JDBC 6.0.0（`opengauss-jdbc-6.0.0-og.jar`，驱动类 `org.opengauss.Driver`）。JPype 使用本机的 64 位 Java 运行时，数据库服务器为云端的 openGauss 5.0.1。框架和桥接包的版本见依赖文件，实际连库后的服务器与驱动版本由验证命令打印。 [Flask 发布信息](https://pypi.org/project/Flask/3.1.3/) · [openGauss JDBC 驱动加载说明](https://docs.opengauss.org/en/docs/latest/ograc/developer_guide/jdbc/loading_the_driver_jdbc.html)

JPype 1.7.1 在 Windows 的中文安装路径下可能无法加载本机库。将虚拟环境放到纯英文路径，项目源文件可留在当前目录。本机已配置 `%TEMP%\wenji-python`。从仓库根目录启动 PowerShell，执行下面前两行选定 Python，首次安装时再执行后两行。 [JPype 路径问题](https://github.com/jpype-project/jpype/issues/1380)

```powershell
$wenjiVenv = Join-Path $env:TEMP 'wenji-python'
$wenjiPython = Join-Path $wenjiVenv 'Scripts/python.exe'
python -m venv $wenjiVenv
& $wenjiPython -m pip install -r ./backend/requirements.txt
```

首次配置时将 `.env.example` 复制为同目录的 `.env`。填入云端数据库地址、`wenji` 数据库账号和凭据、`-og.jar` 路径。Java 不在系统配置中时填写 `WENJI_JVM_DLL`，例如本机 DBeaver 安装目录里的 `jre/bin/server/jvm.dll`。连接加密选项按实验服务器配置填写。`.env` 与本机驱动包都已设置为 Git 忽略项。

## 验证数据库

以下命令分别检查本机驱动、实际数据库登录和提交后的写入读回。

```powershell
& $wenjiPython -m backend.check_db --driver-only
& $wenjiPython -m backend.check_db
& $wenjiPython -m backend.check_db --write
```

写入验证仅针对 `wenji`。程序在配置的 schema 创建随机命名的测试表，使用绑定参数插入一行并提交，再用独立连接读回同一值，最后删除本次创建的测试表。运行这一步需要目标 schema 的建表权限。成功时输出 `rows_written` 和 `rows_read_on_new_connection` 均为 `1`。业务表按开发计划后续由两人各自负责。

## 启动并供队友访问

```powershell
# 本机开发
& $wenjiPython -m backend

# 两台电脑联调，将示例 IP 换成后端电脑可被队友访问的局域网 IP
& $wenjiPython -m backend --host 192.168.1.20 --port 5000
```

联调时由队友在自己的电脑先访问 `http://192.168.1.20:5000/api/v1/health`，看到 `data.status` 为 `up` 后，在终端设置 Vite 代理并重启 Vite。

```powershell
$env:WENJI_API_TARGET = 'http://192.168.1.20:5000'
npm run dev
```

浏览器从队友自己的 Vite 页面请求 `/api/v1/health`。健康接口仅验证 HTTP 连通，云端读写由上一节的命令验证。两台电脑分属不同网络时，需使用双方实际可达的网络地址。启动服务的终端可用 `Ctrl+C` 关闭。

### 在一台电脑运行 Vue 和 Flask

保持到云端 `127.0.0.1:26000` 的 SSH 隧道打开。若隧道在 Windows 监听 `12600`，本地 `backend/.env` 的 `WENJI_DB_HOST` 填 `127.0.0.1`，`WENJI_DB_PORT` 填 `12600`，`WENJI_DB_NAME` 填 `wenji`。运行完整流程需要能读写该库的数据库账号。仅在本机 HTTP 联调时，把 `WENJI_COOKIE_SECURE` 设为 `0`。

在仓库根目录启动本机 Flask，Vite 的 `WENJI_API_TARGET` 设为 `http://127.0.0.1:5000` 后重启前端。先用 `python -m backend.check_db` 验证数据库连接，再核对 [生成记录表结构](../sql/03_generation_results.sql)。在已建 01、02 两组表的测试库运行 `python -m backend.smoke_prompts`，验证目录编辑和删除、星标以及分类和标签统计。也已建 03 表时可加 `--extended`，覆盖历史版本恢复、模型和结果操作等。实际使用虚拟环境时，将 `python` 换成该环境的解释器。

## F01 账号接口

后端实现了接口规范 1.2.0 的 `/api/v1/auth/csrf`、`register`、`login`、`me`、`logout`。注册保存密码哈希，并在同一事务为该账号建立两个演示模型。测试账号在网页注册，数据库账号由后端使用。

首次部署使用 [账号和模型建表脚本](../sql/01_auth_tables.sql)。使用专用的 `WENJI_SECRET_KEY`，可通过 `python -c 'import secrets; print(secrets.token_hex(32))'` 在服务器生成并保存到 `backend/.env`。各后端进程使用同一个密钥。公网账号联调用 HTTPS，保留 `WENJI_COOKIE_SECURE=1`。

在已经安装依赖、配置 JDBC 和数据库连接的项目根目录运行：

```bash
python -m flask --app backend.app init-auth-db
python -m backend.smoke_auth
```

初始化命令适用于尚无 `app_user` 和 `ai_model` 的项目库。如果已存在这些表，先核对结构。验收命令用 Flask 测试客户端发出真实请求，连接配置中的数据库，创建一个随机命名的 `auth_test_` 账号，并验证重名、登录、会话读取和退出。测试账号与预置模型会留在实验库，随机密码只在进程内使用。浏览器随后经前端代理复验刷新与 Cookie 行为。
