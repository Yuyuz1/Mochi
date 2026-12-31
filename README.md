# Mochi

一块 240 × 240 的桌面小屏。可以让 Mochi 在桌上眨眼、显示一张喜欢的照片，或在播放音乐时跟着节拍跳动。使用 **ESP32-C3 SuperMini（4 MB）** 和 **ST7789 SPI 彩屏**，可用 Windows、Android、iOS 和 macOS 助手控制，也可以直接使用小屏自带的网页。

[下载程序和固件](https://github.com/Yuyuz1/Mochi/releases/latest) · [接线图](previews/Mochi-wiring.svg) · [使用说明](使用说明.md) · [构建与更新](BUILD.md) · [版本记录](CHANGELOG.md)

![Mochi 的五个页面，从左到右依次为动态表情、时钟天气、自定义图片、番茄钟与音乐律动](previews/Mochi-gallery.png)

**v1.2.0 新增 [iPhone 和 iPad 真机 IPA](https://github.com/Yuyuz1/Mochi/releases/download/v1.2.0/Mochi-v1.2.0-iOS-Unsigned.ipa)。** 下载后用自己的 Apple 账号签名安装，Windows 用户可按[真机安装指南](apple/README.md#真机-ipa-安装)操作。已装 v1.1.2 固件的小屏无需重刷。

给小屏接上电源，通过蓝牙或 Wi-Fi 热点连接原生助手，即可用手机独立驱动[音乐律动](使用说明.md#音乐律动)。

| 音源 | 适用场景 |
| --- | --- |
| Android 10+「手机播放」 | 可分析允许采集的播放器声音，使用耳机也能律动。请先播放音乐，再返回 Mochi 授权 |
| Android 9+、iPhone、iPad、Mac「麦克风」 | 跟随手机外放、音箱或现场声音。建议在安静环境使用 |
| iPhone、iPad、Mac「本地音频」 | 在 Mochi 里打开未加密的本地音频，边播放边分析。可用耳机，无需麦克风权限 |
| Windows「默认输出」 | 继续通过 USB 或蓝牙同步电脑播放的声音 |

## v1.2.0 下载

[版本说明与 SHA-256 校验文件](https://github.com/Yuyuz1/Mochi/releases/tag/v1.2.0) · [升级已有设备](#升级已有设备)

| 平台 | 安装与连接 |
| --- | --- |
| [Windows x64](https://github.com/Yuyuz1/Mochi/releases/download/v1.2.0/Mochi-v1.2.0-Windows-x64.zip) | 解压后运行 `Mochi.exe`。默认用 USB，也可以[手动搜索蓝牙](desktop/README.md#连接小屏) |
| [Android 9+](https://github.com/Yuyuz1/Mochi/releases/download/v1.2.0/Mochi-v1.2.0-Android.apk) | [测试签名 APK](android/README.md)，可通过系统安装器安装。支持蓝牙和小屏热点 |
| [iPhone 和 iPad 真机 IPA](https://github.com/Yuyuz1/Mochi/releases/download/v1.2.0/Mochi-v1.2.0-iOS-Unsigned.ipa) | iOS / iPadOS 16 及以上。未签名，需先[签名安装](apple/README.md#真机-ipa-安装)，也可在 Mac 上[用 Xcode 运行源码](apple/README.md#从源码构建) |
| [macOS 13+](https://github.com/Yuyuz1/Mochi/releases/download/v1.2.0/Mochi-v1.2.0-macOS.zip) | 解压后打开 `Mochi.app`，支持 Apple 芯片和 Intel。采用临时签名，未经 Apple 公证。见 [Mac 使用说明](apple/README.md) |
| [iOS 模拟器 ZIP](https://github.com/Yuyuz1/Mochi/releases/download/v1.2.0/Mochi-v1.2.0-iOS-Simulator.zip) | 仅供 Mac 上的 iOS 模拟器使用。解压后把 `Mochi.app` 拖到已启动的模拟器中 |
| [ESP32-C3 固件](https://github.com/Yuyuz1/Mochi/releases/download/v1.2.0/Mochi-v1.2.0-ESP32-C3-4MB.zip) | 首次烧录和已有设备升级各有一份镜像，请按下方说明选用 |

苹果端的 [Xcode 工程](apple/)随源码提供。下载后可用 [SHA256SUMS.txt](https://github.com/Yuyuz1/Mochi/releases/download/v1.2.0/SHA256SUMS.txt) 核对原包，IPA 请在个人签名前校验。

**蓝牙需手动连接。** 小屏通电后广播 `Mochi`。在助手里点「搜索」，再点目标小屏旁的「连接」。首次无线配对时，按提示输入小屏显示的六位数字。断开、掉线或重启助手后，需要重新搜索和选择。

**新板的 Wi-Fi 热点默认密码为 `88888888`。** 知道密码的人可以通过网页控制小屏，请在首次使用时[修改热点密码](使用说明.md#修改热点密码)。同布局设备只升级应用分区会保留原有有效密码。

## 五个页面

| 页面 | 亮点 | 断开电脑后 |
| --- | --- | --- |
| [Mochi](previews/Mochi-faces.gif) | 手动选择乖巧、开心、好奇、害羞、惊讶或困困 | 循环播放所选表情，断电后记住选择 |
| [时钟天气](previews/Mochi-clock.png) | 湖畔背景随时段变化。天气支持手动城市、Windows 定位和可选的 IP 粗定位 | 继续走时，天气超过一小时未更新就隐藏。断电后需重新校时 |
| [自定义图片](previews/Mochi-desktop-photo.png) | 选择 JPG、PNG 或 WebP，裁切铺满或完整显示 | 保存一张静态图片，断电后仍能显示 |
| [番茄钟](previews/Mochi-focus-tests.png) | 默认专注 25 分钟，短休息 5 分钟，每 4 轮长休息 15 分钟 | 小屏独立计时，切换页面不打断。每段结束后手动开始下一段 |
| [音乐律动](previews/Mochi-music.gif) | 16 根频谱柱跟随当前音源，横线标出峰值 | 用手机或 Mac 的原生助手[开始律动](使用说明.md#音乐律动)，保持律动页在前台 |

**开机页面只有时钟、Mochi 和图片。** 番茄钟和音乐律动都从控制页手动开启。切换当前画面不会改变下次开机的选择。

<p align="center">
  <img src="previews/Mochi-desktop-face.png" width="72%" alt="Windows 助手的 Mochi 表情选择页">
  <img src="previews/Mochi-mobile-focus.png" width="18%" alt="手机端的番茄钟控制页">
</p>

所有预览图使用模拟数据。更多画面见[桌面助手](desktop/README.md)和[手机控制页](使用说明.md#开机亮度和手机控制)。

## 硬件接线

准备一块 ESP32-C3 SuperMini、一个 8 针 ST7789 240 × 240 SPI 屏幕、8 根连接线和一根可传输数据的 USB-C 线。**先断电，再按引脚标识接线。** 不同批次排针顺序可能不同。

| 屏幕标识 | ESP32-C3 SuperMini | 用途 |
| --- | --- | --- |
| GND | G / GND | 共地 |
| VCC | **3.3 V / 3V3** | 屏幕供电 |
| SCL / SCK | GPIO 8 | SPI 时钟 |
| SDA / MOSI | GPIO 10 | SPI 数据 |
| RST / RES | GPIO 2 | 复位 |
| DC | GPIO 1 | 数据与命令选择 |
| CS | GPIO 4 | 片选 |
| BL / BLK | GPIO 3 | 背光控制 |

此处 SCL 和 SDA 是 SPI 信号。板上标为 `3.3` 的电源脚与标为 `3` 的 GPIO 是两个不同的引脚。蓝牙使用开发板自带的无线功能。

<details>
<summary>展开查看背面接线示意图</summary>

![屏幕背面排针朝上，主板背面 USB-C 朝上](previews/Mochi-wiring.svg)

</details>

## 首次烧录

1. 从 [Releases](https://github.com/Yuyuz1/Mochi/releases/latest) 下载文件名含 `ESP32-C3-4MB` 的固件包并解压，按需下载对应平台的助手。已装好本版固件可直接跳到[首次连接](#首次连接)。
2. 用 USB 数据线接入主板，在 Windows 设备管理器中确认串口号。关闭占用串口的程序，在解压后的固件目录打开 PowerShell。以下命令使用 Python 3.10 和 [esptool 4.x](https://docs.espressif.com/projects/esptool/en/release-v4/esp32c3/esptool/basic-commands.html)，将 `COM5` 换成自己的串口。

```powershell
python -m pip install esptool==4.5.1
python -m esptool --chip esp32c3 --port COM5 flash_id
```

3. 确认芯片为 ESP32-C3、Flash 为 4 MB。以下命令仅用于新板或已备份的设备，**会覆盖原有引导程序、分区表和设置**。已有 Mochi 请先阅读[升级说明](#升级已有设备)。

```powershell
python -m esptool --chip esp32c3 --port COM5 --baud 460800 write_flash 0x0 Mochi-Plus-C3-4MB.bin
```

写入校验通过后等待重启。新板在校时前会显示小屏热点信息。若无法进入烧录模式，按住 BOOT，短按 RESET，松开 BOOT，再确认串口号。

## 首次连接

1. **蓝牙**　小屏安装固件后通电，在 [Windows](desktop/README.md)、[Android](android/README.md) 或 [iOS 和 macOS](apple/README.md) 助手内搜索。多个设备都叫 `Mochi`，可用旁边的编号和信号强度区分。点目标行的「连接」，按提示完成配对。已通过 USB 绑定的 Windows 用户可直接点选连接。
2. **切换设备**　小屏一次可连接一台蓝牙设备。先在原助手点「断开」，再在新助手里搜索。小屏会恢复广播，助手不会自动抢连。
3. **USB**　Windows 助手默认通过数据线连接，同时保存当前用户的蓝牙绑定。可让 Windows 走 USB 同步天气，手机或 Mac 走蓝牙发送频谱。
4. **Wi-Fi**　在小屏读取热点信息，或在 Windows 助手点「显示热点信息」。加入对应的 `Mochi-XXXX` 热点，用手机或 Mac 助手点「连接热点」，也可以在浏览器打开 `http://192.168.4.1`。
5. **更改密码**　Windows 可通过 USB 或已认证的蓝牙连接，点左侧「改密码」。Android、iOS 和 macOS 请通过蓝牙连接后找到「Wi-Fi 热点」或「Wi-Fi 热点密码」。输入两遍新密码，保存后用新密码重新加入热点。详见[各端入口与密码规则](使用说明.md#修改热点密码)。

<img src="previews/Mochi-desktop-bluetooth.png" width="410" alt="Windows 助手蓝牙搜索结果，点击目标设备右侧的连接">

时钟可用四端助手或网页校时。天气由 Windows 助手提供，默认关闭，启用后通过 [Open-Meteo](https://open-meteo.com/) 查询。四端原生助手都能在本机分析声音，发给小屏的音频数据只有 16 个频段的强度。小屏自带的网页可以切页和查看状态，不采集音频。详见[数据与隐私说明](desktop/README.md#选择天气城市)。

## 升级已有设备

| 要更新的部分 | 操作 |
| --- | --- |
| Windows 助手 | 关闭旧助手并替换 `Mochi.exe`。保留原目录中的 `settings.local.json` |
| Android 和 Apple 助手 | 见 [Android 安装说明](android/README.md)和 [Apple 平台指南](apple/README.md)。首次无线配对需要 v1.1.0 或更新的固件。修改热点密码需 v1.1.1 或更新的固件，手机和 Mac 独立律动需 v1.1.2 或更新的固件 |
| 固件和手机网页 | 关闭助手。确认正在使用相同的 4 MB 默认分区布局且从 app0 启动后，单独更新应用分区 |

在固件目录执行下面的命令，将 `COM5` 换成实际串口。**不要同时写入两份镜像，也无需全片擦除。** 如果分区布局或启动分区不确定，请先备份并核对[构建配置](BUILD.md)。

```powershell
python -m esptool --chip esp32c3 --port COM5 --baud 460800 write_flash 0x10000 Mochi-Plus-app.bin
```

这种升级保留设置、绑定和已保存的图片。若旧版曾把番茄钟设为开机页面，升级后会回到时钟。重启会结束本次计时，建议等这一轮结束再升级。

## 继续开发

| 目录 | 内容 |
| --- | --- |
| [mochi_plus/](mochi_plus/) | Arduino 固件、显示与计时、图片存储、USB 和 BLE 通信，以及嵌入的手机网页 |
| [desktop/](desktop/) | Python 与 PyQt5 桌面助手、Windows 原生音频模块、离线地名表和测试 |
| [android/](android/) | Java 原生 Android 助手、安装包构建与协议测试 |
| [apple/](apple/) | SwiftUI 原生 iOS 与 macOS 助手、Xcode 项目和测试 |
| [tools/](tools/) | 固件和桌面构建、离线渲染、交互预览、发行包生成 |
| [previews/](previews/) | 示意图、示例图片与模拟截图 |

日常开发在 `main` 上继续，首版可从 [v1.0.0](https://github.com/Yuyuz1/Mochi/tree/v1.0.0) 取回。按[构建指南](BUILD.md)安装依赖后，可运行 `python -B -X utf8 -m unittest discover -s desktop` 测试桌面逻辑。运行 `python tools/preview.py` 可在本机预览手机网页，无需连接主板。

## 来源与许可

Mochi 沿用了 Yousuf Amanuel 的 [Clawd Mochi](https://github.com/yousifamanuel/clawd-mochi) 接线方案。感谢上游项目。

- Windows 助手及其专用工具采用 [GPLv3](desktop/LICENSE)。
- Android 与 Apple 原生助手、小屏固件、手机网页和其他原创内容采用 [MIT](mochi_plus/LICENSE)。
- 第三方组件、字体和地名数据保留各自许可。详见[许可范围](LICENSE)与[第三方声明](THIRD_PARTY.md)。
