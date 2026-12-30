// Windows shared-mode output loopback. The C interface never exposes PCM.
#define NOMINMAX
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <mmreg.h>
#include <cstdint>
#include <cstring>
#include <new>
#include "music_dsp.h"

namespace {
struct Output {
    IMMDeviceEnumerator *enumerator=nullptr;
    IMMDevice *endpoint=nullptr;
    IAudioClient *client=nullptr;
    IAudioCaptureClient *capture=nullptr;
    LPWSTR id=nullptr;
    WAVEFORMATEX *format=nullptr;
    music::Meter meter;
    bool com=false, floating=false, started=false;
    unsigned stride=0;
    ULONGLONG checked=0, lastPacket=0, faded=0;
    ~Output(){
        if(started)client->Stop();
        if(capture)capture->Release();
        if(client)client->Release();
        if(endpoint)endpoint->Release();
        if(enumerator)enumerator->Release();
        CoTaskMemFree(format); CoTaskMemFree(id);
        if(com)CoUninitialize();
    }
    bool open(){
        com=SUCCEEDED(CoInitializeEx(nullptr,COINIT_MULTITHREADED));
        if(!com || FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator),nullptr,CLSCTX_ALL,
                __uuidof(IMMDeviceEnumerator),reinterpret_cast<void**>(&enumerator))))return false;
        if(FAILED(enumerator->GetDefaultAudioEndpoint(eRender,eMultimedia,&endpoint)) ||
           FAILED(endpoint->GetId(&id)) || FAILED(endpoint->Activate(__uuidof(IAudioClient),
                CLSCTX_ALL,nullptr,reinterpret_cast<void**>(&client))) ||
           FAILED(client->GetMixFormat(&format)))return false;
        DWORD kind=format->wFormatTag;
        if(kind==WAVE_FORMAT_EXTENSIBLE && format->cbSize>=sizeof(WAVEFORMATEXTENSIBLE)-sizeof(WAVEFORMATEX))
            kind=reinterpret_cast<WAVEFORMATEXTENSIBLE*>(format)->SubFormat.Data1;
        floating=kind==WAVE_FORMAT_IEEE_FLOAT;
        stride=format->wBitsPerSample/8;
        if(!format->nChannels || format->nChannels>32 || format->nSamplesPerSec<8000 ||
           format->nBlockAlign!=stride*format->nChannels ||
           !(floating ? stride==4 : kind==WAVE_FORMAT_PCM && stride>=2 && stride<=4))return false;
        meter.init(format->nSamplesPerSec);
        // 120 ms capacity for scheduler jitter. Poll all available packets, without waiting for a full buffer.
        if(FAILED(client->Initialize(AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_LOOPBACK,
                    1200000,0,format,nullptr)) ||
           FAILED(client->GetService(__uuidof(IAudioCaptureClient),reinterpret_cast<void**>(&capture))) ||
           FAILED(client->Start()))return false;
        checked=lastPacket=faded=GetTickCount64();
        return started=true;
    }
    bool unchanged(){
        IMMDevice *now=nullptr; LPWSTR name=nullptr;
        if(FAILED(enumerator->GetDefaultAudioEndpoint(eRender,eMultimedia,&now)))return false;
        bool same=SUCCEEDED(now->GetId(&name)) && wcscmp(id,name)==0;
        CoTaskMemFree(name); now->Release();
        return same;
    }
    double value(const BYTE *p) const {
        if(floating){float v;std::memcpy(&v,p,4);return v;}
        int32_t v=0;
        std::memcpy(reinterpret_cast<BYTE*>(&v)+4-stride,p,stride);
        return v/2147483648.0;
    }
    int poll(uint8_t *out){
        const auto now=GetTickCount64();
        if(now-checked>1000){checked=now;if(!unchanged())return 0;}
        for(int packet=0;packet<32;packet++){
            UINT32 frames=0;
            if(FAILED(capture->GetNextPacketSize(&frames)))return 0;
            if(!frames)break;
            BYTE *data=nullptr;DWORD flags=0;
            HRESULT hr=capture->GetBuffer(&data,&frames,&flags,nullptr,nullptr);
            if(hr==AUDCLNT_S_BUFFER_EMPTY)break;
            if(FAILED(hr))return 0;
            const bool silent=!data || (flags&AUDCLNT_BUFFERFLAGS_SILENT);
            for(UINT32 n=0;n<frames;n++){
                for(unsigned ch=0;ch<format->nChannels;++ch){
                    meter.sample(ch,silent ? 0.0 : value(data+n*format->nBlockAlign+ch*stride));
                }
                meter.endFrame();
            }
            if(FAILED(capture->ReleaseBuffer(frames)))return 0;
            lastPacket=faded=now;
        }
        // WASAPI can stop delivering packets when the last player pauses.
        if(now-lastPacket>35){
            int ticks=int(std::min<ULONGLONG>(40,(now-faded)/10));
            for(int i=0;i<ticks;i++)meter.idleBlock();
            faded=(now-faded>400)?now:faded+ticks*10;
        }
        meter.levels(out);
        return 1;
    }
};
}
extern "C" {
__declspec(dllexport) void *music_open(){
    Output *s=new(std::nothrow) Output;
    if(s && s->open())return s;
    delete s;
    return nullptr;
}
__declspec(dllexport) int music_read_bands(void *s,uint8_t *levels,unsigned count){
    if(!s || !levels || count!=music::bandCount)return 0;
    return static_cast<Output*>(s)->poll(levels);
}
__declspec(dllexport) void music_close(void *s){delete static_cast<Output*>(s);}
}
