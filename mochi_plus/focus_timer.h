#pragma once
#include <stdint.h>
#include <string.h>

// All times except the three user settings and seconds() are in milliseconds.
// The monotonic clock keeps the countdown independent of Wi-Fi and time sync.
class FocusTimer {
 public:
  uint8_t work=25, rest=5, longRest=15;
  bool onBreak=false, isLongBreak=false;
  bool running=false, paused=false, finished=false;
  uint16_t rounds=0;

  static bool valid(int w,int r,int l){
    return w>=1 && w<=90 && r>=1 && r<=30 && l>=1 && l<=60;
  }

  void configure(uint8_t w,uint8_t r,uint8_t l=15){
    if(running || paused || !valid(w,r,l))return;
    work=w;
    rest=r;
    longRest=l;
    standby(false,false,false);
  }

  uint32_t duration() const {
    return 60UL*(onBreak ? (isLongBreak ? longRest : rest) : work);
  }

  uint32_t seconds() const {
    return (remaining+999UL)/1000UL;
  }

  bool tick(uint32_t now){
    if(!running)return false;
    // Unsigned subtraction also handles a wrap of the ESP32 millis() counter.
    const uint32_t elapsed=now-last;
    last=now;
    if(elapsed<remaining){
      remaining-=elapsed;
      return false;
    }
    if(!onBreak && rounds<UINT16_MAX)++rounds;
    standby(!onBreak,!onBreak && rounds%4==0,true);
    return true;
  }

  bool action(const char *op,uint32_t now){
    if(!op)return false;
    if(strcmp(op,"start")==0){
      if(running)return false;
      last=now;
      running=true;
      paused=finished=false;
    }else if(strcmp(op,"pause")==0){
      if(!running)return false;
      if(tick(now))return true; // A phase ending on this exact tick wins.
      running=false;
      paused=true;
    }else if(strcmp(op,"reset")==0){
      rounds=0;
      standby(false,false,false);
    }else if(strcmp(op,"skip")==0){
      if(tick(now))return true;
      standby(!onBreak,false,false);
    }else return false;
    return true;
  }

 private:
  uint32_t remaining=25UL*60000UL, last=0;

  // A phase change never starts the next countdown without user input.
  void standby(bool nextBreak,bool nextLong,bool completed){
    onBreak=nextBreak;
    isLongBreak=nextLong;
    running=paused=false;
    finished=completed;
    remaining=duration()*1000UL;
  }
};
