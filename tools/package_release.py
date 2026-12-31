"""Assemble Mochi downloads from named files only. Never read user settings or device data."""
import argparse
import hashlib
import io
from pathlib import Path, PurePosixPath
import plistlib
import re
import stat
import struct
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
APPLE_FORMATS = {'macOS': 'zip', 'iOS-Simulator': 'zip', 'iOS-Unsigned': 'ipa'}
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


def check_device_binary(binary):
    """Both simulator and device builds can be arm64. Inspect the actual Mach-O platform."""
    # mach_header_64, MH_MAGIC_64, CPU_TYPE_ARM64, MH_EXECUTE
    if len(binary) < 32:
        raise ValueError('Truncated iOS executable')
    magic, cpu, _, kind, count, size = struct.unpack_from('<6I', binary)
    offset, end = 32, 32 + size
    if (magic, cpu, kind) != (0xfeedfacf, 0x0100000c, 2) or end > len(binary):
        raise ValueError('Expected a thin arm64 iOS executable')
    found = False
    for _ in range(count):
        if offset + 8 > end:
            raise ValueError('Truncated Mach-O load command')
        command, length = struct.unpack_from('<II', binary, offset)
        if length < 8 or length % 8 or offset + length > end:
            raise ValueError('Invalid Mach-O load command size')
        if command == 0x32:  # LC_BUILD_VERSION
            if found or length < 24:
                raise ValueError('Invalid Mach-O build version')
            platform, minimum, _, tools = struct.unpack_from('<4I', binary, offset + 8)
            # PLATFORM_IOS=2, PLATFORM_IOSSIMULATOR=7. Target iOS 16.0.
            if platform != 2 or minimum != 16 << 16 or length != 24 + tools * 8:
                raise ValueError('Expected a physical iOS device target with minimum iOS 16.0')
            found = True
        offset += length
    if not found or offset != end:
        raise ValueError('Missing or inconsistent iOS build version')


def read_client(path, platform):
    """Validate a signed APK or a pre-zipped Xcode bundle without repacking it."""
    data = path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.namelist()
        if len({entry.casefold() for entry in entries}) != len(entries) or archive.testzip():
            raise ValueError(f'Corrupt or ambiguous archive: {path.name}')
        for item in archive.infolist():
            name = item.filename
            parts = PurePosixPath(name).parts
            if (not parts or name.startswith('/') or '..' in parts or '\\' in name or ':' in name or
                    item.flag_bits & 1 or stat.S_ISLNK(item.external_attr >> 16) or
                    name.lower().endswith(('.p12', '.p8', '.mobileprovision', '.key', '.jks',
                                           '.pem', '.keystore', '.provisionprofile', '.local.json',
                                           '.pfx', '.xcuserstate', '.dat', '.rgb'))):
                raise ValueError(f'Unexpected file: {name}')
            check_privacy(archive.read(name), name)
        if platform == 'Android':
            required = {'classes.dex', 'AndroidManifest.xml', 'resources.arsc', 'assets/LICENSE.txt'}
            if not required.issubset(entries) or data[archive.start_dir-16:archive.start_dir] != b'APK Sig Block 42':
                raise ValueError('Missing Android payload or signing block')
            manifest = archive.read('AndroidManifest.xml')
            if any(value.encode('utf-16le') not in manifest for value in (
                    'com.yuyuz1.mochi', VERSION, 'android.permission.RECORD_AUDIO',
                    'android.permission.FOREGROUND_SERVICE_MEDIA_PROJECTION')):
                raise ValueError('Android manifest identity or version mismatch')
            notice = 'assets/LICENSE.txt'
        elif platform in APPLE_FORMATS:
            mac = platform == 'macOS'
            device = platform == 'iOS-Unsigned'
            prefix = 'Payload/Mochi.app/' if device else 'Mochi.app/'
            if mac:
                prefix += 'Contents/'
            executable = prefix + ('MacOS/Mochi' if mac else 'Mochi')
            resources = prefix + ('Resources/' if mac else '')
            notice = resources + 'LICENSE.txt'
            required = {prefix + 'Info.plist', executable, notice, resources + 'Assets.car',
                        *(resources + f'mood{i}.png' for i in range(6))}
            optional = {prefix + 'PkgInfo'}
            if mac:
                required.add(prefix + '_CodeSignature/CodeResources')
                optional.add(resources + 'AppIcon.icns')
            elif not device:
                optional.add(prefix + '_CodeSignature/CodeResources')
            if not required.issubset(entries) or any(not archive.getinfo(n).file_size for n in required):
                raise ValueError(f'Missing Apple bundle files: {platform}')
            info = plistlib.loads(archive.read(prefix + 'Info.plist'))
            expected = {'macOS': 'MacOSX', 'iOS-Simulator': 'iPhoneSimulator',
                        'iOS-Unsigned': 'iPhoneOS'}[platform]
            if (info.get('CFBundleIdentifier') != 'com.yuyuz1.mochi' or
                    info.get('CFBundlePackageType') != 'APPL' or
                    info.get('CFBundleShortVersionString') != VERSION or
                    not all(info.get(key) for key in ('NSMicrophoneUsageDescription',
                                                      'NSLocalNetworkUsageDescription',
                                                      'NSBluetoothAlwaysUsageDescription')) or
                    info.get('DTPlatformName') != expected.lower() or
                    info.get('CFBundleSupportedPlatforms') != [expected] or
                    info.get('CFBundleExecutable') != 'Mochi' or
                    not archive.getinfo(executable).external_attr >> 16 & 0o111):
                raise ValueError(f'Unexpected Apple bundle or permissions: {platform}')
            if device:
                if (info.get('MinimumOSVersion') != '16.0' or info.get('UIDeviceFamily') != [1, 2]
                        or info.get('LSRequiresIPhoneOS') is not True
                        or not info.get('DTSDKName', '').startswith('iphoneos')
                        or info.get('CFBundleVersion') != VERSION.replace('.', '')):
                    raise ValueError('Expected an iOS 16+ build for iPhone and iPad')
                check_device_binary(archive.read(executable))
            elif mac:
                binary = archive.read(executable)
                magic, count = struct.unpack_from('>II', binary)
                step = 20 if magic == 0xcafebabe else 32
                if (magic not in (0xcafebabe, 0xcafebabf) or count != 2 or
                        {struct.unpack_from('>I', binary, 8 + step * i)[0] for i in range(2)}
                        != {0x01000007, 0x0100000c}):
                    raise ValueError('Expected a universal macOS app for x86_64 and arm64')
            for name in set(entries) - required - optional:
                if device and name in ('Payload/', prefix):
                    continue
                if not device and name.endswith('/') and name.startswith(('Mochi.app/', '__MACOSX/')):
                    continue
                if not device and name.startswith('__MACOSX/') and PurePosixPath(name).name.startswith('._'):
                    continue
                if not re.fullmatch(re.escape(resources) + r'AppIcon[\d@~a-zA-Z_.-]+\.png', name):
                    raise ValueError(f'Unexpected Apple resource: {name}')
        else:
            raise ValueError(f'Unknown client platform: {platform}')
        license_text = (ROOT / 'mochi_plus/LICENSE').read_text(encoding='utf-8')
        if archive.read(notice).decode('utf-8').splitlines() != license_text.splitlines():
            raise ValueError(f'Missing MIT notice: {path.name}')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=ROOT / '.build/desktop-dist/Mochi.exe')
    parser.add_argument('--firmware', type=Path, default=ROOT / '.build/firmware/dist')
    parser.add_argument('--android', type=Path, help='Directory containing the verified APK')
    parser.add_argument('--apple', type=Path, help='Directory containing the macOS and simulator ZIPs and unsigned iOS IPA')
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
    clients = {}
    for platform, ext in {'Android': 'apk', **APPLE_FORMATS}.items():
        folder = args.android if platform == 'Android' else args.apple
        if folder is not None:
            name = f'Mochi-{TAG}-{platform}.{ext}'
            clients[name] = read_client(folder / name, platform)
    windows = add_package(dest, 'Windows-x64', {'Mochi.exe': exe}, """
1. 将压缩包解压到有写入权限的目录，双击 Mochi.exe。无需另装 Python。
2. 默认使用 USB 数据线。也可以选「蓝牙」，点「搜索」，找到 Mochi 后点「连接」。
3. 如需配对，在助手中输入小屏上的六位码。断开、掉线或重启后需手动重新连接蓝牙。
4. 开机页可选时钟、Mochi 或图片。番茄钟和音乐律动都需手动开启。
5. 更新时关闭助手，替换 Mochi.exe，保留原目录中的 settings.local.json。
6. 新板热点默认密码为 88888888。请通过 USB 或蓝牙连接，在左侧点「改密码」及时更换。修改后需要用新密码重新加入热点。
7. 手机或 Mac 使用 v1.1.2 及以上固件可独立发送频谱。期间 Windows 暂停分析声音，仍可同步天气。请在发送端停止律动以切回电脑。
""", notices, args.exe.stat().st_mtime)
    firmware = add_package(dest, 'ESP32-C3-4MB', images, """
仅适用于 ESP32-C3 SuperMini 4 MB 与 ST7789 240 × 240 SPI 屏幕。接线见 Mochi-wiring.svg。
断电接线，屏幕 VCC 接 3.3 V。烧录时关闭桌面助手和串口监视器。
按设备情况选择一份镜像，不要同时写入两份，也无需整片擦除。

新板首次初始化  Mochi-Plus-C3-4MB.bin  写入 0x0，会覆盖旧分区表及设置。
同布局设备升级  Mochi-Plus-app.bin     写入 0x10000，仅适用于从 app0 启动的设备。

新板 Wi-Fi 热点初始密码为 88888888。请及时通过 USB 或已配对的蓝牙在助手内修改。
只升级应用分区会保留已有的有效密码。可通过助手让小屏显示当前密码。

手机独立律动需要 v1.1.2 或更高版本的原生助手和固件。通过蓝牙或热点连接，
进入「音乐律动」选择音源并开始。内置网页仅显示状态，不能采集声音。

请先核对芯片、Flash 容量、分区和串口。详细步骤和命令见下方安装说明。
""", {**notices, 'Mochi-wiring.svg': (ROOT / 'previews/Mochi-wiring.svg').read_bytes()},
        (args.firmware / FIRMWARE[0]).stat().st_mtime)
    for name, data in clients.items():
        (dest / name).write_bytes(data)
    names = [windows, *clients, firmware]
    if set(p.name for p in dest.iterdir()) - {*names, 'SHA256SUMS.txt'}:
        raise ValueError('Unexpected files in release folder. Check previous output and platform options.')
    manifest = checksums({name: (dest / name).read_bytes() for name in names})
    (dest / 'SHA256SUMS.txt').write_bytes(manifest)
    print(dest)
    print(manifest.decode('ascii'), end='')


if __name__ == '__main__':
    main()
