#pragma once
// ST7789 on the ESP32-C3 SuperMini, with PWM backlight on GPIO 3.
static constexpr int PIN_SCK=8, PIN_MOSI=10, PIN_CS=4, PIN_DC=1, PIN_RST=2, PIN_BL=3;
Adafruit_ST7789 panel(PIN_CS,PIN_DC,PIN_RST);
WebServer web(80);
Preferences prefs;
GFXcanvas8 frame(240,240);
uint16_t band[240*6], palette[256];
#include "clock_face.h"
#include "robot_face.h"
#include "music_face.h"
#include "live_audio.h"
#include "focus_timer.h"
#include "focus_face.h"
#include "photo_store.h"
#include "hotspot.h"

String mode="clock", homePage="clock", ssid;
Hotspot::Key passphrase={};
uint8_t brightness=78;
bool timeValid=false, linked=false, radioLink=false, forecast=false, dirty=true, apOK=false, pairing=false;
int offsetM=0, temp10=0, weatherCode=0;
uint8_t mood=0;
uint32_t faceStart=0,lastFaceFrame=0,faceFrames=0;
uint32_t lastSync=0, lastWeather=0, pairStart=0;
// The passkey is local to the panel. Never include it in deviceState().
uint32_t blePasskey=0;
bool blePrompt=false;
FocusTimer focusTimer;
bool focusNotice=false;
uint32_t focusAlert=0;

// A timer session and the live spectrum can only be selected manually.
bool validHome(const String &v){return v=="clock" || v=="face" || v=="photo";}
bool validMode(const String &v){return validHome(v) || v=="focus" || v=="music";}
bool assistantOnline(){return linked && millis()-lastSync<8500UL;}
bool hasWeather(){return forecast && millis()-lastWeather<3600000UL;}
bool showingPair(){return pairing || (mode=="clock" && !timeValid && !focusNotice);}
static_assert(LiveAudio::bands==MusicFace::count,"Live spectrum width must match the display");
LiveAudio liveAudio;
uint8_t audioLevels[MusicFace::count]={};
bool audioSeen=false, audioPending=false, musicMoving=false;
uint32_t lastAudio=0, lastSound=0, lastMusicFrame=0, musicFrames=0;
bool audioOnline(){return mode=="music" && audioSeen && millis()-lastAudio<650UL && (liveAudio.active() || assistantOnline());}
bool playing(){return audioOnline() && musicMoving && millis()-lastSound<450UL;}
void clearAudio(){
  audioSeen=audioPending=musicMoving=false;
  memset(audioLevels,0,sizeof audioLevels);
  resetMusicFace();
  dirty=true;
}
void clearDesktopAudio(){
  if(mode=="music" && !liveAudio.active())clearAudio();
}
void audioSample(const uint8_t *levels){
  if(mode!="music" || (!liveAudio.active() && !assistantOnline()))return;
  lastAudio=millis();
  audioSeen=true;
  // Keep the strongest transient in each band between screen refreshes.
  bool active=false;
  for(int i=0;i<MusicFace::count;++i){
    if(!audioPending || levels[i]>audioLevels[i])audioLevels[i]=levels[i];
    if(levels[i])active=true;
  }
  audioPending=true;
  if(active){lastSound=lastAudio;musicMoving=true;}
}
void setPage(const String &v){
  if(!validMode(v))return;
  if(v!="music")liveAudio.reset();
  if(mode!=v){clearAudio();if(v=="face")faceStart=millis();}
  mode=v;
  focusNotice=false;
  pairing=false;
  dirty=true;
}
void setMood(uint8_t next){
  if(next>5)return;
  if(mood!=next){
    mood=next;
    prefs.putUChar("mood",mood);
    faceStart=millis();
  }
  setPage("face");
}
void setHome(const String &v){
  if(!validHome(v) || homePage==v)return;
  homePage=v;
  prefs.putString("home",v);
}
void refreshLamp(){
  const int level=blePrompt && brightness<30 ? 30 : brightness;
  int pwm=(level*255+50)/100;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(PIN_BL,pwm);
#else
  ledcWrite(0,pwm);
#endif
}
void setLamp(int n){
  brightness=constrain(n,0,100);
  refreshLamp();
  // A temporary screen-off must never turn a reboot into a black screen.
  if(brightness && prefs.getUChar("light",78)!=brightness)prefs.putUChar("light",brightness);
}
void showBlePrompt(bool visible,uint32_t code=0){
  if(visible==blePrompt && blePasskey==code)return;
  blePrompt=visible;blePasskey=code;
  refreshLamp();
  dirty=true;
}
void setClock(long epoch,int tz){
  if(epoch<1609459200L || tz< -720 || tz>840)return;
  if(!timeValid || tz!=offsetM)dirty=true;
  offsetM=tz;
  timeValid=true;
  if(labs((long)time(nullptr)-epoch)>1){
    struct timeval tv={epoch,0};
    settimeofday(&tv,nullptr);
    dirty=true;
  }
}
void pushPalette(){
  const uint8_t *src=frame.getBuffer();
  for(int y=0;y<240;y+=6){
    for(int i=0;i<1440;i++)band[i]=palette[*src++];
    panel.drawRGBBitmap(0,y,band,240,6);
  }
}
void printAt(int x,int y,const String &s,int size,int color){
  frame.setTextSize(size);frame.setTextColor(color);frame.setCursor(x,y);frame.print(s);
}
// Pairing is a temporary overlay. The password is never sent to the desktop or web UI.
void drawPair(){
  enum {BG, WHITE, MUTED, MINT};
  palette[BG]=Lake::rgb(15,20,29);palette[WHITE]=Lake::rgb(244,247,252);
  palette[MUTED]=Lake::rgb(158,173,195);palette[MINT]=Lake::rgb(117,224,200);
  frame.fillScreen(BG);
  printAt(18,16,"Mochi Wi-Fi",2,WHITE);
  frame.drawFastHLine(18,44,204,MUTED);
  if(!apOK){printAt(18,90,"Wi-Fi error",2,WHITE);printAt(18,126,"Restart device",2,MUTED);return;}
  const size_t count=strlen(passphrase);
  const bool compact=count>32;
  printAt(18,compact?51:59,"01  JOIN NETWORK",1,MUTED);
  printAt(18,compact?64:76,ssid,2,MINT);
  printAt(18,compact?87:105,"02  PASSWORD",1,MUTED);
  frame.setTextSize(2);frame.setTextColor(WHITE);
  for(size_t i=0;i<count;++i){
    if(i%16==0)frame.setCursor(18,(compact?100:121)+19*(i/16));
    frame.write((uint8_t)passphrase[i]);
  }
  printAt(18,compact?183:171,"03  OPEN IN BROWSER",1,MUTED);
  printAt(18,compact?199:189,"192.168.4.1",3,MINT);
}
void drawBlePrompt(){
  enum {BG, WHITE, MUTED, MINT, CARD};
  palette[BG]=Lake::rgb(15,20,29);palette[WHITE]=Lake::rgb(244,247,252);
  palette[MUTED]=Lake::rgb(158,173,195);palette[MINT]=Lake::rgb(117,224,200);
  palette[CARD]=Lake::rgb(30,39,53);
  frame.fillScreen(BG);
  printAt(18,16,"Mochi",2,WHITE);
  printAt(166,21,"BLUETOOTH",1,MINT);
  frame.drawFastHLine(18,44,204,MUTED);
  printAt(18,66,"PAIRING CODE",1,MUTED);
  frame.fillRoundRect(12,86,216,70,12,CARD);
  char digits[7];
  snprintf(digits,sizeof digits,"%06lu",(unsigned long)blePasskey);
  printAt(33,104,digits,5,MINT);
  printAt(18,178,"Enter on your",2,WHITE);
  printAt(18,202,"phone or computer",2,WHITE);
}
void paint(){
  if(blePrompt){
    if(dirty){dirty=false;drawBlePrompt();pushPalette();}
    return;
  }
  static time_t lastMinute=-1;
  static uint32_t lastSeconds=0;
  const time_t local=time(nullptr)+(time_t)offsetM*60;
  const bool pair=showingPair();
  const uint32_t ms=millis();
  const bool music=mode=="music";
  const bool timer=mode=="focus" || focusNotice;
  if(!dirty){
    if(pair)return;
    if(timer){if(lastSeconds==focusTimer.seconds())return;}
    else if(mode=="photo")return;
    else if(mode=="face"){if(ms-lastFaceFrame<47)return;}
    else if(music){
      if(!musicMoving || ms-lastMusicFrame<40)return;
    }else if(local/60==lastMinute)return;
  }
  dirty=false;
  if(pair)drawPair();
  else if(timer){
    lastSeconds=focusTimer.seconds();
    drawFocusFace(focusTimer);
  }
  else if(mode=="photo"){
    if(PhotoStore::draw())return;
    drawPhotoEmpty();
  }
  else if(mode=="face"){
    drawRobotFace(ms-faceStart,mood);
    lastFaceFrame=ms;++faceFrames;
  }
  else if(music){
    if(!audioOnline() || ms-lastAudio>170)memset(audioLevels,0,sizeof audioLevels);
    drawMusicFace(ms,audioLevels);
    audioPending=false;
    lastMusicFrame=ms;
    ++musicFrames;
    if(musicMoving && ms-lastSound>1800UL)musicMoving=false;
  }
  else {
    lastMinute=local/60;
    struct tm now;
    gmtime_r(&local,&now);
    drawClockFace(now.tm_year+1900,now.tm_mon+1,now.tm_mday,now.tm_wday,
                  now.tm_hour,now.tm_min,0,hasWeather(),temp10,weatherCode);
  }
  pushPalette();
}
