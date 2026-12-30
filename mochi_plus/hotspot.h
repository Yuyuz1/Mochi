#pragma once
#include <stddef.h>
#include <string.h>

// Only the local USB port and the authenticated BLE session dispatch APKEY.
// Hex is framing for the line protocol. It offers no protection over HTTP.
namespace Hotspot {
constexpr char initial[]="88888888";
constexpr size_t minLength=8, maxLength=63;
using Key=char[maxLength+1];

inline bool valid(const char *key){
  const size_t n=strlen(key);
  if(n<minLength || n>maxLength)return false;
  for(size_t i=0;i<n;++i)if(key[i]<'!' || key[i]>'~')return false;
  return true;
}
inline int digit(char c){
  if(c>='0' && c<='9')return c-'0';
  if(c>='a' && c<='f')return c-'a'+10;
  return -1;
}
inline bool decode(const char *hex,Key &key){
  const size_t n=strlen(hex);
  if(n<2*minLength || n>2*maxLength || n%2)return false;
  for(size_t i=0;i<n;i+=2){
    int hi=digit(hex[i]),lo=digit(hex[i+1]);
    if(hi<0 || lo<0)return false;
    int c=hi*16+lo;
    if(c<'!' || c>'~')return false;
    key[i/2]=(char)c;
  }
  key[n/2]=0;
  return true;
}

// Keep an existing key across app-only upgrades. If reading an existing
// preference fails, leave the AP off until the owner sets a replacement.
enum ReadResult {Absent, Present, Unreadable};
template<class Read>
bool load(Read read,Key &key){
  memset(key,0,sizeof key);
  const ReadResult result=read(key,sizeof key);
  if(result==Absent)strcpy(key,initial);
  else if(result!=Present || key[maxLength])return false;
  return valid(key);
}

template<class Storage,class Apply>
const char *change(const char *hex,Storage &store,Apply apply,Key &current,bool &active){
  Key next={};
  if(!decode(hex,next))return "APKEY ERROR";
  if(active && !strcmp(next,current))return "APKEY SAME";
  // Check the live WPA2 configuration before committing to flash. Revert
  // the radio on either failure so the original password keeps working.
  if(!apply(next) || store.putString("apkey",next)!=strlen(next)){
    active=apply(current);
    return "APKEY ERROR";
  }
  memcpy(current,next,sizeof current);
  active=true;
  return "APKEY OK";
}
} // namespace Hotspot
