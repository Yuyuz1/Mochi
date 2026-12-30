"""Compile Mochi for ESP32-C3. Requires the toolchain and libraries in BUILD.md."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
CORE = '2.0.12'
FQBN = ('esp32:esp32:esp32c3:CDCOnBoot=cdc,FlashMode=dio,FlashSize=4M,'
        'FlashFreq=80,PartitionScheme=default')
LIBRARIES = {
    'Adafruit GFX Library': '1.12.6',
    'Adafruit ST7735 and ST7789 Library': '1.11.0',
    'Adafruit BusIO': '1.17.4',
    'NimBLE-Arduino': '2.5.1',
}
BLE_FLAGS = ('-DCONFIG_BT_NIMBLE_MAX_CONNECTIONS=1 -DCONFIG_BT_NIMBLE_ROLE_CENTRAL=0 '
             '-DCONFIG_BT_NIMBLE_ROLE_OBSERVER=0 -DCONFIG_BT_NIMBLE_MAX_BONDS=1')


def properties(text):
    return dict(line.split('=', 1) for line in text.splitlines()
                if '=' in line and not line.startswith('#'))


def find_libraries(folder, work):
    found = {}
    for file in folder.glob('*/library.properties'):
        meta = properties(file.read_text(encoding='utf-8-sig', errors='replace'))
        name = meta.get('name')
        if name in LIBRARIES and meta.get('version') == LIBRARIES[name]:
            found[name] = file.parent
    missing = [f'{k}@{v}' for k, v in LIBRARIES.items() if k not in found]
    if missing:
        raise SystemExit(f'Missing in {folder}: {", ".join(missing)}. See BUILD.md.')

    # Hundreds of individual BLE objects can exceed the Windows command-line
    # limit. Ask Arduino to archive a local copy without editing the installation.
    nimble = found['NimBLE-Arduino']
    local = work / 'lib' / 'NimBLE-Arduino'
    shutil.copytree(nimble / 'src', local / 'src', dirs_exist_ok=True)
    meta = (nimble / 'library.properties').read_text(encoding='utf-8-sig')
    (local / 'library.properties').write_text(meta.rstrip() + '\ndot_a_linkage=true\n',
                                              encoding='utf-8')
    return [local] + [found[k] for k in LIBRARIES if k != 'NimBLE-Arduino']


def package(build, platform, esptool, dist, app_only):
    sketch = 'mochi_plus.ino'
    app = build / (sketch + '.bin')
    if not 0 < app.stat().st_size <= 0x140000:
        raise SystemExit('Application does not fit the default 4 MB partition layout.')
    dist.mkdir(exist_ok=True)
    files = [dist / 'Mochi-Plus-app.bin']
    shutil.copyfile(app, files[0])
    if not app_only:
        parts = [(0, build / (sketch + '.bootloader.bin')),
                 (0x8000, build / (sketch + '.partitions.bin')),
                 (0xe000, platform / 'tools' / 'partitions' / 'boot_app0.bin'),
                 (0x10000, app)]
        merged = dist / 'Mochi-Plus-C3-4MB.bin'
        cmd = [sys.executable, esptool] if esptool.suffix == '.py' else [esptool]
        subprocess.run(cmd + ['--chip', 'esp32c3', 'merge_bin', '-o', merged,
                              '--flash_mode', 'dio', '--flash_freq', '80m', '--flash_size', '4MB']
                       + [x for offset, file in parts for x in (hex(offset), file)], check=True)
        # esptool may update flash settings in the bootloader header.
        data = merged.read_bytes()
        for offset, file in parts[1:]:
            if data[offset:offset + file.stat().st_size] != file.read_bytes():
                raise SystemExit(f'Merged image mismatch at {offset:#x}')
        files.append(merged)
    sums = ''.join(f'{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n' for f in files)
    (dist / 'SHA256SUMS.txt').write_text(sums, encoding='ascii')
    print(f'Firmware in {dist}\n{sums}')


def check_paths(image, roots):
    # ESP-IDF assertions can carry __FILE__ into a release image.
    data = image.read_bytes().lower()
    for root in roots:
        for path in {str(root), root.as_posix()}:
            if len(root.parts) > 1 and path.lower().encode('utf-8') in data:
                raise SystemExit('Firmware contains an absolute local path. Check the compiler flags.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', default=os.environ.get('ARDUINO_CLI', 'arduino-cli'))
    parser.add_argument('--config-file', type=Path, help='Optional arduino-cli.yaml')
    parser.add_argument('--libraries', type=Path, default=ROOT / '.build' / 'arduino' / 'libraries')
    parser.add_argument('--build-dir', type=Path, default=ROOT / '.build' / 'firmware')
    parser.add_argument('--app-only', action='store_true', help='Skip the merged image')
    args = parser.parse_args()
    if not shutil.which(args.cli):
        parser.error('Set ARDUINO_CLI or pass --cli with the arduino-cli executable path.')
    work = args.build_dir.resolve()
    obj = work / 'obj'
    work.mkdir(parents=True, exist_ok=True)
    cli = [args.cli]
    if args.config_file:
        cli.extend(['--config-file', args.config_file.resolve()])
    cmd = cli + ['compile', '--fqbn', FQBN, '--build-path', obj]
    if b'--build-cache-path' in subprocess.check_output(cli + ['compile', '--help']):
        cmd.extend(['--build-cache-path', work / 'cache'])
    libraries = args.libraries.resolve()
    for lib in find_libraries(libraries, work):
        cmd.extend(['--library', lib])
    sketch = ROOT / 'mochi_plus'
    props = properties(subprocess.check_output(cmd + ['--show-properties', sketch], encoding='utf-8'))
    platform = Path(props['runtime.platform.path'])
    if platform.name != CORE or props.get('build.partitions') != 'default':
        raise SystemExit(f'Expected esp32:esp32@{CORE} with default partitions. Got {platform}.')
    esptool = Path(props['tools.esptool_py.path']) / props['tools.esptool_py.cmd']
    roots = {ROOT: '/mochi', libraries: '/libraries', work: '/build', platform: '/esp32'}
    maps = ' '.join(f'"-ffile-prefix-map={path.as_posix()}={alias}"'
                    for path, alias in roots.items())
    for language in ('c', 'cpp'):
        cmd.extend(['--build-property', f'compiler.{language}.extra_flags={BLE_FLAGS} {maps}'])
    print(f'Compiling {FQBN} on ESP32 Core {CORE}. The first build may take several minutes.',
          flush=True)
    subprocess.run(cmd + [sketch], check=True)
    check_paths(obj / 'mochi_plus.ino.bin', [*roots, Path.home()])
    package(obj, platform, esptool, work / ('app' if args.app_only else 'dist'), args.app_only)


if __name__ == '__main__':
    main()
