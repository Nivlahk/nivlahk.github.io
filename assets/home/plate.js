// Lesson I's engraving. Nothing is shaded with grey: every tone is a set of cut lines that swell in shadow, as in a woodcut.
{
let cv,c;const W=640,H=520,OX=56,OY=26,INK='#21150d',still=matchMedia('(prefers-reduced-motion:reduce)').matches;
let S=[]; // strokes: {p:[[x,y,w]...],t:start 0..1}
let seed=5;const R=()=>(seed=(seed*16807)%2147483647)/2147483647;
const line=(a,b,w0,w1,j=.5)=>{const n=Math.max(2,Math.ceil(Math.hypot(b[0]-a[0],b[1]-a[1])/9)),p=[];for(let i=0;i<=n;i++){const t=i/n;p.push([a[0]+(b[0]-a[0])*t+(R()-.5)*j,a[1]+(b[1]-a[1])*t+(R()-.5)*j,w0+(w1-w0)*t]);}S.push({p});};
const poly=(P,w=2)=>{for(let i=0;i<P.length;i++)line(P[i],P[(i+1)%P.length],w,w,.4);};
const mix=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];
// fill a four-sided face with lines whose weight follows tone(u,v)
const face=(A,B,C,D,n,tone)=>{for(let i=1;i<n;i++){const v=i/n,a=mix(A,D,v),b=mix(B,C,v),m=26,p=[];for(let k=0;k<=m;k++){const u=k/m,q=mix(a,b,u);p.push([q[0],q[1]+(R()-.5)*.5,Math.max(0,tone(u,v)+(R()-.5)*.25)]);}S.push({p});}};
// table
for(let i=0;i<13;i++){const y=404+i*i*.52+i*1.5;line([18+R()*20,y],[572-R()*20,y],.6+R()*.9,.4+R()*.8);}
for(let i=0;i<30;i++){const x=120+R()*230,y=409+R()*36;line([x,y],[x+30+R()*50,y],1.7,.4);}
// machine box, front and side
const a=[96,330],b=[262,344],d=[96,408],e=[262,428],f=[322,322],g=[322,400],h=[164,310];
face(a,b,e,d,17,(u,v)=>.7+.9*u+(Math.sin(u*9+Math.sin(v*7)*2)>.75?.7:0));face(b,f,g,e,24,()=>2.1);face(h,f,b,a,8,u=>.5+.3*u);
poly([a,b,e,d],2.6);poly([b,f,g,e],2.6);poly([h,f,b,a],2);line([88,412],[266,433],4,4);line([266,433],[330,404],4,4);
// record: one long spiral, cut deeper away from the light
{const p=[];for(let i=0;i<560;i++){const t=i/560,an=t*Math.PI*2*10,r=8+t*62;p.push([206+Math.cos(an)*r,322+Math.sin(an)*r*.25,1.1+.9*Math.sin(an*1+.6)]);}S.push({p,q:1});}
for(let k=0;k<2;k++){const p=[];for(let i=0;i<=50;i++){const n=i/50*6.29;p.push([206+Math.cos(n)*(71+k*2),322+k*3+Math.sin(n)*18,1.8]);}S.push({p});}
// crank
line([322,366],[352,360],4,4);line([352,360],[356,388],4,3.5);line([350,390],[374,386],7,7);
// horn: a surface of revolution drawn as rings, each ring thick on the side turned from the light
{const P0=[226,318],P1=[262,252],P2=[204,190],P3=[104,150];const B=(t,i)=>{const s=1-t;return s*s*s*P0[i]+3*s*s*t*P1[i]+3*s*t*t*P2[i]+t*t*t*P3[i];};
const N=62,edge=[[],[]];for(let k=0;k<=N;k++){const t=Math.pow(k/N,.86),x=B(t,0),y=B(t,1),dx=B(Math.min(1,t+.01),0)-B(t-.01,0),dy=B(Math.min(1,t+.01),1)-B(t-.01,1),l=Math.hypot(dx,dy),nx=-dy/l,ny=dx/l,tx=dx/l,ty=dy/l;const r=5+10*t+86*Math.pow(t,4.2),q=.13+.27*t;
edge[0].push([x+nx*r,y+ny*r,2.6]);edge[1].push([x-nx*r,y-ny*r,3.2]);if(k===N){for(const m of [1,1.05]){const p=[];for(let i=0;i<=72;i++){const n=i/72*6.283;p.push([x+nx*Math.cos(n)*r*m+tx*Math.sin(n)*r*q*m,y+ny*Math.cos(n)*r*m+ty*Math.sin(n)*r*q*m,2.4]);}S.push({p});}
 // the dark throat, radial cuts
 for(let i=0;i<78;i++){const n=i/78*6.283,o=.96,z=.30+.16*R();const at=m=>[x+nx*Math.cos(n)*r*m+tx*(Math.sin(n)*r*q*m-(1-m)*13),y+ny*Math.cos(n)*r*m+ty*(Math.sin(n)*r*q*m-(1-m)*13)];const A=at(o),C=at(z*.06),sh=1.5+1.5*Math.cos(n+2.6);const p=[];for(let j=0;j<=9;j++){const w=j/9,v=mix(A,C,w);p.push([v[0],v[1],Math.max(.2,.35+sh*w)]);}S.push({p});}}
else{const p=[];for(let i=0;i<=22;i++){const n=i/22*Math.PI,co=Math.cos(n);p.push([x+nx*co*r-tx*Math.sin(n)*r*q,y+ny*co*r-ty*Math.sin(n)*r*q,Math.max(.15,1.15-1.35*co+(co>.82?1.3:0))]);}S.push({p});}}
S.push({p:edge[0]});S.push({p:edge[1]});}
// slate on its frame
const s=[352,120,212,268];const FR=16;
const o=[[s[0],s[1]],[s[0]+s[2],s[1]],[s[0]+s[2],s[1]+s[3]],[s[0],s[1]+s[3]]],n=[[s[0]+FR,s[1]+FR],[s[0]+s[2]-FR,s[1]+FR],[s[0]+s[2]-FR,s[1]+s[3]-FR],[s[0]+FR,s[1]+s[3]-FR]];
const SL=S.length;
face(o[0],o[1],n[1],n[0],5,()=>.8);face(o[3],o[2],n[2],n[3],5,()=>1.5);face(o[0],o[3],n[3],n[0],5,()=>.7);face(o[1],o[2],n[2],n[1],5,()=>1.6);poly(o,2.8);
for(const [q,r] of [[0,0],[1,1],[2,2],[3,3]])line(o[q],n[r],1.6,1.6);line([s[0]-4,s[1]+s[3]+3],[s[0]+s[2]+5,s[1]+s[3]+3],5,5);
for(let i=0;i<9;i++)line([s[0]+20,s[1]+s[3]+7+i*2.6],[s[0]+s[2]+26-i*3,s[1]+s[3]+7+i*2.6],1.8,.5);
const says=[['define double with put then',.4,[['define double with put']]],['give put times two ok',3.4,[['   give put * 2']]],['print double five pair',6,[['print double(5)']]],['run',8.4,[]]],DUR=13,INTRO=2.6;
const SETS=[S];
// ---- tools for the other seven
const cut=P=>S.push({cut:P}),say=(text,x,y,size,o={})=>S.push({text,x,y,size,...o});
const bez=(p,n=30)=>Array.from({length:n+1},(_,i)=>{const t=i/n,s=1-t;return [0,1].map(k=>s*s*s*p[0][k]+3*s*s*t*p[1][k]+3*s*t*t*p[2][k]+t*t*t*p[3][k]);});
const curve=(P,w)=>S.push({p:P.map((q,i)=>[q[0],q[1],typeof w==='function'?w(i/(P.length-1)):w])});
const ring=(x,y,r,q,w,a=0,b=6.2832)=>curve(Array.from({length:41},(_,i)=>{const n=a+(b-a)*i/40;return [x+Math.cos(n)*r,y+Math.sin(n)*r*q];}),w);
const table=(y0=404)=>{for(let i=0;i<13;i++){const y=y0+i*i*.52+i*1.5;line([18+R()*20,y],[552-R()*20,y],.6+R()*.9,.4+R()*.8);}};
const shadow=(x,y,l,n=7)=>{for(let i=0;i<n;i++)line([x+i*5,y+i*2.6],[x+l-i*4,y+i*2.6],2,.4);};
// a thing turned on a lathe: rings from the light side to the dark, following a profile of [height, radius]
const turned=(cx,prof,q=.24,step=4.6)=>{const at=y=>{let i=1;while(i<prof.length-1&&prof[i][0]<y)i++;const [a,b]=[prof[i-1],prof[i]],t=(y-a[0])/(b[0]-a[0]),e=t*t*(3-2*t);return a[1]+(b[1]-a[1])*e;};
  const y0=prof[0][0],y1=prof.at(-1)[0],side=s=>{const P=[];for(let y=y0;y<=y1;y+=3)P.push([cx+s*at(y),y]);P.push([cx+s*at(y1),y1]);return P;};
  const l=side(-1),rr=side(1),bot=Array.from({length:21},(_,i)=>{const n=i/20*Math.PI;return [cx-Math.cos(n)*at(y1),y1+Math.sin(n)*at(y1)*q];});cut([...l,...bot,...rr.slice().reverse()]);
  for(let y=y0+step;y<y1;y+=step){const r=at(y);curve(Array.from({length:23},(_,i)=>{const n=i/22*Math.PI;return [cx-Math.cos(n)*r,y+Math.sin(n)*r*q];}),u=>Math.max(.12,.95+2.3*(u-.32)*(u>.32?1:-.9)-(u>.9?(u-.9)*7:0)));}
  curve(l,2.2);curve(rr,3);curve(bot,3);ring(cx,y0,at(y0),q,2.2);};
const block=(x,y,w,h,label,size=19)=>{const d=20,e=13;cut([[x,y],[x+d,y-e],[x+w+d,y-e],[x+w+d,y+h-e],[x+w,y+h],[x,y+h]]);face([x,y],[x+d,y-e],[x+w+d,y-e],[x+w,y],Math.max(4,Math.round(w/16)),()=>.7);face([x+w,y],[x+w+d,y-e],[x+w+d,y+h-e],[x+w,y+h],Math.round(h/4.6),()=>2.2);
  const v=Math.round(h/6);for(let i=1;i<v;i++){const yy=y+h*i/v,g=Math.abs(i/v-.5)<.27;if(g){line([x+3,yy],[x+9+R()*7,yy],1,.3);line([x+w-9-R()*7,yy],[x+w-3,yy],.3,1.2);}else line([x+3,yy],[x+w-3,yy],.6+R()*.5,.7+R()*.7);}
  poly([[x,y],[x+w,y],[x+w,y+h],[x,y+h]],2.4);line([x,y],[x+d,y-e],2.2,2.2);line([x+d,y-e],[x+w+d,y-e],2,2);line([x+w,y],[x+w+d,y-e],2.2,2.2);line([x+w+d,y-e],[x+w+d,y+h-e],2.8,2.8);line([x+w+d,y+h-e],[x+w,y+h],2.8,2.8);say(label,x+w/2,y+h/2+size*.32,size,{b:1});};
const key=(x,y,a,z=1)=>{const T=(u,v)=>[x+(u*Math.cos(a)-v*Math.sin(a))*z,y+(u*Math.sin(a)+v*Math.cos(a))*z],P=(r,cx=0)=>Array.from({length:37},(_,i)=>T(cx+Math.cos(i/36*6.2832)*r,Math.sin(i/36*6.2832)*r));
  cut(P(27));curve(P(27),3);curve(P(15),3);for(let i=0;i<34;i++){const n=i/34*6.2832,o=.5+1.5*Math.max(0,Math.sin(n+a-.4));curve([T(Math.cos(n)*16,Math.sin(n)*16),T(Math.cos(n)*26,Math.sin(n)*26)],o);}
  const B=[T(26,-5),T(150,-5),T(150,5),T(26,5)];cut(B);poly(B,2.4);for(let i=0;i<3;i++)line(T(30,1+i*1.6),T(148,1+i*1.6),1.2,1.2);const c1=[T(34,-8),T(41,-8),T(41,8),T(34,8)];cut(c1);poly(c1,2);
  for(const [u,l] of [[118,24],[138,30]]){const q=[T(u,5),T(u+12,5),T(u+12,l),T(u,l)];cut(q);poly(q,2.4);for(let i=1;i<5;i++)line(T(u+1,5+(l-5)*i/5),T(u+11,5+(l-5)*i/5),1.6,1.6);}};

// II · a quill, an ink bottle, and a letter built stroke by stroke
S=[];seed=11;table(398);{
const P=[[40,436],[318,462],[372,352],[132,336]];cut(P);poly(P,2.4);for(let i=1;i<6;i++)line([42+i*2,440+i*2.4],[318+i,465+i*2.2],1.5,1.5);
const M=(u,v)=>{const a=mix(P[3],P[2],u),b=mix(P[0],P[1],u);return mix(a,b,v);},st=(a,b,w)=>curve(Array.from({length:12},(_,i)=>M(...mix(a,b,i/11))),w);
st([.18,.2],[.18,.82],8);st([.18,.22],[.44,.22],7);curve(Array.from({length:16},(_,i)=>{const n=-1.57+i/15*3.14;return M(.44+Math.cos(n)*.09,.37+Math.sin(n)*.15);}),7);st([.44,.52],[.18,.52],6);st([.30,.80],[.55,.80],7);
for(let i=0;i<4;i++)st([.70,.24+i*.17],[.90,.24+i*.17],1.4);
turned(462,[[292,15],[298,23],[306,23],[312,17],[326,17],[350,50],[368,56],[414,55]]);shadow(500,418,60);
const cu=bez([[292,404],[312,300],[330,150],[448,34]],60);const N=60,out=[[],[]];for(let i=14;i<=N;i++){const t=(i-14)/(N-14),a=cu[i-1],b=cu[Math.min(N,i+1)],l=Math.hypot(b[0]-a[0],b[1]-a[1]),dx=(b[0]-a[0])/l,dy=(b[1]-a[1])/l,L=Math.sin(Math.PI*Math.pow(t,.62))**.8;for(const s of [0,1]){const g=s?1:-1,len=(s?46:30)*L;out[s].push([cu[i][0]+(-dy*g*.72+dx*.7)*len,cu[i][1]+(dx*g*.72+dy*.7)*len]);}}
cut([...out[0],...out[1].slice().reverse()]);out.forEach((o,s)=>{o.forEach((q,i)=>{if(i%1===0&&!(s&&(i===17||i===18))&&!(!s&&i===28)){curve([cu[i+14],mix(cu[i+14],q,.5),q],u=>(s?1.9:1.1)*(1-.55*u));const m=mix(cu[i+14],cu[Math.min(N,i+15)],.5),q2=mix(q,o[Math.min(o.length-1,i+1)],.5);curve([m,q2],u=>(s?1.3:.6)*(1-.5*u));}});curve(o,s?2:1.5);});curve(cu,u=>4.6-3.2*u);curve([[292,404],[288,416]],2);}
SETS.push(S);
// III · blocks: words underneath, the phrases they make on top
S=[];seed=12;table(412);shadow(470,418,70);block(18,350,72,60,'the',22);block(94,350,82,60,'dog',22);block(180,296,118,114,'chased',23);block(302,350,56,60,'a',22);block(362,350,84,60,'cat',22);
block(18,242,158,104,'noun phrase',20);block(302,296,144,50,'noun phrase',18);block(180,242,266,50,'verb phrase',21);block(18,178,428,60,'sentence',27);SETS.push(S);
// IV · an abacus of sound changes
S=[];seed=13;table(424);shadow(470,430,60);{
const X0=96,X1=478,Y0=92,Y1=424,F=17,rows=[['k → t',6],['ɡ → d',4],['s → t',3],['f → p',5],['r → w',2]];
rows.forEach(([lab,n],i)=>{const y=Y0+48+i*59;line([X0+F,y-1.6],[X1-F,y-1.6],1.6,1.6);line([X0+F,y+1.6],[X1-F,y+1.6],2,2);const B=x=>{const o=Array.from({length:37},(_,k)=>{const a=k/36*6.2832;return [x+Math.cos(a)*14,y+Math.sin(a)*21];});cut(o);curve(o,2.4);for(let u=-12;u<=12;u+=2.9){const hh=21*Math.sqrt(1-(u/14)**2);curve(Array.from({length:9},(_,q)=>[x+u,y-hh+2*hh*q/8]),v=>Math.max(.15,.5+(u+12)/24*1.7+(v-.35)*1.3));}};
 for(let k=0;k<n;k++)B(X0+F+17+k*29);for(let k=0;k<8-n;k++)B(X1-F-17-k*29);say(lab,X0-14,y+8,25,{al:'right'});});
for(const [A,B2,t] of [[[X0,Y0],[X0+F,Y1],1],[[X1-F,Y0],[X1,Y1],2],[[X0-10,Y0-F],[X1+10,Y0+2],1],[[X0-10,Y1-4],[X1+10,Y1+F-4],2]]){const Q=[A,[B2[0],A[1]],B2,[A[0],B2[1]]];cut(Q);const tall=Q[2][1]-Q[0][1]>40;if(tall)for(let u=1;u<5;u++)line([A[0]+F*u/5,A[1]+2],[A[0]+F*u/5,B2[1]-2],.5+u*.35*t,.5+u*.35*t);else for(let u=1;u<5;u++)line([A[0]+2,A[1]+(B2[1]-A[1])*u/5],[B2[0]-2,A[1]+(B2[1]-A[1])*u/5],.5+u*.3*t,.6+u*.35*t);poly(Q,2.8);}}SETS.push(S);
// V · a fork in the road
S=[];seed=14;{for(let k=0;k<3;k++)curve(Array.from({length:40},(_,i)=>{const u=i/39;return [10+u*550,292-k*3-34*Math.sin(u*3+.4)-9*Math.sin(u*9+k*.2)];}),k?1:2);for(let i=0;i<46;i++){const x=20+i*11.8,u=(x-10)/550,y=292-34*Math.sin(u*3+.4)-9*Math.sin(u*9);line([x,y+3],[x-9,y+12+R()*20],1.4,.3);}
const L1=bez([[208,470],[228,392],[170,350],[40,322]]),L2=bez([[330,470],[330,410],[260,362],[60,312]]),R1=bez([[372,470],[356,404],[420,352],[540,320]]);const L3=bez([[222,470],[262,398],[330,350],[520,310]]);
curve(bez([[176,470],[196,398],[150,356],[24,332]]),u=>3-2*u);curve(bez([[270,396],[232,362],[170,338],[62,318]]),u=>2.6-1.6*u);curve(bez([[384,470],[364,398],[410,356],[546,330]]),u=>3.4-2.2*u);curve(bez([[270,396],[312,362],[380,338],[508,316]]),u=>2.6-1.6*u);
for(let i=0;i<26;i++){const y=400+R()*66,x=205+R()*150;line([x,y],[x+16+R()*26,y+1],1.3,.3);}for(let i=0;i<60;i++){const s=R()<.5,x=s?10+R()*140:410+R()*150,y=372+R()*92;for(let g=-1;g<2;g++)line([x+g*3,y],[x+g*6,y-9-R()*7],1.5,.3);}
const post=[[270,62],[290,62],[292,402],[268,402]];cut(post);for(let i=1;i<7;i++)line([270+i*3,66],[268+i*3.6,400],.4+i*.36,.4+i*.36);poly(post,2.6);poly([[266,62],[280,46],[294,62]],2.4);for(let i=0;i<9;i++)line([256+R()*8,398+i],[300+R()*14,399+i],1.6,.6);
const arm=(x,y,w,d,t)=>{const Q=d>0?[[x,y],[x+w,y],[x+w+28,y+26],[x+w,y+52],[x,y+52]]:[[x,y],[x-w,y],[x-w-28,y+26],[x-w,y+52],[x,y+52]];cut(Q);for(let i=1;i<11;i++){const v=i*4.9,e=28*(1-Math.abs(v-26)/26),a=Math.min(x,x+d*(w+e))+4,b=Math.max(x,x+d*(w+e))-4,mid=x+d*w*.52;if(i>2&&i<9){line([a,y+v],[mid-34-R()*6,y+v],1,.4);line([mid+34+R()*6,y+v],[b,y+v],.4,1.4);}else line([a,y+v],[b,y+v],.7+i*.05,1+i*.09);}poly(Q,2.8);for(const z of [8,44])ring(x+d*12,y+z,2,1,2);say(t,x+d*w*.52,y+36,32,{b:1});};
arm(262,92,150,1,'yes');arm(298,166,156,-1,'no');}SETS.push(S);
// VI · nothing opens without the right key
S=[];seed=15;table(416);shadow(396,420,110,9);{
const o=[],q=[];for(let i=0;i<=60;i++){const t=i/60;let x,y,nx,ny;if(t<.22){x=-72;y=236-t/.22*70;nx=-1;ny=0;}else if(t>.78){x=72;y=166+(t-.78)/.22*70;nx=1;ny=0;}else{const a=Math.PI*(1+(t-.22)/.56);x=Math.cos(a)*72;y=166+Math.sin(a)*78;nx=Math.cos(a);ny=Math.sin(a);}o.push([262+x+nx*14,y+ny*14]);q.push([262+x-nx*14,y-ny*14]);}
for(let i=0;i<60;i++){const sh=i/60;for(const f of [0,.5]){const a=mix(o[i],o[i+1],f),b=mix(q[i],q[i+1],f);curve(Array.from({length:7},(_,k)=>mix(a,b,k/6)),u=>Math.max(.2,sh<.5?.5+1.9*Math.abs(u-.35):.9+1.9*Math.abs(u-.55)));}}curve(o,3);curve(q,2.6);
const B=[[134,228],[390,228],[398,240],[392,398],[374,416],[150,416],[132,398],[126,240]];cut(B);for(let y=234;y<414;y+=5){const e=y>398?(y-398):0;const P=[];for(let k=0;k<=40;k++){const u=k/40,x=128+e+(268-2*e)*u,d=Math.hypot(x-262,(y-318))/62;P.push([x,y,d<1?0:Math.max(.25,.65+1.9*Math.pow(Math.max(0,u-.25),1.4)+(y-320)/240)]);}S.push({p:P});}poly(B,3.4);
ring(262,318,60,1,3);ring(262,318,54,1,1.6);for(let i=0;i<64;i++){const a=i/64*6.2832;line([262+Math.cos(a)*30,318+Math.sin(a)*30],[262+Math.cos(a)*53,318+Math.sin(a)*53],.4,.7+1.2*Math.max(0,Math.sin(a-.5)));}
S.push({ink:Array.from({length:25},(_,i)=>{const a=2.1+i/24*5.23;return [262+Math.cos(a)*13,308+Math.sin(a)*13];}).concat([[275,346],[249,346]])});for(const [x,y] of [[148,250],[376,250],[150,392],[374,392]]){ring(x,y,6,1,2.4);line([x-3,y+3],[x+3,y-3],1.6,1.6);}
key(430,452,-.42,.86);}SETS.push(S);
// VII · three bells, each one change from the last
S=[];seed=16;table(410);{const bell=(x,y,z,t)=>{shadow(x+40*z,y+2,70*z,6);const hd=(a,b)=>{ring(x,y-172*z,17*z,1.5,a,2.0,7.42);ring(x,y-172*z,11*z,1.5,b,2.0,7.42);};hd(3,2.4);turned(x,[[y-152*z,7*z],[y-140*z,10*z],[y-134*z,8*z],[y-126*z,9*z]],.24,3.2);turned(x,[[y-126*z,12*z],[y-116*z,32*z],[y-70*z,42*z],[y-30*z,55*z],[y-8*z,72*z],[y,74*z]],.2,4.2*Math.max(.8,z));ring(x,y-22*z,61*z,.2,2.4,0,3.1416);ring(x,y-104*z,35*z,.2,2,0,3.1416);say(t,x,y+64,46,{i:1});};
bell(116,396,1.28,'p');bell(302,396,1.06,'b');bell(462,396,.86,'m');}SETS.push(S);
// VIII · a strongbox, and the only key
S=[];seed=17;table(410);shadow(452,414,80,9);{const A=[84,256],B=[380,268],C=[380,414],D2=[84,396],E=[466,238],G=[466,374];cut([A,B,E,G,C,D2]);
face(A,B,C,D2,24,(u,v)=>.7+.7*u+(Math.sin(u*11+Math.sin(v*9)*2)>.8?.8:0));face(B,E,G,C,30,()=>2.2);poly([A,B,C,D2],3);poly([B,E,G,C],3);
const arc=(p,s)=>Array.from({length:21},(_,i)=>{const n=i/20*Math.PI;return [p[0]+(1-Math.cos(n))*43,p[1]-(1-Math.cos(n))*15-Math.sin(n)*66*s];});const l=arc(A,1),rr=arc(B,1);cut([...l,...rr.slice().reverse()]);cut([...rr,B]);
for(let i=1;i<20;i++){const a=l[i],b=rr[i];S.push({p:Array.from({length:22},(_,k)=>{const q=mix(a,b,k/21);return [q[0],q[1]+(R()-.5)*.6,Math.max(.2,.5+Math.abs(i-8)*.09+k*.02)];})});}
for(let i=1;i<20;i++)line(rr[i],[rr[i][0],B[1]-(rr[i][0]-B[0])*.35],2,2);curve(rr,3);curve(l,2.6);line(l[10],rr[10],2,2);line(A,B,4.4,4.4);line(B,E,4.4,4.4);
for(const u of [.14,.80]){const p=v=>mix(mix(A,B,u),mix(D2,C,u),v),p2=v=>mix(mix(A,B,u+.07),mix(D2,C,u+.07),v),Q=[p(0),p2(0),p2(1),p(1)];cut(Q);poly(Q,2.6);for(const v of [.12,.5,.88]){const m=mix(p(v),p2(v),.5);ring(m[0],m[1],4,1,2.6);}const l2=l.map((q,i)=>mix(q,rr[i],u)).slice(0,14),l3=l.map((q,i)=>mix(q,rr[i],u+.07)).slice(0,14);cut([...l2,...l3.slice().reverse()]);curve(l2,2.6);curve(l3,2.6);}
const m=[232,276],pl=[[m[0]-28,m[1]-22],[m[0]+28,m[1]-20],[m[0]+28,m[1]+34],[m[0],m[1]+50],[m[0]-28,m[1]+32]];cut(pl);poly(pl,2.8);S.push({ink:[[m[0]-5,m[1]+4],[m[0]+5,m[1]+4],[m[0]+8,m[1]+28],[m[0]-8,m[1]+28]]});S.push({ink:Array.from({length:20},(_,i)=>[m[0]+Math.cos(i/20*6.283)*8,m[1]+1+Math.sin(i/20*6.283)*8])});
key(96,446,-.06,.98);}SETS.push(S);

let k=1;
function stroke(q,f){const P=q.p,m=Math.max(1,Math.floor((P.length-1)*f));c.beginPath();const L=[],Q=[];for(let i=0;i<=m;i++){const a=P[Math.max(0,i-1)],b=P[Math.min(P.length-1,i+1)],dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy)||1,w=P[i][2]/2;L.push([P[i][0]-dy/l*w,P[i][1]+dx/l*w]);Q.push([P[i][0]+dy/l*w,P[i][1]-dx/l*w]);}
L.concat(Q.reverse()).forEach((v,i)=>i?c.lineTo(v[0],v[1]):c.moveTo(v[0],v[1]));c.fill();}

const area=(P,op)=>{c.beginPath();P.forEach((v,i)=>i?c.lineTo(v[0],v[1]):c.moveTo(v[0],v[1]));c.closePath();c.globalCompositeOperation=op;c.fill();c.globalCompositeOperation='source-over';};
// ink one set of cuts, stroke by stroke; 'cut' clears the paper so nearer things hide what is behind them
function ink(S,u){c.fillStyle=INK;S.forEach((q,i)=>{const f=Math.min(1,(u-i/S.length)/.12);if(f<=0)return;if(q.cut)area(q.cut,'destination-out');else if(q.ink)area(q.ink,'source-over');else if(q.text){c.globalAlpha=f;c.textAlign=q.al||'center';c.font=`${q.i?'italic ':''}${q.b?700:400} ${q.size}px "Old Standard TT",Georgia,"Times New Roman",serif`;c.lineWidth=5;c.fillText(q.text,q.x,q.y);c.globalAlpha=1;c.textAlign='left';}else stroke(q,f);});}
function words(t){ // Lesson I only: speech goes into the horn and comes out in chalk
  if(t<INTRO)return;
  const tt=still?DUR-1:t<INTRO?-1:(t-INTRO)%DUR;c.textBaseline='alphabetic';
  // words fly into the horn
  let cur=null;for(const q of says)if(tt>=q[1])cur=q;
  if(cur&&!still){const ws=cur[0].split(' ');ws.forEach((w,i)=>{const z=(tt-cur[1]-i*.46)/1.25;if(z<=0||z>=1)return;const e=z*z*(1.6-.6*z),x=-44+(128-44+44)*e*.98,y=2+(152-2)*Math.pow(e,1.25);c.globalAlpha=Math.min(1,z*6,(1-z)*5);c.fillStyle='#8c2415';c.font=`italic 700 ${27-15*e}px "Old Standard TT",Georgia,serif`;c.fillText(w,x-(12*z),y);});c.globalAlpha=1;}
  // chalk on the slate
  c.fillStyle='#f3ead6';c.font='400 17px "Old Standard TT",Georgia,serif';says.forEach((q,i)=>q[2].forEach(([x])=>{const f=(tt-q[1]-1)/1.5;if(f>0)c.fillText(x.slice(0,Math.ceil(f*x.length)),n[0][0]+11,n[0][1]+38+i*31);}));
  if(tt>9.6){const f=Math.min(1,(tt-9.6)/.3);c.globalAlpha=f;c.font='400 66px "Abril Fatface",Georgia,serif';c.fillText('10',n[0][0]+54,n[3][1]-30);c.globalAlpha=1;}
}
const all=[...document.querySelectorAll('.pg .plate')].map((el,i)=>({el,S:SETS[i],i,clock:still?99:0,ink:null}));
function draw(p,t=p.clock){cv=p.el;c=cv.getContext('2d');k=cv.width/W;c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,cv.width,cv.height);const set=()=>c.setTransform(k,0,0,k,OX*k,OY*k),slate=a=>{if(p.i)return;c.globalAlpha=a;c.fillStyle=INK;c.fillRect(n[0][0],n[0][1],s[2]-2*FR,s[3]-2*FR);c.globalAlpha=1;};
  if(t<INTRO){set();slate(Math.max(0,Math.min(1,(t/INTRO-.55)/.35)));ink(p.S,t/INTRO*1.12);return;}
  if(!p.ink){set();slate(1);ink(p.S,2);p.ink=document.createElement('canvas');p.ink.width=cv.width;p.ink.height=cv.height;p.ink.getContext('2d').drawImage(cv,0,0);}else c.drawImage(p.ink,0,0);set();if(!p.i)words(t);}
let on=null,near=false,run=false,last=0;
const live=()=>on&&near&&!still&&!document.hidden&&(on.i===0||on.clock<INTRO+.1);
function tick(t){if(!live()){run=false;return;}on.clock+=Math.min(.05,(t-last)/1000);last=t;draw(on);requestAnimationFrame(tick);}
const go=()=>{if(!run&&live()){run=true;last=performance.now();requestAnimationFrame(tick);}};
const size=p=>{const w=p.el.clientWidth;if(!w)return;const z=w/W*Math.min(devicePixelRatio||1,2);p.el.width=Math.round(W*z);p.el.height=Math.round(H*z);p.ink=null;draw(p);};
// the leaf that is turning shows the finished plate
window.plates={show(i){on=all[i]||null;go();},still(i){const p=all[i];if(on===p&&p.clock>0)return p.el;if(p.clock<INTRO)draw(p,INTRO);return p.el;}};
const io=new IntersectionObserver(e=>{near=e[0].isIntersecting;go();},{threshold:.15});io.observe(document.getElementById('lessons'));
const ro=new ResizeObserver(e=>e.forEach(x=>size(all.find(p=>p.el===x.target))));all.forEach(p=>ro.observe(p.el));
document.fonts?.ready.then(()=>all.forEach(p=>{p.ink=null;if(p.el.width)draw(p);}));document.addEventListener('visibilitychange',go);
}
