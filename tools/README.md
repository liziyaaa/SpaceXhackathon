# 仓库自检

[开发环境](../docs/03-开发环境/README.md) · [测试覆盖](../docs/05-联调与测试/README.md) · [协作流程](../CONTRIBUTING.md)

从根目录运行以下命令。请用自己的 Python 3.10+ 解释器替换 `python`。预览本地未提交文档时也可以运行。工具依赖 Git 工作副本，直接下载的源码 ZIP 请先改用 `git clone`。

| 命令 | 检查范围 |
| --- | --- |
| `python tools/check.py --docs-only` | 标准库即可。检查 Markdown 内联相对链接、大小写、代码围栏、JSON/JSONL 示例、四套模板尺寸以及几种不应公开的凭据特征 |
| `python tools/check.py` | 再分进程运行设备、正式服务、旧演示三组测试。先安装 `server/requirements.txt` |

成功退出码为 0。错误信息给出文件和行号，不回显疑似凭据。工具以 Git 跟踪文件和未忽略的新文件为准，读取工作区当前内容。先暂存准备提交的文件，再在干净副本复验，避免链接指向只在开发机存在的文件。

检查不访问外站，不校验锚点、原始 HTML 链接、Mermaid 渲染或图片授权。少量模式匹配无法代替人工隐私审查。更改导出规格时同步修改 [check.py](check.py)、[模板表](../server/public/README.md)、设备文档和服务测试。测试中不存在真实设备令牌或公网开局步骤。

[GitHub Actions](../.github/workflows/check.yml) 在面向 `main` 的 PR 和主分支推送时运行，也可在工作流进入默认分支后手动运行。仅授予读取权限，不部署、不连接现场设备。硬件演练另见[演练说明](../simulations/README.md)。
