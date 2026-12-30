#pragma once
#include <esp_littlefs.h>
#include <esp_partition.h>
#include <esp_rom_crc.h>
#include <mbedtls/base64.h>
#include <stdio.h>

// The display task owns this store. Its six-row RGB565 buffer is shared with
// the palette renderer, so even a full-colour photo needs no second framebuffer.
namespace PhotoStore {
constexpr size_t bytes=240*240*2;
constexpr char file[]="/mochifs/mochi-photo-v1.rgb", temp[]="/mochifs/mochi-photo-v1.part";
constexpr uint32_t magic=0x3149434d;
struct Header {uint32_t tag, crc;};
enum Source:uint8_t {Usb, Bluetooth, Phone};
static bool ready=false, saved=false;
static char id[9]={};
static FILE *writer=nullptr;
static Source owner;
static size_t offset=0, lastSize=0;
static uint32_t expected, check, lastBlock, lastWrite;

static bool blank(const esp_partition_t *p){
  if(!p || p->encrypted)return false;
  for(size_t i=0;i<p->size;i+=sizeof(band)){
    size_t n=p->size-i;
    if(n>sizeof(band))n=sizeof(band);
    if(esp_partition_read(p,i,band,n)!=ESP_OK)return false;
    for(size_t j=0;j<n;j++)if(((uint8_t*)band)[j]!=0xff)return false;
  }
  return true;
}
static void remember(uint32_t crc){
  snprintf(id,sizeof id,"%08lx",(unsigned long)crc);
  saved=true;
}
static bool readFile(const char *path,bool paint,uint32_t &crc){
  FILE *f=fopen(path,"rb");
  if(!f)return false;
  Header h{};
  bool valid=fread(&h,1,sizeof h,f)==sizeof h && h.tag==magic;
  crc=0;
  for(int y=0;valid && y<240;y+=6){
    if(fread(band,1,sizeof band,f)!=sizeof band){valid=false;break;}
    crc=esp_rom_crc32_le(crc,(uint8_t*)band,sizeof band);
    if(paint)panel.drawRGBBitmap(0,y,band,240,6);
  }
  valid=valid && crc==h.crc && fgetc(f)==EOF && !ferror(f);
  fclose(f);
  return valid;
}
static bool draw(){
  uint32_t crc;
  return saved && readFile(file,true,crc);
}
static void setup(){
  // Reuse the pre-existing LittleFS partition. Never format unfamiliar data.
  esp_vfs_littlefs_conf_t fs{};
  fs.base_path="/mochifs";
  fs.partition_label="spiffs";
  fs.format_if_mount_failed=blank(esp_partition_find_first(
      ESP_PARTITION_TYPE_DATA,ESP_PARTITION_SUBTYPE_DATA_SPIFFS,fs.partition_label));
  ready=esp_vfs_littlefs_register(&fs)==ESP_OK;
  if(!ready)return;
  remove(temp);
  uint32_t crc;
  if(readFile(file,false,crc))remember(crc);
}
static void cancel(){
  if(writer){fclose(writer);writer=nullptr;}
  remove(temp);
}
static void poll(){
  if(writer && millis()-lastWrite>=20000UL)cancel();
}
static bool start(const String &cmd,Source source){
  if(cmd.length()!=20 || (writer && owner!=source))return false;
  uint32_t crc=0;
  for(int i=12;i<20;i++){
    int digit=Lake::nibble(cmd[i]);
    if(digit<0)return false;
    crc=(crc<<4)|digit;
  }
  if(writer)cancel();
  writer=fopen(temp,"wb");
  if(!writer)return false;
  const Header h={magic,crc};
  if(fwrite(&h,1,sizeof h,writer)!=sizeof h){cancel();return false;}
  owner=source;expected=crc;check=0;offset=lastSize=0;lastWrite=millis();
  return true;
}
static bool append(const String &cmd){
  size_t pos=11, at=0;
  while(pos<cmd.length() && cmd[pos]>='0' && cmd[pos]<='9'){
    if(pos>=17)return false;
    at=at*10+(cmd[pos++]-'0');
  }
  if(pos==11 || pos>=cmd.length() || cmd[pos++]!=' ')return false;
  const size_t encoded=cmd.length()-pos;
  if(!encoded || encoded>3840 || encoded%4)return false;
  size_t n=0;
  uint8_t *buf=(uint8_t*)band;
  if(mbedtls_base64_decode(buf,sizeof band,&n,(const uint8_t*)cmd.c_str()+pos,encoded)
        || !n || n%2 || at+n>bytes)return false;
  const uint32_t block=esp_rom_crc32_le(0,buf,n);
  // A lost acknowledgement may cause the sender to repeat exactly one block.
  if(at+n==offset && n==lastSize && block==lastBlock){lastWrite=millis();return true;}
  if(at!=offset)return false;
  if(fwrite(buf,1,n,writer)!=n){cancel();return false;}
  lastSize=n;lastBlock=block;check=esp_rom_crc32_le(check,buf,n);
  offset+=n;lastWrite=millis();
  return true;
}
static bool finish(){
  const bool complete=offset==bytes && check==expected && !ferror(writer);
  bool closed=fclose(writer)==0;
  writer=nullptr;
  uint32_t crc;
  // Close and verify the staged file before LittleFS atomically replaces the old one.
  if(!complete || !closed || !readFile(temp,false,crc) || crc!=expected || rename(temp,file)!=0){
    remove(temp);return false;
  }
  remember(crc);
  return true;
}
static bool handle(const String &cmd,Source source){
  if(!ready || (writer && owner!=source))return false;
  if(cmd=="PHOTO CLEAR"){
    if(writer || (saved && remove(file)!=0))return false;
    saved=false;id[0]=0;
    return true;
  }
  if(cmd=="PHOTO CANCEL"){if(writer)cancel();return true;}
  if(cmd.startsWith("PHOTO BEGIN "))return start(cmd,source);
  if(!writer)return false;
  if(cmd=="PHOTO END")return finish();
  return cmd.startsWith("PHOTO DATA ") && append(cmd);
}
} // namespace PhotoStore
