#include <Adafruit_GFX.h>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif

GFXcanvas8 frame(240, 240);
uint16_t palette[256];
#include "clock_face.h"

int main(int argc, char **argv) {
#ifdef _WIN32
  _setmode(_fileno(stdout), _O_BINARY);
#endif
  if (!frame.getBuffer()) return 2;
  frame.setTextWrap(false);
  // Original palette slots shared with other screens by the device firmware.
  const uint32_t colors[] = {0x151c1b,0xfff6dc,0xf6a374,0x8bdabb,0x96aca3,
                             0x344640,0xff7061,0xda1100,0x000000,0xffd280};
  for (int i = 0; i < 10; ++i) {
    uint32_t c = colors[i];
    palette[i] = ((c >> 8) & 0xf800) | ((c >> 5) & 0x07e0) | ((c >> 3) & 31);
  }
  if (argc > 1) loadClockCity(argv[1]);
  int y, m, d, dow, hh, mm, ss, wx, temp, code;
  while (scanf("%d%d%d%d%d%d%d%d%d%d", &y,&m,&d,&dow,&hh,&mm,&ss,&wx,&temp,&code)==10) {
    drawClockFace(y,m,d,dow,hh,mm,ss,wx!=0,temp,code);
    // RGB565 conversion uses bit replication so a white LCD pixel maps to 255.
    const uint8_t *src=frame.getBuffer();
    for (int row=0; row<240; ++row) {
      uint8_t rgb[240*3];
      for (int x=0; x<240; ++x) {
        const uint16_t color = palette[*src++];
        const int r=color>>11, g=(color>>5)&63, b=color&31;
        rgb[3*x]=(r<<3)|(r>>2);
        rgb[3*x+1]=(g<<2)|(g>>4);
        rgb[3*x+2]=(b<<3)|(b>>2);
      }
      if (fwrite(rgb,1,sizeof(rgb),stdout)!=sizeof(rgb)) return 3;
    }
  }
  return ferror(stdin) || ferror(stdout);
}
