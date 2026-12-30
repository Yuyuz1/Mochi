"""Build the Windows x64 WASAPI analyser with MinGW-w64, without a separate runtime."""
from pathlib import Path
import subprocess

from host_compiler import host_compiler

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'desktop' / 'native'
DLL = ROOT / 'desktop' / 'mochi_audio.dll'


def compile_native():
    cmd = host_compiler() + ['-std=c++17', '-O2', '-Wall', '-Wextra', '-s']
    subprocess.run(cmd + ['-shared', str(NATIVE / 'loopback.cpp'), '-o', str(DLL), '-lole32', '-luuid'], check=True)
    return cmd


if __name__ == '__main__':
    compile_native()
    print(DLL)
