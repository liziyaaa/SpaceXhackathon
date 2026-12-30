# 新电脑第一次运行 SlideX

[文档地图](../README.md) · [Watcher](Watcher开发环境.md) · [XIAO](XIAO开发环境.md) · [运行环境区别](../../server/README.md)

以下命令从仓库根目录执行。使用 Git 和带 `venv` 的 Python 3.10–3.13，推荐 3.13。无网络、没装 Python 也能先下载[离线演练](../../simulations/README.md)。已有工作副本时先看 `git status --short --branch`，不在有他人改动的目录强制切换分支。

## 路线 A · 我只想试制卡

```powershell
py -3 server/启动演示.py
```

macOS/Linux 用 `python3 server/启动演示.py`。脚本在系统临时目录创建 `sxai-photo-lab` 环境，第一次从软件源安装依赖。终端打印 `SlideX` 和地址后保持窗口开启。打开 [本机填图](http://127.0.0.1:8786/card/)，用仓库[示例图片](../../server/sample/entry.jpg)选图、缩放、拖动，分别保存横版和竖版。核对[尺寸表](../../server/public/README.md)，在终端按 `Ctrl+C` 退出。

## 路线 B · 我需要改代码

项目环境与上面的临时环境各自独立。下列命令不依赖 PowerShell 激活脚本，也不改全局 Python。若只做文档，直接用 `py -3 tools/check.py --docs-only` 或 `python3 tools/check.py --docs-only`，无需安装第三方包。

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
.\.venv\Scripts\python.exe tools/check.py
.\.venv\Scripts\python.exe -B server/demo.py
```

**macOS / Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements.txt
.venv/bin/python tools/check.py
.venv/bin/python -B server/demo.py
```

检查工具先验文档，再分进程运行三组隔离测试。失败时先看首个报错，按[联调指南](../05-联调与测试/README.md)单跑失败组。最后一行启动与路线 A 相同的回环预览。无需设备令牌、管理员口令、Gunicorn、数据库配置或 Node 构建。每次只起一个预览进程。

## 快速排错

| 看到什么 | 怎么处理 |
| --- | --- |
| Python 版本不对或模块找不到 | Windows 用 `py -0p` 查看可用解释器，创建时可用 `py -3.13`。用同一环境的 `python -m pip check` 检查依赖。Linux 可能需要发行版对应的 venv 包 |
| 隔离测试提示 `No usable temporary directory` | 检查磁盘空间和临时目录写入权限。Windows 路线 B 已建好虚拟环境时，可在新的 PowerShell 窗口、仓库根目录执行 `$env:TMPDIR=(Resolve-Path .\.venv).Path`，再运行 `.\.venv\Scripts\python.exe tools/check.py`。关闭窗口后设置失效，无需调整系统权限 |
| 安装包下载失败或长时间停滞 | 确认软件源可达、版本支持和网络证书。在环境中用 `python -m pip install --no-cache-dir --only-binary=:all: --timeout 30 --retries 2 -r server/requirements.txt` 重试。缺少适配包先核对平台和解释器，不要关闭证书检查 |
| 8786 被占用 | PowerShell 先执行 `$env:SPACEXAI_DEMO_PORT='18787'` 再启动，POSIX 可在启动命令前加 `SPACEXAI_DEMO_PORT=18787`。按终端实际地址访问 |
| 手机打不开电脑的回环地址 | `127.0.0.1` 指设备自身。用[公开制卡页](https://spacex.laowo.online/card/)试手机。演示服务不要监听公网 |
| 找不到真实扫码页面 | 本地预览只验证制卡和示例看板。当前服务由临时数据库测试覆盖。公网演练需另安排空场窗口，见[联调指南](../05-联调与测试/README.md) |
| 运行图形模拟器时报 Tk 错误 | 仅受控联调者需要 Tk。先在同一解释器下确认 `import tkinter` 和 Pillow 可用。切勿用启动真实模拟器来试依赖 |
