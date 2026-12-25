// Offline orthographic renderer. World units are source pixels, Y up, Z towards camera.
// Each strand is seeded in local object space, so curls follow their bone.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
using namespace std;
constexpr double T=6.283185307179586;
double sat(double x){return clamp(x,0.,1.);}
double smooth(double x){x=sat(x);return x*x*(3-2*x);}
double sq(double x){return x*x;}
struct V{
 double x,y,z;
 V operator+(V a)const{return{x+a.x,y+a.y,z+a.z};}
 V operator-(V a)const{return{x-a.x,y-a.y,z-a.z};}
 V operator*(double t)const{return{x*t,y*t,z*t};}
 V mul(V a)const{return{x*a.x,y*a.y,z*a.z};}
 double dot(V a)const{return x*a.x+y*a.y+z*a.z;}
 double len()const{return sqrt(dot(*this));}
 V unit()const{return *this*(1/max(len(),.0001));}
 V cross(V a)const{return{y*a.z-z*a.y,z*a.x-x*a.z,x*a.y-y*a.x};}
};
V mix(V a,V b,double t){return a+(b-a)*t;}
struct Basis{
 V x={1,0,0},y={0,1,0},z={0,0,1};
 V operator()(V p)const{return x*p.x+y*p.y+z*p.z;}
 Basis yaw(double a)const{return{x*cos(a)+z*sin(a),y,z*cos(a)-x*sin(a)};}
 Basis roll(double a)const{return{x,y*cos(a)+z*sin(a),z*cos(a)-y*sin(a)};}
 Basis pitch(double a)const{return{x*cos(a)+y*sin(a),y*cos(a)-x*sin(a),z};}
};
const V cream={251,234,203},vanilla={255,243,218},honey={249,217,173},cocoa={58,34,28},ink={32,21,21},white={255,255,255};
const int W=484,H=380,S=2,N=W*S,M=H*S;
struct Pixel{float d=-10000,r=0,g=0,b=0;};
vector<Pixel> img(N*M);
unsigned seed;
double rnd(){seed=1664525U*seed+1013904223U;return (seed>>8)/16777216.;}
void dot(int x,int y,float z,V c,int w){
 if(x<0||y<0||x>=N-w||y>=M-w)return;
 for(int j=0;j<w;j++)for(int i=0;i<w;i++){
  Pixel& p=img[(y+j)*N+x+i];
  if(z>=p.d)p={z,float(c.x),float(c.y),float(c.z)};
 }
}
V light(V n,V col,double gloss){
 double key=max(0.,n.dot({-.40,.75,.53})),rim=max(0.,n.dot({.65,.67,-.35}));
 double val=.765+.217*key+.08*n.y+.105*rim+.049*n.z;
 double spec=gloss*(.32*pow(max(0.,n.dot({-.31,.50,.808})),16)+.12*pow(max(0.,n.dot({.42,.69,.586})),20));
 return col*val+V{260,243,230}*spec+V{24,19,13}*(rim*rim);
}
void shape(V c,V r,V col,double hair=0,Basis b={},double shine=0){
 double radius=max({r.x,r.y,r.z});
 int n=int((r.x*r.y+r.x*r.z+r.y*r.z)*(hair?4.3:14))+140;
 seed=352;
 for(int i=0;i<n;i++){
  double y=(i+.5)*2/n-1,u=sqrt(1-y*y),a=i*2.399963229728653;
  V q={cos(a)*u,y,sin(a)*u};
  V norm=b(V{q.x/r.x,q.y/r.y,q.z/r.z}.unit());
  double h=rnd(),d=rnd(),l=rnd();
  if(norm.z<-.34)continue;
  V m=q.mul(r);
  V v=c+b(m);
  double wave=0;
  if(hair){
   wave=sin(m.x*.24+sin(m.y*.19)+m.z*.13)*sin(.19*m.y+.12*m.z);
   v=v+norm*(wave*min(2.,hair*.2));
  }
  V color=light(norm,col,shine);
  if(hair) color=color*(.935+.095*h+.046*wave);
  auto px=[](V p){return int((W*.5+p.x)*S);};
  auto py=[](V p){return int((H-13-p.y+.038*p.z)*S);};
  dot(px(v)-2,py(v)-2,v.z,color,hair?5:4);
  if(!hair)continue;
  V curl=b({sin(m.y*.17+m.z*.15+m.x*.05)*.50+.25*(h-.5),-.66+.2*d,cos(m.x*.17+m.y*.15)*.5});
  double length=hair*(.68+.39*l);
  V tip=v+(norm*.79+curl)*length;
  int steps=int(max(abs(tip.x-v.x),abs(tip.y-v.y))*S)+1;
  for(int j=1;j<=steps;j++){
   double f=double(j)/steps;
   V pt=mix(v,tip,f)+b.x*(f*(1-f)*hair*(d-.5)*.78);
   dot(px(pt),py(pt),pt.z,color*(.96+.076*f),j>steps*.7?1:2);
  }
 }
}
void bone(V a,V b,double radius,V col,double fur=5){
 V dir=(b-a).unit(),z={0,0,1}; if(abs(dir.z)>.93)z={1,0,0};
 V x=dir.cross(z).unit();
 shape((a+b)*.5,{radius,(a-b).len()*.5+radius*.77,radius},col,fur,{x,dir,x.cross(dir)});
}
void save(){
 // Depth-based contact occlusion, then premultiplied supersample resolve.
 for(int y=0;y<H;y++)for(int x=0;x<W;x++){
  V rgb={};int count=0;
  for(int iy=0;iy<S;iy++)for(int ix=0;ix<S;ix++){
   int a=x*S+ix,b=y*S+iy; Pixel p=img[b*N+a]; if(p.d<-9999)continue;
   double occ=0;
   for(int rad:{8,24,50}){
    for(int k=0;k<8;k++){
     double f=k*T/8+rad;
     int i=a+int(rad*cos(f)),j=b+int(rad*sin(f));
     if(i<0||i>=N||j<0||j>=M)continue;
     double gap=img[j*N+i].d-p.d;
     occ+=sat((gap-2)*S/rad)*sat(1.24-gap/230.);
    }
   }
   double s=1-.023*occ;
   rgb=rgb+V{p.r*s,p.g*s,p.b*s};
   count++;
  }
  auto quant=[&](double v){return (unsigned char)clamp(v/max(1,count)+.5,0.,255.);};
  unsigned char pixel[]={quant(rgb.x),quant(rgb.y),quant(rgb.z),(unsigned char)round(count*255./(S*S))};
  fwrite(pixel,1,4,stdout);
 }
}
void dog(string action,double t){
 double phase=t*T;
 bool walk=action=="walk",run=action=="run",move=walk||run,turn=action=="rise",
      asleep=action=="sleep",pat=action=="pet",shake=action=="shake",bow=action=="bow",
      carry=action=="play",eat=action=="eat",drag=action=="drag",bath=action=="bath",
      dozy=action=="dozy",hungry=action=="hungry";
 bool fetch=action=="catch";
 double bite=fetch?smooth(t/.32):0;
 double sit=fetch?smooth((t-.32)/.68):0;
 if(fetch&&t>=.32)carry=true;
 bool settle=action=="settle",pivot=action=="pivot";
 double down=asleep?1:settle?smooth(t):0;
 double standing=(move||pivot)?1:turn?smooth(t):bow?1:0;
 if(fetch)standing=1-sit;
 double sway=sin(phase),bob=cos(phase*2);
 double yaw=(1-standing)*1.57+standing*.253;
 if(bow)yaw=.87;
 yaw+=(.93-yaw)*down;
 if(pivot)yaw=.253+1.317*smooth(t);
 Basis body=Basis{}.yaw(yaw);
 double hop=run?max(0.,-cos((t-.2)*T*2))*12:0;
 double lift=drag?19:0;
 double dy=move?3*bob+hop:2*sway;
 double nod=pat?10*sway:eat?18*sway:0;
 V base={-65*down-5*standing,0,0};
 V rump={-71,71+standing*49+dy,0}, chest={62,127+dy,0};
 rump.y+=(80+dy-rump.y)*down;
 chest.y+=(85+dy-chest.y)*down;
 if(move) {chest.y+=8; rump.y+=8;}
 if(bow)chest.y=85+dy;
 if(fetch)chest.y-=43*bite*(1-sit);
 if(drag)rump.y=118;
 auto pos=[&](V v){return base+body(v)+V{0,lift,0};};
 double wag=move?sin(phase):sin(phase*2);
 V prev=rump;
 for(int j=1;j<=10;j++){
  double f=j/10.;
  V end=rump+V{-98*sin(f*2.4),24*f+90*f*f*(3-2*f),wag*39*f+15*f};
  end.y+=wag*10*f;
  if(!drag)end.z+=(1-standing)*118*f;
  end=mix(end,rump+V{-79*f,-21*f,19*f},down);
  bone(pos(prev),pos(end),11+14*sin(f*2.95),cream,9);
  prev=end;
 }
 bone(pos(rump),pos(chest),61,cream,9);
 shape(pos(rump),{63,62,55},cream,7,body);
 shape(pos(chest),{65,70,59},vanilla,10,body);
 for(double side:{-1.,1.})for(int front:{0,1}){
  V root=(front?chest:rump)+V{0,0,side*(front?36.:39.)};
  double offset=front?0:(run?.50:.77);
  double u=fmod(t+offset+(side<0?.5:0),1.);
  double contact=run?.38:.62, stride=run?266:172;
  double travel=stride*(contact*.5-u);
  double swing=sat((u-contact)/(1-contact));
  if(u>contact)travel+=stride*smooth(swing);
  double raised=sq(sin(T*.5*swing))*(run?49:32);
  V paw={(front?75.:-67.)+travel,22+raised,side*39};
  V rest=front?V{91,22,side*32}:V{10,22,side*64};
  if(!move)paw=mix(rest,{front?75.:-67.,22,side*39},standing);
  if(turn) {
   double start=fmod(offset+(side<0?.5:0),1.);
   double u0=sat((start-.62)/.38);
   paw=mix(paw,V{(front?75.:-67.)+172*(.31-start+smooth(u0)),22+32*sq(sin(T*.5*u0)),side*39},smooth((t-.53)/.47));
  }
  if(shake&&front&&side>0)paw={156,114+17*sway,side*57};
  paw=mix(paw,front?V{144,24,side*31}:V{-48.,22,side*51},down);
  if(bow)paw=front?V{153,23,side*31}:V{-97.,22,side*51};
  if(drag)paw={front?99.:-83.,18+side*sway*9,side*41};
  V mid=mix(root,paw,.49);
  if(front){
   mid.x-=13+raised*.47;
   if((shake&&side>0)||bow)mid.y-=19;
   mid.y-=down*5;
   bone(pos(root),pos(mid),25,cream,6);
   bone(pos(mid),pos(paw),21,vanilla,5);
  }else{
   mid.x+=25+raised*.4;
   V hock=mix(mid,paw,.59)+V{-26,1,0};
   bone(pos(root),pos(mid),32,cream,7);
   bone(pos(mid),pos(hock),21,cream,5);
   bone(pos(hock),pos(paw),17,cream,4);
  }
  shape(pos(paw+V{6,0,0}),{28,21,22},vanilla,3,body);
 }
 V head=chest+V{28,101+nod,0};
 head=mix(head,{100,120+dy,0},down);
 if(fetch)head.y-=50*bite*(1-sit);
 if(bow)head.y-=34;
 if(eat)head.y-=34;
 if(dozy)head.y-=17;
 if(move)head.y+=2*sin(phase*2-.4);
 if(down<.94)bone(pos(chest),pos(head),56,vanilla,8);
 double tilt=pat?.26*sway:hungry?.20:shake?-.11:.065*sin(phase);
 double hyaw=move?.36+.04*sway:turn?1.57-1.21*smooth(t):asleep?1.38:1.57+.055*sway;
 if(pivot)hyaw=.36+1.21*smooth(t);
 double pitch=move?-.05+.037*bob:asleep?-.17:dozy?-.30+.09*sway:eat?-.38+.22*sway:pat?.12+.075*sway:.04;
 if(fetch){
  hyaw=.36+sit*1.21;
  pitch=-.65*bite*(1-sit)+.04*sit;
 }
 if(settle){pitch+=(-.17-pitch)*down;hyaw+=(1.38-hyaw)*down;}
 if(action=="look"){
  hyaw=1.57-.62*t;
  tilt=-.20*t;
  pitch=.04+.14*t;
 }
 Basis face=Basis{}.yaw(hyaw).pitch(pitch).roll(tilt);
 auto at=[&](V v){return pos(head)+face(v);};
 shape(at({0,0,0}),{91,91,97},vanilla,10,face);
 shape(at({8,65,0}),{64,34,70},vanilla,9,face);
 double blink=asleep||pat?1:dozy?.8+.2*sway:!move?smooth(1-abs(t-.72)/.050):0;
 if(action=="look")blink=0;
 if(settle)blink=smooth((down-.6)/.4);
 for(double side:{-1.,1.}){
  double flap=move?sin(phase*2-.9):sway*.35;
  V ear={-26,-10+flap*6,side*85};
  V tip=ear+V{run?-66.:-13.+flap*7,-44.+(run?22:0),side*(14+flap*6)};
  V earRoot=ear+V{9,50,-side*14};
  bone(at(earRoot),at(tip),37,honey,11);
  shape(at(tip),{43,42,34},honey,10,face);
  for(int j=-3;j<=3;j++){
   V prev;
   for(int k=0;k<9;k++){
    double u=k/8.;
    V point=mix(earRoot,tip,u);
    double off=j*(8.6+u*2)+5*sin(u*9+j*.7+flap*.4);
    point.x+=off;
    point.z+=side*(34-j*j*2.1+3*sin(u*10+j*.4));
    point.y-=u*(18-1.5*j*j);
    if(k)bone(at(prev),at(point),8+4*u,honey,5.5);
    prev=point;
   }
  }
  if(side<0&&hyaw<.55)continue;
  V eye={81,9,side*45};
  double open=max(.022,1-blink);
  if(open<.22){
   for(int i=-9;i<=9;i++){
    double f=i/9.;
    shape(at(eye+V{14-9*f*side,-2+5*f*f,17*f}),{3,2.6,3},cocoa,0,face);
   }
  }else{
   auto oval=[&](V delta,V r,V color,double spec){r.y*=open;shape(at(eye+delta),r,color,0,face,spec);};
   oval({0,0,0},{19,25,21},cocoa,.25);
   oval({2,0,0},{18,22,19},{103,61,37},.1);
   oval({6,3,0},{16,19,17},ink,.65);
   oval({19,10,side*3+4},{4.7,4.7,4.7},white,0);
   oval({19,1,side*6-3},{2,2,2},white,0);
  }
 }
 if(down<.56&&!dozy){
  shape(at({97,-41,0}),{17,19,27},cocoa,0,face);
  if(!carry){
   shape(at({108,-55+3*sway,0}),{10,17,12},{255,155,158},0,face,.29);
   shape(at({117,-52+3*sway,0}),{.45,5,.45},{218,119,123},0,face);
  }
 }
 for(double s:{-1.,1.})
  shape(at({89,-24,18*s}),{34,27,36},vanilla,4,face);
 shape(at({122,-10,0}),{13,13,19},{71,43,35},0,face,.76);
 for(double s:{-1.,1.})shape(at({132,-12,8*s}),{4,4,5},ink,0,face);
 if(bath){
  for(int j=0;j<8;j++){
   double f=fmod(t+j*.361,1.);
   double r=(7+4*sin(j*17))*sin(T*.5*f);
   if(r>1) {
    V v={(j%2?1.:-1.)*(164+17*sin(j*3+phase)),50+249*f,55};
    shape(v,{r,r,r},{178,227,245},0,{},1.3);
    shape(v+V{-r*.35,r*.44,r*.84},{2,2,2},white);
   }
  }
  for(int j=0;j<22;j++){
   double a=j*2.4;
   double f=sin(j*2.28+phase);
   double radius=11+5*sin(j*1.745);
   V v=at({12+32*sin(a),92+10*cos(a)+radius*.44,58*cos(a*1.5)});
   shape(v,{radius,radius,radius},{229,248,255},0,{},.95);
  }
 }
 if(eat){
  V bowl={0,32,206};
  shape(bowl,{88,31,49},{104,180,153},0,{},.35);
  shape(bowl+V{0,17,0},{85,13,49},{151,210,173},0,{},.2);
  for(int j=-5;j<=5;j++)shape(bowl+V{12.*j,26.+4*sin(j*18.),0},{9,8,9},{184,118,62});
 }
 if(carry||fetch){
  V center=at({127,-60,0});
  if(fetch)center=mix({167,38,0}, center,sit);

  shape(center,{37,37,37},{242,99,48},0,face,.35);
  for(int k=0;k<115;k++){
   double a=T*k/115;
   for(V r:{V{37*cos(a),37*sin(a),0},V{37*cos(a),0,37*sin(a)}})shape(center+face(r),{1.7,1.7,1.7},{112,42,29});
  }
 }
}
int main(int argc,char**argv){
 if(argc!=3)return 1;
 dog(argv[1],atof(argv[2]));
 save();
}
