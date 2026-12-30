// The book. A turning leaf is the real page, cut into narrow strips hinged to one another so the paper bends.
{
const $=id=>document.getElementById(id),book=$('lessons'),pages=[...document.querySelectorAll('.pg')],N=matchMedia('(hover:none) and (pointer:coarse)').matches?7:14;
const calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
let cur=0,leaf=null;
function show(i){cur=i;pages.forEach((p,j)=>{p.classList.toggle('on',j===i);p.inert=j!==i;});$('prev').disabled=i===0;$('next').disabled=i===pages.length-1;window.plates?.show(i-1);}
const bendAt=p=>[176*Math.pow(p,1.3),74*Math.sin(Math.PI*Math.min(1,p*1.02))/N];
// where the free edge of the page sits, 1 = flat on the right, -1 = flat on the left
const edgeAt=p=>{const [b,c]=bendAt(p);let a=0,x=0;for(let k=0;k<N;k++){a+=k?c*(1.5-k/N):b;x+=Math.cos(a*Math.PI/180)/N;}return x;};
const under=x=>{let a=0,b=1;for(let i=0;i<22;i++){const m=(a+b)/2;edgeAt(m)>x?a=m:b=m;}return a;};
function makeLeaf(i){
  const r=book.getBoundingClientRect(),w=r.width/N,photo=window.room?.photo(r);
  const inner=document.createElement('div');inner.className=book.className+' in';inner.style.cssText=`width:${r.width}px;height:${r.height}px`;
  const wrap=document.createElement('div');wrap.className='pages';const pg=pages[i].cloneNode(true);pg.classList.add('on');wrap.append(pg);inner.append(wrap);
  inner.querySelectorAll('[id]').forEach(e=>{e.removeAttribute('id');});
  const root=document.createElement('div');root.className='leaf';root.setAttribute('aria-hidden','true');root.inert=true;
  const shade=document.createElement('div');shade.className='under';root.append(shade);
  const strips=[];let host=root;
  for(let k=0;k<N;k++){const s=document.createElement('div');s.className='strip';s.style.cssText=`left:${k?w:0}px;width:${w}px`;
    for(const back of [0,1]){const f=document.createElement('div');f.className=back?'face back':'face';f.style.width=w+.7+'px';
      if(photo){const c=document.createElement('canvas'),pw=photo.width/N;c.width=Math.ceil(pw)+1;c.height=photo.height;c.getContext('2d').drawImage(photo,-k*pw,0);c.className='tex';c.style.width=(c.width/pw*w)+'px';f.append(c);}
      if(!back){const n=inner.cloneNode(true);n.style.left=-k*w+'px';n.querySelectorAll('.plate').forEach(c=>c.getContext('2d').drawImage(plates.still(+c.dataset.n),0,0));f.append(n);}
      const d=document.createElement('i');f.append(d);s.append(f);}
    host.append(s);strips.push(s);host=s;}
  book.append(root);
  return {root,strips,shade,set(p){this.p=p;const [base,bend]=bendAt(p);let a=0;
    strips.forEach((s,k)=>{const d=k?bend*(1.5-k/N):base;a+=d;s.style.transform=`rotateY(${-d}deg)`;const lit=Math.cos((a-18)*Math.PI/180);const sh=s.querySelectorAll(':scope>.face>i');sh[0].style.opacity=Math.max(0,.62*(1-Math.max(0,lit)));sh[1].style.opacity=.18+.4*Math.max(0,1-Math.abs(lit));});
    shade.style.opacity=.55*Math.sin(Math.PI*Math.min(1,p))**.7;root.style.opacity=p>.86?(1-p)/.14:1;}};
}
function start(to){ // forward lifts the present page off the next; backward lays the earlier page over this one
  if(leaf)finish();if(to<0||to>=pages.length||to===cur)return null;const fwd=to>cur,from=cur;leaf=makeLeaf(fwd?from:to);Object.assign(leaf,{to,from,fwd});leaf.set(fwd?0:1);if(fwd)show(to);return leaf;}
function finish(ok=true){if(!leaf)return;cancelAnimationFrame(leaf.raf);const l=leaf;leaf=null;l.root.remove();show(ok?l.to:l.from);}
function run(ok,ms=950){const l=leaf;if(!l)return;const a=l.p,b=(l.fwd===ok)?1:0,t0=performance.now(),T=Math.max(180,ms*Math.abs(b-a));if(ok)window.room?.gust(l.fwd?-15:15);
  const f=t=>{if(leaf!==l)return;const u=Math.min(1,Math.max(0,(t-t0)/T)),e=u<.5?2*u*u:1-2*(1-u)**2;l.set(a+(b-a)*e);if(u<1)l.raf=requestAnimationFrame(f);else finish(ok);};l.raf=requestAnimationFrame(f);}
function turn(to){if(calm){if(to>=0&&to<pages.length)show(to);return;}if(start(to))run(true);}
$('next').onclick=()=>turn(cur+1);$('prev').onclick=()=>turn(cur-1);
addEventListener('keydown',e=>{if(e.target.closest?.('input,textarea')||e.metaKey||e.ctrlKey||e.altKey)return;{const q=book.getBoundingClientRect();if(q.top>innerHeight*.6||q.bottom<innerHeight*.4)return;}if(e.key==='ArrowRight')turn(cur+1);else if(e.key==='ArrowLeft')turn(cur-1);});
// links inside the site turn to the page that holds their target
const pageOf=h=>{const e=h.length>1&&$(decodeURIComponent(h.slice(1)));return e?pages.findIndex(p=>p===e||p.contains(e)):-1;};
document.addEventListener('click',e=>{const a=e.target.closest('a[href^="#"]');if(!a)return;const i=pageOf(a.hash);if(i<0)return;e.preventDefault();history.replaceState(null,'',a.hash);turn(i);const q=book.getBoundingClientRect();if(q.top<-40||q.top>innerHeight*.5)book.scrollIntoView({behavior:calm?'auto':'smooth'});});
addEventListener('hashchange',()=>{const i=pageOf(location.hash);if(i>=0)turn(i);});
// take hold of a page: the margins with a mouse, anywhere with a finger
let d=null;
book.addEventListener('pointerdown',e=>{if(calm||e.button||e.target.closest('button'))return;const r=book.getBoundingClientRect(),x=e.clientX-r.left,edge=e.target.closest('.edge');if(!edge&&e.pointerType==='mouse')return;if(!edge&&e.target.closest('a'))return;d={x:e.clientX,y:e.clientY,w:r.width,edge,dir:edge?(edge.classList.contains('r')?1:-1):0,id:e.pointerId,t:e.timeStamp,on:false};if(edge){e.preventDefault();book.setPointerCapture(e.pointerId);}});
book.addEventListener('pointermove',e=>{if(!d||e.pointerId!==d.id)return;const dx=e.clientX-d.x,dy=e.clientY-d.y;if(!d.on){if(Math.abs(dx)<7)return;if(!d.edge&&Math.abs(dy)>Math.abs(dx)){d=null;return;}const dir=dx<0?1:-1;if(d.dir&&d.dir!==dir)return;if(!start(cur+dir)){d=null;return;}d.dir=dir;d.on=true;book.setPointerCapture(e.pointerId);}
  const q=Math.min(1,Math.max(0,-dx*d.dir/(d.w*1.05)));d.v=q;leaf?.set(d.dir>0?under(1-q*1.7):under(-1+q*2));});
const end=e=>{if(!d||e.pointerId!==d.id)return;const g=d;d=null;if(g.on){const quick=e.timeStamp-g.t<350&&g.v>.06;run(e.type!=='pointercancel'&&(g.v>.28||quick),800);}else if(g.edge&&e.type==='pointerup')turn(cur+g.dir);};
book.addEventListener('pointerup',end);book.addEventListener('pointercancel',end);
addEventListener('resize',()=>finish());
document.documentElement.classList.add('js');show(Math.max(0,pageOf(location.hash)));
}
