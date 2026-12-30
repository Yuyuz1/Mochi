# Mochi 桌面助手

## 首次连接

1. 关闭占用小屏串口的程序，用 USB 数据线连接小屏和电脑，解压 [Windows 发行包](https://github.com/Yuyuz1/Mochi/releases/latest)，启动 `Mochi.exe`。从源码运行可使用 [Start.cmd](Start.cmd)。
2. 在左下角选择「自动」或「USB」。助手识别到配套固件后，会通过 USB 自动绑定蓝牙。看到串口名和「USB 已连接」即可使用。
3. 打开电脑蓝牙。小屏每次通电都会启用低功耗蓝牙（BLE），无需在 Windows 蓝牙设置里手动配对。需要验证无线连接时，保持 USB 供电，将「连接方式」切到「蓝牙」，等待「蓝牙已连接」。

| 连接方式 | 行为 |
| --- | --- |
| 自动 | 优先使用 USB。没有可用的 USB 连接时，搜索已绑定的小屏。重新接入数据线后切回 USB。 |
| USB | 只使用数据线。首次绑定、换电脑或换 Windows 用户时可选此项。 |
| 蓝牙 | 只通过蓝牙传输，可以用电脑 USB 口、充电头或充电宝供电。断开后助手会重试。 |

圆箭头可重新搜索并连接。连接方式旁的 dBm 数值是发现设备时的蓝牙信号强度，越接近 0，信号越强。上方黄色按钮可最小化窗口，红色按钮会停止同步并断开连接。再次启动会唤起原窗口。

## 切换画面

- **[Mochi](../previews/Mochi-desktop-face.png)**　点选乖巧、开心、好奇、害羞、惊讶或困困。小屏会记住选择，并在本地循环播放[对应动画](../previews/Mochi-faces.gif)，不会自动换表情。把开机页面设为「Mochi」后，只接电源就可以独立运行。
- **[时钟天气](../previews/Mochi-desktop-weather.png)**　助手同步电脑的时间和时区。查询天气需要电脑联网。完全断电后可用助手或手机校时。
- **[自定义图片](../previews/Mochi-desktop-photo.png)**　拖入或选择一张 JPG、PNG 或 WebP，选「居中裁切」或「完整显示」，点「上传到小屏」。USB 和蓝牙都可用，传输时能取消。校验成功后自动显示并替换设备上的旧图，断电保留。点「清除图片」后需要再次确认。
- **[番茄钟](../previews/Mochi-desktop-focus.png)**　默认专注 25 分钟，短休息 5 分钟，每完成 4 轮改为长休息 15 分钟。开始前可修改三种时长并保存。运行时可暂停、继续、跳过和重置，左侧栏显示剩余时间。每段结束后需手动开始下一段。切页或断开连接不影响计时。重置和断电都会清空本轮进度及轮数，保存的时长仍然有效。
- **[音乐律动](../previews/Mochi-desktop-music.png)**　播放电脑音频时，16 根频谱柱从左到右显示低频到高频，短横线标出近期峰值。静音时回落为短柱。助手可以最小化，切换页面或关闭助手会停止分析。

未连接时可以在桌面预览。连接后以小屏的页面和设置为准。开机页面可选时钟、Mochi 或图片。番茄钟和音乐律动只能手动开启。选「显示热点信息」会在小屏上显示 Wi-Fi 名称、密码和地址 15 秒，供[手机控制页](../使用说明.md#开机亮度和手机控制)使用。电脑无需加入小屏热点。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 提示先用 USB 连接，或蓝牙未绑定 | 登录要使用蓝牙的 Windows 账户，选择「USB」，确认接的是数据线，关闭串口监视器，点圆箭头重新连接。 |
| 蓝牙一直在搜索 | 确认小屏已通电、电脑蓝牙已开启，让两者靠近。若另一台电脑的助手已连接，先关闭它，再点圆箭头。 |
| 电脑连了多块开发板 | 助手只会自动选择唯一一块 USB 标识为 `303A:1001` 的设备。关闭助手，在本目录运行 `.\Mochi.exe --port COM9`，把 `COM9` 换成实际串口。 |
| 提示固件版本不匹配 | 本版助手与固件使用 `MOCHI 4` 握手。升级前关闭助手，使用[配套固件和分区说明](../使用说明.md#文件和维护)。 |
| 看不到设备里的图片预览 | 电脑只显示匹配的本地预览，由手机或另一台电脑上传的照片不会自动传回。小屏仍可正常显示已保存的图片。 |
| 上传中断或小屏未接收 | 确保没有其他设备正在传图，连接稳定后重试。若上次传输意外中断，可等 20 秒再试。USB 传输通常更快。 |
| 无法修改时长 | 完成当前阶段或点「重置」后再修改。重置会清空轮数。 |
| 音乐律动没有反应 | 确认小屏与助手已连接，播放器使用 Windows 默认输出。更换音箱或耳机后稍等几秒。独占模式、受保护音频和其他输出设备可能无法读取。 |

绑定信息由 Windows 的 DPAPI 按当前用户保护，保存在 `%LOCALAPPDATA%\Mochi\radio.dat`。更换电脑、用户或小屏时请重新通过 USB 绑定。天气偏好与连接方式保存在程序同目录的 `settings.local.json`，该目录需要有写权限。

图片在本机纠正方向并缩放。只传输 240 × 240 的 RGB565 像素。桌面助手在 `%LOCALAPPDATA%\Mochi\preview.rgb` 缓存一张缩放预览，不复制原始文件，也不发送文件名和 EXIF 信息。在本机清除小屏图片会同时删除该预览。手动删除预览文件不会影响小屏里存储的图片。

音乐页使用 Windows WASAPI 回环模式分析默认播放设备的混音，视频和通知声也会触发律动。助手不打开麦克风，不保存或上传音频。通过 USB 或蓝牙发送给小屏的律动数据仅包含 16 个频段的强度。

## 选择天气城市

在「时钟天气」中选择定位方式，点「查询并保存」立即刷新。自动定位时输入框中的城市用作备用地点。

| 方式 | 工作原理 |
| --- | --- |
| Windows 定位 | 读取 Windows 位置服务，在电脑上匹配城市，只向 Open-Meteo 发送匹配出的城市中心。定位不可用时可检查 Windows 设置的「隐私和安全性 → 位置」。 |
| IP 粗定位 | 主动选中并保存后才会向 ipwho.is 查询公网 IP 对应的大致区域，再由本机匹配城市。代理和移动网络可能影响结果。 |
| 手动城市 | 可填写中文、拼音或 `31.23,121.47` 形式的纬度和经度。城市名会发送至 Open-Meteo 地理编码服务，天气查询使用匹配出的城市中心或手动输入的坐标。 |

助手每 30 分钟重新定位并查询[天气数据](https://open-meteo.com/)。自动定位失败时尝试备用城市，5 分钟后重试。未填备用城市则暂时隐藏天气。Windows 定位失败不会自动转用 IP。天气地点不会改变时钟的时区。

选择「手动城市」并保存即可停用自动定位。「关闭天气」还会清空备用城市。助手只保存定位方式和手动输入的地点，不记录自动定位得到的原始坐标。在市界附近或远离城镇时可能匹配到邻近城镇。

## 开发与测试

使用打包好的 Windows 程序无需安装 Python。从源码运行时，在 `desktop` 目录使用 Python 3.10 或以上版本安装[依赖](requirements.txt)、运行离线测试并启动助手。音乐律动还需按[构建指南](../BUILD.md)编译音频模块。

```powershell
python -m pip install -r requirements.txt
python -B -m unittest discover -v
python -X utf8 mochi.py
```

以下命令在项目根目录运行。截图和动图均为示例，预览工具无需连接实物。

| 命令 | 用途 |
| --- | --- |
| `python tools/preview_desktop.py` | 离屏检查五个页面和常用交互，输出桌面截图 |
| `python tools/preview_focus/render.py` | 编译主板的计时和绘图代码，检查暂停、跨阶段、长休息和计时器回绕，输出[小屏预览](../previews/Mochi-focus-tests.png) |
| `python tools/preview.py` | 在 `http://127.0.0.1:8765/` 预览手机控制页。加 `--offline` 可模拟断开 |
| `python tools/preview_robot/render.py` | 由固件绘图代码生成六个表情 GIF 和[预览图](../previews/Mochi-faces.png) |
| `python tools/preview_music/render.py` | 用模拟频段数据和固件绘图代码生成[频谱动画](../previews/Mochi-music.gif) |
| `python tools/build_audio.py` | 用 64 位 MinGW-w64 g++ 重建音频模块 `mochi_audio.dll` |
| `python tools/build_desktop.py` | 关闭助手并安装 PyInstaller 后重新打包。程序会内嵌地名表、湖景、六个表情、蓝牙组件和音频模块 |

绘图预览需要 g++ 和 Adafruit GFX。若未在本地构建目录找到该库，可用 `ADAFRUIT_GFX` 指定其目录。音频测试 `tools/test_audio.cpp` 使用内存中的测试信号检查分频和静音，不会播放声音。`Start.cmd` 优先启动可执行文件，缺少该文件时才调用 Python。

## 地名数据

`cities.csv.gz` 是本机使用的离线查找表，收录 31,809 个匹配点。地名、经纬度和区划代码来自 [GeoNames cities15000](https://download.geonames.org/export/dump/cities15000.zip)，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可。此处对数据作了筛选、坐标取整、地名缩写和部分城区合并，并选取代表性城市中心。中国部分行政区划名称来自 [modood/Administrative-divisions-of-China](https://github.com/modood/Administrative-divisions-of-China/blob/master/dist/cities.json)，采用 [WTFPL](https://github.com/modood/Administrative-divisions-of-China/blob/master/LICENSE) 许可。匹配基于最近的城镇点，精度受地名表和定位来源限制。
