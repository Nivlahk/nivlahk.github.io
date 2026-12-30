// Runs the Vertex kernels in kernels.js on WebGPU. Same three calls as the WebGL fallback: step, render, photo.
// What the wick gets, moment to moment. Wax does not climb a wick evenly: the pool runs short and the flame gutters,
// then the melt catches up and it spurts. Draughts come and go too. The simulation decides what the flame makes of it.
window.tendWick=()=>{const h=n=>{const s=Math.sin(n*127.1)*43758.5453;return s-Math.floor(s);},w=(t,s)=>{const i=Math.floor(t),f=t-i,k=f*f*(3-2*f);return (h(i+s*57)*(1-k)+h(i+1+s*57)*k)*2-1;};
  let t=0,at=2.5,mode='',end=0,power=1,supply=1,target=1,draft=0,pull=0;
  return (dt,lit,stir,gust=0,calm=false)=>{t+=dt;if(calm){mode='';at=t+1.5;}
    if(mode&&t>end){if(mode==='gutter'){mode='spurt';end=t+.10+Math.random()*.16;power=1.35+Math.random()*.6;}else{mode='';at=t+(Math.random()<.3?.35+Math.random()*.7:2.2+Math.random()*5);}}
    if(!mode&&t>at){const q=Math.random();if(q<.62){mode='gutter';end=t+.22+Math.random()*.55;power=.12+Math.random()*.35;pull=(Math.random()-.5)*1700;}else{mode='spurt';end=t+.08+Math.random()*.12;power=1.25+Math.random()*.4;}}
    target=mode==='gutter'?power+.22*w(t*15,3):mode==='spurt'?power:1+.10*w(t*2.1,1)+.06*w(t*9,2);
    supply+=(target-supply)*(1-Math.exp(-dt*(mode==='spurt'?34:mode?20:9)));draft+=((mode==='gutter'?pull*(.5+.5*w(t*11,4)):110*w(t*.6,5))-draft)*(1-Math.exp(-dt*9));
    const s=Math.max(0,supply);return {rise:4000,puff:56*s*lit,fuel:lit*Math.min(1,.42+.62*s),thin:7.5+(s<.7?(.7-s)*9:0),fat:3.5,spread:.5,soot:20+8*Math.max(0,s-1),calm:1500,draft:draft+gust,rough:calm?90:mode==='gutter'?900:230,stir,mode,s};};};
window.gpuRoom=async()=>{
  if(!navigator.gpu||!window.KERNELS||new URLSearchParams(location.search).has('gl'))return null;
  const ad=await navigator.gpu.requestAdapter({powerPreference:'low-power'});if(!ad)return null;
  const lim=ad.limits.maxStorageBufferBindingSize,dev=await ad.requestDevice();
  const N=2048*2048,FW=160,FH=200,FC=FW*FH,EDGE=.16,FU=1.25,K={},buf={};
  const mk=(n,len)=>{buf[n]?.destroy();buf[n]=dev.createBuffer({size:len*4,usage:GPUBufferUsage.STORAGE|GPUBufferUsage.COPY_DST,label:n});buf[n].v=(mk.n=(mk.n||0)+1);};
  mk('plank',N);mk('bolt',288);mk('sheets',32);mk('sum',3);mk('level',3);for(const n of ['fv0','fv1','f0','f1'])mk(n,2*FC);for(const n of ['fp0','fp1','frh'])mk(n,FC);
  await Promise.all(Object.entries(KERNELS).map(async([n,k])=>{
    const m=dev.createShaderModule({code:k.code,label:n}),vis=GPUShaderStage.COMPUTE;
    const entries=k.lists.map(([,w],i)=>({binding:i,visibility:vis,buffer:{type:w?'storage':'read-only-storage'}}));entries.push({binding:k.lists.length,visibility:vis,buffer:{type:'uniform'}});
    const lay=dev.createBindGroupLayout({entries});
    K[n]={...k,lay,u:dev.createBuffer({size:k.bytes,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST}),bg:new Map(),pipe:await dev.createComputePipelineAsync({layout:dev.createPipelineLayout({bindGroupLayouts:[lay]}),compute:{module:m,entryPoint:'main'}})};}));
  // the smoke's grid is cut to fit the whole picture, keeping about the same number of cells on any screen
  let GW=0,GH=0,CELLS=0,DYE=0,cell=1;
  const fitAir=(w,h)=>{const c=Math.max(2.6,Math.sqrt(w*h/68000)),gw=2*Math.ceil(w/c/2),gh=2*Math.ceil(h/c/2);if(gw===GW&&gh===GH&&Math.abs(c-cell)<.02)return;
    GW=gw;GH=gh;cell=c;CELLS=gw*gh;DYE=CELLS*6.25;for(const n of ['v0','v1'])mk(n,2*CELLS);for(const n of ['p0','p1','rh'])mk(n,CELLS);for(const n of ['d0','d1'])mk(n,DYE);};
  // the flame uses the same air kernels as the smoke, on its own grid with its own settings
  for(const n of ['carry','press','settle'])K['f_'+n]={...K[n],u:dev.createBuffer({size:K[n].bytes,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST}),bg:new Map()};
  const set=(n,vals)=>{const k=K[n],d=new DataView(new ArrayBuffer(k.bytes));k.fields.forEach(([f,isF],i)=>{if(!(f in vals))throw Error(`kernel ${n} wants ${f}`);isF?d.setFloat32(i*4,vals[f],true):d.setInt32(i*4,vals[f],true);});dev.queue.writeBuffer(k.u,0,d.buffer);k.n=vals.n;};
  const go=(pass,n,map={})=>{const k=K[n],bs=k.lists.map(([l])=>buf[map[l]||l]),key=bs.map(b=>b.v).join();let g=k.bg.get(key);
    if(!g){if(k.bg.size>8)k.bg.clear();g=dev.createBindGroup({layout:k.lay,entries:[...bs.map((b,i)=>({binding:i,resource:{buffer:b}})),{binding:bs.length,resource:{buffer:k.u}}]});k.bg.set(key,g);}
    pass.setPipeline(k.pipe);pass.setBindGroup(0,g);pass.dispatchWorkgroups(Math.ceil(k.n/k.size));};
  // copying finished pixels to the page
  const fmt=navigator.gpu.getPreferredCanvasFormat(),sm=dev.createShaderModule({code:`@group(0)@binding(0) var<storage,read> px:array<u32>;@group(0)@binding(1) var<uniform> w:vec4u;
@vertex fn vs(@builtin(vertex_index) i:u32)->@builtin(position) vec4f{return vec4f(vec2f(f32((i<<1u)&2u),f32(i&2u))*2.0-1.0,0.0,1.0);}
@fragment fn fs(@builtin(position) p:vec4f)->@location(0) vec4f{return unpack4x8unorm(px[u32(p.y)*w.x+u32(p.x)]);}`});
  const show=await dev.createRenderPipelineAsync({layout:'auto',vertex:{module:sm,entryPoint:'vs'},fragment:{module:sm,entryPoint:'fs',targets:[{format:fmt}]},primitive:{topology:'triangle-list'}});
  const screen=(id,name,alphaMode)=>{const c=document.getElementById(id),ctx=c.getContext('webgpu');ctx.configure({device:dev,format:fmt,alphaMode});const u=dev.createBuffer({size:16,usage:GPUBufferUsage.UNIFORM|GPUBufferUsage.COPY_DST});let v=0,bg;
    return {c,fit(w,h){if(c.width!==w||c.height!==h||!buf[name]){c.width=w;c.height=h;mk(name,w*h);}dev.queue.writeBuffer(u,0,new Uint32Array([w,0,0,0]));},
      put(enc){if(v!==buf[name].v){v=buf[name].v;bg=dev.createBindGroup({layout:show.getBindGroupLayout(0),entries:[{binding:0,resource:{buffer:buf[name]}},{binding:1,resource:{buffer:u}}]});}
        const p=enc.beginRenderPass({colorAttachments:[{view:ctx.getCurrentTexture().createView(),loadOp:'clear',storeOp:'store',clearValue:[0,0,0,0]}]});p.setPipeline(show);p.setBindGroup(0,bg);p.draw(3);p.end();}};};
  const back=screen('gl','back','opaque'),air=screen('fx','air','premultiplied'),mist=screen('mist','mistpx','premultiplied');
  const one=f=>{const e=dev.createCommandEncoder(),p=e.beginComputePass();f(p);p.end();dev.queue.submit([e.finish()]);};
  set('wood',{n:N});one(p=>go(p,'wood'));
  // one-dimensional wobble for the flame, worked out here once a frame instead of at every pixel
  const h=n=>{const s=Math.sin(n*127.1)*43758.5453;return s-Math.floor(s);},wob=(t,s)=>{const i=Math.floor(t),f=t-i,k=f*f*(3-2*f);return h(i+s*57)*(1-k)+h(i+1+s*57)*k;};
  let v=0,d=0,fv=0,ff=0,busy=0;
  function flame(s){const n=Math.max(1,Math.min(5,Math.round(s.dt/.0056))),h=s.dt/n,f=s.fire,w={wx:80,wy:30},c={n:FC,gw:FW,gh:FH,dt:h,mx:s.mx*FU/n,my:-s.my*FU/n,open:1,edge:EDGE,...w};
    set('f_carry',c);set('swell',{...c,puff:f.puff});set('f_press',c);set('f_settle',c);set('tally',c);set('glow',{n:1,calm:f.calm,ease:1-Math.exp(-s.dt*38),...w});
    set('heat',{...c,t:s.T,rise:f.rise,wu:s.mx/s.dt*FU,wv:-s.my/s.dt*FU,draft:f.draft,rough:f.rough,sx:f.stir[0],sy:f.stir[1],su:f.stir[2]/n,sv:f.stir[3]/n});
    set('burn',{...c,spread:Math.min(.85,f.spread*h/.0056),fuel:f.fuel,make_:f.soot,fat:f.fat,thin:f.thin});
    one(p=>{for(let q=0;q<n;q++){const V=m=>({vin:'fv'+fv,vout:'fv'+(1-fv),...m});go(p,'f_carry',V());fv=1-fv;go(p,'heat',V({fire:'f'+ff}));fv=1-fv;go(p,'swell',{vin:'fv'+fv,rh:'frh',fire:'f'+ff});
      for(let i=0;i<14;i++)go(p,'f_press',{pin:'fp'+i%2,pout:'fp'+(1-i%2),rh:'frh'});go(p,'f_settle',V({pin:'fp0'}));fv=1-fv;go(p,'burn',{vin:'fv'+fv,fire:'f'+ff,fout:'f'+(1-ff)});ff=1-ff;}
      go(p,'tally',{fire:'f'+ff});go(p,'glow');});}
  return {name:'webgpu',smoke:true,most:Math.min(3.2e6,lim/4),lost:dev.lost,busy:()=>busy>1,
    fitAir,
    step(s){const k=2.3214/cell,[x,y]=s.wick,wx=x/cell,wy=GH-y/cell,g={n:CELLS,gw:GW,gh:GH,dw:GW*2.5,dh:GH*2.5,dt:s.dt,mx:0,my:0,open:1,k,wx,wy,ax:wx-s.mx/cell,ay:wy+s.my/cell},V=['v0','v1'],D=['d0','d1'];
      set('carry',g);set('push',{...g,t:s.T,lit:s.lit,src:s.src,jit:wob(s.T*2.3,1)-.5,wu:s.mx/cell/s.dt,wv:-s.my/cell/s.dt,sx:s.stir[0]/cell,sy:GH-s.stir[1]/cell,su:s.stir[2]*k,sv:-s.stir[3]*k});set('gather',g);set('press',g);set('settle',g);
      set('drift',{...g,n:DYE,keep:Math.exp(-s.dt*.13),src:s.src,lift:(3+9*(1-s.lit)+40*s.lit)/cell,wide:(2.2+.6*s.lit)*k*k,edge:EDGE,escape:s.escape??9,zoom:cell*FU});
      one(p=>{const flip=(n,m)=>{go(p,n,{vin:V[v],vout:V[1-v],...m});v=1-v;};flip('carry');flip('push',{dye:D[d]});go(p,'gather',{vin:V[v]});
        for(let i=0;i<16;i++)go(p,'press',{pin:'p'+i%2,pout:'p'+(1-i%2)});flip('settle',{pin:'p0'});go(p,'drift',{vin:V[v],dye:D[d],dout:D[1-d],fire:'f'+ff});d=1-d;});
      flame(s);},
    render(s){const c=back.c,w=c.width,H=c.height,[wx,wy,ww,wh]=s.win,[cx,cy,ch]=s.can,[bx,by,bw,bh]=s.pap[0],L=s.layer;
      back.fit(w,H);air.fit(L.w,L.h);const mw=GW*2.5,mh=GH*2.5;mist.fit(mw,mh);mist.c.style.width=mw*cell/2.5+'px';mist.c.style.height=mh*cell/2.5+'px';
      dev.queue.writeBuffer(buf.bolt,0,s.bolt);dev.queue.writeBuffer(buf.sheets,0,new Float32Array(s.pap.slice(0,8).flat()));
      const all={sc:s.k,flash:s.flash,lit:s.lit,edge:EDGE,amb:s.amb,cx,cy,ch};
      set('scene',{...all,n:w*H,w,ox:0,oy:s.y-s.OS,t:s.sky,desk:s.desk,wx,wy,ww,wh,lx:s.ptr[0],ly:s.ptr[1],lz:s.ptr[2],bx,by_:by,bw,bh,nb:s.nb,np:Math.min(8,s.pap.length),ba:s.ba,be:s.be,hx:s.hit[0],hy:s.hit[1],shx:s.sh[0],shy:s.sh[1],shz:s.sh[2]});
      set('candle',{...all,n:L.w*L.h,w:L.w,ox:L.x,oy:L.y,lz:s.ptr[2]});
      set('haze',{...all,n:mw*mh,w:mw,h:mh,sc:cell/2.5});
      const e=dev.createCommandEncoder(),p=e.beginComputePass();go(p,'haze',{rgba:'mistpx',dye:'d'+d});go(p,'scene',{rgba:'back'});go(p,'candle',{rgba:'air',fire:'f'+ff});p.end();back.put(e);air.put(e);mist.put(e);dev.queue.submit([e.finish()]);busy++;dev.queue.onSubmittedWorkDone().finally(()=>busy--);}};
};
