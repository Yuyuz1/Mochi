# 时钟离线预览

在项目根目录执行以下命令。只编译屏幕绘图代码，不访问串口、Wi-Fi 或天气服务。

```powershell
python -B tools/preview_clock/render.py --date 2026-12-30 --time 19:31:25 --temp 8.7 --code 2 --city 上海 -o .build/native/clock.png
python -B tools/preview_clock/render.py --time 07:12 --temp 13.4 --city 上海 --series -o .build/native/series.png
python -B tools/preview_clock/render.py --time 23:59:59 --scale 2 -o .build/native/no-weather.png
```

`--temp` 用摄氏度，`--code` 是 WMO 天气代码。省略 `--temp` 可预览未开启天气时的画面。`--series` 生成九格预览，`--scale` 用整数倍放大，便于检查像素。所有时间和天气都是示例输入。

本工具使用 Python、Pillow、g++ 和 Arduino 项目同版的 Adafruit GFX。时钟、番茄钟、音乐律动和 Mochi 表情的预览脚本共用同一套绘图库查找规则。

1. 如果已设置环境变量 `ADAFRUIT_GFX`，只使用它指定的目录。该目录须包含 `Adafruit_GFX.cpp` 和 `Adafruit_GFX.h`。
2. 未指定路径时先查找 `.build/arduino/libraries/Adafruit_GFX*`，与固件构建工具的默认目录一致。
3. 如果上一步未找到完整的库，再查找原有目录 `.build/libraries/Adafruit_GFX*`。

编译缓存位于 `.build/native`。主机程序使用真实 `GFXcanvas8`、固件调色板及 `clock_face.h`，将 RGB565 按位扩展成 PNG。预览不模拟实物屏幕亮度和色偏。
