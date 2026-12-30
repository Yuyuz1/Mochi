"""Render Mochi's real C++ clock to an offline PNG. No serial or network access."""
import argparse
from datetime import date, time
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))
from host_compiler import host_compiler

OUT = ROOT / '.build' / 'native'
SKETCH = ROOT / 'mochi_plus'


def find_gfx():
    """Use the same Adafruit GFX source tree for all four offline renderers."""
    override = os.environ.get('ADAFRUIT_GFX')
    if override:
        candidates = [Path(override).expanduser()]
    else:
        candidates = []
        for base in (ROOT / '.build' / 'arduino', ROOT / '.build'):
            candidates.extend(sorted((base / 'libraries').glob('Adafruit_GFX*'), reverse=True))
    for folder in candidates:
        if (folder / 'Adafruit_GFX.cpp').is_file() and (folder / 'Adafruit_GFX.h').is_file():
            return folder.resolve()
    raise SystemExit('Set ADAFRUIT_GFX to the Arduino Adafruit GFX library directory.')


def build(sketch=SKETCH):
    OUT.mkdir(exist_ok=True, parents=True)
    gfx = find_gfx()
    if not (sketch/'clock_face.h').is_file():
        raise SystemExit(f'Missing {sketch / "clock_face.h"}')
    flags = host_compiler() + ['-std=gnu++11', '-O2', '-DARDUINO=10819',
             '-I'+str(HERE/'stubs'), '-I'+str(gfx), '-I'+str(sketch)]

    def stale(product, sources):
        return not product.exists() or any(
            source.stat().st_mtime_ns > product.stat().st_mtime_ns for source in sources
        )

    obj = OUT/'gfx.o'
    binary = OUT/('render.exe' if os.name=='nt' else 'render')
    cpp = gfx/'Adafruit_GFX.cpp'
    if stale(obj, [Path(__file__), cpp, gfx/'glcdfont.c', *gfx.glob('*.h'), *(HERE/'stubs').glob('*.h')]):
        subprocess.run(flags+['-c', cpp, '-o', obj],check=True)
    if stale(binary, [obj, HERE/'preview.cpp', *sketch.rglob('*.h'), *sketch.rglob('*.inc')]):
        subprocess.run(flags+[HERE/'preview.cpp', obj, '-o', binary],check=True)
    return binary


def render(binary, cases, city=''):
    """Render a sequence of (date, time, Celsius or None, WMO code) tuples."""
    label = '-'
    if city:
        sys.path.insert(0, str(ROOT/'desktop'))
        from city_label import city_packet
        label = city_packet(city)[5:].strip()
    input_text = ''.join(f'{d.year} {d.month} {d.day} {d.isoweekday()%7} '
                         f'{t.hour} {t.minute} {t.second} {int(c is not None)} '
                         f'{round((c or 0)*10)} {code}\n' for d,t,c,code in cases)
    raw = subprocess.check_output([binary, label],input=input_text.encode('ascii'))
    stride = 240*240*3
    assert len(raw)==stride*len(cases), f'Unexpected RGB length {len(raw)}'
    return [Image.frombytes('RGB',(240,240),raw[i:i+stride]) for i in range(0,len(raw),stride)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', type=date.fromisoformat, default=date.today())
    parser.add_argument('--time', type=time.fromisoformat, default=time(17,42,24))
    parser.add_argument('--temp', type=float, help='degrees C, omit to hide weather')
    parser.add_argument('--code', type=int, default=0, help='WMO weather code')
    parser.add_argument('--city', default='', help='city rendered through desktop/city_label.py')
    parser.add_argument('--series', action='store_true', help='3 by 3 sheet including weather variations')
    parser.add_argument('--scale', type=int,choices=range(1,9),default=1)
    parser.add_argument('-o','--output', type=Path,default=OUT/'clock.png')
    args = parser.parse_args()
    cases = [(args.date,args.time,args.temp,args.code)]
    if args.series:
        cases += [(args.date,time(h,m,s),temp,code) for h,m,s,temp,code in [
            (7,5,0,14.8,0),(11,11,11,25.3,2),(16,38,19,0.0,3),
            (18,21,30,19.5,63),(20,49,12,-12.4,73),(23,59,59,8.5,95),
            (0,0,0,3.8,45),(9,18,38,None,0)]]
    frames = render(build(),cases,args.city)
    image = frames[0]
    if args.series:
        image = Image.new('RGB',(3*240+4*12,)*2,'#232630')
        for i,frame in enumerate(frames):
            image.paste(frame,(12+(i%3)*252,12+(i//3)*252))
    if args.scale>1:
        image = image.resize(tuple(d*args.scale for d in image.size),Image.Resampling.NEAREST)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    image.save(args.output)
    print(args.output.resolve())


if __name__=='__main__':
    main()
