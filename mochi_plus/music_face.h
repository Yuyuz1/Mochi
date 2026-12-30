#pragma once
#include <stdint.h>
#include <string.h>
#include "music_art.h"

namespace MusicFace {
constexpr int count=16, bottom=202, rest=6, range=166;

// Store thousandths of a pixel so decay is independent of the panel frame rate.
struct Column {
  int height, peak, hold;
  void advance(uint8_t sample,int dt){
    const int target=(sample*range*1000+127)/255;
    if(target>height){
      // Reach 90% of a rising edge in one typical 55 ms refresh.
      const int rise=dt>=61 ? 256 : dt*256/61;
      height+=((target-height)*rise+255)>>8;
    }else{
      height-=dt*280;
      if(height<target)height=target;
    }
    if(dt>hold){
      peak-=(dt-hold)*150;
      hold=0;
    }else hold-=dt;
    if(height>=peak){
      peak=height;
      hold=height ? 110 : 0;
    }
  }
};
struct Motion {
  Column bars[count];
  uint32_t last;
  bool started;
};
static Motion motion;

inline void illuminate(uint8_t &pixel,int hue,int light){
  if(light>(pixel&15))pixel=hue+light;
}

// Centers are 15..225, so each 30px glow fits exactly on the display.
static void halo(int center,int top,int hue){
  const int start=top+3,end=bottom-3;
  for(int y=start-12;y<=end+12;++y){
    const int distance=y<start ? start-y : y>end ? y-end : 0;
    const uint8_t *kernel=MusicArt::glow+15*distance;
    uint8_t *p=frame.getBuffer()+240*y+center;
    for(int x=0;x<15;++x){
      illuminate(p[-1-x],hue,kernel[x]);
      illuminate(p[x],hue,kernel[x]);
    }
  }
}

// Ordered dithering makes the gradients smooth with a 16-shade RGB565 ramp.
static const uint8_t dither[]={0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5};
inline int shade(int intensity,int x,int y){
  return (intensity+dither[(y&3)*4+(x&3)])>>4;
}
static void drawBar(int left,int height,int peak,int hue){
  const int top=bottom-height;
  const int radius=height>=8 ? 5 : 3;
  const uint8_t *corner=radius==5 ? MusicArt::top : MusicArt::base;
  const int slope=7*16*256/(height-1);
  for(int j=0;j<height;++j){
    const int y=top+j;
    const uint8_t *edge=j<radius ? corner+5*j :
                        j>=height-3 ? MusicArt::base+5*(height-1-j) : nullptr;
    uint8_t *p=frame.getBuffer()+y*240+left;
    const int intensity=14*16-((slope*j)>>8);
    for(int x=0;x<10;++x){
      int k=shade(intensity,x,y);
      if(edge){
        const int cover=edge[x<5 ? x : 9-x];
        k=3+(((k-3)*cover+8)>>4);
      }
      p[x]=hue+k;
    }
  }
  // A slim floating peak marker fades into the bar as the sound dies away.
  if(peak>1){
    int light=peak>=12 ? 15 : peak+3;
    for(int y=bottom-rest-peak-7;y<bottom-rest-peak-4;++y){
      uint8_t *p=frame.getBuffer()+y*240+left+1;
      memset(p,hue+light,8);
      if(y!=bottom-rest-peak-6)p[0]=p[7]=hue+(light+1)/2;
    }
  }
  // A short reflection, fading towards the bottom of the panel.
  int depth=height<24 ? height : 24;
  for(int j=0;j<depth;++j){
    uint8_t *p=frame.getBuffer()+(bottom+4+j)*240+left;
    const int strength=64*(depth-j)*(depth-j)/(depth*depth);
    for(int x=0;x<10;++x){
      int k=shade(strength,x,j);
      if(j<3 && x<2)k=(k*MusicArt::base[5*j+x]+8)>>4;
      if(j<3 && x>7)k=(k*MusicArt::base[5*j+9-x]+8)>>4;
      illuminate(p[x],hue,k);
    }
  }
}
} // namespace MusicFace

inline void resetMusicFace(){
  memset(&MusicFace::motion,0,sizeof MusicFace::motion);
}
inline void drawMusicFace(uint32_t ms,const uint8_t *levels){
  using namespace MusicFace;
  Motion &m=motion;
  const uint32_t elapsed=m.started ? ms-m.last : 55;
  m.last=ms;
  m.started=true;
  const int dt=elapsed>1800 ? 1800 : (int)elapsed;
  memcpy(palette,MusicArt::tones,sizeof MusicArt::tones);
  frame.fillScreen(0);
  for(int i=0;i<count;++i){
    Column &bar=m.bars[i];
    bar.advance(levels[i],dt);
    halo(15+i*14,bottom-rest-(bar.height+500)/1000,i*16);
  }
  for(int i=0;i<count;++i){
    const Column &bar=m.bars[i];
    drawBar(10+i*14,rest+(bar.height+500)/1000,(bar.peak+500)/1000,i*16);
  }
}
