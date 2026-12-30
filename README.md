![SlideX 像素锦鲤与成都夜景](assets/slidex.png)

# SlideX · 出口见

**三楼出拳，二楼揭晓。** 成都「洄游」黑客松 · Seeed Studio 硬件方向

入口和出口互相看不见。我们想让玩家带着一个悬念滑下去，等出口检测到人再揭晓这一局。愿意留影的玩家还可以把出拳和滑出的两个瞬间放进同一张成都夜景纪念卡。

[直接做一张卡](https://spacex.laowo.online/card/) · [凭码取图](https://spacex.laowo.online/) · [文档地图](docs/README.md) · [当前分工](docs/01-项目介绍/进度与分工.md) · [Agent 从这里开始](AGENTS.md)

## 第一次来，先选一件事

| 想做什么 | 从哪里开始 | 怎样算完成 |
| --- | --- | --- |
| 不装软件，体验制卡 | [自制纪念卡](https://spacex.laowo.online/card/)，任选一张本机图片 | 拖动、切换横竖版并保存 PNG。自选照片留在浏览器 |
| 没有板子，理解出口时序 | [离线演练](simulations/README.md)，下载后用浏览器打开 | 收到结果先等待，模拟到达只结算一次，试一次停止和复位 |
| 接手代码，验证开发环境 | [本地启动与测试](docs/03-开发环境/README.md) | 本机能填图，三个隔离测试进程都返回 `OK`，不占真实场次 |
| 现场值班或演示 | [现场操作](docs/06-现场操作/README.md) · [三分钟演示](docs/07-项目展示/README.md) | 知道如何验收、清屏和安全停止，断网时能切回离线演示 |

**当前可用**　自制卡、双设备照片接口、扫码直接领取、四位码补领、二楼展示屏和运营看板已上线。双端联调用过合成图。二维码从出码起有效 90 秒，四位码可用 24 小时，持码者能下载或删除本局相册。请勿公开真实领取信息。

**尚待实机验证**　Watcher 识别、两层通信、离槽检测、相机配对和声光彩带联动。下图为目标设计。实线为已有取图流程，虚线为现场接入计划。

```mermaid
flowchart LR
    A[三楼 Watcher] -. 本局结果 .-> B[二楼电脑]
    C[出口一体箱] -. 本地到达 .-> B
    B -. 只结算一次 .-> D[结果屏]
    A -. 入口照 .-> E[双设备客户端]
    B -. 出口照 .-> E
    E -->|授权后同局上传| F[照片服务]
    F --> G[侧台出码]
    G -->|扫码领取| H[手机制卡]
    I[手机自选照片] --> H
```

## 按分工接手

| 负责什么 | 操作指南 | 第一个可验证的结果 |
| --- | --- | --- |
| 三楼入口 | [Watcher 环境](docs/03-开发环境/Watcher开发环境.md) · [入口固件](firmware/entry/README.md) | 复现官方构建，记录板卡和手势拒识测试 |
| 二楼出口 | [物料](hardware/BOM.md) · [一体箱](hardware/exit/README.md) · [出口固件](firmware/exit/README.md) | 用假负载区分路过、重复遮挡和真实离槽 |
| 二楼电脑与相机 | [现场电脑](station/README.md) · [通信边界](docs/04-接口与协议/README.md) | 用同一局号核对入口和出口，丢链不重放 |
| 照片上传与后端 | [设备接口 v1](server/设备照片上传接口.md) · [服务运行](server/README.md) | 隔离验证两端任意顺序上传、重复块和取消 |
| 纪念卡与动画 | [页面和素材说明](server/public/README.md) | 核对四套模板、导出尺寸和减少动态效果 |
| 联调与项目维护 | [验收](docs/05-联调与测试/README.md) · [协作流程](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) | 交接时留下可复现命令、结果和未测项 |

## 在本机看页面

下列命令默认下载 `main`。**如果你正在审阅尚未合并的交接分支**，把第一行换成 `git clone --branch docs/project-guide https://github.com/liziyaaa/SpaceXhackathon.git`，这样才能一起下载新版文档和检查工具。已有工作副本就从仓库根目录执行最后一行。首次运行需联网安装依赖，推荐 Python 3.13。

```powershell
git clone https://github.com/liziyaaa/SpaceXhackathon.git
cd SpaceXhackathon
py -3 server/启动演示.py
```

macOS 或 Linux 使用 `python3 server/启动演示.py`。打开 [本机填图](http://127.0.0.1:8786/card/) 选择**一张**图片，点「保存纪念卡」。[本机看板](http://127.0.0.1:8786/ops/) 用于预览。按 `Ctrl+C` 停止。回环地址仅本机可用，勿对外开放或打印成现场二维码。

> **联调前先确认环境。** 本机演示保留旧接口。验证新版领取请走[隔离测试](docs/05-联调与测试/README.md)。双设备模拟器会访问真实服务、占用在途场次并改变统计。推送 GitHub 不会自动部署网站。
