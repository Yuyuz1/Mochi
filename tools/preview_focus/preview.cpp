#include <Adafruit_GFX.h>
#include <assert.h>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif

GFXcanvas8 frame(240,240);
uint16_t palette[256];
#include "focus_face.h"

static void testTimer(){
  FocusTimer f;
  assert(!f.running && !f.paused && !f.onBreak && !f.finished && !f.rounds);
  assert(f.seconds()==1500 && f.rest==5 && f.longRest==15);
  assert(!f.tick(1234) && !f.action("pause",0) && !f.action("unknown",0));
  assert(!f.action(nullptr,0));
  f.configure(0,5,15);
  f.configure(91,5,15);
  f.configure(1,0,1);
  f.configure(1,31,1);
  f.configure(1,5,0);
  f.configure(1,5,61);
  assert(f.work==25 && f.rest==5 && f.longRest==15 && f.seconds()==1500);
  f.configure(90,30,60);
  assert(f.seconds()==5400 && f.rest==30 && f.longRest==60);
  f.configure(1,1,1);
  assert(f.seconds()==60 && !f.running);

  // Preserve the fractional part of a second through a pause and a millis wrap.
  const uint32_t t=0xffffff00UL;
  assert(f.action("start",t) && f.running && !f.action("start",t+100));
  f.configure(2,2,2);
  assert(f.work==1 && f.running);
  assert(!f.tick(t+500) && f.seconds()==60);
  assert(f.action("pause",t+750) && f.paused && !f.running);
  f.configure(3,3,3);
  assert(f.work==1 && f.paused && !f.tick(120000) && f.seconds()==60);
  assert(f.action("start",120000) && !f.paused);
  assert(!f.tick(120249) && f.seconds()==60);
  assert(!f.tick(120250) && f.seconds()==59);
  assert(!f.tick(179249) && f.seconds()==1);
  assert(f.tick(179250) && f.rounds==1 && f.finished && f.onBreak && !f.running);
  assert(!f.tick(900000) && f.seconds()==60 && f.rounds==1);
  assert(f.action("start",900000) && !f.finished);
  assert(f.tick(962500) && f.rounds==1 && !f.onBreak && f.finished);
  f.configure(2,5);
  assert(f.rounds==1 && !f.onBreak && !f.finished && f.longRest==15 && f.seconds()==120);
  assert(f.action("start",0));
  assert(f.action("skip",25000) && !f.running && f.rounds==1 && f.onBreak && f.seconds()==300);
  assert(f.action("skip",30000) && !f.onBreak && f.rounds==1);
  assert(f.action("start",40000) && f.action("pause",41000));
  assert(f.action("reset",42000) && !f.rounds && !f.onBreak && !f.paused && f.seconds()==120);

  f.configure(1,2,3);
  for(int i=1;i<=8;++i){
    assert(f.action("start",0));
    assert(f.tick(60000) && f.finished && f.rounds==i && f.onBreak);
    assert(f.isLongBreak==(i%4==0) && f.seconds()==(i%4==0 ? 180u : 120u));
    assert(f.action("start",60000) && !f.finished);
    assert(f.tick(240000) && f.rounds==i && f.finished && !f.onBreak && !f.isLongBreak);
  }
  assert(f.action("skip",0) && f.onBreak && !f.isLongBreak && f.rounds==8 && !f.finished);
  assert(f.action("reset",0) && !f.rounds && !f.onBreak && !f.isLongBreak);
  assert(f.action("start",0) && f.action("pause",60000));
  assert(f.finished && f.rounds==1 && f.onBreak && !f.paused);
}

static void snapshot(const FocusTimer *timer){
  // Rendering must not inherit any pixels or colors from the previous mode.
  static uint16_t reference[240*240];
  for(int pass=0;pass<2;++pass){
    memset(palette,pass ? 0xaa : 0x55,sizeof palette);
    frame.fillScreen(pass ? 255 : 0);
    if(timer)drawFocusFace(*timer);else drawPhotoEmpty();
    for(int i=0;i<240*240;++i){
      uint16_t c=palette[frame.getBuffer()[i]];
      if(!pass){reference[i]=c;continue;}
      assert(reference[i]==c);
      int r=c>>11,g=(c>>5)&63,b=c&31;
      putchar((r<<3)|(r>>2));putchar((g<<2)|(g>>4));putchar((b<<3)|(b>>2));
    }
  }
}

int main(){
#ifdef _WIN32
  _setmode(_fileno(stdout),_O_BINARY);
#endif
  if(!frame.getBuffer())return 2;
  testTimer();
  FocusTimer f;
  snapshot(&f); // Ready.
  f.rounds=2;
  f.action("start",0);
  f.tick(443000);
  snapshot(&f); // 17:37.
  f.action("pause",443000);
  snapshot(&f);
  f.action("start",443000);
  f.tick(1500000);
  snapshot(&f); // Focus complete.
  f.action("start",1500000);
  f.tick(1643000);
  snapshot(&f); // 02:37.
  f.tick(1800000);
  snapshot(&f); // Break complete.
  f.action("start",1800000);
  f.tick(3300000);
  assert(f.isLongBreak && f.rounds==4);
  f.action("start",3300000);
  f.tick(3619000);
  snapshot(&f); // Long break.
  f.action("skip",3619000);
  f.action("start",3619000);
  f.tick(5118999);
  snapshot(&f); // Last second.
  snapshot(nullptr);

  // Sweep every arc endpoint, including the half-way point at 12 o'clock.
  f.action("reset",0);
  f.rounds=UINT16_MAX;
  f.configure(90,30,60);
  f.action("start",0);
  for(int i=0;i<=512;++i){
    f.tick((uint32_t)i*5400000/512);
    drawFocusFace(f);
  }
  assert(f.rounds==UINT16_MAX && f.finished);
  return ferror(stdout);
}
