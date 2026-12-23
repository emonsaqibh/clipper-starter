// Cleans the noise, then lens glow, film colour, vignette and grain.
const VS=`#version 300 es
in vec2 p;void main(){gl_Position=vec4(p,0,1);}`;
const CLEAN=`#version 300 es
precision highp float;uniform sampler2D A,B,C;uniform float n,st;uniform int mode;out vec4 o;
vec4 lens(ivec2 x,ivec2 sz){float c0=texelFetch(B,x,0).a/n;vec4 s=vec4(texelFetch(A,x,0).rgb,1.);for(int k=0;k<20;k++){float a=float(k)*2.39996,r=sqrt((float(k)+.5)/20.)*min(st*c0,st*14.);ivec2 y=clamp(x+ivec2(round(vec2(cos(a),sin(a))*r)),ivec2(0),sz-1);float c=texelFetch(B,y,0).a/n;float w=smoothstep(.0,1.,c*st+.6-r*.75)*smoothstep(.5,1.6,c0);s+=vec4(texelFetch(A,y,0).rgb,1.)*w;}return vec4(s.rgb/s.a,1.);}
void main(){ivec2 x=ivec2(gl_FragCoord.xy),sz=textureSize(A,0);if(mode==2){o=lens(x,sz);return;}vec4 c=texelFetch(A,x,0);vec4 g=texelFetch(C,x,0)/n;vec3 al=texelFetch(B,x,0).rgb/n;float k[3]=float[3](.375,.25,.0625);vec4 s=vec4(0);float w=0.;float l0=dot(c.rgb/c.a,vec3(.3,.6,.1));
for(int j=-2;j<=2;j++)for(int i=-2;i<=2;i++){ivec2 y=clamp(x+ivec2(i,j)*int(st),ivec2(0),sz-1);vec4 v=texelFetch(A,y,0);float q=k[abs(i)]*k[abs(j)];
if(mode==0){vec4 h=texelFetch(C,y,0)/n;vec3 a2=texelFetch(B,y,0).rgb/n;q*=exp(-dot(h.xyz-g.xyz,h.xyz-g.xyz)*22.-abs(h.w-g.w)*9./(.25+g.w*.12)-dot(a2-al,a2-al)*30.);float l=dot(v.rgb/v.a,vec3(.3,.6,.1));q*=exp(-abs(sqrt(l)-sqrt(l0))*(st<2.?1.4:2.6));}
else{float l=dot(v.rgb/v.a,vec3(.3,.6,.1));q*=exp(-abs(sqrt(l)-sqrt(l0))*3.5);}
s+=vec4(v.rgb/v.a,1.)*q;w+=q;}o=vec4(s.rgb/w,1.);}`;
const JOIN=`#version 300 es
precision highp float;uniform sampler2D A,B,C;uniform float n;out vec4 o;void main(){ivec2 x=ivec2(gl_FragCoord.xy);o=vec4(texelFetch(A,x,0).rgb*texelFetch(B,x,0).rgb/n+texelFetch(C,x,0).rgb,1);}`;
const FILM=`#version 300 es
precision highp float;uniform sampler2D A;uniform vec2 res;uniform float ex,time,fade;out vec4 o;
float h(vec2 p){p=fract(p*vec2(443.897,441.423));p+=dot(p,p+19.19);return fract(p.x*p.y);}
vec3 aces(vec3 x){return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);}
vec3 soft(vec2 u,float l){vec2 e=exp2(l)/vec2(textureSize(A,0));vec3 s=vec3(0);for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++)s+=min(textureLod(A,u+vec2(i,j)*e*.75,l).rgb,vec3(6.));return s/9.;}
void main(){vec2 u=gl_FragCoord.xy/res;vec2 px=1./vec2(textureSize(A,0));vec3 c=textureLod(A,u,0.).rgb;vec3 b=(textureLod(A,u+px*vec2(1,0),0.).rgb+textureLod(A,u-px*vec2(1,0),0.).rgb+textureLod(A,u+px*vec2(0,1),0.).rgb+textureLod(A,u-px*vec2(0,1),0.).rgb)*.25;c=max(c+(c-b)*.35,0.);
vec3 g=soft(u,3.)*.3+soft(u,4.5)*.35+soft(u,6.)*.35;c=mix(c,g,.13);c*=ex;vec2 v=(u-.5)*vec2(.95,1.);c*=1.-.62*smoothstep(.18,.72,length(v));
c=aces(c);float l=dot(c,vec3(.3,.59,.11));c=mix(c,c*vec3(.90,1.02,1.10)+vec3(0,.006,.014),(1.-smoothstep(0.,.45,l))*.8);c=mix(vec3(l),c,1.08);c=pow(c,vec3(1./2.2));c=mix(c,c*c*(3.-2.*c),.22);
float gr=h(gl_FragCoord.xy*.731+fract(time*7.13)*91.)+h(gl_FragCoord.xy*.517+fract(time*3.7)*37.)-1.;c+=gr*.030*(1.-.6*l);o=vec4(c*fade,1);}`;
