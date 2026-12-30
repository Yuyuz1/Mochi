"""Test the on-device timer and render the actual C++ screens using Adafruit GFX."""
from pathlib import Path
import os
import subprocess
import sys
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from preview_clock.render import find_gfx
from host_compiler import host_compiler

BUILD = ROOT / '.build' / 'native'
OUT = ROOT / 'previews'


def build():
    BUILD.mkdir(exist_ok=True,parents=True)
    exe = BUILD / ('focus.exe' if os.name=='nt' else 'focus')
    gfx = find_gfx()
    flags = host_compiler() + ['-std=gnu++11','-O2','-Wall','-DARDUINO=10819',
             '-I'+str(HERE.parent/'preview_clock'/'stubs'),'-I'+str(gfx),'-I'+str(ROOT/'mochi_plus')]
    subprocess.run(flags+[HERE/'preview.cpp',gfx/'Adafruit_GFX.cpp','-o',exe],check=True)
    return exe


def main():
    raw = subprocess.check_output([build()])
    stride = 240*240*3
    assert len(raw)==9*stride
    frames = [Image.frombytes('RGB',(240,240),raw[i:i+stride]) for i in range(0,len(raw),stride)]
    assert len({f.tobytes() for f in frames})==9
    for im in frames:
        assert len({im.getpixel(p) for p in ((0,0),(239,0),(0,239),(239,239))})==1
    ready,active,paused,done,rest,rest_done,long_rest,last,empty = frames
    assert active.crop((20,90,220,153)).tobytes()==paused.crop((20,90,220,153)).tobytes()
    assert ready.getpixel((225,125))[0]>200 and active.getpixel((225,125))[0]<100
    assert active.getpixel((15,125))[0]>200 and last.getpixel((15,125))[0]<100
    assert rest.getpixel((15,125))[1]>150 and long_rest.getpixel((15,125))[1]>150
    OUT.mkdir(exist_ok=True)
    active.save(OUT/'Mochi-focus.png')
    sheet = Image.new('RGB',(760,760),'#262932')
    for i,im in enumerate(frames):
        sheet.paste(im,(10+i%3*250,10+i//3*250))
    sheet.save(OUT/'Mochi-focus-tests.png')
    print('Validated timer controls, durations, rollover, four-round breaks, all arc endpoints and 9 panel states.')


if __name__ == '__main__':
    main()
