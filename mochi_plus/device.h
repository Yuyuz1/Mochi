#pragma once
#include "display.h"
#include "radio.h"
#include <esp_wifi.h>
#include <nvs.h>

Hotspot::ReadResult readHotspot(char *key,size_t capacity){
  // Preferences::isKey also returns false on storage errors. Use the NVS
  // status to distinguish an empty device from an unreadable password.
  nvs_handle_t handle;
  if(nvs_open("mochiplus",NVS_READONLY,&handle)!=ESP_OK)return Hotspot::Unreadable;
  const esp_err_t result=nvs_get_str(handle,"apkey",key,&capacity);
  nvs_close(handle);
  if(result==ESP_ERR_NVS_NOT_FOUND)return Hotspot::Absent;
  return result==ESP_OK ? Hotspot::Present : Hotspot::Unreadable;
}

// WiFi.persistent(false) keeps the driver configuration in RAM. Only our
// preference survives reboot. Check the driver without returning any key.
bool applyHotspot(const char *key){
  wifi_config_t config={};
  if(Hotspot::valid(key) && WiFi.softAP(ssid.c_str(),key) &&
     esp_wifi_get_config(WIFI_IF_AP,&config)==ESP_OK &&
     config.ap.authmode==WIFI_AUTH_WPA2_PSK &&
     !strncmp((const char*)config.ap.ssid,ssid.c_str(),sizeof config.ap.ssid) &&
     !strncmp((const char*)config.ap.password,key,sizeof config.ap.password))return true;
  WiFi.enableAP(false);
  return false;
}

const char *changeHotspot(const char *hex){
  if(PhotoStore::writer)return "APKEY ERROR";
  const char *result=Hotspot::change(hex,prefs,applyHotspot,passphrase,apOK);
  if(!strcmp(result,"APKEY OK")){
    // Existing clients must authenticate with the new password.
    esp_wifi_deauth_sta(0);
  }
  if(showingPair())dirty=true;
  return result;
}

const char *flag(bool b){return b?"true":"false";}
String deviceState(){
  if(liveAudio.expire(millis()))clearAudio();
  const bool live=assistantOnline(), wx=hasWeather();
  char json[624];
  const char *phase=focusTimer.onBreak?(focusTimer.isLongBreak?"long":"short"):"work";
  const char *status=focusTimer.running?"running":focusTimer.paused?"paused":focusTimer.finished?"done":"idle";
  snprintf(json,sizeof(json),
    "{\"version\":4,\"mode\":\"%s\",\"home\":\"%s\",\"brightness\":%u,\"face\":%u,\"faceFrames\":%lu,"
    "\"online\":%s,\"usb\":%s,\"ble\":%s,\"bt\":%s,\"time\":%s,"
    "\"weather\":%s,\"city\":%s,\"temp10\":%d,\"code\":%d,"
    "\"music\":true,\"bands\":%d,\"audio\":%s,\"playing\":%s,\"frames\":%lu,\"live\":\"%s\","
    "\"pair\":%s,\"ap\":%s,\"apKey\":true,\"heap\":%u,\"up\":%lu,\"stations\":%d,"
    "\"photo\":%s,\"photoId\":\"%s\",\"storage\":%s,"
    "\"focus\":{\"phase\":\"%s\",\"status\":\"%s\",\"left\":%lu,\"rounds\":%u,\"times\":[%u,%u,%u]}}",
    mode.c_str(),homePage.c_str(),brightness,mood,(unsigned long)faceFrames,
    flag(live),flag(live && !radioLink),flag(live && radioLink),flag(Radio::ready),flag(timeValid),
    flag(wx),flag(wx && Lake::cityRight>=Lake::cityLeft),wx?temp10:0,wx?weatherCode:0,
    MusicFace::count,flag(audioOnline()),flag(playing()),(unsigned long)musicFrames,liveAudio.id(),
    flag(showingPair()),flag(apOK),
    ESP.getFreeHeap(),(unsigned long)(millis()/1000),WiFi.softAPgetStationNum(),
    flag(PhotoStore::saved),PhotoStore::id,flag(PhotoStore::ready),
    phase,status,(unsigned long)focusTimer.seconds(),focusTimer.rounds,
    focusTimer.work,focusTimer.rest,focusTimer.longRest);
  return String(json);
}
void replyTo(bool wireless,const String &text){
  if(wireless)Radio::send(text);else Serial.println(text);
}
void sendState(bool wireless){replyTo(wireless,"STATE "+deviceState());}
bool isMood(const String &v){return v.length()==1 && v[0]>='0' && v[0]<='5';}
void respond(bool ok){
  web.sendHeader("Cache-Control","no-store");
  web.send(ok?200:400,"application/json",ok?"{\"ok\":true}":"{\"ok\":false}");
}
bool numeric(const String &v,long low,long high){
  if(v.isEmpty()||v.length()>10)return false;
  char *end=nullptr;
  long n=strtol(v.c_str(),&end,10);
  return end!=v.c_str() && *end=='\0' && n>=low && n<=high;
}
bool focusCommand(String action){
  action.toLowerCase();
  if(action.startsWith("set ")){
    int w,r,l;char extra;
    if(focusTimer.running || focusTimer.paused ||
       sscanf(action.c_str(),"set %2d %2d %2d %c",&w,&r,&l,&extra)!=3 ||
       !FocusTimer::valid(w,r,l) || action!="set "+String(w)+" "+String(r)+" "+String(l))return false;
    uint32_t times=(w<<16)|(r<<8)|l;
    if(prefs.getUInt("focusTimes",0)!=times && !prefs.putUInt("focusTimes",times))return false;
    focusTimer.configure(w,r,l);
  }else if(!focusTimer.action(action.c_str(),millis()))return false;
  focusNotice=false;
  dirty=true;
  return true;
}
void focusWeb(){
  String op=web.arg("action");
  if(op=="set" && web.args()==4 && numeric(web.arg("work"),1,90)
      && numeric(web.arg("short"),1,30) && numeric(web.arg("long"),1,60)){
    op+=" "+String(web.arg("work").toInt())+" "+String(web.arg("short").toInt())+" "+String(web.arg("long").toInt());
  }else if(web.args()!=1 || (op!="start" && op!="pause" && op!="skip" && op!="reset")){
    respond(false);return;
  }
  bool ok=focusCommand(op);
  if(ok && assistantOnline())sendState(radioLink);
  respond(ok);
}
bool photoCommand(const String &cmd,PhotoStore::Source source){
  if(!PhotoStore::handle(cmd,source))return false;
  if(cmd=="PHOTO END")setPage("photo");
  if(cmd=="PHOTO CLEAR" && mode=="photo")dirty=true;
  return true;
}
void photoWeb(){
  const String cmd=web.arg("plain");
  bool ok=web.args()==1 && cmd.length()<=3880 && photoCommand(cmd,PhotoStore::Phone);
  if(ok && (cmd=="PHOTO END" || cmd=="PHOTO CLEAR") && assistantOnline())sendState(radioLink);
  respond(ok);
}
bool liveCommand(const String &cmd,uint32_t peer){
  LiveAudio::Levels levels;
  const bool previous=liveAudio.active();
  const auto result=liveAudio.receive(cmd.c_str(),cmd.length(),peer,millis(),levels);
  if(result==LiveAudio::Started){
    if(mode=="music")clearAudio(); // discard any desktop samples
    setPage("music");
  }else if(result==LiveAudio::Frame)audioSample(levels);
  else if(previous && !liveAudio.active())clearAudio(); // STOP or an expired frame
  // Keep the existing Windows link informed without sending an unsolicited
  // STATE to the BLE peer that is waiting for its LIVE acknowledgement.
  if((result==LiveAudio::Started || result==LiveAudio::Stopped) &&
     assistantOnline() && (!radioLink || peer!=LiveAudio::bluetooth))sendState(radioLink);
  return result!=LiveAudio::Rejected;
}
void liveWeb(){
  String type=web.header("Content-Type");
  int separator=type.indexOf(';');
  if(separator>=0)type.remove(separator);
  type.trim();
  const String cmd=web.arg("plain");
  const uint32_t peer=web.client().remoteIP();
  // WebServer also exposes URL and form parameters under arg(). Require
  // the one raw body, with neither a query parameter nor an embedded NUL.
  respond(type.equalsIgnoreCase("text/plain") && web.args()==1 &&
          web.clientContentLength()==(int)cmd.length() &&
          peer!=LiveAudio::bluetooth && liveCommand(cmd,peer));
}
void settings(){
  if(!web.args() || web.args()>4 || (web.hasArg("face") && web.hasArg("mode") && web.arg("mode")!="face")){respond(false);return;}
  for(int i=0;i<web.args();i++){
    const String name=web.argName(i);
    for(int j=0;j<i;++j)if(web.argName(j)==name){respond(false);return;}
    const bool ok=name=="face" ? isMood(web.arg(i)) : name=="brightness" ? numeric(web.arg(i),0,100) :
                  name=="mode" ? validMode(web.arg(i)) : name=="home" && validHome(web.arg(i));
    if(!ok){respond(false);return;}
  }
  if(web.hasArg("brightness"))setLamp(web.arg("brightness").toInt());
  if(web.hasArg("home"))setHome(web.arg("home"));
  if(web.hasArg("face"))setMood(web.arg("face").toInt());
  else if(web.hasArg("mode"))setPage(web.arg("mode"));
  if(assistantOnline())sendState(radioLink);
  respond(true);
}
void webSetup(){
  const char *headers[]={"Content-Type"};
  web.collectHeaders(headers,1);
  web.on("/",HTTP_GET,[]{web.sendHeader("Cache-Control","no-store");web.send_P(200,"text/html; charset=utf-8",INDEX_HTML);});
  web.on("/api/state",HTTP_GET,[]{web.sendHeader("Cache-Control","no-store");web.send(200,"application/json",deviceState());});
  web.on("/api/time",HTTP_GET,[]{
    bool ok=numeric(web.arg("epoch"),1609459200L,2147483646L) && numeric(web.arg("offset"),-720,840);
    if(ok)setClock(web.arg("epoch").toInt(),web.arg("offset").toInt());
    respond(ok);
  });
  web.on("/api/set",HTTP_GET,settings);
  web.on("/api/focus",HTTP_GET,focusWeb);
  web.on("/api/photo",HTTP_POST,photoWeb);
  web.on("/api/live",HTTP_POST,liveWeb);
  web.onNotFound([]{web.send(404,"text/plain","Not found");});
  web.begin();
}
void command(const String &cmd,bool wireless){
  if(cmd=="HELLO")replyTo(wireless,"MOCHI 4");
  else if(!wireless && cmd=="BIND")Radio::bindUsb();
  else if(cmd=="INFO")sendState(wireless);
  else if(cmd.startsWith("APKEY "))replyTo(wireless,changeHotspot(cmd.c_str()+6));
  else if(cmd.startsWith("FOCUS ")){
    if(!focusCommand(cmd.substring(6)))replyTo(wireless,"FOCUS ERROR");
  }
  else if(cmd.startsWith("PHOTO ")){
    if(!photoCommand(cmd,wireless?PhotoStore::Bluetooth:PhotoStore::Usb))replyTo(wireless,"PHOTO ERROR");
    else if(cmd=="PHOTO END")replyTo(wireless,"PHOTO SAVED "+String(PhotoStore::id));
    else if(cmd=="PHOTO CLEAR")replyTo(wireless,"PHOTO CLEARED");
    else if(cmd=="PHOTO CANCEL")replyTo(wireless,"PHOTO CANCELED");
    else replyTo(wireless,"PHOTO OK "+String(PhotoStore::offset));
  }
  else if(cmd.startsWith("FACE ") && isMood(cmd.substring(5)))setMood(cmd[5]-'0');
  else if(cmd.startsWith("MODE "))setPage(cmd.substring(5));
  else if(cmd.startsWith("HOME "))setHome(cmd.substring(5));
  else if(cmd.startsWith("BRIGHT ") && numeric(cmd.substring(7),0,100))setLamp(cmd.substring(7).toInt());
  else if(cmd=="PAIR"){pairing=true;pairStart=millis();dirty=true;}
  else if(wireless && cmd.startsWith("LIVE ")){
    const bool ok=liveCommand(cmd,LiveAudio::bluetooth);
    if(cmd.endsWith(" START"))replyTo(true,ok?"LIVE OK":"LIVE ERROR");
  }
  else if(cmd.startsWith("BANDS ")){
    if(liveAudio.active() || wireless!=radioLink || cmd.length()!=6+2*MusicFace::count)return;
    uint8_t levels[MusicFace::count];
    for(int i=0;i<MusicFace::count;++i){
      int hi=Lake::nibble(cmd[6+2*i]),lo=Lake::nibble(cmd[7+2*i]);
      if(hi<0 || lo<0)return;
      levels[i]=(hi<<4)|lo;
    }
    audioSample(levels);
  }
  else if(cmd.startsWith("CITY ")){
    loadClockCity(cmd.c_str()+5);
    if(mode=="clock" && hasWeather())dirty=true;
  }else if(cmd.startsWith("CLOCK ")){
    // Mobile clock updates must not take over the Windows audio/weather link.
    long epoch;int z;char extra;
    if(sscanf(cmd.c_str(),"CLOCK %ld %d %c",&epoch,&z,&extra)==2)setClock(epoch,z);
  }else if(cmd.startsWith("SYNC ")){
    long epoch;int z;char extra;
    if(sscanf(cmd.c_str(),"SYNC %ld %d %c",&epoch,&z,&extra)!=2 || z< -720 || z>840 || epoch<1609459200L)return;
    if(!assistantOnline() || radioLink!=wireless)clearDesktopAudio();
    linked=true;radioLink=wireless;lastSync=millis();
    setClock(epoch,z);
  }else if(cmd=="WEATHER OFF"){
    if(forecast && mode=="clock")dirty=true;
    forecast=false;
  }else if(cmd.startsWith("WEATHER ")){
    int t,c;char extra;
    if(sscanf(cmd.c_str(),"WEATHER %d %d %c",&t,&c,&extra)==2 && t>=-1000 && t<=800 && c>=0 && c<=99){
      if(mode=="clock" && (!hasWeather() || temp10!=t || weatherCode!=c))dirty=true;
      temp10=t;weatherCode=c;forecast=true;lastWeather=millis();
    }
  }
}
void handleUsb(){
  static char line[832];static unsigned n=0;static bool discard=false;
  for(int left=1024;left&&Serial.available();left--){
    int v=Serial.read();if(v<0)break;
    if(v=='\n'){
      line[n]=0;
      if(!discard && n)command(String(line),false);
      n=0;discard=false;
    }else if(v!='\r'){
      if(v<32 || v>126 || n>=sizeof(line)-1)discard=true;
      else line[n++]=(char)v;
    }
  }
}
void deviceSetup(){
  Serial.setRxBufferSize(4096);Serial.setTxBufferSize(1024);Serial.begin(115200);
  pinMode(PIN_BL,OUTPUT);digitalWrite(PIN_BL,LOW);
  SPI.begin(PIN_SCK,-1,PIN_MOSI,PIN_CS);
  panel.init(240,240);panel.setSPISpeed(40000000);panel.setRotation(1);
  panel.fillScreen(ST77XX_BLACK);panel.setTextWrap(false);
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(PIN_BL,5000,8);
#else
  ledcSetup(0,5000,8);ledcAttachPin(PIN_BL,0);
#endif
  const bool prefsOK=prefs.begin("mochiplus",false);
  setLamp(prefs.getUChar("light",78));
  if(!frame.getBuffer()){
    panel.setTextColor(ST77XX_WHITE);panel.setCursor(20,120);panel.setTextSize(2);
    panel.print("Low memory");while(true)delay(1000);
  }
  frame.setTextWrap(false);
  PhotoStore::setup();
  const uint32_t times=prefs.getUInt("focusTimes",0);
  focusTimer.configure((times>>16)&255,(times>>8)&255,times&255);
  homePage=prefs.getString("home","clock");
  if(!validHome(homePage)){
    homePage="clock";
    prefs.putString("home",homePage);
  }
  mood=prefs.getUChar("mood",0);if(mood>5)mood=0;
  WiFi.persistent(false);WiFi.mode(WIFI_AP);
  String mac=WiFi.softAPmacAddress();mac.replace(":","");ssid="Mochi-"+mac.substring(8);
  apOK=prefsOK && Hotspot::load(readHotspot,passphrase) && applyHotspot(passphrase);
  if(!apOK)WiFi.enableAP(false);
  webSetup();Radio::start();mode=homePage;faceStart=millis();paint();
  Serial.println("MOCHI 4");
}
void deviceLoop(){
  const uint32_t now=millis();
  if(liveAudio.expire(now))clearAudio();
  if(focusTimer.tick(now)){
    focusNotice=mode!="focus";
    focusAlert=now;
    dirty=true;
    if(assistantOnline())sendState(radioLink);
  }
  if(focusNotice && now-focusAlert>=10000UL){focusNotice=false;dirty=true;}
  PhotoStore::poll();
  handleUsb();Radio::poll(command);web.handleClient();
  if(pairing && millis()-pairStart>=15000UL){pairing=false;dirty=true;}
  if(linked && !assistantOnline()){
    linked=false;
    clearDesktopAudio();
  }
  if(audioSeen && millis()-lastAudio>=650UL)audioSeen=false;
  if(forecast && !hasWeather()){forecast=false;if(mode=="clock")dirty=true;}
  paint();delay(2);
}
