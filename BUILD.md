# Mochi 构建与更新

以下命令在项目根目录的 Windows PowerShell 中执行。固件和桌面助手可以独立构建。构建脚本不会打开串口，也不会自动烧录。需要成品时，请使用同一版本的桌面助手和固件。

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

构建选用 ESP32C3 Dev Module、USB CDC On Boot、DIO 80 MHz 和 4 MB 默认分区。应用容量为 `0x140000` 字节。BLE 只允许一个连接，关闭 Central 和 Observer，并将最大绑定数设为 1。脚本将相同的配置传给 C 和 C++ 编译器，并在构建目录把 NimBLE 的对象文件汇成静态库，避免 Windows 链接命令过长。系统已安装的库保持原样。

脚本通过 `-ffile-prefix-map` 将诊断信息中的本机路径替换为通用路径，并在打包前检查应用固件。发布时只分发 `dist` 内的镜像和校验文件。编译日志、中间文件和 `.build` 缓存可能包含本机路径，应保留在开发机上。

## 2. 构建 Windows 桌面助手

准备 64 位 Python 和 64 位 MinGW-w64。可以把 `g++` 加到 PATH，也可以用 `$env:CXX` 指定编译器。下面用独立的虚拟环境安装依赖并运行测试。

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

## 3. 验证与设备更新

1. 用 `Get-FileHash .build\firmware\dist\*.bin -Algorithm SHA256` 核对本次输出。下载发行包时，对照该发行包随附的校验文件。
2. 关闭桌面助手和串口监视器。核对 USB 端口、芯片为 ESP32-C3、Flash 为 4 MB 和现有分区布局。升级同布局的 Mochi 时，只更新应用分区即可保留蓝牙绑定、设置和图片。首次初始化用的合并镜像会覆盖设置所在的区域，写入前请做好备份。
3. 写入后启动同版本助手，检查 USB、蓝牙重连和五个页面。开机选项应只有时钟、Mochi 和图片。切换到其他页面时，正在运行的番茄钟应继续倒计时。

后续改动只涉及桌面程序时，无需重刷小屏。若改动 `mochi_plus/controller.h` 中的手机页面，需要重新编译并更新固件。若改动通信协议，请同步维护固件和桌面端的握手、状态字段及测试。更多本地预览命令见[桌面助手开发说明](desktop/README.md#开发与测试)。

## 4. 生成发行包

将 `VERSION`、[版本记录](CHANGELOG.md)和[第三方声明](THIRD_PARTY.md)中的版本及依赖信息同步到本次发布。按上面的默认路径完成构建和验证后，运行以下命令。

```powershell
python -B -X utf8 tools/package_release.py
```

若已在其他目录完成构建，可以用 `--exe` 指定桌面程序，`--firmware` 指定包含两份固件及其校验文件的目录。脚本会核对固件校验值和合并镜像中的应用区，生成两份带使用提示、许可和内部校验文件的 ZIP，以及一份校验两个压缩包的 `SHA256SUMS.txt`。输出目录为 `.build/releases/v<版本号>/`。

发布前检查压缩包清单、许可和构建路径，确认没有个人设置、设备标识、用户照片或其他本地文件。将通过测试的源码提交到 `main`，用对应的 `v<版本号>` 标签创建 Release 并附上两份 ZIP 和外部校验文件。版本标签保留当时的源代码，以便以后回溯和重建。
