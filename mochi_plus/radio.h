#pragma once
#include <NimBLEDevice.h>
#include <mbedtls/gcm.h>
#include <mbedtls/md.h>

// New clients use authenticated OS pairing. The original USB-bound channel
// keeps its independent session key and never publishes it over the air.
namespace Radio {
static const char NAME[]="Mochi";
static const char SERVICE[]="7a2e4a30-6383-47a8-9a8b-090b9c69de22";
static const char RX[]     ="7a2e4a31-6383-47a8-9a8b-090b9c69de22";
static const char TX[]     ="7a2e4a32-6383-47a8-9a8b-090b9c69de22";
static const char SALT[]   ="7a2e4a33-6383-47a8-9a8b-090b9c69de22";
static const char PAIRED_RX[]="7a2e4a34-6383-47a8-9a8b-090b9c69de22";
static const char PAIRED_TX[]="7a2e4a35-6383-47a8-9a8b-090b9c69de22";
constexpr uint16_t NONE=0xffff;
constexpr int mtu=247, maxChunk=mtu-3;
enum Kind:uint8_t {Attached, Begin, Data, End, Detached, Prompt, AuthDone,
                   AuthFailed, PairedBegin, PairedData, PairedEnd};
struct Event {Kind kind;uint16_t handle, size;uint8_t bytes[maxChunk];};
static QueueHandle_t incoming;
static NimBLEServer *server;
static NimBLECharacteristic *out,*salt,*control,*pairedOut;
static uint16_t peer=NONE;
static bool ready=false, established=false, paired=false, subscribed=false;
static uint32_t lastMessage=0, sent=0, received=0;
static uint8_t secret[32], encoded[852], plain[833];
static uint16_t used=0, part=0;
static mbedtls_gcm_context cipher;

static void post(Kind kind,uint16_t handle,const uint8_t *data=nullptr,size_t size=0){
  if(size>maxChunk)return;
  Event e{};
  e.kind=kind;e.handle=handle;e.size=size;
  if(size)memcpy(e.bytes,data,size);
  if(xQueueSend(incoming,&e,0)!=pdTRUE && kind!=Data && kind!=PairedData){
    xQueueReset(incoming);
    xQueueSend(incoming,&e,0);
  }
}
static bool secure(const NimBLEConnInfo &info){
  return info.isEncrypted() && info.isAuthenticated();
}
// NimBLE's host task only enqueues bounded fragments. All display, settings,
// WebServer and cryptographic work happens in the Arduino loop task.
class Connections:public NimBLEServerCallbacks {
  // Only the NimBLE host task accesses this handle. There is one active peer.
  uint16_t current=NONE;
  void onConnect(NimBLEServer *s,NimBLEConnInfo &info) override {
    current=info.getConnHandle();
    post(Attached,info.getConnHandle());
    s->updateConnParams(info.getConnHandle(),12,24,0,400);
  }
  void onDisconnect(NimBLEServer *,NimBLEConnInfo &info,int) override {
    current=NONE;
    post(Detached,info.getConnHandle());
  }
  uint32_t onPassKeyDisplay() override {
    const uint32_t code=esp_random()%1000000UL;
    post(Prompt,current,(const uint8_t*)&code,sizeof code);
    return code;
  }
  void onAuthenticationComplete(NimBLEConnInfo &info) override {
    post(secure(info)?AuthDone:AuthFailed,info.getConnHandle());
  }
};
class Endpoint:public NimBLECharacteristicCallbacks {
  void onSubscribe(NimBLECharacteristic *c,NimBLEConnInfo &info,uint16_t flags) override {
    if(c==pairedOut){
      post((flags&1)?PairedBegin:PairedEnd,info.getConnHandle());
      return;
    }
    if(flags&1){
      uint8_t bytes[16];esp_fill_random(bytes,sizeof bytes);
      salt->setValue(bytes,sizeof bytes);
      post(Begin,info.getConnHandle(),bytes,sizeof bytes);
    }else post(End,info.getConnHandle());
  }
  void onWrite(NimBLECharacteristic *c,NimBLEConnInfo &info) override {
    const auto &v=c->getValue();
    if(c==control){
      if(secure(info))post(PairedData,info.getConnHandle(),v.data(),v.size());
      // NimBLE stores the last write. Reads must always return the greeting.
      c->setValue("MOCHI 4");
    }else post(Data,info.getConnHandle(),v.data(),v.size());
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
  if(!incoming || !NimBLEDevice::init(NAME))return false;
  NimBLEDevice::setMTU(mtu);
  NimBLEDevice::setSecurityAuth(true,true,true);
  NimBLEDevice::setSecurityIOCap(BLE_HS_IO_DISPLAY_ONLY);
  server=NimBLEDevice::createServer();
  if(!server)return false;
  server->setCallbacks(&connections,false);
  server->advertiseOnDisconnect(true);
  auto *svc=server->createService(SERVICE);
  if(!svc)return false;
  auto *in=svc->createCharacteristic(RX,NIMBLE_PROPERTY::WRITE|NIMBLE_PROPERTY::WRITE_NR,maxChunk);
  out=svc->createCharacteristic(TX,NIMBLE_PROPERTY::NOTIFY,maxChunk);
  salt=svc->createCharacteristic(SALT,NIMBLE_PROPERTY::READ,16);
  control=svc->createCharacteristic(PAIRED_RX,
      NIMBLE_PROPERTY::READ|NIMBLE_PROPERTY::READ_ENC|NIMBLE_PROPERTY::READ_AUTHEN|
      NIMBLE_PROPERTY::WRITE|NIMBLE_PROPERTY::WRITE_ENC|NIMBLE_PROPERTY::WRITE_AUTHEN,maxChunk);
  pairedOut=svc->createCharacteristic(PAIRED_TX,NIMBLE_PROPERTY::NOTIFY,maxChunk);
  if(!in || !out || !salt || !control || !pairedOut)return false;
  in->setCallbacks(&endpoint);out->setCallbacks(&endpoint);
  control->setValue("MOCHI 4");
  control->setCallbacks(&endpoint);pairedOut->setCallbacks(&endpoint);
  if(!server->start())return false;
  auto *adv=NimBLEDevice::getAdvertising();
  // Flags, complete UUID and the five-letter name fit in the primary advert.
  if(!adv->addServiceUUID(SERVICE) || !adv->setName(NAME))return false;
  adv->enableScanResponse(true);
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
  if(liveAudio.disconnectBluetooth())clearAudio();
  if(established)mbedtls_gcm_free(&cipher);
  paired=established=false;used=part=0;sent=received=0;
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
static void transmit(NimBLECharacteristic *dest,const uint8_t *packet,size_t total){
  int capacity=(int)server->getPeerMTU(peer)-4;
  if(capacity>maxChunk-1)capacity=maxChunk-1;
  if(capacity<19)return;
  size_t pos=0;
  const uint32_t started=millis();
  uint8_t piece[maxChunk],index=0;
  while(pos<total){
    size_t count=total-pos;
    if(count>(size_t)capacity)count=capacity;
    piece[0]=index++ | (pos+count==total ? 128:0);
    memcpy(piece+1,packet+pos,count);
    // At the default MTU a state response may exceed the host buffer pool.
    // Wait briefly for room, keeping the same index until the host accepts it.
    for(;;){
      if(dest==pairedOut && !secure(server->getPeerInfoByHandle(peer)))return;
      if(dest->notify(piece,count+1,peer))break;
      if(!server->getConnectedCount() || millis()-started>=800UL)return;
      delay(5);
    }
    pos+=count;
  }
}
static void send(const String &message){
  if(peer==NONE || message.length()>640)return;
  size_t n=message.length();
  if(paired){
    transmit(pairedOut,(const uint8_t*)message.c_str(),n);
    return;
  }
  if(!established || sent==UINT32_MAX)return;
  uint8_t iv[12]={1}, packet[660];
  sent++;
  memcpy(iv+8,&sent,4);memcpy(packet,&sent,4);
  if(mbedtls_gcm_crypt_and_tag(&cipher,MBEDTLS_GCM_ENCRYPT,n,iv,sizeof iv,nullptr,0,
        (const uint8_t*)message.c_str(),packet+4,16,packet+4+n))return;
  transmit(out,packet,n+20);
}
static const char *assemble(const Event &e){
  if(e.size<2)return nullptr;
  if(e.kind==PairedData){
    if(!subscribed || !secure(server->getPeerInfoByHandle(peer)))return nullptr;
    if(!paired){reset();paired=true;}
  }else if(!established)return nullptr;
  uint8_t index=e.bytes[0]&127;
  if(!index)used=part=0;
  if(index!=part || used+e.size-1>sizeof encoded){used=part=0;return nullptr;}
  memcpy(encoded+used,e.bytes+1,e.size-1);used+=e.size-1;++part;
  if(!(e.bytes[0]&128))return nullptr;
  size_t total=used;used=part=0;
  if(paired){
    if(total>=sizeof plain)return nullptr;
    for(size_t i=0;i<total;++i)if(encoded[i]<32 || encoded[i]>126)return nullptr;
    memcpy(plain,encoded,total);plain[total]=0;lastMessage=millis();
    return (const char*)plain;
  }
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
    if(e.kind==Attached){
      reset();subscribed=false;peer=e.handle;lastMessage=millis();
      showBlePrompt(false);
    }else if(e.handle==peer){
      if(e.kind==Detached){
        reset();subscribed=false;peer=NONE;showBlePrompt(false);
        if(radioLink){linked=false;clearDesktopAudio();}
        if(PhotoStore::writer && PhotoStore::owner==PhotoStore::Bluetooth)PhotoStore::cancel();
      }else if(e.kind==Prompt){
        uint32_t code;
        memcpy(&code,e.bytes,sizeof code);
        showBlePrompt(true,code);lastMessage=millis();
      }else if(e.kind==AuthDone || e.kind==AuthFailed){
        showBlePrompt(false);lastMessage=millis();
        if(e.kind==AuthFailed){reset();server->disconnect(peer);}
      }else if(e.kind==Begin){
        reset();begin(e.bytes);lastMessage=millis();
      }else if(e.kind==End && established){
        reset();
      }else if(e.kind==PairedBegin || e.kind==PairedEnd){
        subscribed=e.kind==PairedBegin;
        if(!subscribed && paired)reset();
      }else if(e.kind==Data || e.kind==PairedData){
        auto cmd=assemble(e);
        if(cmd)command(String(cmd),true);
      }
    }
  }
  const uint32_t idleLimit=blePrompt?30000UL:(!established && !paired?24000UL:14000UL);
  if(peer!=NONE && millis()-lastMessage>idleLimit){
    showBlePrompt(false);server->disconnect(peer);lastMessage=millis();
  }
}
} // namespace Radio
