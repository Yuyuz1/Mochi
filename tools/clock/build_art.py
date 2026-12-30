"""Build the 240 px original landscape art and glyph masks for the ESP32-C3.
Run from the project root with Python, NumPy and Pillow. Font inputs are cached
locally; only the generated coverage maps are included in the firmware.
"""
from pathlib import Path
import math, random, urllib.request, shutil
from PIL import Image, ImageDraw, ImageFont
import numpy as np

SRC=Path('.build/clock-source'); SRC.mkdir(parents=True,exist_ok=True)
DST=Path('mochi_plus'); VIS=Path('.build/native'); VIS.mkdir(parents=True,exist_ok=True)
for tag,folder,file in [('noto','notosanssc','NotoSansSC'),('outfit','outfit','Outfit')]:
    for output,source in [(tag+'.ttf',file+'%5Bwght%5D.ttf'),(tag+'-OFL.txt','OFL.txt')]:
        if not (SRC/output).exists():
            (SRC/output).write_bytes(urllib.request.urlopen(f'https://raw.githubusercontent.com/google/fonts/main/ofl/{folder}/{source}',timeout=30).read())
    shutil.copyfile(SRC/(tag+'-OFL.txt'),Path('tools/clock')/(tag+'-OFL.txt'))

def rgb(hex): return tuple(bytes.fromhex(hex))
def mix(a,b,t):return tuple(int(round(u+(v-u)*max(0,min(1,t)))) for u,v in zip(a,b))
def c565(c):r,g,b=c;return (r>>3)<<11|(g>>2)<<5|b>>3
def bg_gradient(stops,y):
    (lo,a),(hi,b)=next((a,b) for a,b in zip(stops,stops[1:]) if a[0]<=y<=b[0]);return mix(rgb(a),rgb(b),(y-lo)/(hi-lo))
# top, high, mid, sunset, horizon, highland, lower slopes, trees,
# far bank, lake top, lake bottom, near shore, highlights, solar glow, sky mist.
colors=[
 '253456 3f5276 71597f fe9c83 ffd597 aa7c94 765e82 4c4c72 393956 d78d89 504c74 242745 ffdd99 ffe7a4 ffb289',
 '104c78 116494 1d759c 75cbdb fdebc1 699fab 4c8392 236377 154250 5eb9c1 27627c 0c3543 fff3c7 fff6d5 c5edf0',
 '241f48 422e62 7b4366 fd876b ffd184 c36870 884b6b 4d3c61 37294a db756f 53406a 241d3c ffc679 ffd584 ffa072',
 '0e1532 172449 273c70 4162a1 7f9cca 455585 293967 1b2953 131c40 365580 152747 0a122c 90c5ec ffe8b0 6579a9',
]

def scene(kind):
    rng=random.Random(71); rand=rng.randint; ch=rng.choice
    colorset=list(map(rgb,colors[kind].split()))
    high,hi,mid,low,horizon,far,rock,hill,bank,water,end,front,light,sun,mist=colorset
    im=Image.new('RGB',(240,240)); d=ImageDraw.Draw(im)
    def line(x,y,x2,y2,c):d.line((x,y,x2,y2),fill=c)
    def box(x,y,w,h,c):d.rectangle((x,y,x+w-1,y+h-1),fill=c)
    def disk(x,y,r,c):d.ellipse((x-r,y-r,x+r,y+r),fill=c)
    # Air and reflected light. Keep the time and weather bands legible even at midday.
    stops=[(0,high),(82,hi),(137,mid),(169,low),(191,horizon),(240,horizon)]
    colorstops=[(k,bytes(c).hex()) for k,c in stops]
    for y in range(240):line(0,y,239,y,bg_gradient(colorstops,y))
    sx,sy,rr=[(71,169,12),(65,161,10),(67,173,14),(62,163,12)][kind]
    for y in range(sy-42,193):
        for x in range(sx-52,sx+53):
            r=math.hypot(x-sx,(y-sy)*1.25)
            if r<51:im.putpixel((x,y),mix(im.getpixel((x,y)),sun,(1-r/51)**2*(.53 if kind!=3 else .28)))
    if kind==3:
        for i in range(125):
            x,y=rand(1,238),rand(1,172)
            if (11<x<229 and 9<y<136):continue
            box(x,y,1,1,mix(im.getpixel((x,y)),light,rng.uniform(.26,.91)))
    if kind in [0,2,3]:
        for x,y in [(18,20),(221,29),(12,141),(229,139),(106,153),(191,145),(36,148),(133,6)]:
            if kind!=3 and y<135:continue
            hue=mix(im.getpixel((x,y)),sun,.40);line(x-2,y,x+2,y,hue);line(x,y-2,x,y+2,hue);box(x,y,1,1,sun)
    if kind==3:
        # A warm narrow crescent, cut out with the original sky.
        under=im.copy(); disk(sx,sy,rr,sun)
        for x in range(sx-rr,sx+rr+1):
            for y in range(sy-rr,sy+rr+1):
                if (x-sx-5)**2+(y-sy+4)**2<=rr**2:im.putpixel((x,y),under.getpixel((x,y)))
        for x,y in [(84,157),(56,143),(130,152),(202,134),(15,152),(159,163)]:box(x,y,2,2,light)
    else:disk(sx,sy,rr,sun)
    def cloud(x,y,w,h):
        c=mix(im.getpixel((max(0,min(239,x)),y)),mist,.60 if kind!=1 else .85)
        for i in range(9):
            a=rand(0,w*2//3);b=rand(w//8,max(w//6,w-a));t=rand(1,h)
            box(x+a,y-t,b,t,c)
        box(x-6,y,w+9,2,mix(c,light,.32));box(x+6,y+4,w//2,1,mix(c,light,.14))
    if kind!=3:
        cloud(-16,151,49,6);cloud(182,149,65,9);cloud(109,163,39,6);cloud(18,174,44,3)
        if kind==1:cloud(152,155,43,9);cloud(13,159,25,4)
        # Birds in flight.
        for x,y,w in [(116,153,3),(124,149,3),(135,153,2)]:
            line(x-w,y-1,x,y+1,hill);line(x,y+1,x+w,y-1,hill)
    else:
        for x,y,w in [(6,169,38),(118,168,20),(193,156,53)]:
            box(x,y,w,2,mix(im.getpixel((x,y)),mist,.4));box(x+8,y-2,w//2,2,mix(im.getpixel((x,y)),mist,.4))
    def terrain(points,col,rough,base=202):
        values=[];drift=0
        for x in range(240):
            a,b=next((a,b) for a,b in zip(points,points[1:]) if a[0]<=x<=b[0]);drift=drift*.62+rng.uniform(-rough,rough)
            y=round(a[1]+(x-a[0])*(b[1]-a[1])/(b[0]-a[0])+drift);values.append(y);line(x,y,x,base,col)
        return values
    ridge=terrain([(0,164),(19,171),(43,178),(64,184),(86,176),(105,169),(112,171),(129,159),(145,171),(164,156),(176,163),(191,157),(204,160),(224,152),(239,157)],far,1.0)
    for x in range(83,232):
        if ridge[x]<ridge[x-1] and rand(0,2):
            y=ridge[x];line(x,y,x-rand(1,4),y+rand(1,6),mix(far,horizon,.23))
    terrain([(0,159),(16,164),(36,176),(65,187),(88,185),(110,179),(128,176),(157,168),(173,175),(211,168),(239,151)],rock,1.0)
    back=terrain([(0,162),(15,178),(36,188),(54,191),(86,189),(109,182),(135,184),(148,178),(171,183),(207,174),(239,169)],hill,.6)
    for x,y in enumerate(back):
        if x>110 or x<42:
            k=rand(1,4);line(x,y-k,x,y,hill)
    for x in range(0,240):
        y=193-round(4*math.cos(.04*x))
        line(x,min(192,y),x,198,bank)
    # Horizontal bands in the lake, with a broken trail of light.
    for y in range(194,240):
        c=mix(water,end,(y-194)/46);line(0,y,239,y,c)
        width=1+(y-194)//4
        for _ in range(10):
            x=rand(0,238);box(x,y,rand(2,20),1,mix(c,ch([light,hill,bank]),rng.uniform(.07,.26)))
        for _ in range(rand(1,3)):
            x=round(rng.gauss(sx,width));w=rand(2,19);box(x-w//2,y,w,1,mix(c,sun,rng.uniform(.19,.92)))
    for i in range(21):
        x=rand(14,144);y=rand(191,192);box(x,y,rand(1,2),1,ch([light,sun]))
    # A pine-covered island and a cabin with light in its windows.
    def pine(x,y,h,c,lit=None):
        w=max(2,round(h*.19));line(x,y-h,x,y,c)
        for k in range(3):
            top=y-h+int(h*.18*k);bottom=top+int(h*.44);wide=max(1,int(w*(.58+.21*k)))
            for j in range(top,bottom+1):
                q=int(wide*(j-top)/max(1,bottom-top));line(x-q,j,x+q,j,c)
                if lit and q and (j+1)%3:box(x-q,j,1,1,lit)
        box(x-1,y-h//4,3,h//4+1,c)
    for x in range(121,240):
        y=206-min(10,(x-121)//4)+int(2*math.sin(x*.13))
        line(x,y-1,x,208,bank)
        if x%3==0:box(x,y+3,rand(2,7),1,front)
    for x in [124,132,137,143,187,197,205,213,223,234,240]:
        pine(x,201,rand(17,31)+(8 if x>202 else 0),bank,mix(rock,bank,.6))
    for x in [161,166,181,189]:
        for y in range(209,225):
            if rand(0,4):box(x+rand(-4,3),y,rand(1,6),1,mix(im.getpixel((x,y)),rgb('ffba67'),rng.uniform(.16,.6)))
    # Hand-pixelled two-storey lakeside chalet and chimney.
    roof=rgb(['9c463c','ab4934','903142','542942'][kind]);edge=rgb(['f59460','ff9164','ff7b4d','c65e4d'][kind]);wall=rgb(['b05d4b','db965f','a65240','633b50'][kind]);lit=rgb('ffce7b');win=rgb('fff2af')
    box(153,186,40,16,front);box(154,187,20,14,wall);box(175,188,16,13,mix(wall,front,.5));box(181,170,4,12,front);box(180,170,6,2,edge)
    for x,y,w in [(183,166,3),(185,163,4),(189,161,3),(190,158,4)]:box(x,y,w,2,mix(im.getpixel((x,y)),light,.42))
    d.polygon([(149,187),(163,173),(186,173),(197,187)],fill=roof)
    for y in [176,180,184]:line(165+y-176,y,185+y-175,y,mix(edge,roof,.65))
    d.polygon([(152,187),(163,175),(175,187)],fill=wall)
    for k in [0,1]:
        line(148,186+k,163,171+k,front);line(163,171+k,178,186+k,front);line(178,186+k,197,186+k,front)
    line(148,185,163,170,edge);line(163,170,185,170,edge);line(164,171,177,184,edge);line(185,171,197,185,edge)
    box(161,181,5,5,front);box(162,182,3,3,lit)
    for x in [156,167,178,186]:
        box(x-1,190,6,8,front);box(x,191,4,6,lit);box(x,191,3,4,win);box(x,194,4,1,wall)
    box(162,191,4,10,front);box(163,192,2,4,lit);box(149,200,48,3,front);box(153,200,19,1,edge)
    box(108,205,51,2,front);box(109,205,42,1,wall)
    for x in (110,125,141,155):box(x,203,2,8,front)
    box(115,195,1,10,front);box(113,194,5,5,front);box(114,195,3,3,lit);box(112,193,7,1,front)
    for i in range(4):box(113+rand(-3,3),209+3*i,rand(2,5),1,mix(light,water,.75))
    # Near banks frame the lit water, with warm wildflowers in the grass.
    for x,h in [(0,25),(8,32),(16,46),(25,30),(32,23),(40,17),(48,12)]:pine(x,207,h,bank,mix(rock,bank,.55))
    for x in range(240):
        y=int(min(247,204+x*.58,197+(240-x)*.50)+2*math.sin(.1*x)+rng.uniform(-1.5,1.5))
        if y<240:
            line(x,y,x,239,front)
            if rand(0,3)==0:line(x,y,x-rand(0,2),y-rand(1,5),front)
    for x,h in [(3,41),(24,27),(218,35),(232,56),(205,23)]:pine(x,217,h,front,bank)
    for i in range(100):
        x=ch([rand(0,50),rand(193,239)]);y=rand(215,239)
        if im.getpixel((x,y))==front:box(x,y,rand(1,3),1,ch([bank,bank,rock,mix(front,light,.55)]))
    return im

def runs(data):
    # PackBits-style RLE with literal spans. Low 7 bits + 1 are the length.
    res=[];i=0;lit=[]
    def flush():
        if lit:res.extend([len(lit)-1,*lit]);lit.clear()
    while i<len(data):
        j=i+1
        while j<len(data) and data[j]==data[i] and j-i<128:j+=1
        if j-i>=3:flush();res.extend([127+(j-i),data[i]]);i=j
        else:
            lit.append(data[i]);i+=1
            if len(lit)==128:flush()
    flush();return res

def coverage(font,size,weight,ch):
    f=ImageFont.truetype(str(SRC/(font+'.ttf')),size*4);f.set_variation_by_axes([weight])
    im=Image.new('L',(size*6,size*6));d=ImageDraw.Draw(im);d.text((size*3,size*3),ch,font=f,anchor='mm',fill=255)
    return im.crop(im.getbbox())
def make_glyph(font,size,weight,ch,w,h,fit=False):
    im=coverage(font,size,weight,ch)
    fac=min(w/im.width,h/im.height) if fit else min(.25,w/im.width,h/im.height)
    if fit:fac=60/im.height
    dim=[min(w,max(1,round(im.width*fac))),min(h,max(1,round(im.height*fac)))];r=im.resize(dim,Image.Resampling.LANCZOS)
    out=Image.new('L',(w,h));out.paste(r,((w-r.width)//2,(h-r.height)//2))
    mask=[round(n/17) for n in out.tobytes()];return [(a<<4)|b for a,b in zip(mask[::2],mask[1::2])]

def emit(f,t,name,items):
    f.write(f'static const {t} {name}[] = {{\n')
    for i in range(0,len(items),32):f.write('  '+','.join(map(str,items[i:i+32]))+',\n')
    f.write('};\n')
with (DST/'clock_art.h').open('w',encoding='ascii',newline='\n') as f:
    f.write('// Generated by tools/clock/build_art.py. Original landscape and OFL glyph coverage.\n#pragma once\n')
    sheet=Image.new('RGB',(480,480))
    for i in range(4):
        im=scene(i);q=im.quantize(146,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
        pal=q.getpalette();pal=[c565(pal[k:k+3]) for k in range(0,146*3,3)]
        dat=runs([p+10 for p in q.tobytes()]);print('Scene',i,len(dat))
        emit(f,'uint16_t','skyColors'+str(i),pal);emit(f,'uint8_t','skyPixels'+str(i),dat)
        sheet.paste(q.convert('RGB'),(240*(i%2),240*(i//2)))
    sheet.resize((960,960),Image.Resampling.NEAREST).save(VIS/'art.png')
    for tag,font,size,weight,chars,w,h,fit in [('big','outfit',84,640,'0123456789',44,63,True),('mini','outfit',19,630,'0123456789',12,16,False),('zh','noto',16,590,'月日星期一二三四五六晴少云多阴雾毛雨小中大暴阵雪雷冻冰雹',16,18,False),('temp','outfit',23,640,'0123456789C',14,19,False)]:
        raw=[]
        for c in chars:raw.extend(make_glyph(font,size,weight,c,w,h,fit))
        emit(f,'uint8_t','clockFont_'+tag,raw)
        print(tag,len(raw),list(enumerate(chars)))
