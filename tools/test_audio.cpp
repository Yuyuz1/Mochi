// Synthetic signals in memory only. No device, playback or audio file.
#include "../desktop/native/music_dsp.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <limits>
using namespace music;
using Levels = std::array<uint8_t,bandCount>;
static_assert(bandCount==16,"Firmware and desktop expect 16 bands");
constexpr double tau=6.283185307179586;

Levels read(const Meter &m){
    Levels values{};
    m.levels(values.data());
    return values;
}
int main(){
    for(int rate:{8000,44100,48000,96000,192000}){
        for(int band=0;band<bandCount;++band){
            const double hz=50*std::pow(std::min(13500.,rate*.405)/50.,double(band)/15);
            Meter m{}; m.init(rate);
            assert(read(m)==Levels{});
            for(int n=0;n<rate/3;++n){
                const double x=.045*std::sin(tau*n*hz/rate);
                m.sample(0,x); m.sample(1,-x); m.endFrame();
            }
            Levels v=read(m);
            assert(v[band]>200);
            for(int i=0;i<bandCount;++i){
                if(i!=band)assert(v[i]+30<v[band]);
                if(std::abs(i-band)>2)assert(v[i]<100);
            }
            for(int j=0;j<35;++j)m.idleBlock();
            assert(read(m)==Levels{});
            for(int j=0;j<rate/10;++j){m.sample(0,0); m.sample(1,0); m.endFrame();}
            assert(read(m)==Levels{});
        }
        printf("%d Hz: 16/16 isolated tones, opposite-phase stereo and pause/resume passed\n",rate);
    }

    Meter mix{};mix.init(48000);
    for(int n=0;n<24000;++n){
        mix.sample(0,.04*std::sin(tau*73*n/48000));
        mix.sample(1,.02*std::sin(tau*6400*n/48000));
        mix.endFrame();
    }
    Levels v=read(mix);
    assert(v[1]>160 && v[13]>160 && v[7]<25);
    for(int n=0;n<24000;++n){
        mix.sample(0,0);mix.sample(1,0);mix.endFrame();
    }
    assert(read(mix)==Levels{});
    // Invalid float samples and sub-gate noise should never trigger the display.
    for(int n=0;n<16000;++n){
        mix.sample(0,std::numeric_limits<double>::quiet_NaN());
        mix.sample(1,std::numeric_limits<double>::infinity());
        mix.sample(31,.00001*std::sin(n));mix.endFrame();
    }
    assert(read(mix)==Levels{});
    Meter hits{};hits.init(48000);
    for(int pulse=0;pulse<6;++pulse){
        int peak=0;
        for(int n=0;n<24000;++n){
            double x=n<4800?.08*std::sin(tau*106*n/48000):0;
            hits.sample(0,x);hits.endFrame();
            if(n%480==479 && n<2400)peak=std::max(peak,int(read(hits)[2]));
        }
        assert(peak>180 && read(hits)==Levels{});
    }
    puts("Simultaneous low/high tones, noise gate, six onsets and decay passed");
}
