"""Render a short local place label. Only the 2-bit glyph mask goes to the display."""
from pathlib import Path
from functools import lru_cache
import os, re
from PIL import Image, ImageDraw, ImageFont


@lru_cache(maxsize=8)
def city_packet(label):
    # 80x20, high bits first, two-bit coverage. Support CJK without a large
    # Unicode font on the microcontroller. Empty columns are trimmed on board.
    text = ' '.join(str(label or '').strip().split())[:48]
    if not text:
        return 'CITY -'
    text = re.sub(r'特别行政区$|自治州$|市$', '', text) or text
    base = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    path = next((base / n for n in ['msyhbd.ttc', 'msyh.ttc', 'simhei.ttf', 'segoeuib.ttf'] if (base / n).is_file()), None)
    if path is None:
        return 'CITY -'
    scale = 3
    pic = Image.new('L', (80*scale,20*scale))
    pen = ImageDraw.Draw(pic)
    for size in (17,16,15,14):
        face = ImageFont.truetype(str(path), size*scale)
        if pen.textlength(text, font=face) <= 79*scale:
            break
    if pen.textlength(text, font=face) > 79*scale:
        while text and pen.textlength(text+'…', font=face) > 79*scale:
            text = text[:-1]
        text += '…'
    l,t,r,b = pen.textbbox((0,0),text,font=face)
    pen.text(((pic.width-r-l)//2,(pic.height-b-t)//2),text,font=face,fill=255)
    values=pic.resize((80,20),Image.Resampling.LANCZOS).point([round(i*3/255) for i in range(256)]).tobytes()
    data=bytes((a<<6)|(b<<4)|(c<<2)|d for a,b,c,d in zip(*(values[n::4] for n in range(4))))
    return 'CITY '+data.hex()
