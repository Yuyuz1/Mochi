"""Build a sideloadable test APK with JDK 17, Android SDK 35 and Build Tools."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
from xml.etree import ElementTree
import zipfile

HERE = Path(__file__).resolve().parent
WORK = HERE.parent / '.build' / 'android-v11'
MANIFEST = HERE / 'AndroidManifest.xml'
NOTICE = HERE.parent / 'mochi_plus' / 'LICENSE'
VERSION = ElementTree.parse(MANIFEST).getroot().get(
    '{http://schemas.android.com/apk/res/android}versionName')
APK = WORK / 'dist' / f'Mochi-v{VERSION}-Android.apk'
WIN = os.name == 'nt'


def jdk(name):
    binary = name + ('.exe' if WIN else '')
    if os.environ.get('JAVA_HOME'):
        return str(Path(os.environ['JAVA_HOME']) / 'bin' / binary)
    found = shutil.which(name)
    if not found:
        raise SystemExit('Set JAVA_HOME to a JDK 17 installation.')
    return found


def run(*args, **kw):
    subprocess.run([str(s) for s in args], check=True, **kw)


def tools(sdk):
    platforms = sorted(int(path.parent.name.split('-')[-1])
                       for path in (sdk / 'platforms').glob('android-*/android.jar')
                       if path.parent.name[8:].isdigit() and int(path.parent.name[8:]) >= 35)
    builds = sorted((path for path in (sdk / 'build-tools').glob('*')
                     if re.fullmatch(r'\d+\.\d+\.\d+', path.name) and (path / 'lib/d8.jar').is_file()),
                    key=lambda p: tuple(map(int, p.name.split('.'))))
    if not platforms or not builds:
        raise SystemExit('Set ANDROID_HOME to an installed SDK with API 35+ and Build Tools.')
    return sdk / f'platforms/android-{platforms[0]}/android.jar', builds[-1]


def sign(apk, folder, temp):
    # This installation's test identity is deliberately outside of the source tree.
    private = WORK / 'keys'
    private.mkdir(parents=True, exist_ok=True)
    store, password = private / 'test.p12', private / 'pass'
    if not password.exists():
        if store.exists():
            raise SystemExit('Test signing password missing. Restore the original key files.')
        with password.open('x', encoding='ascii') as f:
            f.write(secrets.token_hex(24))
        password.chmod(0o600)
    env = dict(os.environ, MOCHI_TEST_PASS=password.read_text(encoding='ascii').strip())
    if not store.exists():
        run(jdk('keytool'), '-genkeypair', '-alias', 'mochi-test', '-keystore', store,
            '-storetype', 'PKCS12', '-storepass:env', 'MOCHI_TEST_PASS', '-keyalg', 'RSA',
            '-keysize', '3072', '-validity', '10000', '-dname', 'CN=Mochi Local Test', env=env)
        store.chmod(0o600)
    signer = folder / 'lib' / 'apksigner.jar'
    if signer.exists():
        run(jdk('java'), '-jar', signer, 'sign', '--ks', store, '--ks-key-alias', 'mochi-test',
            '--ks-pass', 'env:MOCHI_TEST_PASS', '--out', APK, apk, env=env)
        run(jdk('java'), '-jar', signer, 'verify', '--verbose', APK)
    else:
        lib = folder / 'apksig.jar'
        run(jdk('javac'), '-encoding', 'UTF-8', '-cp', lib, '-d', temp, HERE / 'SignApk.java')
        run(jdk('java'), '-cp', os.pathsep.join((str(lib), str(temp))), 'SignApk',
            store, apk, APK, env=env)


def build(temp, platform, folder):
    aapt = folder / ('aapt2.exe' if WIN else 'aapt2')
    d8 = folder / 'lib/d8.jar'
    if not d8.exists():
        d8 = folder / 'r8.jar'
    classes, dex, generated = (temp / d for d in ('classes', 'dex', 'generated'))
    for d in (classes, dex, generated):
        d.mkdir()
    res, unsigned = temp / 'resources.zip', temp / 'unsigned.apk'
    # Reuse original firmware renderings. No device state or imported photos.
    art = temp / 'res' / 'drawable-nodpi'
    art.mkdir(parents=True)
    shutil.copyfile(HERE.parent / 'previews/Mochi-faces.png', art / 'moods.png')
    run(aapt, 'compile', '--dir', HERE / 'res', '-o', res)
    run(aapt, 'compile', '--dir', art.parent, '-o', temp / 'art.zip')
    run(aapt, 'link', '-I', platform, '--manifest', MANIFEST, '--java', generated, '-o',
        unsigned, res, temp / 'art.zip')
    sources = [*sorted((HERE / 'src').rglob('*.java')), *generated.rglob('*.java')]
    run(jdk('javac'), '--release', '8', '-encoding', 'UTF-8', '-g:none', '-cp', platform,
        '-d', classes, *sources)
    compiled = temp / 'compiled.jar'
    with zipfile.ZipFile(compiled, 'w') as z:
        for p in sorted(classes.rglob('*.class')):
            z.write(p, p.relative_to(classes).as_posix())
    run(jdk('java'), '-cp', d8, 'com.android.tools.r8.D8', '--min-api', '28',
        '--release', '--lib', platform, '--output', dex, compiled)
    with zipfile.ZipFile(unsigned, 'a', zipfile.ZIP_DEFLATED) as z:
        z.write(dex / 'classes.dex', 'classes.dex')
        z.write(NOTICE, 'assets/LICENSE.txt')
    align = folder / ('zipalign.exe' if WIN else 'zipalign')
    if align.is_file():
        run(align, '-f', '4', unsigned, temp / 'aligned.apk')
        unsigned = temp / 'aligned.apk'
    sign(unsigned, folder, temp)
    with zipfile.ZipFile(APK) as z, APK.open('rb') as raw:
        expected = {'AndroidManifest.xml', 'classes.dex', 'resources.arsc', 'assets/LICENSE.txt'}
        if not expected <= set(z.namelist()) or z.testzip() is not None:
            raise SystemExit('APK integrity check failed.')
        if z.read('assets/LICENSE.txt') != NOTICE.read_bytes():
            raise SystemExit('Missing license notice.')
        # Android 11+ checks the *local* ZIP header, whose extra fields may
        # differ from the central directory. Check again after signing.
        table = z.getinfo('resources.arsc')
        raw.seek(table.header_offset + 26)
        name_size, extra_size = struct.unpack('<HH', raw.read(4))
        offset = table.header_offset + 30 + name_size + extra_size
        if table.compress_type != zipfile.ZIP_STORED or offset % 4 != 0:
            raise SystemExit('resources.arsc must be stored and aligned. Build with SDK zipalign.')
        print(f'resources.arsc stored at offset {offset} (4-byte aligned). MIT license included.')
    meta = subprocess.check_output([aapt, 'dump', 'badging', APK]).decode('utf-8')
    for item in ("package: name='com.yuyuz1.mochi'", f"versionName='{VERSION}'",
                 "launchable-activity: name='com.yuyuz1.mochi.MainActivity'"):
        if item not in meta:
            raise SystemExit('APK manifest check failed: ' + item)
    print(f'{hashlib.sha256(APK.read_bytes()).hexdigest()}  {APK.name}')
    print(APK)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, default=os.getenv('ANDROID_HOME') or os.getenv('ANDROID_SDK_ROOT'))
    parser.add_argument('--standalone', type=Path,
                        help='Alternative directory with AOSP android.jar, aapt2, r8.jar and apksig.jar')
    args = parser.parse_args()
    if args.standalone:
        folder = args.standalone.resolve()
        platform = folder / 'android.jar'
    elif args.sdk:
        platform, folder = tools(args.sdk.resolve())
    else:
        parser.error('Set ANDROID_HOME or pass --sdk.')
    APK.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        build(Path(temp), platform, folder)


if __name__ == '__main__':
    main()
