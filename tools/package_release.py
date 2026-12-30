"""Assemble Mochi downloads from named files only. Never read user settings or device data."""
import argparse
import hashlib
from pathlib import Path
import re
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / 'VERSION').read_text(encoding='ascii').strip()
if not re.fullmatch(r'\d+\.\d+\.\d+', VERSION):
    raise SystemExit('Expected a three-part VERSION such as 1.0.0.')
TAG = 'v' + VERSION
SOURCE = f'https://github.com/Yuyuz1/Mochi/tree/{TAG}'
GUIDE = f'https://github.com/Yuyuz1/Mochi/blob/{TAG}/README.md'
FIRMWARE = ('Mochi-Plus-app.bin', 'Mochi-Plus-C3-4MB.bin')
NOTICES = ('LICENSE', 'desktop/LICENSE', 'mochi_plus/LICENSE', 'THIRD_PARTY.md',
           'tools/clock/noto-OFL.txt', 'tools/clock/outfit-OFL.txt')


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def checksums(files):
    return ''.join(f'{sha256(data)}  {name}\n' for name, data in files.items()).encode('ascii')


def check_privacy(data, filename):
    # Best-effort check for plain local paths, not a substitute for inspecting builds.
    lower = data.lower()
    for root in (ROOT, Path.home()):
        for path in (str(root), root.as_posix()):
            if len(root.parts) > 1 and any(path.lower().encode(enc) in lower
                                           for enc in ('utf-8', 'utf-16le')):
                raise ValueError(f'{filename} contains a local directory')


def add_package(dest, label, files, guide, notices, built_at):
    name = f'Mochi-{TAG}-{label}.zip'
    for filename, data in files.items():
        check_privacy(data, filename)
    text = f'Mochi {TAG}   /   {label}\n\n{guide.strip()}\n\n安装与更新  {GUIDE}\n对应源码  {SOURCE}\n许可范围见 LICENSE，第三方声明见 THIRD_PARTY.md。\n'
    contents = {**files, '快速开始.txt': text.replace('\n', '\r\n').encode('utf-8-sig'),
                'SHA256SUMS.txt': checksums(files), **notices}
    with zipfile.ZipFile(dest / name, 'w') as archive:
        for filename, data in contents.items():
            entry = zipfile.ZipInfo(filename, time.localtime(built_at)[:6])
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    with zipfile.ZipFile(dest / name) as archive:
        if archive.namelist() != list(contents) or any(
                archive.read(path) != data for path, data in contents.items()):
            raise ValueError(f'Package verification failed for {name}')
    return name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=ROOT / '.build/desktop-dist/Mochi.exe')
    parser.add_argument('--firmware', type=Path, default=ROOT / '.build/firmware/dist')
    args = parser.parse_args()
    dest = ROOT / '.build' / 'releases' / TAG
    dest.mkdir(parents=True, exist_ok=True)
    notices = {name: (ROOT / name).read_bytes() for name in NOTICES}
    notices.update({p.relative_to(ROOT).as_posix(): p.read_bytes()
                    for p in sorted((ROOT / 'licenses').glob('*.txt'))})
    linked = set(re.findall(r'\]\((licenses/[^)]+)\)', notices['THIRD_PARTY.md'].decode('utf-8')))
    if not linked or linked - notices.keys():
        raise ValueError('Missing third-party license files')
    exe = args.exe.read_bytes()
    images = {name: (args.firmware / name).read_bytes() for name in FIRMWARE}
    app, merged = images.values()
    if not exe.startswith(b'MZ') or not app.startswith(b'\xe9') or not merged.startswith(b'\xe9'):
        raise ValueError('Invalid executable or ESP32 image header')
    if not 0 < len(app) <= 0x140000 or merged[0x10000:] != app:
        raise ValueError('Merged image must contain the same application at 0x10000')
    manifest = (args.firmware / 'SHA256SUMS.txt').read_text(encoding='ascii')
    if manifest.splitlines() != checksums(images).decode('ascii').splitlines():
        raise ValueError('Firmware checksum mismatch')
    windows = add_package(dest, 'Windows-x64', {'Mochi.exe': exe}, """
1. 将压缩包解压到有写入权限的目录，双击 Mochi.exe。无需另装 Python。
2. 第一次使用请用 USB 数据线连接已烧录配套固件的小屏，选择「自动」。
3. 看到「USB 已连接」后即可使用。绑定成功后可改用独立供电和蓝牙。
4. 开机页可选时钟、Mochi 或图片。番茄钟和音乐律动都需手动开启。
5. 更新时关闭助手，替换 Mochi.exe，保留原目录中的 settings.local.json。
""", notices, args.exe.stat().st_mtime)
    firmware = add_package(dest, 'ESP32-C3-4MB', images, """
仅适用于 ESP32-C3 SuperMini 4 MB 与 ST7789 240 × 240 SPI 屏幕。接线见 Mochi-wiring.svg。
断电接线，屏幕 VCC 接 3.3 V。烧录时关闭桌面助手和串口监视器。
按设备情况选择一份镜像，不要同时写入两份，也无需整片擦除。

新板首次初始化  Mochi-Plus-C3-4MB.bin  写入 0x0，会覆盖旧分区表及设置。
同布局设备升级  Mochi-Plus-app.bin     写入 0x10000，仅适用于从 app0 启动的设备。

请先核对芯片、Flash 容量、分区和串口。详细步骤和命令见下方安装说明。
""", {**notices, 'Mochi-wiring.svg': (ROOT / 'previews/Mochi-wiring.svg').read_bytes()},
        (args.firmware / FIRMWARE[0]).stat().st_mtime)
    manifest = checksums({name: (dest / name).read_bytes() for name in (windows, firmware)})
    (dest / 'SHA256SUMS.txt').write_bytes(manifest)
    print(dest)
    print(manifest.decode('ascii'), end='')


if __name__ == '__main__':
    main()
