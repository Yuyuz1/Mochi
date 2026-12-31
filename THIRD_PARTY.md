# Mochi 第三方组件与署名

Mochi v1.1.2 的[项目许可范围](LICENSE)分为两部分。Windows 助手及其专用工具采用 [GPL-3.0-only](desktop/LICENSE)，Android 与 Apple 助手、固件、手机控制页和其他项目原创内容采用 [MIT](mochi_plus/LICENSE)。第三方组件、数据和字体各自保留原许可。下表列出本版所用的主要组件和来源，许可原文及上游声明随项目一同提供。

## 项目来源与图片

- [Clawd Mochi](https://github.com/yousifamanuel/clawd-mochi) 由 Yousuf Amanuel 发布。Mochi 沿用其 ESP32-C3 与 ST7789 的接线方案，在此基础上开发了新的显示页面、通信方式和配套助手。上游 2026 年版权声明和 MIT 许可全文保留在 [mochi_plus/LICENSE](mochi_plus/LICENSE)。
- `previews/` 中重新绘制的接线图、模拟界面和示例插画的原创部分采用 MIT 许可。预览使用示例数据。用户自行导入的照片归相应权利人所有。

## Windows 助手

| 组件 | 用途与许可 |
| --- | --- |
| [CPython 3.10.11](https://www.python.org/downloads/release/python-31011/) | Python 解释器和标准库。见 [PSF 许可、历史条款及附带组件](licenses/Python-3.10.11.txt)和 [libffi](licenses/libffi.txt)。 |
| [PyQt5 5.15.11](https://pypi.org/project/PyQt5/5.15.11/#files) | Riverbank Computing Limited 的 Python 界面绑定。本项目使用 [GNU GPL 第 3 版](desktop/LICENSE)。[PyQt5-sip 12.18.0](licenses/PyQt5-sip.txt) 采用 BSD-2-Clause。 |
| [Qt 5.15.2](https://download.qt.io/archive/qt/5.15/5.15.2/single/) | 由 PyQt5-Qt5 提供的动态库与插件。见 [Qt 随包声明](licenses/Qt-5.15.2.txt)、[LGPL 第 3 版](licenses/LGPL-3.0.txt)、[GPL 第 3 版](desktop/LICENSE)和 [Qt 第三方声明](licenses/Qt-third-party.txt)。各模块适用条款见对应模块源码。 |
| [Pillow 12.2.0](https://github.com/python-pillow/Pillow/tree/12.2.0) | 地名绘制、图像和预览工具。见 [MIT-CMU 和随附图像库声明](licenses/Pillow.txt)。 |
| [pySerial 3.5](https://github.com/pyserial/pyserial/tree/v3.5) | USB 串口通信，采用 [BSD-3-Clause](licenses/pySerial.txt)。 |
| [Bleak 3.1.0](https://github.com/hbldh/bleak) 与 [PyWinRT 3.2.1](https://github.com/pywinrt/pywinrt/tree/v3.2.1) | 低功耗蓝牙通信与 Windows 运行时接口。见 [Bleak MIT](licenses/bleak.txt)、[PyWinRT MIT](licenses/PyWinRT.txt)、[async-timeout 5.0.1](licenses/async-timeout.txt) 和 [typing-extensions 4.16.0](licenses/typing-extensions.txt)。 |
| [cryptography 47.0.0](https://github.com/pyca/cryptography/tree/47.0.0) | 蓝牙通信保护。可按[上游声明](licenses/cryptography.txt)选择 [Apache-2.0](licenses/Apache-2.0.txt) 或 [BSD-3-Clause](licenses/cryptography-BSD.txt)。另见 [CFFI 2.1.1](licenses/cffi.txt)。 |
| [OpenSSL](https://github.com/openssl/openssl) | CPython 和 Qt 的 1.1.1 系列库适用 [OpenSSL 与 SSLeay 许可](licenses/OpenSSL-1.1.1.txt)。本版 cryptography 所用的 OpenSSL 4.0.0 适用 [Apache-2.0](licenses/Apache-2.0.txt)。 |
| [PyInstaller 6.19.0](https://github.com/pyinstaller/pyinstaller/tree/v6.19.0) | Windows 打包与引导程序。见 [GPL 第 2 版或更新版本及打包例外](licenses/PyInstaller.txt)。 |
| [MinGW-w64](https://www.mingw-w64.org/) 和 [GCC](https://gcc.gnu.org/) | 构建原生音频模块。见 [MinGW-w64 声明](licenses/MinGW-w64.txt)、[GCC 运行库例外条款](licenses/GCC-exception-3.1.txt)和 [GPL 第 3 版](desktop/LICENSE)。 |

Windows 接口、系统字体及微软运行库等组件的权利归各自权利人所有。桌面助手使用系统已有的字体绘制地名，项目不分发这些字体文件。

### 随附组件的英文署名

This software is based in part on the work of the Independent JPEG Group.

This product includes software developed by the OpenSSL Project for use in the OpenSSL Toolkit (http://www.openssl.org/).

This product includes cryptographic software written by Eric Young (eay@cryptsoft.com). This product includes software written by Tim Hudson (tjh@cryptsoft.com).

## Android 与 Apple 助手

- [Android 助手](android/README.md)使用 Android 系统 API 和项目自有素材。构建工具包括 JDK、Android SDK、AAPT2、D8 和 apksig，协议测试使用 [JSON-java](https://github.com/stleary/JSON-java)。这些构建与测试工具不随 APK 分发。APK 内的 `assets/LICENSE.txt` 保留 MIT 全文。
- [Apple 助手](apple/README.md)使用 SwiftUI、CoreBluetooth、AVFoundation、Foundation 等系统框架，未引入第三方 Swift 包。应用内含 [MIT 声明](apple/Resources/LICENSE.txt)。Apple 及 Android 平台的系统框架、字体和工具各自保留相应权利。
- 这两个目录中的原创代码沿用本项目其他原创内容的 MIT 许可。Windows 助手继续单独使用 GPLv3。

## 小屏固件

| 组件 | 用途与许可 |
| --- | --- |
| [Arduino-ESP32 2.0.12](https://github.com/espressif/arduino-esp32/tree/2.0.12) | ESP32-C3 平台核心和 Arduino 库。见 [LGPL 第 2.1 版](licenses/arduino-esp32.txt)及各源文件的许可声明。 |
| [ESP-IDF 4.4.5](https://github.com/espressif/esp-idf/tree/v4.4.5) | 底层框架主要采用 [Apache-2.0](licenses/Apache-2.0.txt)。组件分别授权，包括 [FreeRTOS](licenses/FreeRTOS.txt)、[lwIP](licenses/ESP-IDF-lwIP.txt) 和 [Mbed TLS 2.28.3](https://github.com/Mbed-TLS/mbedtls/tree/v2.28.3)。Mbed TLS 相关代码由 Mbed TLS 贡献者提供，采用 Apache-2.0。 |
| [esp_littlefs 1.5.5](https://github.com/joltwallet/esp_littlefs/tree/v1.5.5) 与 [littlefs](https://github.com/littlefs-project/littlefs) | 图片存储。见 [esp_littlefs MIT](licenses/esp_littlefs.txt) 和 [littlefs BSD-3-Clause](licenses/littlefs.txt)。 |
| [NimBLE-Arduino 2.5.1](https://github.com/h2zero/NimBLE-Arduino/tree/2.5.1) | 蓝牙协议栈。见 [Apache-2.0](licenses/Apache-2.0.txt)、[NimBLE-Arduino 署名](licenses/NimBLE-Arduino-NOTICE.txt)、[Apache Mynewt NimBLE 署名](licenses/NimBLE-NOTICE.txt)、[上游许可](licenses/NimBLE.txt)、[BSD 声明](licenses/NimBLE-BSD.txt) 和 [tinycrypt](licenses/tinycrypt.txt)。 |
| [Adafruit GFX 1.12.6](https://github.com/adafruit/Adafruit-GFX-Library/tree/1.12.6) | 屏幕绘图及离屏预览，采用 [BSD-2-Clause](licenses/Adafruit-GFX.txt)。 |
| [Adafruit ST7735 and ST7789 1.11.0](https://github.com/adafruit/Adafruit-ST7735-Library/tree/1.11.0) 与 [BusIO 1.17.4](https://github.com/adafruit/Adafruit_BusIO/tree/1.17.4) | 显示驱动与总线通信。见 [ST77xx 的 MIT 许可和署名](licenses/Adafruit-ST77xx.txt)与 [BusIO MIT](licenses/Adafruit-BusIO.txt)。 |

## 地名、天气与字体

- `desktop/cities.csv.gz` 使用 [GeoNames](https://www.geonames.org/) 的 [cities15000](https://download.geonames.org/export/dump/cities15000.zip) 数据，依 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供，另附[许可全文](licenses/CC-BY-4.0.txt)。本项目筛选地名、取整坐标、缩写名称、合并部分城区并选择代表性城市中心。
- 部分中国行政区划名称来自 [modood/Administrative-divisions-of-China](https://github.com/modood/Administrative-divisions-of-China/blob/master/dist/cities.json)，采用 [WTFPL 第 2 版](licenses/modood.txt)。
- 地理编码和天气数据由 [Open-Meteo](https://open-meteo.com/) 提供。可选的 IP 粗定位服务由 [ipwho.is](https://ipwho.is/) 提供。客户端访问这些在线服务时，适用相应服务的使用条款。
- 时钟和番茄钟图形使用 [Noto Sans SC](https://github.com/google/fonts/tree/main/ofl/notosanssc) 和 [Outfit](https://github.com/google/fonts/tree/main/ofl/outfit) 生成字形位图。两款字体均采用 SIL Open Font License 1.1。见 [Noto Sans SC 署名及许可](tools/clock/noto-OFL.txt)和 [Outfit 署名及许可](tools/clock/outfit-OFL.txt)。

## 对应源码与重新构建

本版源码可从 [Mochi v1.1.2](https://github.com/Yuyuz1/Mochi/tree/v1.1.2) 获取。[构建说明](https://github.com/Yuyuz1/Mochi/blob/v1.1.2/BUILD.md)介绍固件、音频模块和四端助手的构建步骤。上表链接提供所用依赖的项目和源码入口。若要替换 Qt 或 Arduino 核心，可使用兼容版本按构建说明重新构建。再分发时请保留适用的许可证、署名和对应源码信息，按实际打包的组件核对各自的条款。
