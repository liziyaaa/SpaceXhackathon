# Watcher W1-A · 复现出厂固件构建

[入口任务](../../firmware/entry/README.md) · [Seeed 上游](https://github.com/Seeed-Studio/SenseCAP-Watcher-Firmware) · [厂商安装与备份说明](https://github.com/Seeed-Studio/SenseCAP-Watcher-Firmware/blob/8e37f7ccd3d836bb99f483e0f6e74e8252406644/examples/factory_firmware/docs/installation_CN.md)

**目标**　在没有设备时，先验证 ESP32-S3 侧构建环境。2026-12-28 的 Windows 构建记录显示，厂商 `factory_firmware` 1.1.7 配合 ESP-IDF **v5.2.1** 编译通过。尚未刷写、验证串口、部署猜拳模型或完成手势识别。视觉芯片和自定义模型另行验证。

## 1. 准备工具

按 [Espressif v5.2.1 安装说明](https://docs.espressif.com/projects/esp-idf/en/v5.2.1/esp32s3/get-started/index.html) 安装 Git、ESP-IDF 及 ESP32-S3 工具链。Windows 可使用该版本的 ESP-IDF PowerShell，Linux 或 macOS 在对应 SDK 目录运行 `. ./export.sh`。已有其他版本时只切换当前终端。首次下载子模块和托管组件需要联网。

```sh
idf.py --version
python --version
xtensa-esp32s3-elf-gcc --version
cmake --version
ninja --version
```

先确认第一行是 `ESP-IDF v5.2.1`。已有构建使用 Python 3.11.2、GCC 13.2.0、CMake 3.24.0、Ninja 1.11.1。优先使用该 IDF 管理的工具，其他版本未在本项目验证。

## 2. 固定厂商源码版本并构建

在 SlideX 仓库之外选一个新的开发目录。下列 PowerShell 命令从该目录开始，任一步失败时停止。首次 `set-target` 会重建配置，已有项目先保存自定义设置。

```powershell
git clone https://github.com/Seeed-Studio/SenseCAP-Watcher-Firmware.git watcher-sdk
Set-Location watcher-sdk
git switch --detach 8e37f7ccd3d836bb99f483e0f6e74e8252406644
git submodule update --init
git rev-parse HEAD
git submodule status
Set-Location examples/factory_firmware
idf.py set-target esp32s3
idf.py build
Get-Item build/factory_firmware.bin | Select-Object Name,Length
```

预期 `HEAD` 与命令中的完整提交一致。子模块行首为 `-` 表示尚未初始化，`+` 表示版本不符。先排查本地改动，再重试初始化。两条 `idf.py` 构建命令均应退出 0。参考产物 `factory_firmware.bin` 为 7,449,152 字节，配置与依赖变化可能影响体积。日常修改一般只需在工程目录执行 `idf.py build`。

| 症状 | 优先检查 |
| --- | --- |
| `python` 打开应用商店，或找不到 `idf.py` | 重新打开对应版本的 IDF 终端，运行 `Get-Command python,idf.py`，确认使用 IDF 的解释器和工具目录 |
| 找不到编译器或命中别的 SDK | 核对 `IDF_PATH`、`IDF_TOOLS_PATH` 和安装时选的芯片目标。不要为一个项目卸载其他版本 |
| 首次配置卡在组件下载 | 检查到 GitHub 和 Espressif 组件源的网络及证书，保留首条错误、版本和失败组件名，再重试构建 |
| 电脑只供电或串口无输出 | 核对数据线、底部 USB-C 数据口和驱动。背面端口只供电。可能出现两个 UART，按厂商说明区分 ESP32-S3 与 Himax，不固定假设串口编号 |

## 3. 上板前停在这里核验

确认板型、借用及写入许可、原固件、实际分区表和恢复方案。按对应硬件的厂商文档备份并核验 `nvsfactory`，保存在仓库外受控位置。禁止全片擦除。只有确认应用分区兼容且允许写入时才考虑厂商介绍的 `app-flash`。不要把其他 ESP32-S3 示例直接写到 Watcher。

厂商仓库声明 Apache-2.0。二次开发保留必要许可和修改声明，子模块、模型与素材分别核实使用条件。提交自研改动与复现步骤，排除厂商完整工程、设备备份和构建产物。
