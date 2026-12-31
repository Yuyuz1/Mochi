#pragma once
#include <stdint.h>
#include <string.h>

// A companion explicitly starts a stream. Its public ID distinguishes stale
// frames from a later run. Bind it to the sole BLE peer or the sender's AP IP.
class LiveAudio {
 public:
  static constexpr uint32_t bluetooth=0; // never a valid Wi-Fi station address
  static constexpr size_t bands=16;
  using Levels=uint8_t[bands];
  enum Result {Rejected, Started, Repeated, Frame, Stopped};

  const char *id() const {return token;}
  bool active() const {return token[0]!=0;}
  void reset(){token[0]=0;}
  bool disconnectBluetooth(){
    if(!active() || owner!=bluetooth)return false;
    reset();
    return true;
  }
  bool expire(uint32_t now){
    if(!active() || now-last<2500u)return false;
    reset();
    return true;
  }

  Result receive(const char *cmd,size_t length,uint32_t peer,uint32_t now,Levels &levels){
    expire(now);
    if(length<18 || memcmp(cmd,"LIVE ",5) || cmd[13]!=' ')return Rejected;
    const char *key=cmd+5, *body=cmd+14;
    if(active() && (peer!=owner || memcmp(key,token,8)))return Rejected;
    if(length==19 && !memcmp(body,"START",5)){
      for(int i=0;i<8;++i)if(digit(key[i])<0)return Rejected;
      last=now;
      if(active())return Repeated;
      owner=peer;
      memcpy(token,key,8);
      return Started;
    }
    if(!active())return Rejected;
    if(length==18 && !memcmp(body,"STOP",4)){
      reset();
      return Stopped;
    }
    if(length!=14+2*bands)return Rejected;
    for(size_t i=0;i<bands;++i){
      const int hi=digit(body[i*2]),lo=digit(body[i*2+1]);
      if(hi<0 || lo<0)return Rejected;
      levels[i]=(hi<<4)|lo;
    }
    last=now;
    return Frame;
  }

 private:
  char token[9]={};
  uint32_t owner=0,last=0;
  static int digit(char c){
    if(c>='0' && c<='9')return c-'0';
    if(c>='a' && c<='f')return c-'a'+10;
    return -1;
  }
};
