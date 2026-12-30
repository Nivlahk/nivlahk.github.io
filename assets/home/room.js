// The room: desk, window, storm, candle and smoke. It is drawn by the Vertex kernels in kernels.js (see gpu.js).
// The WebGL2 shaders below draw the same room for browsers without WebGPU.
{
const $=id=>document.getElementById(id);let cv=$('gl');
const reduce=matchMedia('(prefers-reduced-motion:reduce)').matches;
const HEAD=`#version 300 es
precision highp float; precision highp sampler2D; out vec4 o;
float h1(float n){return fract(sin(n*127.1)*43758.5453);}
float h2(vec2 p){p=fract(p*vec2(.1031,.1030));p+=dot(p,p.yx+33.33);return fract((p.x+p.y)*p.x*37.);}
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+1.),f.x),f.y);}
float fb(vec2 p){float a=.5,s=0.;for(int i=0;i<5;i++){s+=a*ns(p);p=mat2(1.6,1.2,-1.2,1.6)*p;a*=.5;}return s;}
`;
const VS=`#version 300 es
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0,1);}`;

const BAKE=HEAD+`
void main(){
  vec2 p=gl_FragCoord.xy; float PH=2048./12.; float id=floor(p.y/PH), v=fract(p.y/PH)*PH; float r=h1(id+3.7), r2=h1(id*2.3+9.1);
  float jx=r*2048.; if(p.x>jx) {r=h1(id+41.);r2=h1(id*3.1+17.);}
  // a flat cut through a log: distance from a wandering heart gives the growth rings
  float x=p.x+r*4000.;
  float heart=PH*(.5+(r-.5)*1.5)+38.*(ns(vec2(x*.0016,id))-.5);
  float depth=26.+70.*r2+46.*ns(vec2(x*.0022,id*7.+2.));
  float d=length(vec2(v-heart,depth))+9.*(fb(vec2(x*.006,v*.03+id*9.))-.5)+2.*ns(vec2(x*.02,v*.25));
  // a knot on some boards bends the rings round itself
  vec2 k=vec2(p.x-(r2*1500.+250.),v-PH*(.3+.4*r)); float kd=length(k*vec2(.55,1.)); float has=step(.55,h1(id*5.7+2.));
  d+=has*34.*exp(-kd*kd/900.);
  float ring=fract(d*.105); float late=smoothstep(.25,.92,ring)*(1.-smoothstep(.93,1.,ring));
  float fine=ns(vec2(x*.012,v*1.7+id*31.)), fibre=ns(vec2(x*.045,v*3.1+id*13.));
  float pore=smoothstep(.76,.9,ns(vec2(x*.05,v*1.25+id*50.)))*(.4+.6*(1.-late));
  vec3 a=mix(vec3(.235,.118,.054),vec3(.088,.038,.017),late*.85);
  a*=.72+.5*fine; a*=.88+.24*fibre; a*=.75+.5*r2; a=mix(a,a*vec3(1.15,.92,.8),fb(vec2(x*.004,v*.02)));
  a*=1.-.55*pore;
  float kn=has*exp(-kd*kd/170.); a=mix(a,vec3(.035,.013,.006),kn*.85);
  float seam=min(min(v,PH-v),abs(p.x-jx)*1.0); float gap=smoothstep(0.,3.2,seam);
  a*=mix(.12,1.,gap);
  // wear: ink stains and scratches from a schoolroom's worth of lessons
  a*=1.-.4*smoothstep(.66,.8,fb(p*.0065+7.));
  float sc=smoothstep(.985,1.,ns(vec2(dot(p,vec2(.7,.72))*.9,dot(p,vec2(-.72,.7))*.006))); a+=sc*.05;
  float h=.55+.14*(1.-late)+.10*fine-.22*pore-.5*(1.-gap)-.12*sc;
  o=vec4(sqrt(a),h);
}`;

const SCENE=HEAD+`
uniform vec2 uRes,uOff; uniform float uS,uT,uDesk,uFlash,uLit,uAmb; uniform float uEven,uEnd; float FL; uniform vec4 uWin,uSm; uniform vec3 uCan,uPtr;
uniform vec4 uPap[8]; uniform int uNp,uNb; uniform vec4 uBolt[72]; uniform float uBA,uBE; uniform vec2 uHit; uniform sampler2D uWood,uDye; uniform vec3 uSh; uniform float uLean;
float box(vec2 p,vec4 r){vec2 c=r.xy+r.zw*.5,q=abs(p-c)-r.zw*.5;return length(max(q,0.))+min(max(q.x,q.y),0.);}
const vec3 WARM=vec3(1.,.57,.26), COOL=vec3(.62,.74,1.);
uniform sampler2D uFire,uLv; float flick(){float b=textureLod(uLv,vec2(.5),7.).x*16384./1500.;return 1.6*b/(.6+b);}
// light reaching a flat surface at p with normal n
vec3 light(vec2 p,vec3 n,float gloss,bool desk){
  vec3 L=vec3(0.),V=vec3(0,0,1);
  vec2 cp=vec2(uCan.x,desk?max(uCan.y-16.,uDesk+10.):uCan.y-uCan.z); vec3 l=vec3(cp-p,desk?150.:95.); float d2=dot(l,l); l/=sqrt(d2);
  float k=uLit*flick()/(1.+d2/62000.); L+=WARM*k*(3.1*max(dot(n,l),0.)+gloss*5.*pow(max(dot(n,normalize(l+V)),0.),46.));
  // the lamp the reader carries
  l=(uEven>.5?vec3(uPtr.x-p.x,-70.,190.):vec3(uPtr.xy-p,190.)); d2=dot(l,l); l/=sqrt(d2); k=uPtr.z/(1.+d2/70000.);
  L+=vec3(1.,.66,.36)*k*(1.7*max(dot(n,l),0.)+gloss*2.2*pow(max(dot(n,normalize(l+V)),0.),60.));
  // lightning: the window's panes thrown across the desk
  if(FL>.002){
    if(desk){float dy=p.y-uDesk; vec2 q=vec2((p.x-uWin.x+dy*.42)/uWin.z,dy/(uWin.w*1.25)); vec2 g=abs(fract(q*vec2(3.,2.))-.5);
      float s=.02+.05*clamp(q.y,0.,1.); float in_=smoothstep(-s,s,q.x)*smoothstep(-s,s,1.-q.x)*smoothstep(-.02,.05,q.y)*(1.-smoothstep(.5,1.5,q.y));
      float bars=smoothstep(.5,.5-s*3.-.05,g.x)*smoothstep(.5,.5-s*2.-.05,g.y);
      vec3 fl=normalize(vec3(-.35,-.75,.6)); L+=COOL*FL*(in_*bars*3.6+.35)*(max(dot(n,fl),0.)+gloss*.8*pow(max(dot(n,normalize(fl+V)),0.),18.));
    } else L+=COOL*FL*.22;
  }
  return L+uAmb*vec3(.80,.86,1.);
}
vec4 wood(vec2 p){vec4 t=texture(uWood,p/2048.);t.rgb*=t.rgb;return t;}
vec3 woodN(vec2 p,float s){float e=1.4;return normalize(vec3((texture(uWood,(p-vec2(e,0))/2048.).a-texture(uWood,(p+vec2(e,0))/2048.).a)*s,(texture(uWood,(p-vec2(0,e))/2048.).a-texture(uWood,(p+vec2(0,e))/2048.).a)*s,1.));}
float seg(vec2 p,vec2 a,vec2 b){vec2 q=p-a,d=b-a;return length(q-d*clamp(dot(q,d)/dot(d,d),0.,1.));}
vec3 storm(vec2 p){
  vec2 q=(p-uWin.xy)/uWin.zw; float asp=uWin.z/uWin.w; vec2 u=vec2(q.x*asp,q.y);
  float t=uT*.018; float c=fb(u*vec2(2.1,3.4)+vec2(t*2.,0.)+fb(u*3.+t)*.9), c2=fb(u*vec2(4.6,7.)+vec2(t*4.,3.)+c);
  float cl=smoothstep(.25,.85,c*.7+c2*.35);
  vec3 s=mix(vec3(.010,.017,.032),vec3(.040,.052,.078),cl)*(1.1-.35*q.y);
  vec2 h=(uHit-uWin.xy)/uWin.zw; float near=exp(-2.6*length((u-vec2(h.x*asp,.12))*vec2(1.,1.3)));
  s+=FL*vec3(.50,.56,.95)*(near*1.9+.13)*(.16+1.25*cl*cl+.4*c2);
  if(uBA>.003||uBE>.003){ float core=0.,gl=0.; for(int i=0;i<72;i++){ if(i>=uNb) break; vec4 b=uBolt[i]; float w=abs(b.w)>5000.?.34:1.; vec2 e=vec2(b.z,abs(b.w)>5000.?b.w-10000.:b.w);
      float d=seg(p,b.xy,e); core=max(core,w*smoothstep(1.9*w+.7,.25,d)); gl+=w*(1.1/(1.+d*d*.09)+.16/(1.+d*d*.0035)); }
    s+=uBA*(vec3(1.,.97,1.)*core*4.5+vec3(.55,.56,1.)*min(gl,3.5)*.55);
    s+=uBE*(vec3(1.,.42,.13)*(core*1.5+min(gl,2.5)*.10)); }
  // hills, and a schoolhouse with someone still up
  float hill=.80+.055*sin(q.x*5.+.6)+.018*ns(vec2(q.x*24.,2.)); float hill2=.875-.05*sin(q.x*4.+2.3);
  vec3 hc=vec3(.007,.010,.012)+FL*vec3(.045,.055,.075);
  s=mix(s,hc*1.5,smoothstep(0.,.006,q.y-hill));
  vec2 z=(u-vec2(.235*asp,(.875-.05*sin(.235*4.+2.3))-.052)); float house=max(abs(z.x)-.062,abs(z.y-.02)-.045); float roof=max(abs(z.x)*.62+(z.y+.062)-.012*0.-.022,-(z.y+.075)); roof=max(abs(z.x)*.7+abs(z.y+.025)*1.-.052,z.y+.024);
  float bell=max(abs(z.x)-.012,abs(z.y+.085)-.022); float bt=max(abs(z.x)*1.6+(z.y+.107)-.0,-(z.y+.135)); float sil=min(min(house,roof),min(bell,bt));
  s=mix(s,hc,smoothstep(.003,0.,sil));
  for(int i=-1;i<2;i++){float w=max(abs(z.x-float(i)*.034)-.008,abs(z.y-.018)-.015);s=mix(s,vec3(1.,.50,.14)*.75,smoothstep(.003,0.,w));}
  s=mix(s,hc*.55,smoothstep(0.,.006,q.y-hill2));
  // rain
  float rn=0.; for(int i=0;i<3;i++){float f=float(i); vec2 r=vec2(u.x*(46.+f*34.)+u.y*(7.+f*3.),u.y*(2.6+f)-uT*(3.4-f*.5)); float id=floor(r.x); r.y+=h1(id+f*77.)*9.;
    float on=step(.62,h2(vec2(id,floor(r.y)))); rn+=on*smoothstep(.16,.0,abs(fract(r.x)-.5))*smoothstep(0.,.5,fract(r.y))*smoothstep(1.,.75,fract(r.y))*(1.-f*.25);}
  s+=rn*(vec3(.028,.036,.052)+FL*vec3(.22,.25,.34));
  // drops on the glass, some of them running
  for(int i=0;i<2;i++){float f=float(i),sc=17.+f*13.; vec2 g=u*sc; float col=floor(g.x); g.y-=uT*(.05+.22*step(.7,h1(col+f*9.)))*(1.+.7*sin(uT*.7+col)*0.); vec2 id=floor(g),c0=vec2(.3+.4*h2(id+f),.5); vec2 e=(fract(g)-c0)*vec2(1.,.72);
    float r=.05+.12*h2(id+4.); float dd=length(e); float m=step(.5,h2(id+11.))*smoothstep(r,r-.06,dd); s=mix(s,s*.75+(vec3(.05,.065,.09)+FL*vec3(.5,.55,.75))*smoothstep(-.1,.14,e.y),m*.75);}
  // the candle, caught in the glass
  vec2 g=p-vec2(uCan.x+16.,uCan.y-uCan.z-22.); s+=uLit*WARM*(.22*exp(-dot(g*vec2(1.,.45),g*vec2(1.,.45))/60.)+.05*exp(-length(g)/60.));
  return s;
}
vec3 paper(vec2 p,int i,vec4 r){
  float f=fb(p*.55+float(i)*31.), b=fb(p*.011+float(i)*17.), fibre=ns(vec2(p.x*.07+p.y*.02,p.y*.9))*ns(vec2(p.x*.9,p.y*.06));
  float e=-box(p,r); vec3 c=vec3(.80,.66,.42); c*=.90+.10*f+.12*fibre; c=mix(c,vec3(.62,.43,.22),smoothstep(.45,.85,b)*.35); c=mix(vec3(.50,.32,.15),c,.45+.55*smoothstep(0.,46.,e+14.*(b-.5)));
  float sp=smoothstep(.80,.90,ns(p*.045+float(i)*9.)*.65+f*.42); return mix(c,c*vec3(.80,.62,.45),sp*.5);
}
void main(){
  vec2 p=vec2(gl_FragCoord.x,uRes.y-gl_FragCoord.y)/uS+uOff; FL=uFlash*(uEven>.5?1.-smoothstep(uEnd-150.,uEnd-8.,p.y):1.); vec3 c; bool desk=p.y>uDesk;
  if(desk){ // desk top
    vec2 wp=p-vec2(0.,uDesk); vec4 w=wood(wp); vec3 n=woodN(wp,2.6); float gl=.10*smoothstep(.45,.7,w.a);
    vec3 L=light(p,n,0.,true), G=light(p,n,gl,true)-L; c=w.rgb*L+G*.75;
    c*=mix(.35,1.,smoothstep(0.,26.,wp.y)); c+=w.rgb*.8*smoothstep(3.,0.,abs(wp.y-3.))*(uLit*WARM*exp(-abs(p.x-uCan.x)/260.)+FL*COOL);
  } else { // plaster wall with a panelled rail
    float pl=fb(p*.021)*.6+fb(p*.16)*.4; float e=1.5; vec3 n=normalize(vec3(fb((p-vec2(e,0.))*.11)-fb((p+vec2(e,0.))*.11),fb((p-vec2(0.,e))*.11)-fb((p+vec2(0.,e))*.11),1.15));
    vec3 a=vec3(.105,.135,.115)*(.72+.55*pl); c=a*light(p,n,0.,false)*1.15;
    c*=mix(.42,1.,smoothstep(0.,60.,uDesk-p.y));
  }
  // window
  float wd=box(p,uWin); if(!desk){ c*=1.-.62*exp(-max(box(p,uWin+vec4(-20.,-8.,28.,34.)),0.)/18.);
    vec4 sill=vec4(uWin.x-22.,uWin.y+uWin.w-4.,uWin.z+44.,20.); 
    if(wd<0.){
      float rim=22.; vec4 in_=uWin+vec4(rim,rim,-2.*rim,-2.*rim); vec2 q=(p-in_.xy)/in_.zw; float bx=1e3; 
      bx=min(abs(q.x-1./3.),abs(q.x-2./3.))*in_.z; float by=abs(q.y-.5)*in_.w; float bar=min(bx-5.,by-(6.)); float inn=box(p,in_);
      float g=max(inn,-bar); // <0 on glass
      if(g<0.){ c=storm(p); c*=.45+.55*smoothstep(0.,16.,-g); }
      else { bool vert=(inn>0.)?(q.x<0.||q.x>1.)&&(p.y>in_.y-rim*.0&&q.y>-.0&&q.y<1.):bx-5.<by-6.; vec2 wp=vert?p.yx+vec2(300.,40.):p+vec2(90.,610.); vec4 w=wood(wp*vec2(1.,.62)); 
        float prof=smoothstep(0.,7.,g); vec3 n=normalize(vec3(0.,0.,1.)+vec3(woodN(wp,1.6).xy,0.)); c=w.rgb*1.55*light(p,n,0.,false); c*=.45+.62*prof; c+=COOL*FL*.35*(1.-prof)*w.rgb*6.; c*=.7+.3*smoothstep(0.,5.,-wd); }
    }
    float sd=box(p,sill); if(sd<0.){vec4 w=wood(p+vec2(0.,900.)); c=w.rgb*1.8*light(p,vec3(0.,-.35,.93),0.,false)*(.55+.75*smoothstep(sill.w,0.,p.y-sill.y)); c+=w.rgb*COOL*FL*3.*smoothstep(8.,0.,p.y-sill.y);}
  }
  vec2 k=p-uCan.xy; float H=uCan.z;
  c+=uLit*flick()*WARM*.15*exp(-length((k+vec2(0.,H+24.))*vec2(1.,.85))/62.);
  // sheets of paper, and the book on its cover
  for(int i=0;i<8;i++){ if(i>=uNp) break; vec4 r=uPap[i]; bool bk=i<2; vec4 cov=bk?r+vec4(-15.,-13.,34.,29.):r; float d=box(p,cov); if(d>90.) continue;
    vec2 away=normalize(cov.xy+cov.zw*.5-uCan.xy+.01)*(bk?18.:9.); float sh=box(p-away,cov); c*=1.-(bk?.74:.62)*(1.-smoothstep(-6.,bk?46.:26.,sh)); 
    if(d<0.){
      vec3 L=light(p,vec3(0.,0.,1.),0.,true); L=min(L,vec3(2.1)); float dd=box(p,r);
      if(bk&&dd>0.){ vec2 q=p-(r.xy+r.zw); float o2=max(p.x-(r.x+r.z),p.y-(r.y+r.w)); float blk=box(p,r+vec4(0.,0.,12.,9.)); 
        if(blk<0.&&p.x>r.x&&p.y>r.y){float ln=.55+.45*step(.42,fract(o2/3.)); c=vec3(.70,.55,.33)*ln*L*.62;}
        else {float cl=.75+.5*ns(p*vec2(.9,.12))*ns(p*vec2(.12,.9)); c=vec3(.24,.028,.016)*cl*(L+.12)*(.7+.5*smoothstep(0.,4.,-d));} }
      else { float lm=dot(L,vec3(.4,.45,.15)); L=vec3(.70,.625,.53)+(vec3(1.,.86,.66)*.62)*(1.-exp(-lm*.75))+COOL*FL*.22; c=paper(p,i,r)*L*1.06; if(bk) c*=.86+.14*smoothstep(0.,34.,p.x-r.x); }
    } }
  // the dish's shadow, softer the higher it is held
  {vec2 g=(p-uSh.xy)*vec2(.018,.06)/(1.+uSh.z*1.6); float q=exp(-dot(g,g)*1.2); c*=1.-.75*q/(1.+uSh.z*2.5);}
  c*=1.06; c=(c*(2.51*c+.03))/(c*(2.43*c+.59)+.14); c=pow(clamp(c,0.,1.),vec3(1./2.2)); c+=(h2(gl_FragCoord.xy+fract(uT)*61.)-.5)/200.; o=vec4(c,1.);
}
`;
const LAYER=SCENE.slice(0,SCENE.indexOf('void main(){'))+`
#define OV(col,al) {float z_=clamp(al,0.,1.);c=mix(c,col,z_);A=mix(A,1.,z_);}
void main(){
  vec2 p=vec2(gl_FragCoord.x,uRes.y-gl_FragCoord.y)/uS+uOff; vec3 c=vec3(0.),hl=vec3(0.); float A=0.;
  // candle
  vec2 k=p-uCan.xy; float H=uCan.z, R=15.; 
  if(abs(k.x)<170.&&k.y>-H-190.&&k.y<80.){
    // brass dish and finger ring
    vec2 q=vec2(k.x,k.y-2.)/vec2(47.,12.5); float d=length(q); float rg=abs(length((k-vec2(55.,0.))*vec2(1.,1.35))-12.);
    vec3 brass=vec3(.55,.30,.075); float env=.18+.9*pow(.5+.5*sin(k.x*.11+1.2),5.)+.35*smoothstep(.2,-.9,q.y); vec3 bl=(uLit*flick()*WARM*2.+uFlash*COOL*1.6+uAmb+uPtr.z*.25);
    OV(brass*bl*(.25+.8*smoothstep(3.4,0.,rg-1.)),smoothstep(3.6,2.6,rg));
    vec2 q2=vec2(k.x,k.y-6.)/vec2(47.,12.5); OV(brass*.35*bl*env,smoothstep(1.03,.98,length(q2)));
    OV(brass*bl*env*(d>.86?1.7:.62+.5*d),smoothstep(1.02,.98,d));
    float so=max(abs(k.x)-20.,abs(k.y+9.)-9.); OV(brass*bl*(.25+1.2*pow(max(1.-abs(k.x+6.)/20.,0.),2.)),smoothstep(1.,-1.,so));
    // wax, with runs down its sides
    float yy=-k.y, run=0.; for(int i=0;i<5;i++){float f=float(i),x0=(h1(f+2.)-.5)*30.,len=18.+58.*h1(f+8.); float in1=step(H-len,yy); run=max(run,exp(-pow((k.x-x0)/4.2,2.))*mix(exp(-pow((yy-(H-len))/6.,2.)),1.,in1)*step(yy,H));}
    float ed=R+2.2*run*smoothstep(.0,1.,abs(k.x)/R)+.7*ns(vec2(yy*.05,k.x>0.?1.:5.)); float top=H-3.*(1.-pow(k.x/R,2.))*.0+2.*ns(vec2(k.x*.16,3.)); 
    float body=max(abs(k.x)-ed,max(-yy+14.,yy-top)); if(body<1.){ float nx=clamp(k.x/ed,-1.,1.); float cyl=sqrt(1.-nx*nx*.98); float glow=exp(-(H-yy)/34.);
      vec3 wax=vec3(.86,.76,.56); vec3 l=wax*(uLit*flick()*(WARM*(.34+.35*cyl)+vec3(1.,.62,.28)*glow*(1.6+.8*cyl))+uAmb*(1.+cyl)+uFlash*COOL*(.25+1.1*smoothstep(.1,-1.,nx)*1.)+uPtr.z*.2*WARM*cyl); l*=1.+.35*run*(1.-abs(nx))-.18*smoothstep(.2,.8,run)*smoothstep(0.,1.,nx);
      OV(l,smoothstep(1.,-.5,body)); }
    vec2 e=(k+vec2(0.,H-.5))/vec2(R+.4,4.2); float pool=length(e); OV((pool>.82?vec3(1.,.80,.52):vec3(1.,.60,.25))*(uLit*flick()*1.15+uAmb*1.2+uFlash*.7),smoothstep(1.04,.97,pool));
    // wick and flame
    vec2 wk=k+vec2(0.,H); float wx=abs(wk.x-1.6*smoothstep(0.,-14.,wk.y)); float wick=max(wx-1.2,max(wk.y-1.,-wk.y-13.)); OV(vec3(.012,.008,.006)+vec3(1.,.22,.03)*smoothstep(-8.,-13.,wk.y)*(uLit*1.2+(1.-uLit)*smoothstep(.0,1.,uLit+.0)),smoothstep(.8,-.4,wick));
    { vec2 hc=wk+vec2(0.,24.); float hd=length(hc*vec2(1.,.8)); hl+=uLit*flick()*WARM*.42*exp(-hd/17.); }
  }
  {vec2 g=vec2((p.x-uCan.x)*1.25+80.,30.-(p.y-uCan.y+uCan.z)*1.25); const float E=.16;
   if(g.x>2.&&g.x<158.&&g.y>2.&&g.y<198.){vec2 f=texture(uFire,g/vec2(160.,200.)).xy; if(f.x>E*.3){float sk=smoothstep(E*.55,E*1.15,f.x),y=min(f.y,1.3)*sk*(.62+.38*smoothstep(E,E*3.4,f.x));
    vec3 q=vec3(2.7*smoothstep(0.,.34,y),.1*smoothstep(0.,.2,y)+1.55*smoothstep(.1,.98,y),.92*smoothstep(.36,1.18,y)); float lo=1.-smoothstep(6.,30.,length(vec2(g.x-80.8,(g.y-34.)*.8)));
    float bl=sk*lo*(1.-smoothstep(E*1.8,E*4.,f.x)*.7)*(1.-smoothstep(.05,.45,y)); q+=vec3(.04,.15,.85)*bl; OV(q,max(smoothstep(.02,.5,y)*.97,bl*.55));}}}
  c=max(c,0.)/max(A,1e-3)*1.06; c=(c*(2.51*c+.03))/(c*(2.43*c+.59)+.14); c=pow(clamp(c,0.,1.),vec3(1./2.2)); vec3 g=1.-exp(-hl*1.1); o=vec4(c*A+g*(1.-A*.6),max(A,max(g.r,max(g.g,g.b))*.55));
}`;

const MIST=SCENE.slice(0,SCENE.indexOf('void main(){'))+`uniform vec2 uRes2; uniform float uC,uB;
void main(){vec2 q=gl_FragCoord.xy+vec2(0.,uB); if(q.y>uRes2.y){o=vec4(0);return;} float d=texelFetch(uDye,ivec2(q),0).r,k=(1.-exp(-d*1.05))*.72*smoothstep(0.,.06,q.y/uRes2.y); vec2 p=vec2(q.x,uRes2.y-q.y)*uC;
  float m=uLit*flick()*(.1+.85*exp(-length(p-uCan.xy+vec2(0.,uCan.z+20.))/85.)); vec3 c=vec3(.17,.187,.215)*(1.+uAmb*2.)+m*vec3(1.,.66,.4)+uFlash*vec3(.71,.79,.95); c*=1.06; c=(c*(2.51*c+.03))/(c*(2.43*c+.59)+.14); o=vec4(pow(clamp(c,0.,1.),vec3(1./2.2))*k+(h2(q)-.5)/255.,k);}`;

function fallback(why){document.documentElement.classList.add('flat');cv.remove();$('fx').remove();$('mist').remove();$('say').textContent='';console.warn(why);}
function glRoom(lite=false){
  const gl=cv.getContext('webgl2',{alpha:true,antialias:false,powerPreference:'low-power'});
  if(!gl)return null;
  const prog=fs=>{const p=gl.createProgram();for(const [t,s] of [[gl.VERTEX_SHADER,VS],[gl.FRAGMENT_SHADER,fs]]){const h=gl.createShader(t);gl.shaderSource(h,s);gl.compileShader(h);if(!gl.getShaderParameter(h,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(h));gl.attachShader(p,h);}
    gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));const u={};return {p,u:n=>n in u?u[n]:(u[n]=gl.getUniformLocation(p,n))};};
  const vao=gl.createVertexArray();gl.bindVertexArray(vao);
  const tex=(w,h,i,f,t,filt,wrap)=>{const x=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,x);gl.texImage2D(gl.TEXTURE_2D,0,i,w,h,0,f,t,null);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,filt);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,wrap);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,wrap);const b=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,b);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,x,0);return {x,b,w,h};};
  const to=(t,P)=>{gl.bindFramebuffer(gl.FRAMEBUFFER,t?t.b:null);gl.viewport(0,0,t?t.w:cv.width,t?t.h:cv.height);gl.useProgram(P.p);};
  const bind=(P,n,x,i)=>{gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,x);gl.uniform1i(P.u(n),i);};
  const draw=()=>gl.drawArrays(gl.TRIANGLES,0,3);

  // wood, once
  const wood=tex(2048,2048,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,gl.LINEAR_MIPMAP_LINEAR,gl.MIRRORED_REPEAT);
  const B=prog(BAKE);to(wood,B);draw();gl.bindTexture(gl.TEXTURE_2D,wood.x);gl.generateMipmap(gl.TEXTURE_2D);
  const S=prog(SCENE),Y=lite?null:prog(LAYER),Z=lite?null:prog(MIST),mi=$('mist'),m2=mi.getContext('2d'),fx=$('fx'),f2=fx.getContext('2d');

  // smoke: a small incompressible fluid, solved every frame
  let sim=null,cell=1,GW=0,GH=0;
  if(!lite&&(gl.getExtension('EXT_color_buffer_float')||gl.getExtension('EXT_color_buffer_half_float'))){
    const H=HEAD+`uniform sampler2D uV,uX,uD;uniform vec2 px,G;uniform float dt,uT,src,lit,k;uniform vec4 uM,uW,uP;\nfloat sg(vec2 p,vec2 a,vec2 b){vec2 q=p-a,d=b-a;return length(q-d*clamp(dot(q,d)/(dot(d,d)+1e-4),0.,1.));}\n`; // uW: wick now, wick before · uP: wick velocity, lift, width
    const adv=H+`uniform float fade;void main(){vec2 u=gl_FragCoord.xy*px;vec2 v=texture(uV,u).xy;v=texture(uV,u-.5*dt*v/G).xy;vec2 q=u-dt*v/G;vec2 e=step(vec2(0.),q)*step(q,vec2(1.));o=texture(uX,q)*fade*e.x*e.y;}`;
    const frc=H+`float cu(vec2 u){return texture(uV,u+vec2(px.x,0)).y-texture(uV,u-vec2(px.x,0)).y-texture(uV,u+vec2(0,px.y)).x+texture(uV,u-vec2(0,px.y)).x;}
    void main(){vec2 g=gl_FragCoord.xy,u=g*px;vec2 v=texture(uV,u).xy;float c=cu(u),up=clamp((g.y-uW.y)/(224.*k),0.,1.);vec2 e=vec2(abs(cu(u+vec2(px.x,0)))-abs(cu(u-vec2(px.x,0))),abs(cu(u+vec2(0,px.y)))-abs(cu(u-vec2(0,px.y))));e/=length(e)+1e-3;
    v+=dt*2.*vec2(e.y,-e.x)*clamp(c,-30.,30.);v.y+=dt*min(texture(uD,u).r,3.)*70.*k;float n=sg(g,uW.zw+vec2(0,4.*k),uW.xy+vec2(0,4.*k)),q=exp(-n*n/(14.*k*k));v+=dt*q*k*vec2(130.*(ns(vec2(uT*2.3,1.))-.5),lit*520.+src*16.);
    q=exp(-n*n/(60.*k*k))*min(dt*14.,.6);v+=(uP.xy-v)*q*min(abs(uP.xy)/(20.*k),1.);v+=dt*k*vec2(62.*(ns(vec2(uT*.33+g.x*.012/k,g.y*.016/k))-.5),26.*(ns(vec2(g.x*.014/k+30.,g.y*.014/k-uT*.3))-.5));
    vec2 m=g-uM.xy;v+=uM.zw*exp(-dot(m,m)/(90.*k*k));if(g.y>uW.y)v.y+=dt*48.*k*exp(-pow((g.x-uW.x)/(13.*k),2.))*(1.-up*.6);o=vec4(clamp(v*(1.-dt*.42),-160.,160.),0,0);}`;
    const div=H+`void main(){vec2 u=gl_FragCoord.xy*px;o=vec4(.5*(texture(uV,u+vec2(px.x,0)).x-texture(uV,u-vec2(px.x,0)).x+texture(uV,u+vec2(0,px.y)).y-texture(uV,u-vec2(0,px.y)).y));}`;
    const jac=H+`void main(){vec2 u=gl_FragCoord.xy*px;vec2 b=min(u,1.-u);float t=b.x<px.x||b.y<px.y?0.:1.;o=vec4(t*.25*(texture(uX,u+vec2(px.x,0)).r+texture(uX,u-vec2(px.x,0)).r+texture(uX,u+vec2(0,px.y)).r+texture(uX,u-vec2(0,px.y)).r-texture(uD,u).r));}`;
    const grd=H+`void main(){vec2 u=gl_FragCoord.xy*px;vec4 v=texture(uV,u);v.xy-=.5*vec2(texture(uX,u+vec2(px.x,0)).r-texture(uX,u-vec2(px.x,0)).r,texture(uX,u+vec2(0,px.y)).r-texture(uX,u-vec2(0,px.y)).r);o=v;}`;
    const ink=H+`uniform float zoom;void main(){vec2 u=gl_FragCoord.xy*px,g=u*G,f=(g-uW.xy)*zoom+vec2(80.,30.);float q=sg(g,uW.zw+vec2(0,uP.z),uW.xy+vec2(0,uP.z)),e=0.;if(f.x>1.&&f.y>1.&&f.x<159.&&f.y<198.){vec2 z=texture(uD,f/vec2(160.,200.)).xy;e=z.y*(1.-smoothstep(.04,.128,z.x))*9.;}o=texture(uX,u)+dt*(src*exp(-q*q/uP.w)+e);}`;
    sim={A:prog(adv),F:prog(frc),D:prog(div),J:prog(jac),R:prog(grd),I:prog(ink)};
  }
  const fitAir=(w,h)=>{if(!sim)return;const c=Math.max(2.6,Math.sqrt(w*h/68000)),a=2*Math.ceil(w/c/2),b=2*Math.ceil(h/c/2);if(a===GW&&b===GH&&Math.abs(c-cell)<.02)return;
    const old=[sim.v,sim.p,sim.k].filter(Boolean).flatMap(p=>[p.a,p.b]).concat(sim.d||[]);old.forEach(t=>{gl.deleteTexture(t.x);gl.deleteFramebuffer(t.b);});GW=a;GH=b;cell=c;
    const mk=(w,h)=>{const t=tex(w,h,gl.RGBA16F,gl.RGBA,gl.HALF_FLOAT,gl.LINEAR,gl.CLAMP_TO_EDGE);gl.viewport(0,0,w,h);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT);return t;},pair=(w,h)=>({a:mk(w,h),b:mk(w,h),flip(){[this.a,this.b]=[this.b,this.a];}});
    sim.v=pair(a,b);sim.p=pair(a,b);sim.d=mk(a,b);sim.k=pair(a*2.5,b*2.5);};
  const FW=160,FH=200; let fire=null;
  if(sim){const mk=()=>tex(FW,FH,gl.RGBA16F,gl.RGBA,gl.HALF_FLOAT,gl.LINEAR,gl.CLAMP_TO_EDGE),pair=()=>({a:mk(),b:mk(),flip(){[this.a,this.b]=[this.b,this.a];}});
    const H=HEAD+`uniform sampler2D uV,uX,uD;uniform vec2 px;uniform float dt,uT;uniform vec4 uM,A,B,C;const vec2 G=vec2(160.,200.),K=vec2(80.,30.);const float E=.16;
#define V(a,b) texelFetch(uV,clamp(I+ivec2(a,b),ivec2(0),ivec2(159,199)),0)
#define X(a,b) texelFetch(uX,clamp(I+ivec2(a,b),ivec2(0),ivec2(159,199)),0)
`;
    // A: rise, draft, rough, spread · B: wick velocity, moved · C: fuel, soot, thin, fat
    const heat=H+`float cu(ivec2 I){return V(1,0).y-V(-1,0).y-V(0,1).x+V(0,-1).x;}
    void main(){ivec2 I=ivec2(gl_FragCoord.xy);vec2 f=gl_FragCoord.xy,v=V(0,0).xy;float m=X(0,0).x;v.y+=dt*A.x*(m>E?1.-.55*(m-E)/(1.-E):m/E);
    float c=cu(I);vec2 e=vec2(abs(cu(I+ivec2(1,0)))-abs(cu(I-ivec2(1,0))),abs(cu(I+ivec2(0,1)))-abs(cu(I-ivec2(0,1))));v+=vec2(e.y,-e.x)*dt*5.*clamp(c,-120.,120.)/(length(e)+.01);
    float q=ns(vec2(f.x*.035+uT*1.3,f.y*.03-uT*2.1))-.5,p=ns(vec2(f.x*.03-uT*1.7,f.y*.035+uT*1.1+40.))-.5;v+=dt*vec2(A.y+q*A.z-v.x*.6,p*A.z*.7-v.y*.6);
    v+=uM.zw*exp(-dot(f-uM.xy,f-uM.xy)/160.);float s=abs(f.x-K.x)<18.5&&f.y<K.y?1.:0.;if(abs(f.x-K.x-.8)<1.3&&f.y>=K.y&&f.y<K.y+13.)s=.6;o=vec4(clamp(mix(v,B.xy,s),vec2(-900.),vec2(900.,1400.)),0,0);}`;
    const swell=H+`uniform float puff;void main(){ivec2 I=ivec2(gl_FragCoord.xy);vec2 f=gl_FragCoord.xy-.5;vec2 q=(f-K-vec2(.3,9.))/vec2(7.,9.);o=vec4(.5*(V(1,0).x-V(-1,0).x+V(0,1).y-V(0,-1).y)-puff*exp(-dot(q,q))*smoothstep(.02,.5,X(0,0).x));}`;
    const press=H+`void main(){ivec2 I=ivec2(gl_FragCoord.xy);if(I.x<1||I.y<1||I.x>158||I.y>198){o=vec4(0);return;}o=vec4(.25*(X(1,0).x+X(-1,0).x+X(0,1).x+X(0,-1).x-texelFetch(uD,I,0).x));}`;
    const settle=H+`void main(){ivec2 I=ivec2(gl_FragCoord.xy);o=vec4(V(0,0).xy-.5*vec2(X(1,0).x-X(-1,0).x,X(0,1).x-X(0,-1).x),0,0);}`;
    const burn=H+`void main(){vec2 f=gl_FragCoord.xy,u=f+B.zw;vec2 v=texture(uV,u/G).xy;v=texture(uV,(u-.5*dt*v)/G).xy;u-=dt*v;float m=0.,s=0.;if(u.x>1.&&u.y>1.&&u.x<159.&&u.y<199.){vec2 z=texture(uX,u/G).xy;ivec2 I=ivec2(u);
    float r=.125*(X(3,0).x+X(-3,0).x+X(0,3).x+X(0,-3).x+X(2,2).x+X(-2,2).x+X(2,-2).x+X(-2,-2).x);m=mix(z.x,r,A.w);s=z.y;}
    m*=1.-dt*C.z;float rich=smoothstep(E*1.05,E*1.9,m),lean=1.-smoothstep(E*.45,E*1.1,m);s+=dt*C.y*rich*(1.35-s);s*=1.-min(dt*(26.*(1.-rich)*(1.-lean)+16.*lean),.9);
    vec2 q=(f-K-vec2(.8,8.))/vec2(C.w,6.5);m=max(m,C.x*exp(-dot(q,q)));if(f.y<K.y&&abs(f.x-K.x)<18.5){m=0.;s=0.;}o=vec4(min(m,1.),max(s,0.),0,0);}`;
    const tally=H+`void main(){ivec2 I=ivec2(gl_FragCoord.xy)+ivec2(16,24);vec2 z=X(0,0).xy;o=vec4(z.y*smoothstep(E*.5,E,z.x));}`;
    const adv=H+`void main(){vec2 u=gl_FragCoord.xy+B.zw;u-=dt*texture(uV,u/G).xy;vec2 e=step(vec2(0.),u)*step(u,G);o=texture(uX,u/G)*.999*e.x*e.y;}`;
    fire={v:pair(),p:pair(),f:pair(),d:mk(),l:tex(128,128,gl.RGBA16F,gl.RGBA,gl.HALF_FLOAT,gl.LINEAR_MIPMAP_LINEAR,gl.CLAMP_TO_EDGE),A:prog(adv),H:prog(heat),S:prog(swell),P:prog(press),R:prog(settle),B:prog(burn),T:prog(tally)};}
  function flame(q){const F=fire,f=q.fire,n=Math.max(1,Math.min(5,Math.round(q.dt/.0056))),h=q.dt/n,u={dt:h,uT:q.T,A:[f.rise,f.draft,f.rough,Math.min(.85,f.spread*h/.0056)],B:[q.mx/q.dt*1.25,-q.my/q.dt*1.25,q.mx*1.25/n,-q.my*1.25/n],C:[f.fuel,f.soot,f.thin,f.fat],uM:[f.stir[0],f.stir[1],f.stir[2]/n,f.stir[3]/n]};
    for(let k=0;k<n;k++){pass(F.A,F.v.b,{uV:F.v.a,uX:F.v.a},u);F.v.flip();pass(F.H,F.v.b,{uV:F.v.a,uX:F.f.a},u);F.v.flip();pass(F.S,F.d,{uV:F.v.a,uX:F.f.a},{puff:f.puff});for(let i=0;i<14;i++){pass(F.P,F.p.b,{uX:F.p.a,uD:F.d},{});F.p.flip();}
      pass(F.R,F.v.b,{uV:F.v.a,uX:F.p.a},{});F.v.flip();pass(F.B,F.f.b,{uV:F.v.a,uX:F.f.a},u);F.f.flip();}
    pass(F.T,F.l,{uX:F.f.a},{});gl.bindTexture(gl.TEXTURE_2D,F.l.x);gl.generateMipmap(gl.TEXTURE_2D);}
  const pass=(P,t,tx,f)=>{to(t,P);gl.uniform2f(P.u('px'),1/t.w,1/t.h);let i=0;for(const n in tx)bind(P,n,tx[n].x,i++);for(const n in f){const a=f[n];if(Array.isArray(a))gl.uniform4f(P.u(n),...a);else gl.uniform1f(P.u(n),a);}draw();};
  function step(q){const {dt,lit,src,stir}=q,k=2.3214/cell,wx=q.wick[0]/cell,wy=GH-q.wick[1]/cell,s=sim,V=s.v,K=s.k;
    const c={dt,uT:q.T,src,lit,k,uW:[wx,wy,wx-q.mx/cell,wy+q.my/cell],uP:[q.mx/cell/dt,-q.my/cell/dt,(12+31*lit)/cell,(2.2+.6*lit)*k*k],uM:[stir[0]/cell,GH-stir[1]/cell,stir[2]*k,-stir[3]*k],zoom:cell*1.25};
    for(const n of ['A','F','D','J','R','I']){gl.useProgram(s[n].p);gl.uniform2f(s[n].u('G'),GW,GH);}
    pass(s.A,V.b,{uV:V.a,uX:V.a},{dt,fade:.999});V.flip();pass(s.F,V.b,{uV:V.a,uD:K.a},c);V.flip();
    pass(s.D,s.d,{uV:V.a},{});for(let i=0;i<16;i++){pass(s.J,s.p.b,{uX:s.p.a,uD:s.d},{});s.p.flip();}pass(s.R,V.b,{uV:V.a,uX:s.p.a},{});V.flip();
    pass(s.A,K.b,{uV:V.a,uX:K.a},{dt,fade:Math.exp(-dt*.13)});K.flip();pass(s.I,K.b,{uX:K.a,uD:fire.f.a},c);K.flip();flame(q);}

  function uni(q,P,w,h,ox,oy){to(null,P);const u=P.u,f=(n,...v)=>gl['uniform'+v.length+'f'](u(n),...v);f('uRes',w,h);f('uOff',ox,oy);f('uS',q.k);f('uT',q.sky);f('uDesk',q.desk);f('uFlash',q.flash);f('uLit',q.lit);f('uAmb',q.amb);
    f('uWin',...q.win);f('uCan',...q.can);f('uPtr',...q.ptr);gl.uniform4fv(u('uPap'),q.pap.flat());gl.uniform1i(u('uNp'),q.pap.length);gl.uniform1i(u('uNb'),q.nb);gl.uniform4fv(u('uBolt'),q.bolt);f('uBA',q.ba);f('uBE',q.be);f('uHit',...q.hit);f('uSh',...q.sh);
    bind(P,'uWood',wood.x,0);bind(P,'uDye',sim&&sim.k?sim.k.a.x:wood.x,1);bind(P,'uFire',fire?fire.f.a.x:wood.x,2);bind(P,'uLv',fire?fire.l.x:wood.x,3);}
  function render(q){const {x,y,w,h}=q.layer,lw=Math.min(w,cv.width),lh=Math.min(h,cv.height);
    uni(q,Y,lw,lh,x,y);gl.viewport(0,0,lw,lh);draw();if(fx.width!==w||fx.height!==h){fx.width=w;fx.height=h;}else f2.clearRect(0,0,w,h);f2.drawImage(cv,0,cv.height-lh,lw,lh,0,0,lw,lh);
    if(sim&&sim.k&&q.smoky){const w=Math.min(GW*2.5,cv.width),h=Math.min(GH*2.5,cv.height);if(mi.width!==GW*2.5||mi.height!==GH*2.5){mi.width=GW*2.5;mi.height=GH*2.5;}else m2.clearRect(0,0,mi.width,mi.height);mi.style.width=GW*cell+'px';mi.style.height=GH*cell+'px';
      // the drawing surface can be shorter than the smoke, so it is copied over in strips
      for(let b=0;b<GH*2.5;b+=h){uni(q,Z,w,h,0,0);gl.uniform1f(Z.u('uC'),cell/2.5);gl.uniform2f(Z.u('uRes2'),GW*2.5,GH*2.5);gl.uniform1f(Z.u('uB'),b);gl.viewport(0,0,w,h);draw();m2.drawImage(cv,0,cv.height-h,w,h,0,GH*2.5-b-h,w,h);}}
    uni(q,S,cv.width,cv.height,0,q.y-q.OS);draw();}
  // phones: one stretch of the page, drawn at whatever size the canvas is
  const plain=(q,y)=>{uni(q,S,cv.width,cv.height,0,y);const u=S.u;gl.uniform1f(u('uEven'),1);gl.uniform1f(u('uEnd'),q.end);draw();};
  return {name:'webgl',plain,smoke:!!sim,most:3.2e6,fitAir,step,render,busy:()=>false,lost:new Promise(r=>cv.addEventListener('webglcontextlost',e=>{e.preventDefault();r();}))};
}

// ---- phones: no candle, fire or smoke. The desk and its papers are drawn once into still pictures that scroll like any
// other image; only the window at the top stays alive, and only while it is on screen.
function phoneRoom(){
  document.documentElement.classList.add('phone','baking');const eng=glRoom(true);if(!eng)return fallback('no graphics');
  const room=$('room'),tiles=[],TILE=900,bolt=new Float32Array(288);let W=0,k=1,live=Math.min(devicePixelRatio||1,1.5),geo=null,key='',job=0,sky=0,T=0,flash=0,ba=0,be=0,nb=0,hit=[0,0],pulses=[],next=2,still=reduce,last=0,slow=0,count=0;
  const rect=e=>{const r=e.getBoundingClientRect();return [r.left+scrollX,r.top+scrollY,r.width,r.height];};
  const state=k=>({k,sky,T,desk:geo.desk,flash,lit:0,amb:.2,win:geo.win,can:[-900,-900,1],ptr:[W*.5,0,1],pap:geo.pap,bolt,nb,ba,be,hit,sh:[-9999,-9999,0],end:geo.end});
  function paint(){cv.width=Math.round(W*live);cv.height=Math.round(geo.end*live);eng.plain(state(cv.width/W),0);}
  function lay(){W=document.documentElement.clientWidth;const sc=rect($('scene')),win=rect($('win')),pap=[...document.querySelectorAll('[data-paper]')].map(rect),H=Math.ceil(rect(document.body)[3]),now=JSON.stringify([W,H,win,pap].flat(2).map(Math.round));
    if(now===key)return;key=now;geo={win,desk:win[1]+win[3]+34,pap,end:Math.round(pap[0][1]>win[1]+win[3]?pap[0][1]-24:Math.max(sc[1]+sc[3],pap[0][1]+pap[0][3])+44),H};cv.style.width=W+'px';cv.style.height=geo.end+'px';bake(++job);}
  function bake(id){k=Math.min(devicePixelRatio||1,2);const n=Math.ceil(geo.H/TILE),had=[flash,ba,be];
    while(tiles.length>n)tiles.pop().remove();while(tiles.length<n){const t=document.createElement('canvas');t.className='tile';room.prepend(t);tiles.push(t);}
    let i=0;const one=()=>{if(id!==job)return;const h=Math.min(TILE,geo.H-i*TILE),t=tiles[i];cv.width=t.width=Math.round(W*k);cv.height=t.height=Math.round(h*k);t.style.cssText=`top:${i*TILE}px;width:${W}px;height:${h}px`;
      const q=state(cv.width/W);q.flash=q.ba=q.be=0;eng.plain(q,i*TILE);t.getContext('2d').drawImage(cv,0,0);paint();if(++i<n)requestAnimationFrame(one);else document.documentElement.classList.remove('baking');};one();}
  function strike(x){const s=boltFor(geo.win,x);nb=s.nb;bolt.set(s.bolt);hit=s.hit;pulses=[[T,1],[T+.42,.7]];next=T+5+Math.random()*9;wake();}
  let awake=false;const wake=()=>{if(!awake){awake=true;last=0;requestAnimationFrame(frame);}};
  function frame(t){const seen=geo&&scrollY<geo.end&&!document.hidden;if(!seen||still&&!pulses.length){awake=false;return;}requestAnimationFrame(frame);if(last&&t-last<30)return; // thirty pictures a second is plenty for rain
    const dt=last?Math.min(.1,(t-last)/1000):.033;last=t;T+=dt;if(!still)sky+=dt;if(!still&&T>next)strike();
    const f=glowOf(pulses,T);[flash,ba,be]=f;if(pulses.length&&T-pulses.at(-1)[0]>3)pulses=[];if(document.documentElement.classList.contains('baking'))return;paint();
    slow+=dt;if(++count===40){if(slow/40>.045&&live>.8)live=Math.max(.8,live*.8);slow=count=0;}}
  $('say').textContent='Tap the window for lightning.';$('win').onclick=e=>strike(e.detail?Math.max(geo.win[0]+30,Math.min(geo.win[0]+geo.win[2]-30,e.pageX)):undefined);
  const label=()=>{$('still').textContent=still?'Let it storm':'Still the storm';$('still').setAttribute('aria-pressed',still);};label();$('still').onclick=()=>{still=!still;label();next=T+1.5;wake();};
  window.room={gust(){},photo(r){const o=document.createElement('canvas');o.width=Math.round(r.width*k);o.height=Math.round(r.height*k);const c=o.getContext('2d'),top=r.top+scrollY;tiles.forEach((t,i)=>c.drawImage(t,-(r.left+scrollX)*k,(i*TILE-top)*k));return o;}};
  addEventListener('scroll',wake,{passive:true});document.addEventListener('visibilitychange',wake);new ResizeObserver(lay).observe(document.body);document.fonts?.ready.then(lay);
  eng.lost.then(()=>{job++;geo=null;document.documentElement.classList.remove('phone','baking');tiles.forEach(t=>t.remove());fallback('graphics lost');});
  document.documentElement.dataset.engine='phone';lay();wake();
}
// a bolt for a window: up to 72 short pieces
function boltFor(w,x){const s=[],bolt=new Float32Array(288);const x0=x??w[0]+w[2]*(.15+.7*Math.random()),y0=w[1]+8,y1=w[1]+w[3]*(.70+.12*Math.random());
    // midpoint displacement: each half of a segment wanders again, which is why real bolts look jagged at every size
    const grow=(a,b,r,n)=>{let P=[a,b];for(let i=0;i<n;i++){const Q=[P[0]];for(let j=1;j<P.length;j++){const [p,q]=[P[j-1],P[j]],l=Math.hypot(q[0]-p[0],q[1]-p[1]);const o=(Math.random()-.5)*l*r;Q.push([(p[0]+q[0])/2+o,(p[1]+q[1])/2+(Math.random()-.5)*l*.16],q);}P=Q;}return P;};
    const main=grow([x0,y0],[x0+(Math.random()-.5)*w[2]*.4,y1],.62,5);for(let i=1;i<main.length;i++)s.push([...main[i-1],...main[i]]);
    for(let b=0;b<5;b++){const i=3+Math.floor(Math.random()*22),p=main[i],side=Math.random()<.5?-1:1,l=w[3]*(.12+.2*Math.random());const B=grow(p,[p[0]+side*l*.8,p[1]+l],.7,3);for(let j=1;j<B.length;j++)s.push([...B[j-1],B[j][0],B[j][1]+10000]);}
    s.slice(0,72).forEach((q,i)=>bolt.set(q,i*4));return {bolt,nb:Math.min(72,s.length),hit:[x0,y0]};}
function glowOf(pulses,T){let flash=0,ba=0,be=0;for(const [t,a] of pulses){const e=T-t;if(e<0)continue;const rise=Math.min(1,e/.035);flash+=a*rise*Math.exp(-e*5.2);ba=Math.max(ba,a*rise*Math.exp(-e*6.5));be=Math.max(be,a*rise*Math.exp(-e*2.2)*(1-Math.exp(-e*9)));}return [flash<.002?0:flash,ba,be];}
async function boot(){
  if(matchMedia('(hover:none) and (pointer:coarse)').matches&&Math.min(screen.width,screen.height)<600)return phoneRoom();
  let eng=null;try{eng=await window.gpuRoom?.();}catch(e){console.warn('WebGPU:',e);cv=fresh();}
  if(!eng)eng=glRoom();if(!eng)return fallback('no graphics');
  const stir=[0,0,0,0],hand=[0,0,0,0],wick=tendWick();let mx=0,my=0;

  // layout comes from the page itself, so the picture always fits the text
  let W=0,Hh=0,OS=160,scale=Math.min(devicePixelRatio||1,1.5),geo;
  const rect=e=>{const r=e.getBoundingClientRect();return [r.left+scrollX,r.top+scrollY,r.width,r.height];};
  function measure(){W=document.documentElement.clientWidth;Hh=innerHeight+2*OS;cv.style.width=W+'px';cv.style.height=Hh+'px';scale=Math.min(scale,Math.sqrt(eng.most/(W*Hh)));cv.width=Math.round(W*scale);cv.height=Math.round(Hh*scale);
    const w=rect($('win')),c=rect($('candle')),pap=[...document.querySelectorAll('[data-paper]')].map(rect),sc=rect($('scene'));
    // the candle's button is laid out by CSS; everything after that is an offset from home
    const hx=c[0]-off[0]+c[2]/2,hy=c[1]-off[1]+c[3]-16; geo={w,home:[hx,hy],ch:c[3]*.56,desk:hy-34,pap,floor:sc[1]+sc[3]+(W>820?16:-14),left:pap[0][0]+pap[0][2]+19,end:pap[0][1]-13}; if(!held)rest(off); place(); const hr=rect(document.querySelector('.hero'));if(eng.smoke)eng.fitAir(W,hr[1]+hr[3]);
    // smoke belongs to the picture with the window: at the title page's cover it passes behind
    $('mist').style.clipPath=W>820?`inset(0 0 0 ${geo.left}px)`:`polygon(0 0,100% 0,100% ${geo.end}px,0 ${geo.end}px)`; dirty=true;if(frame.y!==undefined)render(scrollY);}
  let off=[0,0],goal=[0,0],held=false,gust=0;
  // where a candle let go at this spot would come to stand
  // and so does the candle: it can go anywhere in that picture, but not out over the page
  const west=()=>W>820?geo.left+50:56;
  function rest(o){const x=Math.max(west(),Math.min(W-72,geo.home[0]+o[0])),y=Math.max(geo.desk+20,Math.min(geo.floor,geo.home[1]+o[1]));goal=[x-geo.home[0],y-geo.home[1]];return goal;}
  function place(){const x=geo.home[0]+off[0],y=geo.home[1]+off[1];geo.c=[x,y,geo.ch];$('candle').style.translate=`${off[0]}px ${off[1]}px`;}
  function move(nx,ny){mx+=nx-off[0];my+=ny-off[1];off=[nx,ny];place();dirty=true;}
  let lit=1,litTo=1,puff=0,flash=0,ba=0,be=0,bolt=new Float32Array(288),nb=0,hit=[0,0],pulses=[],next=2.2,still=reduce,dirty=true,T=0,sky=0,last=0,ptr=[0,0,0],pt=[innerWidth*.5,innerHeight*.6];
  function strike(x){const s=boltFor(geo.w,x);nb=s.nb;bolt.set(s.bolt);hit=s.hit;pulses=[[T,1],[T+.42,.7]];if(Math.random()<.4)pulses.push([T+.95,.4]);next=T+5+Math.random()*9;dirty=true;}
  function state(y){const k=cv.width/W,g=[geo.home[0]+goal[0],held?rest(off)[1]+geo.home[1]:geo.home[1]+goal[1]],x=geo.c[0]-110,ly=geo.c[1]-geo.ch-150;
    return {k,T,sky,y,OS,desk:geo.desk,flash,lit,amb:.17,win:geo.w,smoky:eng.smoke,can:geo.c,ptr,pap:geo.pap,bolt,nb,ba,be,hit,sh:[geo.c[0],g[1]+8,Math.min(1,Math.abs(g[1]-geo.c[1])/260)],layer:{x,y:ly,w:Math.round(220*k),h:Math.round((geo.c[1]+34-ly)*k)}};}
  function render(y){const q=state(y),L=q.layer,fx=$('fx');eng.render(q);fx.style.width=L.w/q.k+'px';fx.style.height=L.h/q.k+'px';fx.style.transform=`translate(${L.x}px,${L.y}px)`;cv.style.transform=`translateY(${y-OS}px)`;}
  window.room={gust(d){gust=d;stir[0]=20;stir[1]=60;stir[2]=d*.9;stir[3]=2;dirty=true;},
    photo(r){render(scrollY);const k=cv.width/W,o=document.createElement('canvas');o.width=Math.round(r.width*k);o.height=Math.round(r.height*k);o.getContext('2d').drawImage(cv,r.left*k,(r.top+OS)*k,o.width,o.height,0,0,o.width,o.height);return o;}};
  function frame(now){requestAnimationFrame(frame);if(document.hidden||!geo){last=now;return;}if(eng.busy())return;
    const real=Math.min(.1,(now-last)/1000);last=now;const dt=Math.max(.002,Math.min(.033,real)); T+=real;if(!still)sky+=real;
    if(!still&&T>next)strike(); flash=0;ba=0;be=0;for(const [t,a] of pulses){const e=T-t;if(e<0)continue;const rise=Math.min(1,e/.035);flash+=a*rise*Math.exp(-e*5.2);ba=Math.max(ba,a*rise*Math.exp(-e*6.5));be=Math.max(be,a*rise*Math.exp(-e*2.2)*(1-Math.exp(-e*9)));}
    if(flash<.002)flash=0; lit+=(litTo-lit)*(1-Math.exp(-real*(litTo?5:16)));if(Math.abs(lit-litTo)<.002)lit=litTo; if(puff>0)puff-=real*.22;
    const y=scrollY,tx=pt[0],ty=pt[1]+y; const mv=Math.abs(tx-ptr[0])+Math.abs(ty-ptr[1]); ptr[0]+=(tx-ptr[0])*.14;ptr[1]+=(ty-ptr[1])*.14; const lamp=Math.min(1,Math.max(0,(y-innerHeight*.25)/(innerHeight*.5)));ptr[2]=lamp+(1-lamp)*(.03+.17*lit);
    if(!held&&Math.abs(goal[0]-off[0])+Math.abs(goal[1]-off[1])>.3){const e=1-Math.exp(-real*11);move(off[0]+(goal[0]-off[0])*e,off[1]+(goal[1]-off[1])*e);}
    gust*=Math.exp(-real*2.6);
    const see=y<geo.floor, live=see; if(!(live||flash||dirty||mv>.6||y!==frame.y))return; frame.y=y;dirty=false;
    if(live&&eng.smoke){const cl=v=>Math.max(-40,Math.min(40,v));mx=cl(mx);my=cl(my);eng.step({wick:[geo.c[0],geo.c[1]-geo.ch],dt,T,lit,src:lit>.5?4:Math.max(0,puff)*95,stir,mx,my,fire:wick(dt,lit,hand,gust*60,still)});hand[2]*=.5;hand[3]*=.5;mx=my=0;stir[2]*=.5;stir[3]*=.5;}
    render(y);
    // slow machine: trade sharpness for smoothness
    if(live){frame.n=(frame.n||0)+1;frame.s=(frame.s||0)+real;if(frame.n===45){if(frame.s/45>.026&&scale>.6){scale=Math.max(.6,scale*.8);measure();}frame.n=frame.s=0;}}
  }
  $('win').onclick=e=>{const w=geo.w;strike(e.detail?Math.max(w[0]+30,Math.min(w[0]+w[2]-30,e.pageX)):undefined);};
  const cb=$('candle');let grab=null,moved=false;
  const snuff=()=>{litTo=litTo?0:1;puff=litTo?0:1;dirty=true;cb.setAttribute('aria-pressed',!!litTo);$('say').textContent=litTo?'Carry the candle. Tap it to blow it out.':'Tap the wick to relight it.';};
  cb.onpointerdown=e=>{if(e.button)return;grab=[e.pageX-off[0],e.pageY-off[1],e.pageX,e.pageY];moved=false;cb.setPointerCapture(e.pointerId);};
  cb.onpointermove=e=>{if(!grab)return;if(!moved&&Math.hypot(e.pageX-grab[2],e.pageY-grab[3])<10)return;moved=held=true;cb.classList.add('held');const x=Math.max(west()-(W>820?0:26),Math.min(W-60,geo.home[0]+e.pageX-grab[0])),y=Math.max(geo.ch+60,Math.min(geo.floor,geo.home[1]+e.pageY-grab[1]));move(x-geo.home[0],y-geo.home[1]);};
  const drop=()=>{if(!grab)return;grab=null;held=false;cb.classList.remove('held');rest(off);dirty=true;};
  cb.onpointerup=drop;cb.onpointercancel=drop;cb.onclick=e=>{if(moved&&e.detail){moved=false;return;}snuff();};
  cb.onkeydown=e=>{const d={ArrowLeft:[-36,0],ArrowRight:[36,0],ArrowUp:[0,-18],ArrowDown:[0,18]}[e.key];if(!d)return;e.preventDefault();e.stopPropagation();rest([goal[0]+d[0],goal[1]+d[1]]);dirty=true;};
  $('still').onclick=()=>{still=!still;$('still').textContent=still?'Let it storm':'Still the storm';$('still').setAttribute('aria-pressed',still);next=T+1.5;dirty=true;};
  if(still)$('still').textContent='Let it storm';
  addEventListener('pointermove',e=>{if(e.pointerType!=='touch')pt=[e.clientX,e.clientY];if(!eng.smoke||held)return;{const c=geo?.c;if(c){const x=(e.pageX-c[0])*1.25+80,y=30-(e.pageY-c[1]+c[2])*1.25,v=q=>Math.max(-260,Math.min(260,(q||0)*14));if(x>-20&&x<180&&y>-10&&y<210){hand[0]=x;hand[1]=y;hand[2]=v(e.movementX);hand[3]=v(-e.movementY);}}}const c=v=>Math.max(-9,Math.min(9,v*.8));stir[0]=e.pageX;stir[1]=e.pageY;stir[2]=c(e.movementX||0);stir[3]=c(e.movementY||0);},{passive:true});
  eng.lost.then(()=>{if(eng.name==='webgpu'){eng.busy=()=>true;cv=fresh();const g=glRoom();if(g){eng=g;measure();return;}}geo=null;fallback('graphics lost');});
  document.documentElement.dataset.engine=eng.name;
  new ResizeObserver(measure).observe(document.body);addEventListener('resize',measure);document.fonts?.ready.then(measure);measure();
  requestAnimationFrame(t=>{last=t;frame(t);});
}
// a canvas can only ever hold one kind of picture, so changing engines needs new ones
function fresh(){for(const id of ['gl','fx','mist']){const a=$(id),b=a.cloneNode();a.replaceWith(b);}return $('gl');}
boot().catch(fallback);
}
