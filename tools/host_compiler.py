"""Find the native C++ compiler used by the audio module and offline previews."""
import os
from pathlib import Path
import shutil
import subprocess


def host_compiler():
    compiler = shutil.which(os.environ.get('CXX', 'g++'))
    if not compiler:
        raise SystemExit('Install g++ or set CXX to the compiler path.')
    flags = [compiler]
    if os.name != 'nt':
        return flags

    flags.append('-static')
    # Some MinGW installations cannot find the DLLs in bin from lib/gcc.
    # Keep a private runtime under .build, using only the selected toolchain.
    tools = Path(compiler).resolve().parent
    if not (tools / 'libmpfr-6.dll').is_file():
        return flags
    host = Path(__file__).resolve().parents[1] / '.build' / 'native' / 'host'
    host.mkdir(exist_ok=True, parents=True)
    for name in ('libgmp-10.dll', 'libisl-23.dll', 'libmpc-3.dll', 'libmpfr-6.dll',
                 'libzstd.dll', 'libgcc_s_seh-1.dll', 'libwinpthread-1.dll', 'zlib1.dll',
                 'libstdc++-6.dll', 'as.exe', 'ld.exe', 'libiconv-2.dll', 'libintl-8.dll',
                 'libxxhash.dll', 'cc1plus.exe', 'collect2.exe'):
        src = tools / name
        if not src.is_file() and name in ('cc1plus.exe', 'collect2.exe'):
            src = Path(subprocess.check_output([compiler, '-print-prog-name=' + name[:-4]],
                                               text=True).strip())
        if not src.is_absolute() or not src.is_file():
            continue
        target = host / name
        if not target.is_file() or (src.stat().st_size, src.stat().st_mtime_ns) != (
                target.stat().st_size, target.stat().st_mtime_ns):
            shutil.copy2(src, target)
    return flags + ['-B' + str(host) + '/', '-fno-use-linker-plugin']
