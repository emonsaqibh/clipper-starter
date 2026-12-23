uvec4 rs;
float rnd(){rs=rs*1664525u+1013904223u;rs.x+=rs.y*rs.w;rs.y+=rs.z*rs.x;rs.z+=rs.x*rs.y;rs.w+=rs.y*rs.z;rs^=rs>>16u;rs.x+=rs.y*rs.w;return float(rs.x>>8u)/16777216.;}
float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float h31(vec3 p){p=fract(p*.1031);p+=dot(p,p.zyx+31.32);return fract((p.x+p.y)*p.z);}
float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
 return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x),mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y),mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x),mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm(vec3 p){return vn(p)*.55+vn(p*2.1+7.)*.28+vn(p*4.3+3.)*.17;}
mat2 R(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
float box(vec3 p,vec3 b,float r){vec3 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-r;}
float cap(vec3 p,vec3 a,vec3 b,float r1,float r2){vec3 pa=p-a,ba=b-a;float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.);return length(pa-ba*h)-mix(r1,r2,h);}
float ell(vec3 p,vec3 r){float k=length(p/r),m=length(p/(r*r));return k*(k-1.)/max(m,1e-4);}
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
float cyl(vec3 p,float r,float h,float e){vec2 d=vec2(length(p.xz)-r,abs(p.y)-h)+e;return min(max(d.x,d.y),0.)+length(max(d,0.))-e;}
float cone(vec3 p,float h,float r1,float r2,float w){float k=clamp((p.y+h)/(2.*h),0.,1.);float d=abs(length(p.xz)-mix(r1,r2,k))-w;return max(d*.92,abs(p.y)-h);}
vec2 U(vec2 a,vec2 b){return a.x<b.x?a:b;}


// a faceless person. The origin is the hip; hands, knees and feet are given in that space.
// for shadows and bounced light: a body of a few simple forms, a little thinner than the real one
bool lite=false;
vec2 body(vec3 q,int i){vec3 u=q;u.yz=R(fr[i].y)*u.yz;vec3 w=u;w.x/=1.24;float d=cap(w,vec3(0,.02,.004),vec3(0,.40,-.005),.132,.118);for(int k=0;k<2;k++){vec3 e=fa[i*4+k*2],h=fa[i*4+k*2+1];d=min(d,min(cap(u,vec3(k==0?-.185:.185,.435,0),e,.050,.040),cap(u,e,h+normalize(h-e)*.05,.040,.030)));}vec2 r=vec2(d*.9,10.+float(i));r=U(r,vec2(min(length(u-vec3(0,.74,.0))-.105,cap(u,vec3(0,.5,0),vec3(0,.64,0),.04,.05)),80.+float(i)));
 for(int k=0;k<2;k++){vec3 a=fl[i*4+k*2],b=fl[i*4+k*2+1];r=U(r,vec2(min(cap(q,vec3(k==0?-.08:.08,.05,0),a,.075,.055),cap(q,a,b,.055,.04)),20.+float(i)));}
 if(SKIRT[i]>.5)r=U(r,vec2(min(cap(q,vec3(0,-.02,0),.5*(fl[i*4]+fl[i*4+2]),.14,.14),cap(q,.5*(fl[i*4]+fl[i*4+2]),.5*(fl[i*4+1]+fl[i*4+3]),.13,.11)),20.+float(i)));return r;}
vec2 person(vec3 p,int i){
 float s=fp[i].w;if(s<=0.)return vec2(1e3,0);vec3 q=(p-fp[i].xyz)/s;q.xz=R(-fr[i].x)*q.xz;
 float lo=fh[i].w,b=box(q-vec3(0,.5*(1.0+lo),.12),vec3(.50,.5*(1.0-lo)+.04,.56),.12);if(b>.10)return vec2(b*s,0.);if(lite){vec2 y=body(q,i);return vec2(y.x*s,y.y);}
 int st=STYLE[i];float fi=float(i);
 vec3 u=q;u.yz=R(fr[i].y)*u.yz;u.xy=R(fr[i].z)*u.xy;vec3 c=u;c.x/=1.24;
 float d=cap(c,vec3(0,-.02,.006),vec3(0,.40,-.005),.146,.130);
 d=smin(d,cap(u,vec3(-.145,.445,-.005),vec3(.145,.445,-.005),.062,.062),.10);
 for(int k=0;k<2;k++){float sg=k==0?-1.:1.;vec3 sh=vec3(sg*.185,.435,0),e=fa[i*4+k*2],h=fa[i*4+k*2+1];d=smin(d,smin(cap(u,sh,e,.056,.046),cap(u,e,h,.046,.036),.03),.045);}
 if(d<.03)d+=(vn(u*vec3(13,8,13)+fi*9.)-.5)*.012;
 d=min(d,min(length(vec2(length(u.xz-vec2(0,.004))-.062,u.y-.508))-.016,length(vec2(length(u.xz/vec2(1.24,1.))-.146,u.y+.052))-.009));d=max(d,-(u.y+.062));
 vec2 r=vec2(d,10.+fi);
 for(int k=0;k<2;k++){vec3 e=fa[i*4+k*2],h=fa[i*4+k*2+1],w=normalize(h-e);vec3 v=u-h-w*.045;float sg=k==0?1.:-1.;float hd=length(v)-.12;
  if(hd<.03){vec3 sd=normalize(cross(w,vec3(0,1,0))+vec3(1e-4)),up_=cross(sd,w);sd*=sg*sign(sd.x);vec3 z=vec3(dot(v,sd),dot(v,up_),dot(v,w));
   hd=ell(z-vec3(0,0,-.012),vec3(.038,.019,.044));for(int f=0;f<4;f++){float g=float(f)-1.5;vec3 a0=vec3(-g*.0175,0,.018),a1=a0+vec3(-g*.004,-.006,.030),a2=a1+vec3(-g*.001,-.016,.022-.003*abs(g));hd=smin(hd,min(cap(z,a0,a1,.0095,.0088),cap(z,a1,a2,.0088,.0072)),.010);}
   hd=smin(hd,min(cap(z,vec3(.026,0,-.024),vec3(.050,-.004,.006),.012,.010),cap(z,vec3(.050,-.004,.006),vec3(.054,-.010,.030),.010,.008)),.012);hd=smin(hd,cap(u,h-w*.03,h+w*.02,.026,.026),.02);}
  r=U(r,vec2(hd,80.+fi));}
 // neck and head
 float nk=cap(u,vec3(0,.46,0),vec3(0,.61,.012),.053,.047);
 vec3 h=u-vec3(0,.60,.012);h.xz=R(-fh[i].x)*h.xz;h.yz=R(fh[i].y)*h.yz;h.xy=R(fh[i].z)*h.xy;h-=vec3(0,.125,.012);
 float hb=length(h)-.25;if(hb>.05)r=U(r,vec2(min(hb,nk),80.+fi));else{
 float hd=ell(h-vec3(0,.018,-.012),vec3(.098,.124,.118));
 hd=smin(hd,ell(h-vec3(0,-.052,.022),vec3(.068,.082,.080)),.07);
 hd=smin(hd,ell(h-vec3(0,-.012,.106),vec3(.012,.028,.015)),.04);          // only a hint of a nose
 float sock=ell(vec3(abs(h.x)-.036,h.y-.010,h.z-.131),vec3(.030,.018,.020));hd=-smin(-hd,sock,.035);
 hd=smin(hd,ell(vec3(abs(h.x)-.098,h.y+.004,h.z+.012),vec3(.013,.030,.020)),.012);
 r=U(r,vec2(smin(hd,nk,.04),80.+fi));
 // hair
 float wv=(vn(h*vec3(40,24,40))-.5)*.010+(vn(h*vec3(150,40,150))-.5)*.0035;
 float shell=ell(h-vec3(0,.030,-.020),vec3(.110,.130,.128))+wv,ha;
 float line=dot(h-vec3(0,.058+.012*cos(h.x*34.)+(vn(h*60.)-.5)*.012,.078),normalize(vec3(0,-.62,.80)));float side_=-(h.y+.035+smoothstep(-.02,.06,h.z)*.10);
 if(st==0){ha=max(max(shell+.004,h.y-.045),max(h.z-.035,-(h.y+.05)));ha=min(ha,smin(ell(h-vec3(0,-.115,.058),vec3(.058,.060,.050)),ell(h-vec3(0,-.075,.088),vec3(.046,.020,.028)),.03)+wv);}
 else ha=max(shell,max(line,side_));
 if(st==1){ha=smin(ha,length(h-vec3(0,.075,-.150))-.058+wv,.02);}
 if(st==3){vec3 g=vec3(abs(h.x)-.135,h.y+.01,h.z+.03);ha=min(ha,ell(g,vec3(.036,.062,.036))+wv);}
 if(st==4){ha=smin(ha,ell(h-vec3(.012,.120,.030),vec3(.092,.045,.085))+wv*1.8,.03);}
 if(st==5){float o=ell(h-vec3(0,.012,-.018),vec3(.122,.150,.136))+wv*.3;o=smin(o,ell(u-vec3(0,.50,.005),vec3(.150,.115,.125)),.09);o=max(o,-ell(h-vec3(0,-.012,.128),vec3(.071,.100,.095)));ha=o;}
 r=U(r,vec2(ha,st==0?36.:st==5?39.:35.));
 if(st==0){vec3 g=vec3(abs(h.x)-.037,h.y-.014,h.z-.120);float gl=length(vec2(length(g.xy)-.027,g.z))-.0028;gl=min(gl,cap(vec3(abs(h.x),h.yz),vec3(.064,.016,.118),vec3(.103,.018,.0),.0024,.0024));r=U(r,vec2(gl,38.));}}
 // legs, and a long skirt for whoever wears one
 for(int k=0;k<2;k++){float sg=k==0?-1.:1.;vec3 kn=fl[i*4+k*2],an=fl[i*4+k*2+1];float lg=smin(cap(q,vec3(sg*.082,.052,0),kn,.086,.062),cap(q,kn,an,.062,.048),.035);
  if(SKIRT[i]>.5)lg=smin(lg,cap(q,vec3(0,.02,0),vec3(mix(kn.x+an.x,0.,1.),an.y+.02,an.z*.5+kn.z*.25),.135,.175),.10);
  if(lg<.03)lg+=(vn(q*vec3(16,10,11)+fi*5.)-.5)*.010;r=U(r,vec2(lg,20.+fi));
  float sh=smin(ell(q-an-vec3(0,-.068,.078),vec3(.044,.040,.115)),ell(q-an-vec3(0,-.053,.008),vec3(.042,.052,.052)),.03);sh=max(sh,-(q.y-an.y+.108));r=U(r,vec2(sh,37.));}
 return vec2(r.x*s*.86,r.y);}
vec2 mosquito(vec3 q,float s,float fw,bool wings){
 float d=ell(q,vec3(.155,.185,.235));d=smin(d,length(q-vec3(0,-.07,.31))-.092,.06);
 vec3 a=q;float bend=a.z+.15;a.y+=bend*bend*.16*step(bend,0.);
 float seg=.012*cos(a.z*46.);d=smin(d,cap(a,vec3(0,.0,-.18),vec3(0,-.02,-1.0),.112+seg,.050),.07);
 vec2 r=vec2(d,50.);vec3 m=vec3(abs(q.x),q.yz);
 r=U(r,vec2(ell(m-vec3(.062,-.045,.345),vec3(.060,.070,.062)),51.));
 float l=cap(m,vec3(0,-.11,.39),vec3(0,-.40,.86),.017,.008);
 l=min(l,cap(m,vec3(.03,-.03,.40),vec3(.13,.06,.70),.008,.005));l=min(l,cap(m,vec3(.02,-.12,.39),vec3(.06,-.16,.62),.012,.012));
 l=min(l,cap(m,vec3(.08,-.12,.12),vec3(.42,.16,.34),.020,.015));l=min(l,cap(m,vec3(.42,.16,.34),vec3(.62,-.46,.50),.014,.008));l=min(l,cap(m,vec3(.62,-.46,.50),vec3(.70,-.62,.72),.008,.006));
 l=min(l,cap(m,vec3(.09,-.13,.0),vec3(.52,.18,-.06),.020,.015));l=min(l,cap(m,vec3(.52,.18,-.06),vec3(.74,-.52,-.12),.014,.008));l=min(l,cap(m,vec3(.74,-.52,-.12),vec3(.84,-.70,-.05),.008,.006));
 l=min(l,cap(m,vec3(.08,-.12,-.12),vec3(.40,.22,-.50),.020,.015));l=min(l,cap(m,vec3(.40,.22,-.50),vec3(.60,-.34,-.95),.014,.008));l=min(l,cap(m,vec3(.60,-.34,-.95),vec3(.64,-.10,-1.18),.008,.006));
 l-=s<.1?.007:.0;r=U(r,vec2(l,52.));
 if(wings){vec3 w=m-vec3(.06,.13,-.04);w.xy=R(fw)*w.xy;w.xz=R(-.52)*w.xz;r=U(r,vec2(max(ell(w-vec3(.50,0,0),vec3(.52,.02,.155)),abs(w.y)-.004),53.));}
 return vec2(r.x*.85,r.y);}


// ---------------------------------------------------------------- things. Origin: the floor under the middle, facing +z. c = the id of the main colour
vec2 sofa(vec3 s,float c){float d=box(s-vec3(0,.23,0),vec3(1.46,.13,.44),.04);d=min(d,box(vec3(abs(s.x)-1.53,s.y-.36,s.z),vec3(.12,.27,.47),.08));vec3 bk=s-vec3(0,.62,-.42);bk.yz=R(-.14)*bk.yz;d=min(d,box(bk,vec3(1.50,.37,.11),.07));
 float cx=s.x-.94*clamp(round(s.x/.94),-1.,1.);float pf=.018*(1.-smoothstep(0.,.45,abs(cx)));d=min(d,box(vec3(cx,s.y-.405-pf,s.z-.05),vec3(.462,.085,.42),.05));vec3 b2=bk-vec3(0,.08,.15);d=min(d,box(vec3(cx,b2.y,b2.z-pf),vec3(.455,.25,.07),.06));
 if(d<.04)d+=(vn(s*7.)-.5)*.012;vec3 g=vec3(abs(s.x)-1.4,s.y-.05,abs(s.z)-.36);return U(vec2(d*.9,c),vec2(cyl(g,.022,.05,.003),9.));}
vec2 chair(vec3 q,float c){float d=box(q-vec3(0,.455,.03),vec3(.235,.022,.235),.02);vec3 g=vec3(abs(q.x)-.19,q.y,q.z);d=min(d,cap(g,vec3(.02,0,.24),vec3(0,.45,.20),.014,.019));d=min(d,cap(g,vec3(.02,0,-.24),vec3(0,.95,-.21),.015,.017));d=min(d,box(q-vec3(0,.88,-.215),vec3(.20,.055,.012),.01));return vec2(min(d,box(q-vec3(0,.72,-.21),vec3(.20,.03,.010),.008)),c);}
vec2 table(vec3 t,float c){float d=box(t-vec3(0,.72,0),vec3(.62,.02,.36),.012);vec3 g=vec3(abs(t.x)-.53,t.y,abs(t.z)-.28);return vec2(min(d,cap(g,vec3(.02,0,.02),vec3(-.02,.71,-.02),.015,.024)),c);}
vec2 lowtable(vec3 t,float c){float d=box(t-vec3(0,.36,0),vec3(.58,.018,.31),.012);vec3 g=vec3(abs(t.x)-.50,t.y,abs(t.z)-.24);return vec2(min(d,cap(g,vec3(.02,0,.02),vec3(-.03,.35,-.03),.013,.02)),c);}
vec2 counter(vec3 t,float c){float d=box(t-vec3(0,.46,0),vec3(1.0,.46,.27),.012);d=min(d,box(t-vec3(0,.945,.02),vec3(1.06,.024,.33),.012));float gx=abs(fract(t.x*3.)-.5)/3.;if(t.z>.2)d=max(d,-box(vec3(gx-.0,t.y-.45,t.z-.28),vec3(.004,.40,.012),.001));return vec2(d*.9,c);}
vec2 lamp(vec3 l,float c){vec2 r=vec2(min(cyl(l-vec3(0,.015,0),.15,.015,.008),cyl(l-vec3(0,.75,0),.011,.75,.002)),6.);return U(r,vec2(cone(l-vec3(0,1.58,0),.15,.21,.145,.004),40.));}
vec2 pendant(vec3 q,float c){return U(vec2(min(cone(q,.10,.24,.05,.004),cyl(q-vec3(0,.55,0),.006,.45,.001)),46.),vec2(length(q-vec3(0,-.03,0))-.045,47.));}
vec2 plant(vec3 v,float c){vec2 r=vec2(cone(v-vec3(0,.18,0),.18,.12,.165,.012),43.);r=U(r,vec2(cyl(v-vec3(0,.31,0),.15,.02,.002),44.));float d=1e3;for(int k=0;k<8;k++){float a=float(k)*2.399,e=.35+.55*h21(vec2(k,3));vec3 q=v-vec3(0,.33,0);q.xz=R(a)*q.xz;vec3 tip=vec3(e*.42,.55+.5*h21(vec2(k,7)),0);d=min(d,cap(q,vec3(0),tip,.007,.004));vec3 f=q-tip-vec3(.10,.02,0);f.xy=R(.55)*f.xy;f.y+=f.x*f.x*1.2+f.z*f.z*1.6;d=min(d,max(ell(f,vec3(.20,.05,.095)),abs(f.y)-.003)*.7);}return U(r,vec2(d,45.));}
vec2 tree(vec3 v,float c){float d=cap(v,vec3(0),vec3(.05,1.5,0),.12,.07);d=smin(d,cap(v,vec3(.04,1.2,0),vec3(.55,1.9,.1),.05,.03),.06);d=smin(d,cap(v,vec3(.04,1.3,0),vec3(-.5,2.0,-.1),.05,.03),.06);float f=length(v-vec3(0,2.4,0))-.62;f=smin(f,length(v-vec3(.55,2.1,.15))-.42,.12);f=smin(f,length(v-vec3(-.52,2.15,-.1))-.44,.12);if(f<.25)f+=(vn(v*7.)-.5)*.16+(vn(v*19.)-.5)*.07;return U(vec2(d,9.),vec2(f*.6,45.));}
vec2 phone(vec3 q,float c){vec2 r=vec2(box(q,vec3(.038,.079,.0042),.0040),c);return U(r,vec2(box(q-vec3(0,0,.0040),vec3(.0350,.0755,.0006),.0004),60.));}
vec2 laptop(vec3 q,float c){vec2 r=vec2(box(q-vec3(0,.009,.0),vec3(.165,.009,.115),.006),c);r=U(r,vec2(box(q-vec3(0,.0185,-.02),vec3(.145,.001,.055),.001),6.));vec3 s=q-vec3(0,.012,-.115);s.yz=R(-.28)*s.yz;r=U(r,vec2(box(s-vec3(0,.112,-.004),vec3(.165,.112,.004),.004),c));return U(r,vec2(box(s-vec3(0,.114,.0008),vec3(.155,.100,.0008),.0005),60.));}
vec2 tv(vec3 q,float c){vec2 r=vec2(box(q-vec3(0,.95,0),vec3(.62,.36,.022),.01),6.);r=U(r,vec2(box(q-vec3(0,.95,.0215),vec3(.60,.34,.002),.001),60.));r=U(r,vec2(box(q-vec3(0,.25,0),vec3(.75,.25,.2),.015),c));return U(r,vec2(box(q-vec3(0,.55,0),vec3(.2,.05,.02),.005),6.));}
vec2 sign_(vec3 q,float c){vec2 r=vec2(box(q-vec3(0,1.35,0),vec3(.42,.27,.018),.012),c);r=U(r,vec2(box(q-vec3(0,1.35,.0180),vec3(.395,.245,.0012),.001),60.));return U(r,vec2(cyl(q-vec3(0,.55,-.01),.02,.55,.003),6.));}
vec2 cup(vec3 c_,float c){vec3 q=c_-vec3(0,.045,0);float cu=max(abs(length(q.xz)-.038)-.004,abs(q.y)-.045);cu=min(cu,cyl(q+vec3(0,.040,0),.036,.004,.002));cu=min(cu,length(vec2(length(q.xy-vec2(.045,0))-.022,q.z))-.005);return U(vec2(cu,c),vec2(cyl(q-vec3(0,.012,0),.034,.018,.001),44.));}
vec2 plate(vec3 q,float c){float r_=length(q.xz);float d=max(abs(q.y-.012-r_*r_*1.1)-.004,r_-.135)*.8;vec2 r=vec2(d,c);float f=ell(q-vec3(0,.02,0),vec3(.092,.052,.092));if(f<.02)f+=(vn(q*150.)-.5)*.010;return U(r,vec2(f*.8,61.));}
vec2 sack(vec3 q,float c){float d=box(q-vec3(0,.34,0),vec3(.21,.33,.15),.12);d=smin(d,ell(q-vec3(0,.70,0),vec3(.13,.07,.09)),.08);d=smin(d,box(q-vec3(0,.77,0),vec3(.15,.03,.02),.015),.04);if(d<.05)d+=(vn(q*vec3(9,6,9))-.5)*.035;return vec2(d*.8,c);}
vec2 note(vec3 q,float c){q.y-=.006*sin(q.x*30.);return vec2(box(q,vec3(.075,.0008,.033),.0005)*.8,62.);}
vec2 coin(vec3 q,float c){float d=cyl(q,.014,.0013,.0004);return vec2(d,63.);}
vec2 parcel(vec3 q,float c){return U(vec2(box(q-vec3(0,.15,0),vec3(.2,.15,.15),.006),c),vec2(box(q-vec3(0,.151,0),vec3(.028,.151,.1512),.002),64.));}
vec2 books(vec3 q,float c){vec2 r=vec2(box(q-vec3(0,.018,0),vec3(.13,.016,.095),.004),41.);q.xz=R(.4)*q.xz;r=U(r,vec2(box(q-vec3(0,.052,0),vec3(.115,.014,.08),.004),42.));q.xz=R(-.6)*q.xz;return U(r,vec2(box(q-vec3(0,.082,0),vec3(.12,.013,.085),.004),c));}
vec2 bottle(vec3 q,float c){float d=cyl(q-vec3(0,.055,0),.026,.055,.006);d=smin(d,cyl(q-vec3(0,.122,0),.012,.014,.002),.012);return U(vec2(d,c),vec2(cyl(q-vec3(0,.142,0),.016,.010,.002),43.));}
vec2 bed(vec3 q,float c){vec2 r=vec2(box(q-vec3(0,.22,0),vec3(.78,.10,1.02),.02),9.);r=U(r,vec2(box(q-vec3(0,.6,-1.03),vec3(.80,.42,.035),.02),9.));float m=box(q-vec3(0,.42,0),vec3(.74,.12,.98),.07);r=U(r,vec2(m,43.));float b=box(q-vec3(0,.50,.28),vec3(.78,.09,.74),.07);if(b<.05)b+=(vn(q*vec3(7,5,6))-.5)*.04;r=U(r,vec2(b*.8,c));vec3 w=vec3(abs(q.x)-.36,q.y-.60,q.z+.70);return U(r,vec2(ell(w,vec3(.29,.085,.18)),43.));}
vec2 door(vec3 q,float c){vec2 r=vec2(box(q-vec3(0,1.03,0),vec3(.43,1.03,.022),.006),c);vec3 w=vec3(q.x,abs(q.y-1.03)-.48,q.z-.022);r.x=max(r.x,-box(w,vec3(.29,.36,.008),.004));float f=max(box(q-vec3(0,1.06,0),vec3(.51,1.09,.05),.006),-box(q-vec3(0,1.0,0),vec3(.445,1.06,.2),.002));r=U(r,vec2(f,4.));return U(r,vec2(length(q-vec3(.35,1.0,.05))-.026,63.));}
vec2 clock(vec3 q,float c){float r_=length(q.xy);vec2 r=vec2(max(r_-.17,abs(q.z)-.02),c);return U(r,vec2(max(r_-.152,abs(q.z-.003)-.02),65.));}
vec2 bus(vec3 q,float c){float d=box(q-vec3(0,1.55,0),vec3(3.6,1.15,1.05),.16);vec3 w=vec3(q.x-1.05*clamp(round(q.x/1.05),-2.,2.),q.y-1.95,abs(q.z)-1.05);float win=box(w,vec3(.44,.34,.05),.05);vec2 r=vec2(max(d,-win),c);r=U(r,vec2(box(q-vec3(0,1.93,0),vec3(3.2,.36,1.015),.05),66.));r=U(r,vec2(box(q-vec3(0,1.20,0),vec3(3.61,.07,1.06),.02),64.));vec3 e=vec3(abs(q.x)-2.35,q.y-.5,abs(q.z)-.92);e.yz=e.zy;r=U(r,vec2(cyl(e,.48,.15,.05),6.));return U(r,vec2(cyl(e-vec3(0,.02,0),.24,.15,.02),63.));}
vec2 heart(vec3 q,float c){q.y-=.12;q.x=abs(q.x);float d=ell(q-vec3(.045,.03,0),vec3(.068,.070,.055));d=smin(d,cap(q,vec3(.030,.0,0),vec3(0,-.085,0),.055,.016),.05);return vec2(d,c);}
vec2 brain(vec3 q,float c){q.y-=.12;float d=ell(vec3(abs(q.x)-.045,q.y,q.z),vec3(.075,.085,.115));d=smin(d,ell(q-vec3(0,-.06,-.06),vec3(.055,.04,.05)),.02);if(d<.03)d+=.0055*sin(vn(q*20.)*20.);return vec2(d*.55,c);}
