// Host tests for the BLE and Wi-Fi music stream. No device or SDK required.
#include "../mochi_plus/live_audio.h"
#include <cassert>
#include <iostream>
#include <string>

int main(){
  constexpr uint32_t ble=LiveAudio::bluetooth, wifi=0x0104a8c0u, other=0x0204a8c0u;
  LiveAudio stream;
  LiveAudio::Levels levels={};
  const std::string prefix="LIVE 0123abcd ",start=prefix+"START",stop=prefix+"STOP";
  const std::string silence=prefix+std::string(32,'0');
  auto send=[&](const std::string &s,uint32_t peer,uint32_t now){
    return stream.receive(s.data(),s.size(),peer,now,levels);
  };

  // Only an explicit start takes over the spectrum. The protocol accepts
  // exactly eight lowercase hex digits, including a leading zero.
  assert(!stream.active() && !*stream.id());
  for(const char *bad:{"","LIVE","LIVE 1234567 START","LIVE 123456789 START",
                       "LIVE 0123ABCD START","LIVE 0123abcd  START","LIVE 0123abcd START ",
                       "live 0123abcd START","LIVE 0123abcd\tSTART","LIVE 0123abcd start"})
    assert(send(bad,ble,0)==LiveAudio::Rejected);
  assert(send(silence,ble,0)==LiveAudio::Rejected);
  assert(send(stop,ble,0)==LiveAudio::Rejected);
  assert(send(start,ble,100)==LiveAudio::Started);
  assert(std::string(stream.id())=="0123abcd");
  assert(send(start,ble,200)==LiveAudio::Repeated);
  assert(send("LIVE 11111111 START",ble,300)==LiveAudio::Rejected);
  assert(send("LIVE 11111111 STOP",ble,300)==LiveAudio::Rejected);
  assert(send(start,wifi,300)==LiveAudio::Rejected);
  assert(send(silence,wifi,300)==LiveAudio::Rejected);
  assert(send(stop,wifi,300)==LiveAudio::Rejected);
  assert(!stream.expire(2699));
  assert(stream.disconnectBluetooth() && !stream.active());
  assert(!stream.disconnectBluetooth());

  // A new Wi-Fi owner can start immediately. Bluetooth disconnects, old
  // frames and even a second station with the same ID cannot take it over.
  assert(send(start,wifi,2700)==LiveAudio::Started);
  assert(!stream.disconnectBluetooth());
  assert(send(start,other,2700)==LiveAudio::Rejected);
  assert(send(silence,other,2700)==LiveAudio::Rejected);
  assert(send(stop,other,2700)==LiveAudio::Rejected);
  assert(send(silence,ble,2700)==LiveAudio::Rejected);
  assert(send(stop,ble,2700)==LiveAudio::Rejected);
  const char hex[]="0123456789abcdef";
  for(int row=0;row<16;++row){
    std::string frame=prefix;
    for(int i=0;i<16;++i){frame+=hex[row];frame+=hex[i];}
    assert(send(frame,wifi,2800+row*50)==LiveAudio::Frame);
    for(int i=0;i<16;++i)assert(levels[i]==row*16+i);
  }
  assert(send(silence,wifi,6000)==LiveAudio::Frame);
  for(auto level:levels)assert(!level);
  // Rejected input must never keep the lease alive.
  assert(send(silence+"0",wifi,7000)==LiveAudio::Rejected);
  assert(send(silence.substr(1),wifi,7000)==LiveAudio::Rejected);
  assert(send(silence.substr(0,45),wifi,7000)==LiveAudio::Rejected);
  for(char c:{'A','x',' ','\0','\n'})
    assert(send(silence.substr(0,45)+c,wifi,7000)==LiveAudio::Rejected);
  assert(send("LIVE ffffffff "+std::string(32,'1'),wifi,8499)==LiveAudio::Rejected);
  assert(!stream.expire(8499));
  assert(send(silence,wifi,8500)==LiveAudio::Rejected);
  assert(!stream.active() && !*stream.id());
  assert(send(start,ble,8500)==LiveAudio::Started);
  assert(send(stop,ble,8600)==LiveAudio::Stopped);
  assert(send(silence,ble,8600)==LiveAudio::Rejected);
  assert(send(start,wifi,8700)==LiveAudio::Started);
  stream.reset(); // leaving the music page
  assert(send(silence,wifi,8800)==LiveAudio::Rejected);

  // An idle stream also expires across millis() rollover.
  assert(send(start,wifi,UINT32_MAX-999u)==LiveAudio::Started);
  assert(!stream.expire(1499));
  assert(stream.expire(1500));
  assert(!stream.expire(1501));
  assert(send(start,wifi,1600)==LiveAudio::Started);
  assert(send("LIVE 00000000 START",ble,4100)==LiveAudio::Started);
  assert(std::string(stream.id())=="00000000");
  std::cout<<"Live audio framing, ownership, silence, release and rollover passed.\n";
}
