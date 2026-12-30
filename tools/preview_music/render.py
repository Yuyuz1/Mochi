"""Render the C++ panel code with synthetic 16-band test data. No audio is needed."""
from pathlib import Path
from PIL import Image
import math
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from preview_clock.render import find_gfx
from host_compiler import host_compiler

BUILD = ROOT / '.build' / 'native'
OUT = ROOT / 'previews'


def build():
    BUILD.mkdir(exist_ok=True, parents=True)
    exe = BUILD / ('music.exe' if os.name == 'nt' else 'music')
    gfx = find_gfx()
    flags = host_compiler() + ['-std=gnu++11','-O2','-Wall','-DARDUINO=10819',
             '-I'+str(HERE.parent/'preview_clock'/'stubs'),'-I'+str(gfx),'-I'+str(ROOT/'mochi_plus')]
    subprocess.run(flags+[HERE/'preview.cpp',gfx/'Adafruit_GFX.cpp','-o',exe],check=True)
    return exe


def render(exe,controls):
    lines=[' '.join(map(str,row)) for row in controls]
    data=subprocess.check_output([exe],input=('\n'.join(lines)+'\n').encode('ascii'))
    stride=240*240*3
    assert len(data)==stride*sum(1 for row in controls if row[1]>=0)
    return [Image.frombytes('RGB',(240,240),data[i:i+stride]) for i in range(0,len(data),stride)]


QUIET = (0,)*16
MAXIMUM = (255,)*16
RESET = (0,-1)


def demo(i):
    """A repeating set of envelopes, with a low pulse and moving upper accents."""
    t = math.tau*i/80
    def pulse(period,offset):
        return math.exp(-((i+offset)%period)*.32)
    def bell(x,center,width):
        return math.exp(-.5*((x-center)/width)**2)
    values=[]
    for x in range(16):
        low=(115+110*pulse(10,0))*bell(x,2.2+math.sin(3*t),1.08)
        mid=(100+55*math.cos(5*t+1))*bell(x,6.6+1.4*math.cos(2*t),1.23)
        high=(73+92*pulse(8,2))*bell(x,11.8+1.7*math.sin(2*t+.8),1.28)
        texture=27+23*math.sin(5*t+2*x)+24*math.sin(3*t-.65*x)**2
        values.append(min(255,max(0,round(low+mid+high+texture))))
    return (i*50,*values)


def main():
    exe=build()
    quiet=render(exe,[(0,*QUIET),(50,*QUIET)])
    assert quiet[0].tobytes()==quiet[1].tobytes()
    # Verify every frequency lights only its own column, from low to high.
    channels=[]
    for i in range(16):
        channels.extend([RESET,(1,*(255 if j==i else 0 for j in range(16)))])
    for i,image in enumerate(render(exe,channels)):
        for j in range(16):
            assert (max(image.getpixel((15+14*j,120)))>100)==(i==j)
    wrap=render(exe,[(0xfffffff0,*MAXIMUM),(26,*QUIET),RESET,(50,*QUIET)])
    normal=render(exe,[(0,*MAXIMUM),(42,*QUIET)])
    assert wrap[1].tobytes()==normal[1].tobytes()
    assert wrap[-1].tobytes()==quiet[0].tobytes()
    stress=[(40*i,*MAXIMUM) for i in range(10)]
    stress.extend((40*i,*QUIET) for i in range(10,56))
    full=render(exe,stress)
    assert full[0].tobytes()!=quiet[0].tobytes()
    assert full[-1].tobytes()==full[-6].tobytes()==quiet[0].tobytes()
    assert full[9].getpixel((15,29))!=full[9].getpixel((15,33))
    assert max(full[9].getpixel((15,24)))>180
    # One long render pause must also be enough to clear every peak.
    gap=render(exe,[(0,*MAXIMUM),(55,*MAXIMUM),(1855,*QUIET)])
    assert gap[-1].tobytes()==quiet[0].tobytes()
    # Warm up the peak followers before exporting one seamless four-second loop.
    frames=render(exe,[demo(i) for i in range(160)])[80:]
    OUT.mkdir(exist_ok=True)
    frames=frames[30:]+frames[:30]
    frames[0].save(OUT/'Mochi-music.png')
    sheet=Image.new('RGB',(3*240+4*10,3*240+4*10),'#262932')
    for n,image in enumerate([quiet[0],*(frames[i] for i in (0,8,13,20,33,50,68)),full[9]]):
        sheet.paste(image,(10+n%3*250,10+n//3*250))
    sheet.save(OUT/'Mochi-music-tests.png')
    frames[0].save(OUT/'Mochi-music.gif',save_all=True,append_images=frames[1:],duration=50,loop=0,optimize=False,disposal=2)
    print('Validated 16 independent bars, silence, clipping, peak decay, reset and 32-bit timer wraparound.')


if __name__ == '__main__':
    main()
