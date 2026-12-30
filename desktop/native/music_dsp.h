#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

// One independent band-pass pair per bar and per channel. Only accumulated
// power is mixed, so even opposite-phase stereo drives the display correctly.
namespace music {
constexpr int bandCount = 16;

struct Band {
    double b0, a1, a2, gain;
};
struct Filter {
    double z1=0, z2=0;
    double run(const Band &f, double x) {
        // Constant peak-gain band-pass: b1 = 0, b2 = -b0.
        const double bx=x*f.b0, y=bx+z1;
        z1=z2-y*f.a1;
        z2=-bx-y*f.a2;
        return y;
    }
};
class Meter {
    struct Pair { Filter first, second; };
    struct Channel { Pair filters[bandCount]; int tail=0; };
    Channel channels[32]{};
    Band bands[bandCount]{};
    double power[bandCount]{}, envelope[bandCount]{};
    double reference=0.009;
    int count=0, block=480, quiet=0;

    void update(){
        double rms[bandCount], peak=0;
        for(int i=0;i<bandCount;++i){
            rms[i]=std::max(0.,std::sqrt(power[i]/block)-0.00009)*bands[i].gain;
            peak=std::max(peak,rms[i]);
            power[i]=0;
        }
        count=0;
        // A shared, slowly decaying reference preserves differences between
        // bands without requiring a sensitivity knob for every volume change.
        reference=std::max({0.0016,reference*0.995,peak});
        quiet=peak>0 ? 0 : std::min(quiet+1,24);
        for(int i=0;i<bandCount;++i){
            const double level=std::pow(std::max(0.,rms[i]/reference-0.003),0.57);
            envelope[i]+=(level>envelope[i]?0.76:0.19)*(level-envelope[i]);
            if(quiet>=24 || envelope[i]<0.001)envelope[i]=0;
        }
    }
public:
    void init(int rate){
        block=std::max(1,rate/100);
        const double step=std::log(std::min(13500.,rate*0.405)/50.)/(bandCount-1);
        for(int i=0;i<bandCount;++i){
            // Logarithmic centers. Compensate for bandwidth compression near
            // Nyquist and overlap the two cascaded sections at neighboring edges.
            const double w=6.283185307179586*50.*std::exp(step*i)/rate;
            const double s=std::sin(w), a=s*std::sinh(0.69*step*w/s);
            const double position=double(i)/(bandCount-1);
            bands[i]={a/(1+a), -2*std::cos(w)/(1+a), (1-a)/(1+a),
                      1.+1.65*position*position};
        }
    }
    void sample(int ch,double x){
        Channel &c=channels[ch];
        x=std::isfinite(x)?std::clamp(x,-1.,1.):0.;
        if(x!=0)c.tail=block*20;
        else if(!c.tail)return;
        else if(--c.tail==0){c=Channel{};return;}
        for(int i=0;i<bandCount;++i){
            const Band &f=bands[i];
            Pair &p=c.filters[i];
            const double v=p.second.run(f,p.first.run(f,x));
            power[i]+=v*v;
        }
    }
    void endFrame(){if(++count>=block)update();}
    void idleBlock(){
        // WASAPI can stop returning packets during a pause. Drop the residual
        // filter history so old notes cannot reappear on the next playback.
        for(auto &c:channels)if(c.tail)c=Channel{};
        update();
    }
    void levels(uint8_t *out) const {
        for(int i=0;i<bandCount;++i)out[i]=uint8_t(std::round(envelope[i]*255));
    }
};
} // namespace music
