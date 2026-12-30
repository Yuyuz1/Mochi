#pragma once
#include <stdint.h>
#include <string.h>
#include "clock_art.h"

// An indexed 240x240 framebuffer. Slots 0..9 belong to other pages, 10..155
// to the selected landscape, and 156..255 to the icons and coverage ramps.
namespace Lake {
static const uint8_t sun=156,white=157,blue=158,rain=159,gold=160,muted=161,navy=162;
static const int DATE=164, TIME=180, WEATHER=196, DIMMED=212, SHADOW=228;
static uint8_t city[400];
static int cityLeft=80,cityRight=-1;
inline int nibble(char c){if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;if(c>='A'&&c<='F')return c-'A'+10;return -1;}
inline int alpha(int x,int y){return (city[y*20+(x>>2)]>>(6-2*(x&3)))&3;}
inline uint16_t rgb(int r,int g,int b){return (r>>3)<<11|(g>>2)<<5|(b>>3);}
inline uint16_t blend(uint16_t a,uint16_t b,int k){
  int r=(((a>>11)*(15-k)+(b>>11)*k)+7)/15;
  int g=((((a>>5)&63)*(15-k)+((b>>5)&63)*k)+7)/15;
  int u=(((a&31)*(15-k)+(b&31)*k)+7)/15;
  return (r<<11)|(g<<5)|u;
}
inline void ramp(int start,int y,uint16_t target){
  uint16_t base=palette[frame.getBuffer()[y*240+120]];
  for(int k=0;k<16;k++)palette[start+k]=blend(base,target,k);
}
static void landscape(int phase){
  static const uint16_t *const colors[]={skyColors0,skyColors1,skyColors2,skyColors3};
  static const uint8_t *const packed[]={skyPixels0,skyPixels1,skyPixels2,skyPixels3};
  memcpy(palette+10,colors[phase],146*sizeof(uint16_t));
  const uint8_t *in=packed[phase];uint8_t *out=frame.getBuffer();uint8_t *end=out+57600;
  while(out<end){int token=*in++,len=(token&127)+1;if(token&128)memset(out,*in++,len);else{memcpy(out,in,len);in+=len;}out+=len;}
  palette[sun]=rgb(255,208,98);palette[white]=rgb(255,251,239);palette[blue]=rgb(174,221,250);
  palette[rain]=rgb(114,212,255);palette[gold]=rgb(255,218,155);palette[muted]=rgb(190,214,242);palette[navy]=rgb(34,53,99);
  ramp(DATE,21,rgb(255,242,213));ramp(TIME,70,rgb(255,253,244));ramp(WEATHER,125,rgb(255,252,237));
  ramp(DIMMED,125,rgb(255,224,168));ramp(SHADOW,119,rgb(31,36,70));
}
static void glyph(const uint8_t *map,int index,int w,int h,int x,int y,int shade){
  const uint8_t *p=map+index*w*h/2;
  for(int j=0;j<h;j++){
    uint8_t *dst=frame.getBuffer()+(y+j)*240+x;
    for(int i=0;i<w;i+=2){uint8_t a=*p++;if(a>>4)dst[i]=shade+(a>>4);if(a&15)dst[i+1]=shade+(a&15);}
  }
}
static void zh(int c,int x,int y,int ramp){glyph(clockFont_zh,c,16,18,x,y,ramp);}
static int pairNumber(int v,int x,int y){if(v>=10){glyph(clockFont_mini,v/10,12,16,x,y,DATE);x+=12;}glyph(clockFont_mini,v%10,12,16,x,y,DATE);return x+12;}
static void calendar(int m,int d,int dow,int y){
  int w=12*(2+(m>=10)+(d>=10))+16*5+26;
  int x=(240-w)/2;x=pairNumber(m,x,y+1);zh(0,x+1,y,DATE);x+=20;
  x=pairNumber(d,x,y+1);zh(1,x+1,y,DATE);x+=17;
  frame.fillCircle(x+10,y+9,2,gold);x+=21;
  zh(2,x,y,DATE);zh(3,x+16,y,DATE);zh(dow==0?1:3+dow,x+32,y,DATE);
}
static void number(int x,int y,int n){glyph(clockFont_big,n,44,63,x,y,TIME);}
static void timeText(int h,int m,int y){
  number(14,y,h/10);number(63,y,h%10);number(133,y,m/10);number(182,y,m%10);
  for(int dy=20;dy<=43;dy+=23){frame.fillCircle(120,y+dy,4,gold);}
}
static void weatherIcon(int x,int y,int code,bool night){
  bool clear=code==0||code==1,part=code==2,fog=code==45||code==48;
  bool snow=(code>=71&&code<=77)||code==85||code==86;bool storm=code>=95;
  int k=(part?x-5:x),j=(part?y-4:y);
  if(clear||part){
    if(night){frame.fillCircle(k,j,8,gold);frame.fillCircle(k+4,j-3,7,WEATHER);frame.fillRect(k+7,j+1,3,1,gold);frame.fillRect(k+8,j,1,3,gold);}
    else{
      frame.fillCircle(k,j,6,sun);
      for(int sign:{-1,1}){
        frame.fillRect(k+sign*10-1,j-1,3,3,sun);frame.fillRect(k-1,j+sign*10-1,3,3,sun);
        for(int dir:{-1,1})frame.fillRect(k+sign*7-1,j+dir*7-1,3,3,sun);
      }
    }
    if(clear)return;
  }
  if(fog){for(int i=0;i<3;i++)frame.fillRoundRect(x-10+(i%2)*3,y-7+i*6,19,3,1,i==1?blue:white);return;}
  bool precip=code>=50;int cy=precip?y-3:y+3;
  frame.fillCircle(x-6,cy,5,white);frame.fillCircle(x,cy-3,7,white);frame.fillCircle(x+7,cy,5,white);
  frame.fillRect(x-6,cy,14,6,white);frame.drawFastHLine(x-6,cy+5,14,blue);
  if(precip){
    if(storm){frame.fillRect(x-1,cy+4,5,3,sun);frame.fillRect(x-3,cy+7,7,2,sun);frame.fillRect(x,cy+9,3,2,sun);frame.fillRect(x-2,cy+11,3,2,sun);}
    else for(int i=-1;i<=1;i++){
      int u=x+i*7,v=cy+9+(i==0?2:0);
      if(snow){frame.fillRect(u-2,v,5,1,white);frame.fillRect(u,v-2,1,5,white);}
      else{frame.fillRect(u,v-1,2,3,rain);frame.fillRect(u-1,v+1,2,2,rain);}
    }
  }
}
// Character indices in clock_art.h follow the Chinese glyph list in build_art.py.
static int weatherWords(int c,int &a,int &b,int &d){
  b=d=-1;
  if(c==0)a=10;else if(c==1){a=11;b=12;}else if(c==2){a=13;b=12;}
  else if(c==3)a=14;else if(c==45||c==48)a=15;
  else if(c==56||c==57||c==66||c==67){a=25;b=17;}
  else if(c==51||c==53||c==55){a=16;b=16;d=17;}
  else if(c==61||c==63||c==65){a=c==61?18:c==63?19:20;b=17;}
  else if(c==71||c==73||c==75||c==77){a=c==71?18:c==73?19:20;b=23;}
  else if(c==85||c==86){a=22;b=23;}
  else if(c>=95){a=24;b=22;d=17;}
  else{a=22;b=17;}
  return d>=0?3:b>=0?2:1;
}
static void weatherLine(int val,int code,bool night){
  int a,b,d;const int count=weatherWords(code,a,b,d);int v=val<0?-val:val;
  const int wt=(val<0?10:0)+(v>=1000?14:0)+(v>=100?14:0)+14+6+14+9+14;
  int cityWidth=cityRight-cityLeft+1;
  if(cityWidth<1||cityWidth+14+30+count*16+10+wt>230)cityWidth=0;
  const int all=(cityWidth?cityWidth+14:0)+30+count*16+10+wt;
  int x=(240-all)/2;const int y=123;
  if(cityWidth){
    for(int j=0;j<20;j++)for(int i=cityLeft;i<=cityRight;i++){
      int k=alpha(i,j);if(k)frame.drawPixel(x+i-cityLeft,y-10+j,WEATHER+k*5);
    }
    x+=cityWidth+14;
  }
  weatherIcon(x+12,y,code,night);x+=30;zh(a,x,y-9,WEATHER);x+=16;
  if(b>=0){zh(b,x,y-9,WEATHER);x+=16;}if(d>=0){zh(d,x,y-9,WEATHER);x+=16;}x+=10;
  if(val<0){frame.fillRoundRect(x,y,8,3,1,white);x+=10;}
  if(v>=1000){glyph(clockFont_temp,v/1000,14,19,x,y-9,WEATHER);x+=14;}
  if(v>=100){glyph(clockFont_temp,v/100%10,14,19,x,y-9,WEATHER);x+=14;}
  glyph(clockFont_temp,v/10%10,14,19,x,y-9,WEATHER);x+=14;
  frame.fillCircle(x+2,y+6,1,white);x+=6;glyph(clockFont_temp,v%10,14,19,x,y-9,WEATHER);x+=14;
  frame.drawCircle(x+4,y-6,2,white);x+=9;glyph(clockFont_temp,10,14,19,x,y-9,WEATHER);
}

}
inline void loadClockCity(const char *hex){
  using namespace Lake;cityLeft=80;cityRight=-1;
  if(!hex||strlen(hex)!=800)return;
  for(int i=0;i<400;i++){int a=nibble(hex[2*i]),b=nibble(hex[2*i+1]);if(a<0||b<0)return;city[i]=(a<<4)|b;}
  for(int i=0;i<80;i++)for(int j=0;j<20;j++)if(alpha(i,j)){
    if(i<cityLeft)cityLeft=i;if(i>cityRight)cityRight=i;break;
  }
}
inline void drawClockFace(int year,int month,int day,int dow,int hour,int minute,int second,bool wx,int temp10,int code){
  (void)year; (void)second;
  int phase=(hour<5||hour>=19)?3:hour<8?0:hour<17?1:2;
  Lake::landscape(phase);
  Lake::calendar(month,day,dow,wx?12:22);
  Lake::timeText(hour,minute,wx?40:55);
  if(wx)Lake::weatherLine(temp10,code,phase==3);
}
