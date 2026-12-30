#include <Adafruit_GFX.h>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
GFXcanvas8 frame(240,240);
uint16_t palette[256];
#include "music_face.h"

int main(){
#ifdef _WIN32
  _setmode(_fileno(stdout),_O_BINARY);
#endif
  if(!frame.getBuffer())return 2;
  unsigned long ms;
  int first;
  uint8_t bands[MusicFace::count];
  while(scanf("%lu%d",&ms,&first)==2){
    if(first<0){resetMusicFace();continue;}
    for(int i=0;i<MusicFace::count;++i){
      int value=first;
      if(i && scanf("%d",&value)!=1)return 3;
      if(value<0 || value>255)return 4;
      bands[i]=value;
    }
    memset(palette,0x55,sizeof palette);
    frame.fillScreen(255);
    drawMusicFace((uint32_t)ms,bands);
    for(int i=0;i<240*240;++i){
      uint16_t c=palette[frame.getBuffer()[i]];
      int r=c>>11,g=(c>>5)&63,b=c&31;
      putchar((r<<3)|(r>>2));putchar((g<<2)|(g>>4));putchar((b<<3)|(b>>2));
    }
  }
  return ferror(stdin)||ferror(stdout);
}
