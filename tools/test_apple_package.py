"""Offline release checks. Synthetic bundles contain no executable code or signing data."""
from pathlib import Path
import plistlib
import struct
import tempfile
import unittest
import zipfile

from package_release import ROOT, VERSION, read_client


def macho(platform=2, cpu=0x0100000c, minimum=16):
    uuid = struct.pack('<II16x', 0x1b, 24)
    build = struct.pack('<8I', 0x32, 32, platform, minimum << 16, 26 << 16, 1, 3, 1)
    return struct.pack('<8I', 0xfeedfacf, cpu, 0, 2, 2, len(uuid + build), 0, 0) + uuid + build


class ApplePackageTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'Mochi.ipa'
        self.info = dict(CFBundleExecutable='Mochi', CFBundleIdentifier='com.yuyuz1.mochi',
                         CFBundlePackageType='APPL', CFBundleShortVersionString=VERSION,
                         CFBundleVersion=VERSION.replace('.', ''), DTPlatformName='iphoneos',
                         DTSDKName='iphoneos26.0', CFBundleSupportedPlatforms=['iPhoneOS'],
                         UIDeviceFamily=[1, 2], LSRequiresIPhoneOS=True, MinimumOSVersion='16.0',
                         NSMicrophoneUsageDescription='Audio', NSLocalNetworkUsageDescription='LAN',
                         NSBluetoothAlwaysUsageDescription='BLE')
        self.files = {'Mochi': macho(), 'Assets.car': b'assets',
                      'LICENSE.txt': (ROOT / 'apple/Resources/LICENSE.txt').read_bytes(),
                      **{f'mood{i}.png': b'png' for i in range(6)}}

    def package(self, *, prefix='Payload/Mochi.app/', mode=0o100755, extra=None, **info):
        files = {**self.files, 'Info.plist': plistlib.dumps({**self.info, **info})}
        with zipfile.ZipFile(self.path, 'w') as archive:
            if prefix.startswith('Payload/'):
                archive.writestr('Payload/', b'')
            archive.writestr(prefix, b'')
            for name, data in files.items():
                entry = zipfile.ZipInfo(prefix + name)
                entry.external_attr = (mode if name == 'Mochi' else 0o100644) << 16
                archive.writestr(entry, data)
            if extra:
                archive.writestr(extra, b'unexpected')
        return self.path

    def test_ipa_keeps_original_bytes(self):
        path = self.package()
        self.assertEqual(read_client(path, 'iOS-Unsigned'), path.read_bytes())

    def test_simulator_is_separate(self):
        self.files['Mochi'] = macho(platform=7)
        path = self.package(prefix='Mochi.app/', DTPlatformName='iphonesimulator',
                            CFBundleSupportedPlatforms=['iPhoneSimulator'], DTSDKName='iphonesimulator26.0')
        self.assertEqual(read_client(path, 'iOS-Simulator'), path.read_bytes())
        with self.assertRaises(ValueError):
            read_client(path, 'iOS-Unsigned')

    def test_device_plist_cannot_disguise_wrong_binary(self):
        for binary in (macho(platform=7), macho(cpu=0x01000007), macho(minimum=17),
                       macho()[:-1], macho()[:32], b'invalid'):
            with self.subTest(binary=binary), self.assertRaises(ValueError):
                self.files['Mochi'] = binary
                read_client(self.package(), 'iOS-Unsigned')

    def test_identity_platform_and_permissions(self):
        for key, value in [('DTPlatformName', 'iphonesimulator'), ('DTSDKName', 'iphonesimulator26.0'),
                           ('CFBundleSupportedPlatforms', ['iPhoneSimulator']), ('UIDeviceFamily', [1]),
                           ('CFBundleVersion', '0'), ('CFBundleShortVersionString', '0.0.0'),
                           ('CFBundleIdentifier', 'com.example.other'), ('NSMicrophoneUsageDescription', ''),
                           ('NSLocalNetworkUsageDescription', ''), ('NSBluetoothAlwaysUsageDescription', '')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                read_client(self.package(**{key: value}), 'iOS-Unsigned')

    def test_signing_material_and_unexpected_payloads(self):
        for name in ('embedded.mobileprovision', 'personal.p12', '_CodeSignature/CodeResources',
                     'settings.local.json', '../Other.app/Mochi', 'Mochi/other', 'info.plist'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                read_client(self.package(extra='Payload/Mochi.app/' + name), 'iOS-Unsigned')

    def test_bundle_integrity(self):
        for mode in (0o100644, 0o120755):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                read_client(self.package(mode=mode), 'iOS-Unsigned')
        for name in ('mood3.png', 'Assets.car', 'LICENSE.txt'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.files[name] = b'wrong license' if name == 'LICENSE.txt' else b''
                read_client(self.package(), 'iOS-Unsigned')
            self.files[name] = b'restored'


if __name__ == '__main__':
    unittest.main()
