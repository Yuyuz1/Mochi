# Mochi 构建与更新

v1.2.0 的固件和四个平台的助手可以独立构建。固件沿用 v1.1.2 的代码和二进制镜像，已有 v1.1.2 的设备无需重新烧录。以下命令均在仓库根目录运行，Apple 构建使用 Mac 终端，其余示例使用 Windows PowerShell。构建脚本不会打开串口或自动烧录。只想安装成品时，请查看[下载与升级说明](README.md)。

## 1. 从源码构建固件

准备 Python 3.10 或以上版本和 [Arduino CLI](https://arduino.github.io/arduino-cli/installation/)。本版的开发环境使用 CLI 0.34.0、ESP32 Arduino Core 2.0.12 和 ESP32-C3 SuperMini 4 MB。

若 `arduino-cli` 不在 PATH 中，可将下面第一行的值改成 Arduino IDE 随附的 `arduino-cli.exe` 的完整路径。下面的环境变量只对本次终端会话生效。重新打开终端后再执行这一组命令，即可复用原来的下载和工具链。

```powershell
$env:ARDUINO_CLI = 'arduino-cli'
$env:ARDUINO_DIRECTORIES_USER = Join-Path (Get-Location).Path '.build\arduino'
$env:ARDUINO_DIRECTORIES_DATA = Join-Path (Get-Location).Path '.build\arduino-data'
$env:ARDUINO_DIRECTORIES_DOWNLOADS = Join-Path (Get-Location).Path '.build\downloads'
$index = 'https://espressif.github.io/arduino-esp32/package_esp32_index.json'
```

首次构建先安装开发板平台和四个库。指定 `--no-deps` 可避免额外安装未使用的示例依赖。

```powershell
& $env:ARDUINO_CLI core update-index --additional-urls $index
& $env:ARDUINO_CLI core install esp32:esp32@2.0.12 --additional-urls $index
& $env:ARDUINO_CLI lib update-index
& $env:ARDUINO_CLI lib install --no-deps 'Adafruit BusIO@1.17.4' 'Adafruit GFX Library@1.12.6' 'Adafruit ST7735 and ST7789 Library@1.11.0' 'NimBLE-Arduino@2.5.1'
```

日常构建只需运行以下命令。

```powershell
python -B -X utf8 tools/build_firmware.py
```

已有上述版本的 Arduino 环境时，也可在一个新终端里跳过安装，直接指定 CLI 的配置和库目录。例如，使用 Arduino IDE 的默认配置和文档目录下的库。

```powershell
python -B -X utf8 tools/build_firmware.py --config-file "$HOME\.arduinoIDE\arduino-cli.yaml" --libraries "$HOME\Documents\Arduino\libraries"
```

脚本会检查平台和库版本。首次编译 NimBLE 需要几分钟。编译缓存位于 `.build/firmware/obj/`，输出位于 `.build/firmware/dist/`。添加 `--app-only` 会只生成应用固件和校验文件，放在 `.build/firmware/app/`。可用 `--build-dir` 指定单独的构建目录。

| 产物 | 用途 |
| --- | --- |
| `Mochi-Plus-app.bin` | 已采用相同分区且从 app0 启动的设备，应用地址为 `0x10000` |
| `Mochi-Plus-C3-4MB.bin` | ESP32-C3 4 MB 首次初始化，起始地址为 `0x0`。含引导程序、分区表、OTA 初始数据和应用 |
| `SHA256SUMS.txt` | 本次构建产物的 SHA-256 值，用于核对传输完整性。不同构建的时间戳和路径可能不同 |

构建选用 ESP32C3 Dev Module、USB CDC On Boot、DIO 80 MHz 和 4 MB 默认分区。应用容量为 `0x140000` 字节。小屏最多保存 **4 条系统蓝牙配对记录**，同时只允许 **1 台设备通过 BLE 连接**。固件关闭了 Central 和 Observer。脚本将相同的配置传给 C 和 C++ 编译器，并在构建目录把 NimBLE 的对象文件汇成静态库，避免 Windows 链接命令过长。系统已安装的库保持原样。

脚本通过 `-ffile-prefix-map` 将诊断信息中的本机路径替换为通用路径，并在打包前检查应用固件。发布时只分发 `dist` 内的镜像和校验文件。编译日志、中间文件和 `.build` 缓存可能包含本机路径，应保留在开发机上。

## 2. 构建 Windows 桌面助手

准备 64 位 Python 3.10 或以上版本和 64 位 MinGW-w64。可以把 `g++` 加到 PATH，也可以用 `$env:CXX` 指定编译器。下面用独立的虚拟环境安装依赖并运行测试。`preview_desktop.py` 会用模拟数据检查交互并更新 `previews/` 中的桌面截图。

```powershell
python -m venv .build\venv
$python = '.\.build\venv\Scripts\python.exe'
& $python -m pip install -r desktop/requirements.txt pyinstaller
& $python -B -X utf8 -m unittest discover -s desktop
& $python -B -X utf8 tools/build_audio.py
& $python -B -X utf8 tools/preview_desktop.py
$env:MOCHI_DIST = Join-Path (Get-Location).Path '.build\desktop-dist'
& $python -B -X utf8 tools/build_desktop.py
```

关闭旧助手后，运行 `.build/desktop-dist/Mochi.exe` 检查新版本。确认正常后，可将新版程序复制到旧程序所在目录，保留原有的 `settings.local.json`。程序已内嵌音频模块、图片资源和离线地名表。

## 3. 构建 Android 助手

准备 Python 3.10 或以上版本、JDK 17、Android SDK Platform 35 及 Build Tools 35 或更高版本。将 `JAVA_HOME` 和 `ANDROID_HOME` 分别指向 JDK 和 Android SDK 的安装目录。也可在构建命令中用 `--sdk` 指定 SDK 目录。

```powershell
python -B -X utf8 android/test.py
python -B -X utf8 android/build.py
```

第一条命令只需 Python 和 JDK。它用模拟蓝牙和本机 HTTP 服务验证控制指令、分片、传图、取消和手机律动，并用内存中的合成信号检查分频、静音和立体声。首次运行会下载并核对 `org.json:json:20240303`，已有该文件时可加 `--json-jar .build/android-v11/json.jar` 离线测试。独立工具链的构建方法见 [Android 构建说明](android/README.md#从源码构建)。

第二条命令编译、签名并检查 APK，输出 `.build/android-v11/dist/Mochi-v1.2.0-Android.apk`，支持 Android 9 及以上版本。首次构建会生成本地测试签名。要让后续版本可以覆盖安装，请单独备份 `.build/android-v11/keys/` 中的密钥和密码，切勿提交或随包发布。

## 4. 构建 macOS 应用、真机 IPA 和 iOS 模拟器包

在 Mac 上安装 Xcode 16 或以上版本、macOS 与 iOS 平台组件以及 Python 3。在完整仓库中运行以下命令。

```bash
bash apple/build.sh
```

脚本先运行 Swift 协议、频谱分析和本机 HTTP 测试，再构建 [Xcode 工程](apple/Mochi.xcodeproj)中的两个方案，检查版本、Mac 架构与临时签名、真机目标平台和签名状态，并将三个安装包写入 `.build/apple-v11/dist/`。

| 方案 | 产物 | 运行范围 |
| --- | --- | --- |
| `Mochi-macOS` | `Mochi-v1.2.0-macOS.zip` | macOS 13 及以上，含 arm64 和 x86_64。采用临时签名，未经 Apple 公证 |
| `Mochi-iOS` | `Mochi-v1.2.0-iOS-Unsigned.ipa` | iOS / iPadOS 16 及以上的 arm64 真机。使用者需自行签名安装 |
| `Mochi-iOS` | `Mochi-v1.2.0-iOS-Simulator.zip` | Mac 上的 iOS 16 及以上模拟器。无法安装到 iPhone 或 iPad |

真机构建使用 `generic/platform=iOS` 和 `iphoneos` SDK，关闭开发者签名后保留可执行权限，将 `Payload/Mochi.app/` 放在 IPA 根目录。公开构建不使用 Apple 账号或开发者证书。真机安装时请先[进行个人签名](apple/README.md#真机-ipa-安装)，也可以[用 Xcode 构建并运行](apple/README.md#从源码构建)。

在仓库根目录执行 `python3 -m unittest discover -s tools -p test_apple_package.py` 可离线测试包校验逻辑。发行检查会读取真机可执行文件中的 `LC_BUILD_VERSION`，确认平台为 iOS、最低版本为 16.0。只检查 arm64 无法区分真机和模拟器。还会检查权限描述、资源与许可，并拒绝混入个人描述文件的包。

也可在 GitHub Actions 运行 [Apple 工作流](.github/workflows/apple.yml)。构建成功后，下载对应提交的 `Mochi-Apple` 构建产物，提取其中的两份 ZIP 和一份 IPA 到上述目录，保留三份文件原样。[Companion protocols 工作流](.github/workflows/protocols.yml)在 Linux 上分别测试 Swift 和 Java 的通信协议，不生成应用安装包。

如果其他平台已发布，可用 GitHub CLI 从版本标签补发 Apple 包。维护者执行 `gh workflow run apple.yml --ref v1.2.0 -f attach_to_release=true` 后，工作流会核对版本、目标提交与正式发布状态，上传两份 ZIP、一份 IPA 和独立的 `SHA256SUMS-Apple.txt`，再回读校验。已有同名附件不会被覆盖。普通推送、拉取请求和默认的手动构建都不会上传到发布页。

## 5. 验证与设备更新

1. 用 `Get-FileHash .build\firmware\dist\*.bin -Algorithm SHA256` 核对本次输出。下载发行包时，对照该发行包随附的校验文件。
2. 关闭桌面助手和串口监视器。重启会结束当前的番茄钟。核对 USB 端口、ESP32-C3 芯片、4 MB Flash 和现有分区布局。[升级同布局且从 app0 启动的设备](README.md#升级已有设备)时，只写入应用分区即可保留蓝牙绑定、设置和图片。[首次初始化](README.md#首次烧录)用的合并镜像会覆盖原有分区表和设置，写入前请做好备份。
3. 在四端分别验证蓝牙。小屏通电即广播 `Mochi`。打开助手时应保持蓝牙未连接，点「搜索」才开始扫描。在结果中选择目标设备并连接。首次无线配对时，按提示输入小屏上的六位数字，保留开头的零。通过 USB 绑定过的 Windows 助手可免输配对码。
4. 分别测试主动断开、意外掉线和重启助手。小屏空闲时应恢复广播，助手应等待用户重新搜索并选择设备。换设备前先在原助手断开蓝牙。Windows 可用 USB 持续同步天气和音乐频谱，同时让手机或 Mac 通过蓝牙控制小屏。
5. 在 Android、iOS 和 macOS 上另测 Wi-Fi。先加入 `Mochi-XXXX` 热点，再点「连接热点」。检查五个页面、亮度、校时、图片传输和番茄钟。开机选项应只有时钟、Mochi 和图片。切换到其他页面时，正在运行的番茄钟应继续倒计时。
6. 在各端检查[修改热点密码](使用说明.md#修改热点密码)。通过 USB 或已认证的蓝牙保存并确认，重启后再提交相同密码。检查小屏保留密码且不会重复写入。旧固件应提示升级。测试时请勿使用个人密码。
7. 给小屏单独供电，分别用蓝牙和热点连接手机。在「音乐律动」试用允许采集的 Android 播放器、麦克风外放和 Apple 助手的本地文件播放。验证拒绝授权、静音、来电中断、切页、后台与断线。再让 Windows 通过 USB 同步天气，确认手机律动期间电脑不抢占频谱，停止后能切回 Windows。

### 手机音乐律动协议测试

沿用 `MOCHI 4`。状态字段 `live` 缺失表示固件不支持独立律动，助手不应请求录音权限。空字符串表示没有移动音源，其他值是当前发送端生成的 8 位小写十六进制会话编号。编号用于区分不同次播放，公开可读，不承担身份验证。原有 `online`、`usb`、`ble` 表示 Windows 同步状态，`audio` 和 `playing` 则反映当前音源。

通过已配对的蓝牙发送下表中的一行命令，或使用热点的 `POST /api/live` 接口。HTTP 正文为 `text/plain`，只含该命令，无换行。成功时返回 HTTP 200 和 `{"ok":true}`，拒绝时返回 HTTP 400 和 `{"ok":false}`。

| 命令 | 含义 | 蓝牙应用层应答 |
| --- | --- | --- |
| `LIVE <id> START` | 手动取得空闲音源并切换到音乐页。同一来源、同一编号可重复确认 | `LIVE OK` 或 `LIVE ERROR` |
| `LIVE <id> <hex>` | 从低到高 16 个频段，强度为 0–255，共 32 个小写十六进制字符 | 无 |
| `LIVE <id> STOP` | 释放本次音源，停留在音乐页 | 无 |

会话绑定蓝牙连接或热点客户端 IP。小屏拒绝其他移动音源抢占，忽略电脑的 `BANDS`，同时继续处理校时和天气。连续 2.5 秒无有效帧、切换到其他画面或发送端蓝牙断开后释放。静音时也要继续发零值帧。客户端仅保留最新帧，并轮询状态确认编号，发现会话结束后停止采集。

以下测试不需要实物或麦克风。Windows 若缺 MinGW 运行库，可使用 [host_compiler.py](tools/host_compiler.py) 提供的编译参数。

```powershell
New-Item -Path .build -ItemType Directory -Force | Out-Null
g++ -std=c++11 -Wall -Wextra -Werror tools/test_live.cpp -o .build/test_live.exe
& .\.build\test_live.exe
python -B -X utf8 tools/test_live.py
```

### 热点协议测试

协议 4 的状态增加布尔字段 `apKey`，值为 `true` 表示支持修改，字段缺失时禁用改密。USB 与已认证的蓝牙会话可发送 `APKEY <hex>`，参数为 8–63 个可见 ASCII 字符（0x21–0x7E）对应的小写十六进制。编码只用于分帧。固件不提供 HTTP 改密接口，状态和回执不含密码。回执 `APKEY OK` 表示已更新，`APKEY SAME` 表示密码未变，`APKEY ERROR` 表示未接受。超时后先让小屏显示当前信息并核对，禁止跨连接重试。

以下测试使用模拟存储和热点，可离线检查初始值、旧版升级、输入边界、断电保存与写入失败回滚。

```powershell
New-Item -Path .build -ItemType Directory -Force | Out-Null
g++ -std=c++11 -Wall -Wextra -Werror tools/test_hotspot.cpp -o .build/test_hotspot.exe
& .\.build\test_hotspot.exe
```

后续改动只涉及助手时，无需重刷小屏。若改动 `mochi_plus/controller.h` 中的手机页面，需要重新编译并更新固件。若改动通信协议，请同步维护固件、各端助手和模拟器的握手、状态字段及测试。更多本地预览命令见[桌面助手开发说明](desktop/README.md#开发与测试)。

## 6. 生成发行包

构建前核对根目录的 `VERSION`、Android 清单、Xcode 工程及 `apple/build.sh` 中的版本，并更新[版本记录](CHANGELOG.md)和[第三方声明](THIRD_PARTY.md)。将同一版本各端构建结果放在上文的默认目录后，运行以下命令生成完整发行包。

```powershell
python -B -X utf8 tools/package_release.py --android .build/android-v11/dist --apple .build/apple-v11/dist
```

Windows 与固件是必需输入。若已在其他目录完成构建，可用 `--exe` 指定桌面程序，`--firmware` 指定包含两份固件及其校验文件的目录。`--android` 和 `--apple` 可独立省略，后者需要同时提供两份 Apple ZIP 和一份真机 IPA。例如，仅打包 Windows 和固件时运行以下命令。

```powershell
python -B -X utf8 tools/package_release.py
```

脚本会核对固件校验值和合并镜像中的应用区，为 Windows 和固件分别生成带使用提示、许可和内部校验文件的 ZIP。Android APK、Apple ZIP 和 IPA 通过内容与版本检查后原样复制。输出目录为 `.build/releases/v1.2.0/`。若缩减打包平台，请先将上次多出的产物移到其他目录，否则脚本会停止并提示检查目录。

发布前按输出目录的 `SHA256SUMS.txt` 逐项核对下载包。完整发行应有四份 ZIP、一份 APK、一份 IPA 和这份校验文件。检查包内清单、许可和构建路径，确保不含个人设置、设备标识、用户照片、签名私钥或本机备份。将通过测试的源码提交到 `main`，用对应的 `v<版本号>` 标签创建 Release，附上本次校验清单及其中列出的文件。
