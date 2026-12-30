#pragma once
#include <stdint.h>
#include <string.h>
#include "focus_timer.h"
#include "focus_art.h"

// Shared 240 x 240 canvas. Each 16-color ramp maps a 4-bit antialiasing mask
// onto the background. The last 64 entries hold the small illustration palette.
namespace FocusFace {
enum Tone { Paper=0, Muted=16, Accent=32, Track=48, Edge=64, Gradient=128 };
inline uint16_t rgb(int r,int g,int b){
  return (r>>3)<<11 | (g>>2)<<5 | (b>>3);
}
inline void ramp(int offset,int red,int green,int blue,int maxAlpha=15){
  for(int n=0;n<=maxAlpha;++n){
    int r=(16*(maxAlpha-n)+red*n+maxAlpha/2)/maxAlpha;
    int g=(21*(maxAlpha-n)+green*n+maxAlpha/2)/maxAlpha;
    int b=(34*(maxAlpha-n)+blue*n+maxAlpha/2)/maxAlpha;
    palette[offset+n]=rgb(r,g,b);
  }
}
static void prepare(bool rest){
  ramp(Paper,250,249,246);
  ramp(Muted,176,189,210);
  ramp(Track,45,55,74);
  if(rest)ramp(Accent,87,218,187);
  else ramp(Accent,255,115,104);
  // A smooth 64-step gradient for solid pixels and eight shorter edge ramps.
  for(int i=0;i<64;++i){
    int r=rest ? 40+84*i/63 : 255;
    int g=rest ? 188+49*i/63 : 87+70*i/63;
    int b=rest ? 182+21*i/63 : 96+14*i/63;
    palette[Gradient+i]=rgb(r,g,b);
    if(i%8==4)ramp(Edge+(i/8)*8,r,g,b,7);
  }
  frame.fillScreen(Paper);
}
static void mask(const uint8_t *bits,int x,int y,int w,int h,int shade){
  for(int row=0;row<h;++row){
    uint8_t *dst=frame.getBuffer()+240*(y+row)+x;
    for(int i=0;i<w;i+=2){
      const uint8_t v=*bits++;
      dst[i]=shade+(v>>4);
      dst[i+1]=shade+(v&15);
    }
  }
}
static void label(const FocusArt::Label &text,int cx,int cy,int shade){
  mask(text.mask,cx-text.width/2,cy-text.height/2,text.width,text.height,shade);
}
static void bitmap(const uint8_t *pixels,int x,int y,int w,int h){
  for(int row=0;row<h;++row){
    memcpy(frame.getBuffer()+240*(y+row)+x,pixels+w*row,w);
  }
}
inline int arcColor(int x,int alpha){
  return alpha==15 ? Gradient+(x+112)*64/224 : Edge+((x+112)/28)*8+alpha/2;
}
static void disk(int cx,int cy,int r,int shade){
  const int outer=(r+1)*(r+1);
  for(int y=-r;y<=r;++y){
    uint8_t *dst=frame.getBuffer()+240*(cy+y)+cx;
    for(int x=-r;x<=r;++x){
      int d=x*x+y*y;
      if(d>=outer)continue;
      int k=d<=r*r ? 15 : (outer-d)*15/(2*r+1);
      if(shade==Gradient){
        int c=arcColor(cx+x-120,k);
        if(dst[x]<c)dst[x]=c;
      }else if((dst[x]&0xf0)!=shade || (dst[x]&15)<k)dst[x]=shade+k;
    }
  }
}
static void progress(uint32_t left,uint32_t total){
  const int cx=120,cy=125;
  const int step=(512*left+total/2)/total;
  const int px=FocusArt::arc[step*2],py=FocusArt::arc[step*2+1];
  const int startX=FocusArt::arc[0],startY=FocusArt::arc[1];
  // Compare polar angles separately on either side of twelve o'clock. The
  // squared radius also gives a one-pixel falloff on both edges of the arc.
  for(int y=-110;y<=startY+5;++y){
    uint8_t *dst=frame.getBuffer()+(cy+y)*240+cx;
    for(int x=-110;x<=110;++x){
      const int d=x*x+y*y;
      if(d<=99*99 || d>=111*111)continue;
      if(y>0 && (x<0 ? -x : x)*startY < -startX*y)continue;
      const bool lit=(x<0)==(px<0) ? x*py>=y*px : x<0;
      const int alpha=d<100*100 ? (d-99*99)*15/199 :
                      d>110*110 ? (111*111-d)*15/221 : 15;
      dst[x]=lit ? arcColor(x,alpha) : Track+alpha;
    }
  }
  disk(cx-startX,cy+startY,5,step==512 ? Gradient : Track);
  disk(cx+startX,cy+startY,5,Gradient);
  disk(cx+px,cy+py,5,Gradient);
  if(step<512)frame.fillCircle(cx+px,cy+py,2,Paper+15);
}
static void drawTime(uint32_t sec){
  const int digits[]={int(sec/600),int(sec/60%10),int(sec%60/10),int(sec%10)};
  const int x[]={32,72,130,170};
  for(int i=0;i<4;++i)mask(FocusArt::digits+digits[i]*38*52/2,x[i],97,38,52,Paper);
  disk(120,112,4,Accent);
  disk(120,134,4,Accent);
}
static void heading(const FocusTimer &timer){
  const FocusArt::Label &title=timer.finished
    ? (timer.onBreak ? FocusArt::workDone : FocusArt::restDone)
    : timer.isLongBreak ? FocusArt::longRest
    : timer.onBreak ? (timer.running ? FocusArt::resting : FocusArt::rest)
    : (timer.running ? FocusArt::working : FocusArt::work);
  const int x=120-title.width/2-4;
  if(timer.finished){
    disk(x,65,11,Accent);
    for(int i=0;i<3;++i){
      frame.drawLine(x-6,64+i,x-2,68+i,Paper);
      frame.drawLine(x-2,68+i,x+6,60+i,Paper);
    }
  }else{
    memcpy(palette+192,FocusArt::iconsColors,sizeof FocusArt::iconsColors);
    bitmap(FocusArt::icons+(timer.onBreak ? 24*24 : 0),x-12,52,24,24);
  }
  label(title,136,65,Accent);
}
static void status(const FocusTimer &timer){
  const int y=176;
  if(timer.finished){
    const FocusArt::Label &next=timer.isLongBreak ? FocusArt::nextLong :
                                timer.onBreak ? FocusArt::nextRest : FocusArt::nextWork;
    int x=112-next.width/2;
    frame.fillTriangle(x,y-6,x,y+6,x+9,y,Accent+15);
    label(next,129,y,Paper);
  }else if(timer.paused){
    frame.fillRoundRect(87,y-6,4,13,1,Accent+15);
    frame.fillRoundRect(94,y-6,4,13,1,Accent+15);
    label(FocusArt::pause,129,y,Paper);
  }else{
    uint8_t number[5];
    int count=0;
    uint16_t value=timer.rounds;
    do{number[count++]=value%10;value/=10;}while(value);
    int x=120-(48+6+count*12+6+16)/2;
    label(FocusArt::completed,x+24,y,Muted);
    x+=54;
    while(count){
      mask(FocusArt::small+number[--count]*12*18/2,x,y-9,12,18,Paper);
      x+=12;
    }
    label(FocusArt::unit,x+14,y,Muted);
  }
  // Four marks show how close the next long break is.
  const int filled=timer.isLongBreak ? 4 : timer.rounds%4;
  for(int i=0;i<4;++i){
    int x=90+20*i;
    bool current=!timer.onBreak && i==filled;
    disk(x,215,4,(i<filled || current) ? Accent : Track);
    if(current)frame.fillCircle(x,215,2,Paper);
  }
}
} // namespace FocusFace

inline void drawFocusFace(const FocusTimer &timer){
  FocusFace::prepare(timer.onBreak);
  FocusFace::progress(timer.seconds(),timer.duration());
  FocusFace::drawTime(timer.seconds());
  FocusFace::heading(timer);
  FocusFace::status(timer);
}

inline void drawPhotoEmpty(){
  FocusFace::prepare(false);
  memcpy(palette+192,FocusArt::pictureColors,sizeof FocusArt::pictureColors);
  FocusFace::bitmap(FocusArt::picture,64,38,112,88);
  FocusFace::label(FocusArt::photo,120,155,FocusFace::Paper);
  FocusFace::label(FocusArt::upload,120,190,FocusFace::Muted);
}
