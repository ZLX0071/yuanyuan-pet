// Extract the transparent animation cells at the desktop renderer's fixed resolution.
// clang++ -std=c++17 tools/silk/atlas.cpp -framework ImageIO -framework CoreGraphics -framework CoreFoundation -o build/atlas
#include <CoreGraphics/CoreGraphics.h>
#include <ImageIO/ImageIO.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <string>
#include <vector>
using namespace std;

CFURLRef url(const string &path) {
    return CFURLCreateFromFileSystemRepresentation(nullptr,(const UInt8*)path.data(),path.size(),false);
}
int main(int argc, char **argv) {
    if (argc!=3) return 1;
    auto rgb=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    for (string name: {"face","care","extra","transition","walk","run"}) {
        auto input=url(string(argv[1])+"/"+name+".png");
        auto source=CGImageSourceCreateWithURL(input,nullptr);
        if (!source) return 2;
        auto atlas=CGImageSourceCreateImageAtIndex(source,0,nullptr);
        int w=CGImageGetWidth(atlas), h=CGImageGetHeight(atlas);
        bool walk=name=="walk", run=name=="run", turn=name=="transition";
        int cols=walk||run?4:3;
        vector<int> xs{0,w/cols,2*w/cols,3*w/cols,w},ys{0,h/3,2*h/3,h};
        if (name=="care" || name=="extra") ys={0,410,826,h};
        if (turn) {xs={0,415,820,w};ys={0,420,796,h};}
        vector<unsigned char> pixels(w*h*4);
        auto ctx=CGBitmapContextCreate(pixels.data(),w,h,8,w*4,rgb,kCGImageAlphaPremultipliedLast);
        CGContextDrawImage(ctx,CGRectMake(0,0,w,h),atlas);
        // Atlas matte levels differ. Preserve fine hair with continuous alpha at the contour.
        int floorAlpha=turn?104:(name=="face"||name=="extra"?113:12);
        for(int i=0;i<w*h*4;i+=4) {
            auto p=pixels.data()+i;
            int a=p[3];
            if(!a) continue;
            int b=clamp((a-floorAlpha)*255/(244-floorAlpha),0,255);
            for(int j=0;j<3;j++) p[j]=min(b,(p[j]*b+a/2)/a);
            p[3]=b;
        }
        auto clean=CGBitmapContextCreateImage(ctx);
        for(int i=0;i<cols*3;i++) {
            int x=xs[i%cols],y=ys[i/cols],r=xs[i%cols+1],d=ys[i/cols+1];
            int x0=r,x1=x,y0=d,y1=y;
            for(int v=y;v<d;v++) for(int u=x;u<r;u++) if(pixels[4*(v*w+u)+3]>100) {
                x0=min(x0,u);x1=max(x1,u);y0=min(y0,v);y1=max(y1,v);
            }
            double scale=336./(y1-y0+1), anchor=(x0+x1+1)*.5, lift=0;
            if(walk){scale=1.18; anchor=x+181;lift=max(0,314-(y1-y))*scale;}
            if(run){
                const int flight[]={34,15,0,0,0,0,0,2,8,18,33,39};
                scale=1.21;anchor=x+196;lift=flight[i];
            }
            if(turn){
                const int heights[]={336,332,326,297,253,215,324,324,333};
                scale=double(heights[i])/(y1-y0+1);
            }
            if ((name=="care"||name=="extra")&&i==6) scale=284./(y1-y0+1);
            if ((name=="care"||name=="extra")&&i==7) scale=351./(y1-y0+1);
            auto cell=CGImageCreateWithImageInRect(clean,CGRectMake(x,y,r-x,d-y));
            auto frame=CGBitmapContextCreate(nullptr,484,380,8,0,rgb,kCGImageAlphaPremultipliedLast);
            CGContextSetInterpolationQuality(frame,kCGInterpolationHigh);
            CGContextDrawImage(frame,CGRectMake(242-(anchor-x)*scale,7+lift-(d-1-y1)*scale,(r-x)*scale,(d-y)*scale),cell);
            auto img=CGBitmapContextCreateImage(frame);
            auto path=url(string(argv[2])+"/"+name[0]+to_string(i)+".png");
            auto dest=CGImageDestinationCreateWithURL(path,CFSTR("public.png"),1,nullptr);
            CGImageDestinationAddImage(dest,img,nullptr);
            if(!CGImageDestinationFinalize(dest)) return 3;
            CFRelease(dest); CFRelease(path); CGImageRelease(img); CGContextRelease(frame); CGImageRelease(cell);
        }
        CGImageRelease(clean); CGContextRelease(ctx); CGImageRelease(atlas); CFRelease(source); CFRelease(input);
    }
    CGColorSpaceRelease(rgb);
}
