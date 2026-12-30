# SlideX 单套物料清单

[硬件总览](README.md) · [入口试装](entry/README.md) · [出口试装](exit/README.md)

**数量按一条滑道、一个入口、一只执行箱和一台侧台电脑估算。** 交接时逐件核实领用数量、硬件版本和随附配件。SKU 供检索，接口以实物丝印、对应版本数据表及测量为准。

## 先准备桌面验证件

| 位置 | 器件 | SKU | 建议量 | 开盒先核对 |
| --- | --- | --- | --- | --- |
| 三楼 | [SenseCAP Watcher W1-A](https://www.seeedstudio.com/SenseCAP-Watcher-W1-A-p-5979.html) | 113991315 | 1 台 | 版本、供电、数据线、按键、原厂恢复条件 |
| 三楼 | 防滑支架、挡边或固定带 | 按实物配 | 1 套 | 夹持位置、视场、散热和抗倾覆 |
| 二楼 | 自带电脑 | 自备 | 1 台 | 蓝牙中心角色、USB 数据口、屏幕、音响、休眠策略 |
| 箱内 | [XIAO ESP32-S3](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) 普通版 | 113991114 | 1 块 | 天线、焊接针脚、USB-C 数据线，勿混用 Sense 接线图 |
| 箱内 | [Grove Ultrasonic Ranger](https://wiki.seeedstudio.com/Grove-Ultrasonic_Ranger/) | 101020010 | 1 个 | 优先核验 V2.0 的 3.3 V 供电和双向 SIG 电平 |
| 试验台 | 纸模、移动靶、尺、万用表、带限流的台架电源、假负载 | 自备 | 1 套 | 工具量程与负载额定值，电源可独立切断 |
| 跨层 | 可互访的局域网，必要时试 [LinkStar-H68K-1432 V2](https://wiki.seeedstudio.com/h68kv2_datasheet/) | 102110958 | 0–1 台 | 两层覆盖、接入点隔离、DHCP、天线和电源 |

## 试装执行箱前补齐

| 器件 | SKU | 建议量 | 接法与用途 |
| --- | --- | --- | --- |
| [RGB LED Ring 20 WS2813 Mini](https://wiki.seeedstudio.com/Grove-LED_ring/) | 104020128 | 1 个 | 低亮度起测，独立受保护供电，数据输入匹配电平 |
| [Grove Speaker](https://wiki.seeedstudio.com/Grove-Speaker/) | 107020001 | 1 个 | 首轮短提示音，核实模块供电和输入阈值 |
| [Grove Mini Fan v1.1](https://wiki.seeedstudio.com/Grove-Mini_Fan/) | 108020021 | 1 套 | 含匹配驱动、电机与扇叶，保护验证前保持断电 |
| Grove Button | 101020003 | 2 个 | 分别用作演出和复位，另备独立硬件停止装置 |
| 直流额定的保持型停止装置、独立复位和限时保护 | 按负载选型 | 1 套 | 硬件直接切断效果支路，断线异常、复电均不得自启 |
| 稳压电源、支路保护、电平转换、连接端子、Grove 转接线 | 按实测选型 | 1 套 | 按[电源预算](exit/README.md)核对峰值及电压降，市电适配器在箱外 |
| 绝缘壳、透明窗、隔网、系牢的轻带、风道和固定件 | 按纸模配 | 1 套 | 防伸手、防卷带、防外逸、减振，独立防坠和线缆应力释放 |

## 按需替换或增加

| 场景 | 候选 | SKU | 选择条件 |
| --- | --- | --- | --- |
| 授权取景 | [ET-S231-90 USB](https://www.seeedstudio.com/ET-S231-90-USB-Camera-p-6684.html) 1 个 | 100035502 | 优先直连电脑，纸靶核验视场、USB 线长、焦点和逆光 |
| 相机直连对测 | [reCamera 2002w 64GB](https://www.seeedstudio.com/reCamera-2002w-64GB-p-6249.html) 1 台 | 102991897 | 仅对测 BLE 与取帧并发，蓝牙规格不能证明现有系统已支持该流程 |
| 箱内语音 | [Grove MP3 V4](https://wiki.seeedstudio.com/grove_mp3_v4/) 1 套 | 107020129 | 配 TF 卡和匹配的无源扬声器，替代提示音模块，核实阻抗、功率及接口 |
| 入口备用 | [reTerminal D1001](https://wiki.seeedstudio.com/getting_started_with_reterminal_d1001/) 1 台 | 100058144 | Watcher 输入不可用时单独评估触屏应用，先确认板卡版本 |
| 更大显示 | HDMI 屏、线、底座及防倾倒件 | 自备 | 电脑屏幕视距不足且现场允许独立固定时再配 |
| 中段响度 | [Grove Loudness Sensor](https://www.seeedstudio.com/Grove-Loudness-Sensor.html) 1 个 | 101020063 | 可省。另需独立主控和电源，只取特征，无法安全布置则用离槽自评 |

现场交接时再带上备用 USB 数据线、绝缘端子、线槽、软垫桌夹和紧固工具。所有电压及电流数字都要与借到的实际板卡版本复核，不能按颜色猜测线序。
