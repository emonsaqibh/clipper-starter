//@HEAD
layout(location=0) out vec4 oIll; layout(location=1) out vec4 oAlb; layout(location=2) out vec4 oNor; layout(location=3) out vec4 oVol;
uniform vec2 res; uniform int seed, bounce; uniform vec3 ro, ta; uniform float fov, focus, apert, wing;
uniform vec4 fp[NP], fr[NP], fh[NP]; uniform vec3 fa[NP*4], fl[NP*4];
uniform vec4 tp[NT], tr[NT];
uniform vec4 lp[3]; uniform vec4 spot; uniform vec3 spotTo, keyDir, keyCol, fillCol, skyTop, skyLow; uniform float keyI, fillI, glassI, haze;
uniform sampler2D scr;
const float PI=3.14159265, WZ=-1.5;
//@CONST
//@MODELS
#if SET==0 || SET==4
// a living room (0) or an office (4): a big window with a blind in the back wall
vec2 shell(vec3 p){
 vec2 r=vec2(p.y,1.);r=U(r,vec2(p.z-WZ,2.));r=U(r,vec2(p.x+2.75,2.5));r=U(r,vec2(4.9-p.x,2.5));r=U(r,vec2(3.35-p.y,3.));r=U(r,vec2(box(p-vec3(1.,.07,WZ+.012),vec3(4.,.07,.014),.004),4.));
 vec3 w=p-vec3(0,2.1,WZ);if(w.z>=.35)r=U(r,vec2(w.z-.20,5.));else{float f=max(box(w,vec3(1.20,.98,.045),.006),-box(w,vec3(1.10,.88,.2),.002));f=min(f,box(w,vec3(.022,.9,.03),.004));f=min(f,box(w-vec3(0,-1.0,.07),vec3(1.28,.025,.11),.008));r=U(r,vec2(f,4.));
#if SET==0
  vec3 c=vec3(abs(w.x)-1.42,w.y+.30,w.z-.13);r=U(r,vec2(box(c+vec3(0,0,.028*sin(p.x*42.)),vec3(.24,1.42,.022),.02)*.6,5.));r=U(r,vec2(cap(w,vec3(-1.8,1.13,.13),vec3(1.8,1.13,.13),.014,.014),6.));
#endif
 }
#if SET==0
 float rg=box(p-vec3(.0,.008,.75),vec3(1.55,.010,.95),.008);if(rg<.02)rg+=(vn(p*90.)-.5)*.004;r=U(r,vec2(rg,7.));
 for(int k=0;k<2;k++){vec3 f=p-(k==0?vec3(2.15,1.95,WZ+.02):vec3(2.62,1.55,WZ+.02));vec3 z=k==0?vec3(.26,.34,.018):vec3(.17,.22,.018);r=U(r,vec2(box(f,z,.005),6.));r=U(r,vec2(box(f-vec3(0,0,.012),z-vec3(.03,.03,.004),.002),48.));}
#endif
 return r;}
float slats(vec3 p,vec3 d){if(d.z>=0.)return 0.;float t=(WZ-p.z)/d.z;vec2 q=(p+d*t).xy-vec2(0,2.1);if(t<0.||abs(q.x)>1.09||abs(q.y)>.87||abs(q.x)<.025)return 0.;float f=fract(q.y*7.);return smoothstep(.30,.40,f)*smoothstep(1.,.92,f);}
float keyFar(vec3 p,vec3 d){return (WZ-p.z)/d.z-.09;}
#elif SET==1
// a small shop: full shelves on the wall behind
vec2 shell(vec3 p){
 vec2 r=vec2(p.y,1.);r=U(r,vec2(p.z-WZ,2.));r=U(r,vec2(p.x+3.2,2.5));r=U(r,vec2(3.2-p.x,2.5));r=U(r,vec2(box(p-vec3(0,3.2,.1),vec3(3.3,.1,1.7),.01),3.));
 float dz=p.z-(WZ+.42);if(dz>.12)return U(r,vec2(dz-.02,9.));
 float ry=clamp(round((p.y-.55)/.52),0.,4.);vec3 s=p-vec3(0,.55+ry*.52,WZ+.2);r=U(r,vec2(box(s,vec3(3.2,.014,.19),.003),9.));float ux=p.x-1.06*round(p.x/1.06);r=U(r,vec2(box(vec3(ux,p.y-1.4,p.z-WZ-.2),vec3(.016,1.4,.19),.002),9.));
 float cy=clamp(floor((p.y-.55)/.52),0.,3.);float cx=floor(p.x/.176);float h=h21(vec2(cx,cy)),g=h21(vec2(cx,cy+7.));vec3 b=vec3(p.x-(cx+.5)*.176,p.y-(.565+cy*.52),p.z-WZ-.21);
 if(g>.10){float hh=.10+.09*h;float d=h>.52?cyl(b-vec3(0,hh,0),.052+.018*g,hh,.012):box(b-vec3(0,hh,0),vec3(.060+.018*g,hh,.09),.008);r=U(r,vec2(max(d*.75,-.02),67.));}
 return r;}
float slats(vec3 p,vec3 d){return d.z>-.05&&d.y>0.?1.:0.;}
float keyFar(vec3 p,vec3 d){return 6.;}
#elif SET==2
// a street: road, pavement, and houses with windows behind
vec2 shell(vec3 p){vec2 r=vec2(p.z>-.9?p.y:max(p.y-.12,-1.),p.z>-.9?70.:71.);r.x=min(p.y,max(p.y-.12,p.z+.9));if(p.y-.12<p.y&&p.z<-.88)r.y=71.;float bx=round(p.x/5.2),hb=5.2+3.*h21(vec2(bx,2.));vec3 b=p-vec3(bx*5.2,0,-5.0);
 float d=box(b-vec3(0,hb*.5,0),vec3(2.55,hb*.5,2.3),.03);r=U(r,vec2(d*.9,72.));
 vec3 l=p-vec3(-1.9,0,-1.25);r=U(r,vec2(min(cap(l,vec3(0),vec3(0,3.05,0),.045,.03),cap(l,vec3(0,3.05,0),vec3(.42,3.2,.0),.03,.022)),6.));r=U(r,vec2(box(l-vec3(.50,3.18,0),vec3(.14,.03,.07),.02),47.));return r;}
float slats(vec3 p,vec3 d){return d.y>0.?1.:0.;}
float keyFar(vec3 p,vec3 d){return 14.;}
#else
// an empty studio in one colour, for ideas that need no place
vec2 shell(vec3 p){float z=p.z+3.4;const float r_=1.6;float d=(z<r_&&p.y<r_)?r_-length(vec2(r_-z,r_-p.y)):min(p.y,z);return vec2(d,73.);}
float slats(vec3 p,vec3 d){return d.y>0.?1.:0.;}
float keyFar(vec3 p,vec3 d){return 8.;}
#endif
//@MAP
vec3 normal(vec3 p,float e){near(p);vec2 k=vec2(1,-1);bool w=wing>.5;return normalize(k.xyy*map(p+k.xyy*e,w).x+k.yyx*map(p+k.yyx*e,w).x+k.yxy*map(p+k.yxy*e,w).x+k.xxx*map(p+k.xxx*e,w).x);}
vec2 march(vec3 o,vec3 d,float far,int n,bool w){aim(o,d,far);float t=.004;vec2 h=vec2(0);for(int i=0;i<n;i++){h=map(o+d*t,w);if(h.x<.0005*max(t,.3)||t>far)break;t+=h.x*.95;}return vec2(t>far?-1.:t,h.y);}
float shadow(vec3 o,vec3 d,float far){bool was=lite;lite=true;aim(o,d,far);float t=.012,s=1.;for(int i=0;i<34;i++){vec2 h=map(o+d*t,false);if(h.x<.0012&&h.y!=40.&&h.y!=46.&&h.y!=47.){s=0.;break;}t+=max(h.x,.006);if(t>far)break;}lite=was;return s;}
float keySee(vec3 p,vec3 d){float s=slats(p,d);if(s<=0.)return 0.;return s*shadow(p,d,keyFar(p,d));}
vec3 jitter(vec3 d,float a){float z=rnd()*2.-1.,f=rnd()*2.*PI;return normalize(d+a*vec3(sqrt(1.-z*z)*vec2(cos(f),sin(f)),z));}
vec3 ball(){return jitter(vec3(0),1.);}
vec3 sky(vec3 d){return mix(skyLow,skyTop,smoothstep(-.05,.6,d.y));}
struct M{vec3 a;float rough,spec;vec3 e;};
M mat(float id,vec3 p,inout vec3 n){M m=M(vec3(.5),.7,.04,vec3(0));int k=int(id);
 if(k>=200){vec4 u=screenAt(k-200,p);vec3 c=texture(scr,u.xy).rgb;c*=c;m.a=c*(u.w>.5?.12:.85);m.e=c*(u.w>.5?.62:.0);m.rough=u.w>.5?.12:.6;}
 else if(k>=100){vec4 c=PAL[k-100];m.a=c.rgb;m.rough=min(c.w,1.);if(c.w>1.)m.e=c.rgb*(c.w-1.);else{m.a*=.90+.20*fbm(p*9.);if(c.w<.3)m.spec=.09;}}
 else if(k==1){
#if SET==1 || SET==4
  vec2 g=p.xz/.42,c=floor(g),f=abs(fract(g)-.5);float e=smoothstep(.485,.495,max(f.x,f.y));m.a=mix(FLOOR*(.86+.22*h21(c))*(.9+.2*fbm(p*5.)),FLOOR*.4,e);m.rough=.28+.3*e;m.spec=.05;
#else
  float row=floor(p.z/.145),x=p.x+h21(vec2(row,1.))*2.;float bd=floor(x/1.3);float gr=fbm(vec3(x*2.2,row*3.,p.z*46.)+bd*3.);m.a=mix(FLOOR*.48,FLOOR,gr)*(.78+.44*h21(vec2(row,bd)));float gap=min(abs(fract(p.z/.145)),1.-fract(p.z/.145))*.145;gap=min(gap,min(fract(x/1.3),1.-fract(x/1.3))*1.3);m.a*=smoothstep(.0,.004,gap)*.75+.25;m.rough=.26+.22*gr;m.spec=.05;
#endif
 }
 else if(k==2){m.a=WALL*(.90+.18*fbm(p*3.));m.rough=.85;
#if SET==0 || SET==4
  vec2 q=p.xy-vec2(0,2.1);if(abs(q.x)<1.1&&abs(q.y)<.88){float f=fract(q.y*7.);float s=smoothstep(.30,.40,f)*smoothstep(1.,.92,f);vec3 sk=mix(skyTop,skyLow,smoothstep(.9,-.6,q.y));vec2 g=q*vec2(9.,8.)+3.;vec2 c=floor(g);float on=step(.66,h21(c))*step(q.y,.05)*NIGHT;vec2 o=fract(g)-.5-.25*(vec2(h21(c+3.),h21(c+9.))-.5);sk+=on*smoothstep(.17,.12,length(o))*mix(vec3(1.7,.85,.32),vec3(.6,.9,1.5),step(.72,h21(c+5.)))*.9;m.a=vec3(.22);m.e=sk*s*glassI;m.rough=.5;}
#endif
 }
 else if(id==2.5){m.a=WALL*.95;m.rough=.9;}
 else if(k==3){m.a=vec3(.35);m.rough=.95;} else if(k==4){m.a=vec3(.50,.47,.42);m.rough=.45;} else if(k==5){m.a=CURTAIN;m.rough=.95;m.spec=.02;}
 else if(k==6){m.a=vec3(.055,.048,.042);m.rough=.3;m.spec=.3;}
 else if(k==7){vec2 q=abs(p.xz-vec2(0,.75))/vec2(1.55,.95);float e=max(q.x,q.y);m.a=mix(vec3(.46,.40,.31),CURTAIN,smoothstep(.02,.0,abs(e-.88)-.03));m.a=mix(m.a,WALL,smoothstep(.02,.0,abs(e-.76)-.01));m.a*=.8+.4*vn(p*140.);m.rough=.98;m.spec=.01;}
 else if(k==9){float g=fbm(vec3(p.x*3.,p.y*30.,p.z*30.));m.a=mix(vec3(.17,.085,.042),vec3(.33,.18,.095),g);m.rough=.42;}
 else if(k>=10&&k<20){m.a=SHIRT[k-10];m.rough=.94;m.spec=.02;float kn=vn(p*vec3(260.,420.,260.))-.5;n=normalize(n+.16*vec3(kn,vn(p*300.+7.)-.5,vn(p*300.+17.)-.5));m.a*=.90+.24*kn+.10*fbm(p*14.);}
 else if(k>=20&&k<30){m.a=PANTS[k-20]*(.88+.24*vn(p*220.));m.rough=.92;m.spec=.02;}
 else if(k>=80&&k<90){m.a=SKIN[k-80];m.rough=.52;} else if(k==35){m.a=vec3(.020,.015,.013)*(.7+.6*vn(p*vec3(230.,60.,230.)));m.rough=.62;m.spec=.03;}
 else if(k==36){m.a=vec3(.68,.67,.65);m.rough=.8;} else if(k==37){m.a=vec3(.055,.040,.034);m.rough=.35;} else if(k==38){m.a=vec3(.03);m.rough=.2;m.spec=.2;} else if(k==39){m.a=SCARF*(.9+.2*vn(p*200.));m.rough=.9;m.spec=.02;}
 else if(k==40){m.a=vec3(.8,.62,.42);m.e=vec3(1.,.56,.24)*2.1*LAMPON;m.rough=.9;} else if(k==41){m.a=vec3(.11,.20,.27);} else if(k==42){m.a=vec3(.55,.31,.08);}
 else if(k==43){m.a=vec3(.66,.63,.58);m.rough=.35;} else if(k==44){m.a=vec3(.05,.035,.025);} else if(k==45){m.a=vec3(.055,.16,.075)*(.75+.5*vn(p*24.));m.rough=.45;m.spec=.05;}
 else if(k==46){m.a=vec3(.05,.055,.06);m.rough=.35;m.spec=.15;if(shadeIn(p)){m.a=vec3(.02);m.e=vec3(1.,.66,.36)*.95;}}
 else if(k==47){m.e=vec3(1.,.74,.45)*14.*LAMPON;}
 else if(k==48){float g=fbm(p*vec3(5.,7.,1.));m.a=mix(vec3(.55,.42,.27),vec3(.13,.24,.27),smoothstep(.42,.52,g+(p.y-1.8)*.4));m.rough=.4;}
 else if(k==50||k==52){m.a=vec3(.045,.036,.034);m.rough=.34;m.spec=.07;vec3 q=mosAt(p);if(k==50){float s=smoothstep(.60,.72,cos(q.z*46.+2.6))*step(q.z,-.24);s=max(s,smoothstep(.018,.008,abs(abs(q.x)-.055))*step(-.18,q.z)*step(q.z,.2)*step(0.,q.y));m.a=mix(m.a,vec3(.62,.60,.56),s);}else if(NMOS==1)m.a=mix(m.a,vec3(.60,.58,.54),smoothstep(.75,.85,sin(length(q)*26.)));}
 else if(k==51){m.a=vec3(.16,.022,.012);m.rough=.14;m.spec=.08;} else if(k==53){m.a=NMOS>1?vec3(.55,.60,.66):vec3(.24,.25,.27);m.e=NMOS>1?vec3(.10,.12,.15):vec3(0);m.rough=.22;m.spec=.16;}
 else if(k==61){float g=vn(p*60.);m.a=mix(vec3(.62,.36,.10),vec3(.78,.62,.34),g);m.a=mix(m.a,vec3(.22,.07,.03),step(.80,vn(p*33.+4.)));m.rough=.7;}
 else if(k==62){m.a=mix(vec3(.18,.33,.22),vec3(.48,.55,.42),fbm(p*120.));m.rough=.8;} else if(k==63){m.a=vec3(.55,.42,.18);m.rough=.25;m.spec=.5;} else if(k==64){m.a=vec3(.62,.50,.30);m.rough=.5;}
 else if(k==65){m.a=vec3(.72,.70,.65);m.rough=.5;} else if(k==66){m.a=vec3(.05,.07,.09);m.rough=.1;m.spec=.08;m.e=vec3(.55,.40,.20)*.35*NIGHT;}
#if SET==1
 else if(k==67){float cx=floor(p.x/.176),cy=clamp(floor((p.y-.55)/.52),0.,3.),h=h21(vec2(cx+3.,cy));vec3 a=h<.2?vec3(.52,.10,.07):h<.4?vec3(.60,.36,.06):h<.55?vec3(.08,.27,.17):h<.7?vec3(.07,.17,.36):h<.85?vec3(.56,.50,.40):vec3(.36,.16,.30);float y=fract((p.y-.565)/.52)*.52;m.a=mix(a,vec3(.62,.58,.50),smoothstep(.003,.0,abs(y-.10)-.026)*step(.35,h21(vec2(cx,cy+2.))));m.rough=.4;}
#endif
 else if(k==70){m.a=vec3(.075,.078,.085)*(.7+.6*fbm(p*7.));float ln=smoothstep(.06,.05,abs(p.z-1.6))*step(.42,fract(p.x*.42));m.a=mix(m.a,vec3(.55),ln*.8);m.rough=.42+.4*fbm(p*2.);m.spec=.05;}
 else if(k==71){vec2 g=p.xz/.5,f=abs(fract(g)-.5);m.a=vec3(.26,.24,.22)*(.8+.3*h21(floor(g)))*(1.-.5*smoothstep(.48,.495,max(f.x,f.y)));m.rough=.85;}
 else if(k==72){float bx=round(p.x/5.2),h=h21(vec2(bx,5.));m.a=(h<.33?vec3(.34,.20,.15):h<.66?vec3(.20,.27,.30):vec3(.42,.35,.25))*(.85+.25*fbm(p*2.));m.rough=.9;vec2 q=vec2((p.x-bx*5.2)/1.02,(p.y-.7)/1.45);vec2 c=floor(q),f=fract(q)-.5;if(abs(n.z)>.6&&abs(f.x)<.30&&abs(f.y)<.32&&p.y>.7){float on=step(.45,h21(c+bx*9.));m.a=vec3(.05,.06,.08);m.rough=.12;m.spec=.08;m.e=on*NIGHT*mix(vec3(1.,.60,.26),vec3(.75,.80,.95),step(.8,h21(c+3.)))*(.75-.4*step(.0,abs(f.x)-.27));if(abs(f.x)<.014||abs(f.y-.03)<.012){m.a=vec3(.4);m.e=vec3(0);}}}
 else if(k==73){m.a=WALL;m.rough=.75;}
 return m;}
float ggx(vec3 n,vec3 v,vec3 l,float r){vec3 h=normalize(v+l);float a=r*r,a2=a*a,nh=max(dot(n,h),0.),d=nh*nh*(a2-1.)+1.;float k=a*.5;float nl=max(dot(n,l),0.),nv=max(dot(n,v),.02);return a2/(PI*d*d)*(.25/((nl*(1.-k)+k)*(nv*(1.-k)+k)));}
vec3 brdf(M m,vec3 n,vec3 v,vec3 l){float nl=max(dot(n,l),0.);float f=m.spec+(1.-m.spec)*pow(1.-max(dot(normalize(v+l),v),0.),5.);return (m.a/PI*(1.-f)+vec3(min(ggx(n,v,l,m.rough),12.)*f))*nl;}
const vec3 CL=vec3(1.,.56,.25),CS=vec3(1.,.75,.50);
float cone_(vec3 p){return smoothstep(.78,.93,dot(normalize(p-spot.xyz),normalize(spotTo-spot.xyz)));}
vec3 direct(vec3 p,vec3 n,vec3 v,M m){vec3 c=vec3(0);vec3 l=jitter(keyDir,.035);if(keyI>0.&&dot(n,l)>0.)c+=brdf(m,n,v,l)*keyCol*keyI*keySee(p+n*.004,l);
 vec3 e[5],dd[5];float w[5],far[5],sum=0.;
 for(int i=0;i<3;i++){vec3 L=lp[i].xyz+ball()*.12-p;float r=max(length(L),.05);dd[i]=L/r;far[i]=r-.26;e[i]=lp[i].w>0.?brdf(m,n,v,dd[i])*CL*lp[i].w*9./(r*r):vec3(0);}
 {vec3 L=spot.xyz+ball()*.09-p;float r=max(length(L),.05);dd[3]=L/r;far[3]=r-.16;e[3]=spot.w>0.?brdf(m,n,v,dd[3])*CS*spot.w*cone_(p)/(r*r):vec3(0);}
 {vec3 L=vec3(ta.x+1.6,3.1,3.4)+ball()*.9-p;float r=length(L);dd[4]=L/r;far[4]=min(r,3.6);e[4]=brdf(m,n,v,dd[4])*fillCol*fillI*14./(r*r);}
 for(int i=0;i<5;i++){w[i]=dot(e[i],vec3(.33));sum+=w[i];}if(sum<=1e-6)return c;float x=rnd()*sum;
 for(int i=0;i<5;i++){if(x<w[i]){c+=e[i]*(sum/w[i])*shadow(p+n*.004,dd[i],far[i]);break;}x-=w[i];}return c;}
void main(){
 rs=uvec4(gl_FragCoord.xy,seed,uint(gl_FragCoord.x)*7919u^uint(seed)*104729u);rnd();rnd();
 vec2 uv=(gl_FragCoord.xy+vec2(rnd(),rnd())-.5-.5*res)/(.5*res.x);vec3 f=normalize(ta-ro),r=normalize(cross(f,vec3(0,1,0))),u=cross(r,f);
 vec3 d=normalize(f+fov*(uv.x*r+uv.y*u));float a=rnd()*2.*PI,q=sqrt(rnd())*apert;vec3 fp_=ro+d*(focus/dot(d,f));vec3 o=ro+q*(cos(a)*r+sin(a)*u);d=normalize(fp_-o);
 vec2 h=march(o,d,FAR,110,wing>.5);float t=h.x<0.?FAR:h.x;
 vec3 vol=vec3(0);if(haze>0.){float mt=min(t,7.),s=rnd()*mt;vec3 p=o+d*s;vec3 l=jitter(keyDir,.03);float g=.55,ct=dot(d,l),hg=(1.-g*g)/pow(1.+g*g-2.*g*ct,1.5)*.08+.03;float sl=slats(p,l);if(sl>0.&&keyI>0.)vol+=keyCol*keyI*hg*sl*(SET==0||SET==4?1.:.05)*(SET==0||SET==4?shadow(p,l,keyFar(p,l)):1.)*(.7+.6*vn(p*2.6));
  if(spot.w>0.){vec3 e=spot.xyz-p;float rr=length(e);vol+=CS*spot.w*cone_(p)/(rr*rr+.12)*.030*shadow(p,e/rr,rr-.16);}
  for(int i=0;i<3;i++)if(lp[i].w>0.){vec3 e=lp[i].xyz-p;float rr=dot(e,e);vol+=CL*lp[i].w*.10/(rr+.25);}vol*=mt*.080*haze;}
 vec3 alb=vec3(0),ill=vec3(0),n=vec3(0),emi=vec3(0);
 if(h.x>0.){vec3 p=o+d*t;n=normal(p,max(.0006,.0007*t));vec3 gn=n;M m=mat(h.y,p,n);emi=m.e;alb=max(m.a,vec3(.02));vec3 c=direct(p,n,-d,m);
  float F=m.spec+(1.-m.spec)*pow(1.-max(dot(n,-d),0.),5.)*(1.-m.rough);float ps=clamp(F*2.2,.05,.75);vec3 b,thr;
  if(rnd()<ps){b=normalize(reflect(d,n)+ball()*m.rough*m.rough*.9);thr=vec3(F/ps);}else{b=normalize(n+ball()*.999);thr=m.a*(1.-F)/(1.-ps);}thr*=2.;
  if(bounce==1&&dot(b,gn)>0.){lite=true;vec2 k=march(p+gn*.005,b,8.,52,false);if(k.x>0.){vec3 p2=p+b*k.x;vec3 n2=normal(p2,.002);M m2=mat(k.y,p2,n2);vec3 cc=min(m2.e,vec3(3.))+direct(p2,n2,-b,m2)+m2.a*AMB;c+=thr*min(cc,vec3(4.));}else c+=thr*(OPEN>0?sky(b)*.55:AMB*.6);}
  ill=min(c/alb,vec3(24.));}else emi=sky(d);
 if(any(isnan(ill))||any(isinf(ill)))ill=vec3(0);if(any(isnan(vol))||any(isinf(vol)))vol=vec3(0);if(any(isnan(n)))n=vec3(0,1,0);if(any(isnan(alb)))alb=vec3(.1);if(any(isnan(emi))||any(isinf(emi)))emi=vec3(0);
 oIll=vec4(ill,1);oAlb=vec4(alb,apert*abs(1./(t*dot(d,f))-1./focus)/fov*.5*res.x);oNor=vec4(n,t);oVol=vec4(vol+emi,1);}
