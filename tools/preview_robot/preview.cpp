#include <Adafruit_GFX.h>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
GFXcanvas8 frame(240,240);
uint16_t palette[256];
#include "robot_face.h"

int main(){
#ifdef _WIN32
  _setmode(_fileno(stdout),_O_BINARY);
#endif
  if(!frame.getBuffer())return 2;
  unsigned long ms;
  unsigned mood;
  while(scanf("%lu%u",&ms,&mood)==2){
    if(mood>255)return 3;
    memset(palette,0x55,sizeof palette);
    frame.fillScreen(255);
    drawRobotFace((uint32_t)ms,(uint8_t)mood);
    for(uint16_t c:palette){
      int r=c>>11,g=(c>>5)&63,b=c&31;
      putchar((r<<3)|(r>>2));putchar((g<<2)|(g>>4));putchar((b<<3)|(b>>2));
    }
    if(fwrite(frame.getBuffer(),1,57600,stdout)!=57600)return 4;
  }
  return ferror(stdin)||ferror(stdout);
}
