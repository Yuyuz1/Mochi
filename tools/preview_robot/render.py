"""Render the real indexed firmware graphics, including all six 4-second loops."""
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
ASSETS = ROOT / 'desktop' / 'ui_assets' / 'faces'


def build():
    BUILD.mkdir(exist_ok=True, parents=True)
    exe = BUILD / ('robot.exe' if os.name == 'nt' else 'robot')
    gfx = find_gfx()
    flags = host_compiler() + ['-std=gnu++11','-O2','-Wall','-DARDUINO=10819',
             '-I'+str(HERE.parent/'preview_clock'/'stubs'),'-I'+str(gfx),'-I'+str(ROOT/'mochi_plus')]
    subprocess.run(flags+[HERE/'preview.cpp',gfx/'Adafruit_GFX.cpp','-o',exe],check=True)
    return exe


def render(exe, timeline):
    commands=''.join(f'{ms} {mood}\n' for ms,mood in timeline)
    data=subprocess.check_output([exe],input=commands.encode('ascii'))
    stride=768+240*240
    assert len(data)==stride*len(timeline)
    images=[]
    for offset in range(0,len(data),stride):
        image=Image.frombytes('P',(240,240),data[offset+768:offset+stride])
        image.putpalette(data[offset:offset+768])
        images.append(image)
    return images


def sheet(faces):
    output=Image.new('RGB',(760,510),'#262932')
    for i,face in enumerate(faces):
        output.paste(face,(10+i%3*250,10+i//3*250))
    return output


def animation(path,frames):
    frames[0].save(path,save_all=True,append_images=frames[1:],duration=50,loop=0,
                   optimize=False,disposal=1)
    with Image.open(path) as check:
        duration=0
        for i in range(check.n_frames):
            check.seek(i)
            assert check.convert('RGB').tobytes()==frames[duration//50].convert('RGB').tobytes()
            duration+=check.info['duration']
        assert duration==4000 and check.info['loop']==0


def main():
    exe=build()
    OUT.mkdir(exist_ok=True)
    ASSETS.mkdir(exist_ok=True,parents=True)
    faces=[]
    for i in range(6):
        loop=render(exe,[(t,i) for t in range(0,4001,50)])
        end=loop.pop()
        assert loop[0].tobytes()==end.tobytes()
        assert len({frame.tobytes() for frame in loop})>12
        for frame in loop:
            assert all(frame.getpixel(p)==0 for p in ((0,0),(239,0),(0,239),(239,239)))
        # A single palette per expression keeps the GIF identical to the panel.
        animation(ASSETS/f'{i}.gif',loop)
        faces.append(loop)
    starts=[frames[0] for frames in faces]
    check=render(exe,[(4000,5),(4000,3),(0,255),(0xffffffff,4),(0xffffffff%4000,4)])
    assert check[0].tobytes()==starts[5].tobytes()
    assert check[1].tobytes()==starts[3].tobytes()
    assert check[2].tobytes()==starts[0].tobytes()
    assert check[3].tobytes()==check[4].tobytes()
    assert len({frame.tobytes() for frame in starts})==6
    sheet(starts).save(OUT/'Mochi-faces.png')
    combined=[sheet(frame) for frame in zip(*faces)]
    colors=combined[0].quantize(256)
    frames=[f.quantize(palette=colors,dither=Image.Dither.NONE) for f in combined]
    animation(OUT/'Mochi-faces.gif',frames)
    print('Validated six 4-second loops, corner colors, reset, mood fallback and wraparound.')


if __name__=='__main__':
    main()
