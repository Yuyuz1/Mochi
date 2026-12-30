#pragma once
#include <stdint.h>

// Mochi's six independent four-second loops. Geometry is evaluated directly
// into the shared indexed canvas, without a second framebuffer or animation data.
namespace RobotFace {
enum Mood { Calm, Happy, Curious, Shy, Surprised, Sleepy };
enum Ink { Aqua=0, Iris=32, Pupil=64, Milk=96, Rose=128, Peach=160, Gold=192, Lilac=224 };
inline int small(int a,int b){return a<b?a:b;}
inline int large(int a,int b){return a>b?a:b;}
inline int mag(int a){return a<0?-a:a;}
inline void ramp(int index,int r,int g,int b,int rr,int gg,int bb){
  for(int i=0;i<32;i++){
    const int u=(r*(31-i)+rr*i+15)/31, v=(g*(31-i)+gg*i+15)/31, w=(b*(31-i)+bb*i+15)/31;
    palette[index+i]=((u>>3)<<11)|((v>>2)<<5)|(w>>3);
  }
}
static void colors(bool shy){
  ramp(Aqua,8,8,24,shy?255:78,shy?153:254,shy?196:240);
  if(shy)ramp(Iris,177,109,255,255,165,197);
  else ramp(Iris,55,135,255,95,255,236);
  ramp(Pupil,8,13,42,28,54,108);
  ramp(Milk,8,8,24,244,255,255);
  ramp(Rose,8,8,24,255,134,156);
  ramp(Peach,8,8,24,255,193,192);
  ramp(Gold,8,8,24,255,220,114);
  ramp(Lilac,8,8,24,182,161,255);
}

// Integer triangle wave softened at its extrema. Output range -128..128.
inline int wave(int t){
  int x=(t%4000)*512/4000;
  x=x<128?x:x<384?256-x:x-512;
  return x*(256-mag(x))/128;
}
inline int pulse(int t,int center,int span){
  const int diff=mag(t-center),a=small(diff,4000-diff);
  if(a>=span)return 0;
  const int x=(span-a)*128/span;
  return x*x*(384-2*x)/16384;
}
inline int lid(int t,int when){
  return small(128,pulse(t,when,170)*5/4);
}
// One row at a time. Normalized squared distance drives either a soft halo,
// an edge coverage ramp, or the vertical gradient of an iris.
enum Brush { Flat, Glow, Gradient };
static void oval(int x,int y,int w,int h,int color,Brush brush=Flat){
  if(w<1 || h<1)return;
  const int left=large(0,x-w),right=small(239,x+w);
  const int top=large(0,y-h),bottom=small(239,y+h);
  if(left>right || top>bottom)return;
  const int sx=65536/(2*w+1),sy=65536/(2*h+1),radius=small(w,h)+1;
  const int ink=color&~31,level=color&31;
  for(int j=top;j<=bottom;++j){
    uint8_t *dst=frame.getBuffer()+240*j+left;
    const int dy=mag((j-y)*sy)>>7;
    int q=(left-x)*sx;
    const int row=brush==Gradient ? ink+(j-y+h)*31/(2*h) : color;
    for(int i=left;i<=right;++i,++dst,q+=sx){
      const int dx=mag(q)>>7, e=65536-dx*dx-dy*dy;
      if(e<=0)continue;
      if(brush==Glow){
        const int f=e>>8;
        static const uint8_t noise[]={0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5};
        const int k=(f*f*level+(noise[(j&3)*4+(i&3)]<<12))>>16;
        if(k>(*dst&31))*dst=ink+k;
      }else{
        int k=row;
        if(e*radius<131072){
          const int a=(e*radius)>>12;
          if(brush==Gradient && ink==Iris)k=large(*dst&31,a*(18+(row&31)/2)/32);
          else if(ink==Pupil || ((*dst&~31)!=ink && (*dst&31)>10)){
            if(a<14)continue;
          }else k=ink+((level*a+16)>>5);
          if((*dst&~31)==ink && *dst>k)continue;
        }
        *dst=k;
      }
    }
  }
}
static void stroke(int x,int y,int u,int v,int r,int ink){
  const int n=large(1,large(mag(u-x),mag(v-y)));
  for(int i=0;i<=n;++i)
    oval(x+(u-x)*i/n,y+(v-y)*i/n,r,r,ink);
}
// Positive for a smile, negative for an arch. The six poses keep all bow
// samples a safe distance from the canvas edges, including during blinks.
static void bow(int x,int y,int w,int arc,int r,int color){
  // Walk the curve in quarter pixels to keep its edge steady at small sizes.
  const int ink=color&~31, level=color&31;
  for(int i=-w;i<=w;++i){
    const int y4=4*y+arc*4*(w*w-i*i)/(w*w);
    const int cy=y4/4;
    for(int j=-r-1;j<=r+1;++j){
      const int dy=(cy+j)*4-y4;
      const int v=(4*r+2)*(4*r+2)-dy*dy;
      if(v<=0)continue;
      uint8_t *dst=frame.getBuffer()+(cy+j)*240+x+i-r;
      for(int k=-r;k<=r;++k,++dst){
        const int d=v-16*k*k;
        if(d<=0)continue;
        const int n=small(level,(d*level)/(32*r));
        if(n>(*dst&31))*dst=ink+n;
      }
    }
  }
}
static void sparkle(int x,int y,int r){
  oval(x,y,r*2,r*2,Gold+6,Glow);
  for(int j=-r;j<=r;++j){
    const int w=(r-mag(j))*(r-mag(j))/(r*2);
    frame.drawFastHLine(x-w,y+j,2*w+1,Gold+31);
  }
  frame.drawFastVLine(x,y-2,5,Milk+31);
}
static void heart(int x,int y,int r){
  oval(x,y,3*r,3*r,Rose+7,Glow);
  for(int s=-1;s<=1;s+=2)oval(x+s*r/2,y-r/4,r/2,r/2,Rose+31);
  frame.fillTriangle(x-r+1,y,x+r-1,y,x,y+r,Rose+31);
  if(r>7)oval(x-r/2,y-r/2,1,1,Peach+31);
}
static void cheek(int x,int y,int w,bool deep){
  oval(x,y,w+15,deep?22:15,Rose+(deep?18:10),Glow);
  oval(x,y,w,deep?8:5,Rose+(deep?28:25));
  if(deep)for(int i=-1;i<=1;++i)stroke(x+i*9+2,y-4,x+i*9-2,y+4,1,Peach+31);
}
static void eye(int x,int y,int w,int h,int gazeX,int gazeY,int close,bool wide){
  h=large(3,h*(128-close)/128);
  oval(x,y,w+22,h+24,Aqua+9,Glow);
  if(h<8){bow(x,y,w-4,3,4,Aqua+31);return;}
  oval(x,y,w,h,Iris+31,Gradient);
  const int a=w*(wide?53:65)/100,b=h*(wide?54:69)/100;
  const int cx=x+gazeX,cy=y+(gazeY-2)*h/37;
  oval(cx,cy,a,b,Pupil+31,Gradient);
  oval(cx-a/3,cy-b/2,small(7,a/2),small(7,b/3),Milk+31);
  oval(cx+a/2,cy+b/3,3,small(3,b/4),Milk+28);
  if(h>=20)oval(cx+a/3,cy-b/2-2,2,2,Milk+31);
}
static void laugh(int x,int y,int h){
  // D-shaped open smile with a little tongue at the bottom.
  for(int j=0;j<=h;++j){
    for(int i=-22;i<=22;++i){
      const int d=i*i*h*h+j*j*484;
      if(d>484*h*h)continue;
      const int k=(d>=360*h*h || j<3) ? Milk+31 :
        (j>=h-9+i*i/23) ? Peach+31 : Rose+15;
      frame.drawPixel(x+i,y+j,k);
    }
  }
  bow(x,y,20,0,2,Milk+31);
}
static void question(int x,int y){
  oval(x,y,23,28,Gold+5,Glow);
  const int8_t path[][2]={{-9,-8},{-7,-12},{-3,-14},{3,-14},{8,-11},{9,-6},{7,-2},{1,2},{0,5}};
  for(int i=1;i<9;++i)stroke(x+path[i-1][0],y+path[i-1][1],x+path[i][0],y+path[i][1],3,Gold+31);
  oval(x,y+15,3,3,Gold+31);
}
static void zed(int x,int y,int size,int ink){
  int a=size*3/4,r=large(1,size/5);
  stroke(x-a,y-size,x+a,y-size,r,ink);
  stroke(x+a,y-size,x-a,y+size,r,ink);
  stroke(x-a,y+size,x+a,y+size,r,ink);
}
static void render(int t,int face){
  colors(face==Shy);
  frame.fillScreen(0);
  const int breath=wave(t+3800)*4/128, tick=wave(t*2+1000);
  const int look=(pulse(t,1100,720)-pulse(t,2750,640))*4/128;
  const int blink=large(lid(t,810),lid(t,3140));
  const int y=105+breath;
  if(face==Happy){
    const int jump=(pulse(t,460,300)+pulse(t,1060,300)+pulse(t,2770,420))*12/128;
    for(int s=-1;s<=1;s+=2){
      const int x=120+s*52;
      oval(x,y-jump-4,47,41,Aqua+9,Glow);
      bow(x,y-jump+9,22,-21,7,Aqua+31);
      cheek(120+s*73,y+38-jump,17,false);
      sparkle(120+s*85,y-47-jump,11+s*tick/39);
    }
    laugh(120,y+40-jump,23+jump/2);
  }else if(face==Curious){
    const int lean=7+wave(t+1000)*5/128;
    eye(68+look,y-lean,30,40,3,-4,blink,false);
    eye(172+look,y+lean,24,31,3,-4,blink,false);
    bow(65+look,y-lean-52,12,-4,3,Aqua+30);
    cheek(43+look,y+46-lean,13,false);
    cheek(194+look,y+45+lean,13,false);
    oval(118+look,y+51,6,5,Milk+31);
    question(193,y-64+tick/40);
  }else if(face==Shy){
    const int dip=pulse(t,1950,870)*9/128;
    for(int s=-1;s<=1;s+=2){
      eye(120+s*50,y+dip,24,31,look,6,large(blink,lid(t,1110)),false);
      cheek(120+s*71,y+48+dip,22,true);
      bow(120+s*7,y+53+dip,7,5,2,Milk+31);
    }
    heart(176,42+tick/28,11+tick/50);
    heart(201,26-tick/34,6-tick/60);
  }else if(face==Surprised){
    const int pop=(pulse(t,100,520)+pulse(t,2050,550))*6/128;
    for(int s=-1;s<=1;s+=2){
      eye(120+s*54,y-pop,36+pop,38+pop,0,-1,lid(t,3520),true);
      cheek(120+s*84,y+48,12,false);
      for(int k=0;k<2;++k){
        const int x=120+s*(73+k*16),v=y-56+9*k-pop;
        stroke(x,v,x+s*(6+k*5),v-11+5*k,2,Gold+31);
      }
    }
    oval(120,y+57,13,17+pop,Milk+31);
    oval(120,y+57,8,12+pop,0);
  }else if(face==Sleepy){
    const int nod=wave(t+1000)*5/128;
    for(int s=-1;s<=1;s+=2){
      const int x=120+s*51;
      oval(x,y+12+nod,43,28,Lilac+7,Glow);
      bow(x,y+4+nod,20,10,5,Lilac+31);
      cheek(120+s*74,y+43+nod,13,false);
    }
    const int bubble=5+(tick+128)/31;
    bow(120,y+49+nod,9,4,2,Lilac+31);
    oval(132+bubble,y+43+nod-bubble,bubble,bubble,Lilac+25);
    oval(132+bubble,y+43+nod-bubble,bubble-2,bubble-2,Lilac+5);
    oval(132+bubble/2,y+43+nod-bubble*3/2,1,1,Milk+31);
    zed(163,68+tick/40,6,Lilac+25);
    zed(184,48-tick/40,9,Lilac+29);
    zed(210,25+tick/40,11,Lilac+31);
  }else{
    for(int s=-1;s<=1;s+=2){
      eye(120+s*52+look,y,28,37,look,0,blink,false);
      cheek(120+s*74+look,y+49,15,false);
    }
    bow(120+look,y+48,15,10+tick/64,3,Milk+31);
  }
}
} // namespace RobotFace

inline void drawRobotFace(uint32_t elapsedMs,uint8_t face){
  RobotFace::render(elapsedMs%4000U,face);
}
