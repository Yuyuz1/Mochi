// Host-side protocol and persistence tests. No Arduino SDK or real device.
#include "../mochi_plus/hotspot.h"
#include <cassert>
#include <iostream>
#include <string>

struct PreferencesStub {
  std::string saved;
  int writes=0;
  bool readable=true, writable=true;
  Hotspot::ReadResult operator()(char *out,size_t capacity) const {
    if(!readable || saved.size()>=capacity)return Hotspot::Unreadable;
    if(saved.empty())return Hotspot::Absent;
    strcpy(out,saved.c_str());
    return Hotspot::Present;
  }
  size_t putString(const char *name,const char *value){
    assert(!strcmp(name,"apkey"));
    ++writes;
    if(!writable)return 0;
    saved=value;
    return saved.size();
  }
};

std::string hex(const std::string &text){
  const char *digits="0123456789abcdef";
  std::string result;
  for(unsigned char c:text){
    result+=digits[c>>4];
    result+=digits[c&15];
  }
  return result;
}

int main(){
  PreferencesStub storage;
  Hotspot::Key current;
  bool active=Hotspot::load(storage,current);
  assert(active && !strcmp(current,"88888888") && storage.writes==0);
  storage.saved="oldKey1234";
  assert(Hotspot::load(storage,current) && current==storage.saved);
  std::string radio=current;
  int calls=0;
  bool fail=false;
  auto apply=[&](const char *value){
    ++calls;
    if(fail || !Hotspot::valid(value))return false;
    radio=value;
    return true;
  };
  auto send=[&](const std::string &wire)->std::string{
    return Hotspot::change(wire.c_str(),storage,apply,current,active);
  };
  for(std::string input:{std::string(),std::string(7,'a'),std::string(64,'a'),
      std::string("1234 678"),std::string("12345678\n"),std::string("12345678\0",9),
      std::string("12345678\x7f"),std::string("12345678\xc3\xa9")}){
    assert(send(hex(input))=="APKEY ERROR");
  }
  for(const char *bad:{"6161616161616161a","61616161616161zz","616161616161617E"})
    assert(send(bad)=="APKEY ERROR");
  assert(send(hex(current))=="APKEY SAME");
  assert(storage.writes==0 && calls==0);

  for(const std::string &input:{std::string("A!9#\\%~+"),std::string(63,'~')}){
    assert(send(hex(input))=="APKEY OK" && active);
    assert(current==input && radio==input && storage.saved==input);
    Hotspot::Key reboot;
    assert(Hotspot::load(storage,reboot) && reboot==input);
    assert(send(hex(input))=="APKEY SAME");
  }
  assert(storage.writes==2 && calls==2);
  storage.writable=false;
  assert(send(hex("testKey9"))=="APKEY ERROR" && active);
  assert(calls==4 && current==storage.saved && radio==storage.saved);
  fail=true;
  assert(send(hex("testKey9"))=="APKEY ERROR" && !active);
  assert(storage.writes==3 && current==storage.saved);
  storage.readable=false;
  assert(!Hotspot::load(storage,current));
  storage.readable=true;
  storage.saved="short";
  assert(!Hotspot::load(storage,current));
  storage.saved=std::string(64,'x');
  assert(!Hotspot::load(storage,current));
  std::cout<<"Hotspot defaults, upgrade, validation, persistence and rollback passed.\n";
}
