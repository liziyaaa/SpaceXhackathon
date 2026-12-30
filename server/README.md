# SlideX｜双格纪念照和运营看板

HTTPS 服务支持两端独立上传 JPEG，自动配成同一局。见[双设备接入说明](设备照片上传接口.md)。电脑可用 `py -3 server/simulator.py` 模拟入口和出口，默认生成两张标注局号的测试图。仅模拟设备，现场相机和游戏事件未接入。

## HTTPS 服务

公网入口使用 `live:application`，当前流程**没有工作人员确认环节**。

- **玩家首页 `/`**：项目介绍和四位取图码输入框。凭码即可下载本局相册。
- **制作纪念卡 `/card/`** 可直接选择本机照片。扫码或输码进入 `/take/` 后会自动填入同局照片。拖动、缩放和替换只在浏览器内完成，导出 2400 × 1600 PNG，服务器上的原图不变。
- **管理员 `/ops/`**：登录后自动显示最新一局的四位码和 90 秒二维码，保留手动生成插画示例的按钮和取图统计。
- **运营看板 `/ops/board/`**：同一管理员会话下打开，滑行、玩法和设备仍为模拟数据。
- **取图页 `/take/`**：扫码或输码后直接显示本局相册，可下载两张图和双格卡，也可随时删除。

一局从出码起 24 小时有效。二维码只在 90 秒内可用，失效后仍可凭四位码在首页下载。同一局的四位码在有效期内可被多个浏览器使用，领取只计一次。输错取图码按来源 IP 限流，5 分钟内累计 8 次后暂停。

- 使用 Python 3.10+ 和 `requirements-live.txt`。通过进程环境传入裸域名 `SX_HOST`、私有可写目录 `STATE_DIRECTORY`、随机密钥 `SX_SECRET`，以及管理员口令的 SHA-256 十六进制摘要 `SX_OPS`。口令用 `secrets.token_urlsafe(24)` 生成，不能使用人选短密码。轮换时一并更换密钥，使旧会话失效。旧环境变量 `SX_DESK` 不再使用。
- 在服务目录中运行 `python live.py init` 建表。**从旧版本升级时必须先对现有数据库执行一次 `init`**，新增 `rounds` 和 `grants` 两张表；旧 `albums` 表不再读写。用 `gunicorn -b 127.0.0.1:8051 -w 2 live:application` 启动。HTTPS 代理须强制重设 Host、X-Forwarded-Proto 和 X-Real-IP，限制请求体为 16 KiB，禁止直接公开后端端口。
- 定时访问本机代理的 `/health/` 或在同一环境执行 `python live.py clean` 回收过期数据。读取时也会核验有效期。SQLite 目录须在发布目录之外，只允许服务进程访问。
- 分别运行 `python check_live.py -v` 和 `python check_devices.py -v`，在临时目录验证领取权限、双端上传、重传、超时和删除。`live.py init` 同时创建设备、配对、图片和展示表，设备令牌需单独配置。

[SlideX 纪念卡模板](public/frame.png)

## 本地演示

`demo.py` 提供本机填图和看板预览，保留旧版接口以运行回归测试。扫码和凭码领取请用 `live.py` 加 `check_live.py` 验证。

以下命令从仓库根目录执行。Windows 已验证 Python 3.13。首次安装依赖需要联网，依赖放在系统临时目录下独立的 sxai-photo-lab 环境中。

~~~powershell
py .\server\启动演示.py
~~~

Linux 或 macOS 使用 `python3 server/启动演示.py`。需要 Python 的 venv 模块。若 8786 已占用，可设置环境变量 `SPACEXAI_DEMO_PORT`，下方访问链接的端口也要相应替换。

1. 在[本地填图页](http://127.0.0.1:8786/card/)选择两张照片，调整位置和缩放后保存。
2. 打开[运营看板](http://127.0.0.1:8786/ops/)，点击柱子、切换今日与昨日、手动刷新。
3. 在启动终端按 Ctrl+C 关闭。已下载的文件会保留。

## 本地验证

启动脚本准备好依赖后，在项目根目录运行。测试不接外部服务或数据库。

~~~powershell
& "$env:TEMP\sxai-photo-lab\Scripts\python.exe" -B .\server\test_demo.py
~~~

也可以在独立虚拟环境中运行测试。

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements.txt
.venv/bin/python -B server/test_demo.py
~~~

- `test_demo.py` 6 项通过，覆盖旧演示流程的拒绝同意、非演示图、重复场次、两人扫码、错误码、取消、删除和过期。
- `check_live.py` 覆盖新流程：首页与后台隔离、未登录 401、会话撤销、出码校验、扫码即取、另一设备无权限、凭码下载、输错限流、二维码过期后仍可凭码、整局过期、取消和登录限流。
- 未测手机真机、微信内置浏览器、实际相机、网络延时、线上安装、生产账号权限、服务器容量或多人并发。试用时只展示模拟样图。

**请勿公开本机演示。** demo.py 只绑定 127.0.0.1，签发演示侧台 Cookie 的入口和示例统计无需登录。该入口只适用于单机、单进程内存验证。公网使用上方独立服务。
