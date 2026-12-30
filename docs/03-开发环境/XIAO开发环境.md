# XIAO ESP32-S3 · 出口箱开发环境

[出口固件任务](../../firmware/exit/README.md) · [硬件方案](../../hardware/README.md) · [Seeed 板卡说明](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) · [引脚复用表](https://wiki.seeedstudio.com/xiao_esp32s3_pin_multiplexing/)

目标板为普通版 XIAO ESP32-S3，先核对实物是否为同一型号。建议第一轮沿用 Watcher 的 ESP-IDF v5.2.1 工具链，先构建两个独立示例。两块板的应用固件、引脚、Flash 布局不能混用。

## 1. 无板检查

按 [ESP-IDF v5.2.1 安装说明](https://docs.espressif.com/projects/esp-idf/en/v5.2.1/esp32s3/get-started/index.html) 准备 Git、ESP32-S3 编译工具与 Python。打开 ESP-IDF PowerShell，运行 `idf.py --version`，应显示 `ESP-IDF v5.2.1`。如未识别命令，参照 [Watcher 环境指南](Watcher开发环境.md) 排查当前终端。无需克隆 Watcher 工程。

以下命令在系统临时目录创建独立副本，不改动 SDK 原始示例，不需要连接串口。依次构建 [Hello World](https://github.com/espressif/esp-idf/tree/v5.2.1/examples/get-started/hello_world) 和 [NimBLE 外设](https://github.com/espressif/esp-idf/tree/v5.2.1/examples/bluetooth/nimble/bleprph)。

```powershell
$lab = Join-Path $env:TEMP ('slidex-idf-' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $lab
foreach ($example in 'get-started\hello_world','bluetooth\nimble\bleprph') {
    $name = Split-Path -Leaf $example
    $dest = Join-Path $lab $name
    Copy-Item -Recurse -Path (Join-Path $env:IDF_PATH "examples\$example") -Destination $dest -ErrorAction Stop
    Push-Location $dest
    try {
        idf.py set-target esp32s3
        if ($LASTEXITCODE) { throw "目标配置失败 $name" }
        idf.py build
        if ($LASTEXITCODE) { throw "构建失败 $name" }
        Get-Item "build/$name.bin" | Select-Object Name,Length
    } finally { Pop-Location }
}
```

预期两次均编译成功，分别得到 `hello_world.bin` 和 `bleprph.bin`。若找不到示例目录，先核对 `IDF_PATH`、SDK 版本及示例是否完整。若首个示例即失败，优先检查工具链和首条 CMake 错误。仅第二个失败时记录 NimBLE 配置和首条组件错误。保留版本和错误摘要即可，无需提交临时目录。

2026-12-30 在 Windows 使用 ESP-IDF v5.2.1 和 `esp32s3` 目标从临时副本构建，两个示例的 `set-target` 和 `build` 均退出 0。Hello World 应用为 219,824 字节，NimBLE 外设应用为 593,824 字节。未连接实板，未验证引脚、电源、BLE 收发或实际测距。

## 2. 拿到实物后

1. 记录板卡型号、Flash 与 PSRAM 配置、天线和原始固件，确认借用方允许写入，有备份和恢复路线。断开外部电源及全部执行负载。按厂商指导确认数据线、串口和下载模式，核对构建配置后才可按该板流程写入。未识别设备先检查 USB 数据线、端口、驱动与串口占用。
2. 先用 Hello World 核对启动和串口日志。再用 BLE 示例验证广播、电脑订阅、断开与重连。按 `Ctrl+]` 退出 IDF 串口监视。示例 GATT 数据库、默认配对方式不适合直接上线。部署前复核受信中心端、配对窗口、链路加密和操作权限。
3. 新建自研工程时，先实现[出口固件的移动靶和重复事件实验](../../firmware/exit/README.md)。XIAO ESP32-S3 走 BLE 传状态和事件，音效在本地播放。不要用蓝牙传输照片或连续音频。

## 如何记录结果

把主机系统、IDF 与编译器版本、目标、两个构建退出码及应用大小写入测试记录。另列实机串口、GATT 通信、传感器和假负载的单独结果，没做的项目明确标为未测。复用上游示例源码时核查具体文件的许可与第三方依赖声明。
