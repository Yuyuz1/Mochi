#pragma once
#include <NimBLEDevice.h>
#include <mbedtls/gcm.h>
#include <mbedtls/md.h>

// Provisioning is possible only from the physical USB port. The Wi-Fi page
// and Bluetooth characteristics never return the long-lived device key.
namespace Radio {
static const char SERVICE[]="7a2e4a30-6383-47a8-9a8b-090b9c69de22";
static const char RX[]     ="7a2e4a31-6383-47a8-9a8b-090b9c69de22";
static const char TX[]     ="7a2e4a32-6383-47a8-9a8b-090b9c69de22";
static const char SALT[]   ="7a2e4a33-6383-47a8-9a8b-090b9c69de22";
constexpr uint16_t NONE=0xffff;
constexpr int mtu=247, maxChunk=mtu-3;
enum Kind:uint8_t {Attached, Begin, Data, End, Detached};
struct Event {Kind kind;uint16_t handle, size;uint8_t bytes[maxChunk];};
static QueueHandle_t incoming;
static NimBLEServer *server;
static NimBLECharacteristic *out,*salt;
static uint16_t peer=NONE;
static bool ready=false, established=false;
static uint32_t lastMessage=0, sent=0, received=0;
static uint8_t secret[32], encoded[852], plain[833];
static uint16_t used=0, part=0;
static mbedtls_gcm_context cipher;

static void post(Kind kind,uint16_t handle,const uint8_t *data=nullptr,size_t size=0){
  if(size>maxChunk)return;
  Event e{};
  e.kind=kind;e.handle=handle;e.size=size;
  if(size)memcpy(e.bytes,data,size);
  if(xQueueSend(incoming,&e,0)!=pdTRUE && kind!=Data){
    xQueueReset(incoming);
    xQueueSend(incoming,&e,0);
  }
}
// NimBLE's host task only enqueues bounded fragments. All display, settings,
// WebServer and cryptographic work happens in the Arduino loop task.
class Connections:public NimBLEServerCallbacks {
  void onConnect(NimBLEServer *s,NimBLEConnInfo &info) override {
    post(Attached,info.getConnHandle());
    s->updateConnParams(info.getConnHandle(),12,24,0,400);
  }
  void onDisconnect(NimBLEServer *,NimBLEConnInfo &info,int) override {
    post(Detached,info.getConnHandle());
  }
};
class Endpoint:public NimBLECharacteristicCallbacks {
  void onSubscribe(NimBLECharacteristic *,NimBLEConnInfo &info,uint16_t flags) override {
    if(flags&1){
      uint8_t bytes[16];esp_fill_random(bytes,sizeof bytes);
      salt->setValue(bytes,sizeof bytes);
      post(Begin,info.getConnHandle(),bytes,sizeof bytes);
    }else post(End,info.getConnHandle());
  }
  void onWrite(NimBLECharacteristic *c,NimBLEConnInfo &info) override {
    const auto &v=c->getValue();
    post(Data,info.getConnHandle(),v.data(),v.size());
  }
};
static Connections connections;
static Endpoint endpoint;
static bool start(){
  if(prefs.getBytesLength("radioKey")!=sizeof secret){
    esp_fill_random(secret,sizeof secret);
    if(prefs.putBytes("radioKey",secret,sizeof secret)!=sizeof secret)return false;
  }else if(prefs.getBytes("radioKey",secret,sizeof secret)!=sizeof secret)return false;
  incoming=xQueueCreate(12,sizeof(Event));
  if(!incoming || !NimBLEDevice::init(ssid.c_str()))return false;
  NimBLEDevice::setMTU(mtu);
  server=NimBLEDevice::createServer();
  if(!server)return false;
  server->setCallbacks(&connections,false);
  server->advertiseOnDisconnect(true);
  auto *svc=server->createService(SERVICE);
  if(!svc)return false;
  auto *in=svc->createCharacteristic(RX,NIMBLE_PROPERTY::WRITE|NIMBLE_PROPERTY::WRITE_NR,maxChunk);
  out=svc->createCharacteristic(TX,NIMBLE_PROPERTY::NOTIFY,maxChunk);
  salt=svc->createCharacteristic(SALT,NIMBLE_PROPERTY::READ,16);
  if(!in || !out || !salt)return false;
  in->setCallbacks(&endpoint);out->setCallbacks(&endpoint);
  if(!server->start())return false;
  auto *adv=NimBLEDevice::getAdvertising();
  adv->enableScanResponse(true);
  adv->addServiceUUID(SERVICE);
  adv->setName(ssid.c_str());
  adv->setMinInterval(96);adv->setMaxInterval(160);
  return ready=adv->start();
}
static void bindUsb(){
  if(!ready){Serial.println("NO BLE");return;}
  const char digits[]="0123456789abcdef";
  char key[65];
  for(int i=0;i<32;++i){key[i*2]=digits[secret[i]>>4];key[i*2+1]=digits[secret[i]&15];}
  key[64]=0;
  Serial.printf("BOUND %s %s\n",NimBLEDevice::getAddress().toString().c_str(),key);
}
static void reset(){
  if(established)mbedtls_gcm_free(&cipher);
  established=false;used=part=0;sent=received=0;
}
static bool begin(const uint8_t *seed){
  // A fresh 128-bit random salt per notification subscription separates
  // sessions. Each direction has its own range of monotonically increasing IVs.
  uint8_t key[32];
  const auto *sha=mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  if(!sha || mbedtls_md_hmac(sha,secret,sizeof secret,seed,16,key))return false;
  mbedtls_gcm_init(&cipher);
  if(mbedtls_gcm_setkey(&cipher,MBEDTLS_CIPHER_ID_AES,key,256)){
    mbedtls_gcm_free(&cipher);return false;
  }
  return established=true;
}
static void send(const String &message){
  if(!established || peer==NONE || sent==UINT32_MAX || message.length()>640)return;
  uint8_t iv[12]={1}, packet[660];
  sent++;
  memcpy(iv+8,&sent,4);memcpy(packet,&sent,4);
  size_t n=message.length();
  if(mbedtls_gcm_crypt_and_tag(&cipher,MBEDTLS_GCM_ENCRYPT,n,iv,sizeof iv,nullptr,0,
        (const uint8_t*)message.c_str(),packet+4,16,packet+4+n))return;
  int capacity=(int)server->getPeerMTU(peer)-4;
  if(capacity>maxChunk-1)capacity=maxChunk-1;
  if(capacity<19)return;
  size_t total=n+20,pos=0;
  uint8_t piece[maxChunk],index=0;
  while(pos<total){
    size_t count=total-pos;
    if(count>(size_t)capacity)count=capacity;
    piece[0]=index++ | (pos+count==total ? 128:0);
    memcpy(piece+1,packet+pos,count);
    if(!out->notify(piece,count+1,peer))return;
    pos+=count;
  }
}
static const char *assemble(const Event &e){
  if(!established || e.size<2)return nullptr;
  uint8_t index=e.bytes[0]&127;
  if(!index)used=part=0;
  if(index!=part || used+e.size-1>sizeof encoded){used=part=0;return nullptr;}
  memcpy(encoded+used,e.bytes+1,e.size-1);used+=e.size-1;++part;
  if(!(e.bytes[0]&128))return nullptr;
  size_t total=used;used=part=0;
  if(total<=20)return nullptr;
  uint32_t seq;
  memcpy(&seq,encoded,4);
  if(seq<=received)return nullptr;
  uint8_t iv[12]={};memcpy(iv+8,&seq,4);
  size_t n=total-20;
  if(mbedtls_gcm_auth_decrypt(&cipher,n,iv,sizeof iv,nullptr,0,encoded+4+n,16,
                              encoded+4,plain))return nullptr;
  for(size_t i=0;i<n;++i)if(plain[i]<32 || plain[i]>126)return nullptr;
  plain[n]=0;received=seq;lastMessage=millis();
  return (const char*)plain;
}
static void poll(void (*command)(const String &,bool)){
  if(!ready)return;
  Event e;
  for(int i=0;i<16 && xQueueReceive(incoming,&e,0)==pdTRUE;++i){
    if(e.kind==Attached || e.kind==Begin){
      reset();peer=e.handle;lastMessage=millis();
      if(e.kind==Begin)begin(e.bytes);
    }else if(e.handle==peer){
      if(e.kind==Detached || e.kind==End){
        reset();if(e.kind==Detached)peer=NONE;
      }else if(e.kind==Data){
        auto cmd=assemble(e);
        if(cmd)command(String(cmd),true);
      }
    }
  }
  if(peer!=NONE && millis()-lastMessage>14000){
    server->disconnect(peer);lastMessage=millis();
  }
}
} // namespace Radio
