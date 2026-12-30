"""Build a Windows companion with offline artwork, WASAPI and Bluetooth LE."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / 'desktop'
WORK = ROOT / '.build' / 'windows'
WORK.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(DESKTOP))


def make_version():
    """Use the release version for both the app and Explorer's file properties."""
    from PyInstaller.utils.win32 import versioninfo as vi
    version = (ROOT / 'VERSION').read_text(encoding='ascii').strip()
    parts = tuple(map(int, version.split('.')))
    if len(parts) != 3 or any(n < 0 or n > 65535 for n in parts):
        raise ValueError('VERSION must contain three unsigned 16-bit components.')
    fields = {
        'FileDescription': 'Mochi Windows 桌面助手',
        'FileVersion': version,
        'InternalName': 'Mochi',
        'OriginalFilename': 'Mochi.exe',
        'ProductName': 'Mochi',
        'ProductVersion': version,
    }
    info = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=parts + (0,), prodvers=parts + (0,)),
        kids=[
            vi.StringFileInfo([vi.StringTable('080404B0', [
                vi.StringStruct(key, value) for key, value in fields.items()])]),
            vi.VarFileInfo([vi.VarStruct('Translation', [2052, 1200])]),
        ])
    target = WORK / 'Mochi.version'
    target.write_text(str(info), encoding='utf-8')
    return target


def make_icon():
    from PIL import Image
    from PyQt5.QtWidgets import QApplication
    from ui import glyph
    app = QApplication([])
    png = WORK / 'icon.png'
    icon = DESKTOP / 'ui_assets' / 'Mochi.ico'
    if not glyph('logo', 128).save(str(png)):
        raise RuntimeError('Could not render the application icon')
    with Image.open(png) as image:
        image.save(icon, sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
    app.quit()
    return icon


def main():
    if os.name != 'nt':
        raise SystemExit('Build on Windows using python -m pip install PyInstaller')
    from build_audio import DLL, NATIVE, compile_native
    if not DLL.exists() or any(p.stat().st_mtime > DLL.stat().st_mtime for p in NATIVE.glob('*')):
        compile_native()
    icon = make_icon()
    version = make_version()
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--onefile', '--windowed', '--noconfirm',
        '--name', 'Mochi', '--icon', str(icon), '--distpath', os.getenv('MOCHI_DIST', str(DESKTOP)),
        '--version-file', str(version), '--add-data', str(ROOT / 'VERSION') + ';.',
        '--specpath', str(WORK), '--workpath', str(WORK / 'temp'),
        '--add-binary', str(DLL) + ';.',
        '--add-data', str(DESKTOP / 'cities.csv.gz') + ';.',
        '--add-data', str(DESKTOP / 'ui_assets' / 'lake.png') + ';ui_assets',
        '--add-data', str(DESKTOP / 'ui_assets' / 'faces') + ';ui_assets/faces',
        '--collect-submodules', 'bleak.backends.winrt', '--collect-submodules', 'winrt',
        '--collect-binaries', 'winrt',
        '--exclude-module', 'tkinter', '--exclude-module', 'numpy',
        str(DESKTOP / 'mochi.py')], check=True, cwd=ROOT)


if __name__ == '__main__':
    main()
