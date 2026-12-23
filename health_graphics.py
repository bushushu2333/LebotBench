"""Embedded WebGL 2 island scene. Generated geometry, fixed camera, no web requests."""

PREVIEW = r'''
<section id="lb-trial" aria-labelledby="lh-play">
  <div class="lh-overview">
    <h2 id="lh-play">游戏预览 · 灯塔海湾</h2><span class="lh-chip">可选 · 单独计时</span>
  </div>
  <p>让浏览器实时绘制 3D 海面、灯塔和航行中的小船。请保持页面在前台，切到其他标签会终止测试。此项不影响本机开发分。</p>
  <div class="lh-controls">
    <button type="button" data-run="15">试玩 15 秒</button>
    <button type="button" data-run="120">连续测 3 轮 × 120 秒</button>
    <button type="button" data-stop hidden>停止</button>
  </div>
  <p data-state role="status" aria-live="polite">画面固定为 1280 × 720。使用 WebGL 2，帧率会受显示器刷新率和浏览器影响。</p>
  <progress data-meter hidden max="1" value="0" aria-label="游戏预览进度"></progress>
  <canvas hidden width="1280" height="720" aria-label="低多边形风格的海湾与灯塔"></canvas>
  <p class="lh-renderer" data-driver></p>
  <div data-result hidden>
    <div class="lh-cells"></div>
    <p>帧时间越短，动作越流畅。第 99 百分位帮助判断偶发卡顿。长帧指超过 50 毫秒的帧。</p>
    <a class="lh-export" download="LebotBench-Lighthouse.json">保存游戏预览记录</a>
    <details><summary style="margin-top:15px;cursor:pointer">和另一台电脑的预览记录比较</summary>
      <p>选择同一模式导出的 JSON，以选中的记录为 100 分。尽量使用相同浏览器和屏幕刷新率。文件只在本机读取。</p>
      <input type="file" accept=".json,application/json" aria-label="本地游戏预览参考记录" style="max-width:100%;margin-top:10px">
      <p data-relative role="status"></p>
    </details>
  </div>
  <noscript>需要允许本地网页脚本才能运行游戏预览。</noscript>
</section>
<script>
(()=>{
'use strict';
const root=document.getElementById('lb-trial'), $=s=>root.querySelector(s);
const canvas=$('canvas'), state=$('[data-state]'), meter=$('[data-meter]'), stop=$('[data-stop]');
const results=$('[data-result]'), file=$('input'), relative=$('[data-relative]');
const buttons=Array.from(root.querySelectorAll('[data-run]'));
const scene='LebotBench-Lighthouse-1', width=1280, height=720;
let active=false, raf=0, url='', report=null, gl=null, dispose=null;
const fmt=x=>x.toFixed(1);
const median=xs=>{
  const v=[...xs].sort((a,b)=>a-b), n=Math.floor(v.length/2);
  return v.length%2?v[n]:(v[n-1]+v[n])/2;
};
const vec=(a,b)=>a.map((v,i)=>v-b[i]);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const unit=v=>{const len=Math.hypot(...v)||1;return v.map(f=>f/len)};
function island(){
  let seed=233;
  const rnd=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
  const sky=[], water=[], world=[], boat=[];
  let out=world;
  const color=c=>[c>>16,(c>>8)&255,c&255].map(k=>k/255);
  function tri(a,b,c,tint){
    const n=unit(cross(vec(b,a),vec(c,a))), rgb=color(tint);
    for(const p of [a,b,c]) out.push(...p,...n,...rgb);
  }
  function quad(a,b,c,d,tint){tri(a,b,c,tint);tri(c,d,a,tint)}
  function box(x,y,z,w,h,d,tint){
    const points=Array.from({length:8},(_,i)=>[x+(i&1?.5:-.5)*w,y+(i&2?.5:-.5)*h,z+(i&4?.5:-.5)*d]);
    for(const side of [[0,1,3,2],[4,5,7,6],[0,4,5,1],[2,6,7,3],[0,4,6,2],[1,5,7,3]])
      quad(...side.map(k=>points[k]),tint);
  }
  const TAU=Math.PI*2;
  function ring(x,y,z,r,h,s,tint,n=10,shape=null){
    const point=(i,size,dy)=>[x+Math.sin(i*TAU/n)*size*(shape?shape[i%n]:1),y+dy,z+Math.cos(i*TAU/n)*size*(shape?shape[i%n]:1)];
    for(let i=0;i<n;i++){
      const a=point(i,r,0),b=point(i+1,r,0),c=point(i+1,s,h),d=point(i,s,h);
      tri(a,b,c,tint);
      if(s>0){tri(c,d,a,tint);tri(c,d,[x,y+h,z],tint)}
    }
  }
  // Four profiles share one irregular coastline so no gaps open along the cliffs.
  const coast=Array.from({length:32},()=>.9+rnd()*.22);
  ring(0,-1,0,7.5,1.5,6.8,0x8a7669,32,coast);
  ring(0,.5,0,6.8,.5,6.3,0xf5c990,32,coast);
  ring(0,1,0,6.3,.35,5.8,0x92ba65,32,coast);
  ring(0,1.35,0,5.8,.01,5.6,0xa5ce78,32,coast);
  const ink=0x2a4251,red=0xf36226,white=0xfff2d7;
  ring(0,1.35,0,1.8,.36,1.76,ink,24);
  for(let i=0;i<5;i++) ring(0,1.71+i,0,1.4-i*.1,1,1.3-i*.1,i%2?red:white,24);
  ring(0,6.71,0,1.4,.21,1.4,ink,24);
  ring(0,6.92,0,.87,1.13,.87,0xffcf57,16);
  for(let i=0;i<12;i++){
    const a=i*TAU/12;
    box(Math.sin(a)*.88,7.47,Math.cos(a)*.88,.085,1.14,.085,ink);
    box(Math.sin(a)*1.29,7.13,Math.cos(a)*1.29,.054,.42,.054,ink);
  }
  ring(0,8.05,0,1.21,.76,.15,red,20);
  ring(0,8.81,0,.09,.55,.07,ink,8);
  for(const side of [-1,1]){
    box(0,2.23,side*1.36,.57,1.06,.13,ink);
    box(side*1.11,4.2,0,.11,.54,.36,ink);
    box(0,6.2,side*.95,.31,.5,.1,ink);
  }
  // Woods, coastal cottages and piers.
  for(let i=0;i<50;i++){
    const a=rnd()*TAU,r=2.4+rnd()*2.7,x=Math.sin(a)*r,z=Math.cos(a)*r;
    if(Math.abs(z)<1.25 || Math.abs(x)<.75) continue;
    const size=.6+rnd()*.9;
    ring(x,1.35,z,.092,size*.8,.088,0x805441,6);
    ring(x,1.35+size*.42,z,size*.5,size,0,0x137463,7);
    ring(x,1.35+size*.9,z,size*.41,size*.94,0,0x42a36f,7);
  }
  for(const s of [-1,1]){
    box(s*3.6,1.96,0,2,1.18,1.74,white);
    ring(s*3.6,2.55,0,1.68,.81,.01,red,4);
    box(s*4.58,1.84,0,.08,.91,.48,ink);
    for(const z of [-.872,.872]) box(s*3.6,2.05,z,.54,.55,.075,ink);
    for(let k=0;k<20;k++) box(0,1.37,s*(1.8+.32*k),.99,.12,.29,0xd7a267);
    for(let k=0;k<4;k++) for(const x of [-.4,.4])box(x,.68,s*(6+k*.74),.14,1.63,.14,ink);
  }
  for(let k=0;k<52;k++){
    const a=k*TAU/52,r=32+rnd()*14,x=Math.sin(a)*r,z=Math.cos(a)*r;
    const size=2.5+rnd()*5;
    ring(x,-1,z,size*1.38,size*1.25,.33*size,k%2?0x5b9394:0x75a990,7);
    ring(x,size*1.25-1,z,.33*size,.33*size,0,size>5?0xf1eddb:0x81b497,7);
  }
  for(let k=0;k<240;k++){
    const a=k*TAU/240,r=15+rnd()*11,x=Math.sin(a)*r,z=Math.cos(a)*r,size=.14+rnd()*.5;
    ring(x,-.32,z,size*1.4,size+.44,.35*size,k%2?0x396271:0x6a786d,6);
  }
  for(let i=0;i<11;i++){
    const a=i*TAU/11,x=13.3*Math.cos(a),z=13.3*Math.sin(a);
    ring(x,-.23,z,.36,.47,.27,red,9);ring(x,.24,z,.27,.32,.14,white,9);
    ring(x,.56,z,.09,.53,.05,red,8);
  }
  out=boat;
  ring(0,-.18,0,.68,.49,.93,ink,9);
  ring(0,.31,0,.93,.18,.91,red,9);
  box(0,1.65,0,.08,2.35,.08,ink);
  tri([.08,.74,0],[.08,2.48,0],[1.24,.74,0],white);
  tri([-.08,.74,0],[-.08,2.21,0],[-1.05,.74,0],red);
  tri([0,2.51,0],[0,2.82,0],[.62,2.58,0],red);
  out=water;
  for(let i=-96;i<96;i++) for(let k=-96;k<96;k++){
    const x=i*.45,z=k*.45;
    quad([x,0,z],[x+.45,0,z],[x+.45,0,z+.45],[x,0,z+.45],0x239baa);
  }
  out=sky;
  tri([-1,-1,0],[3,-1,0],[-1,3,0],0xffffff);
  return [sky,world,boat,water];
}
const vertex=`#version 300 es
layout(location=0) in vec3 a;
layout(location=1) in vec3 n;
layout(location=2) in vec3 c;
uniform vec3 eye;
uniform float t;
uniform int kind;
out vec3 normal;
out vec3 color;
out vec3 worldPos;
void main(){
 vec3 p=a; normal=n; color=c; worldPos=p;
 if(kind==0){gl_Position=vec4(a.xy,.99998,1.);return;}
 if(kind==2){
   float b=.32*t;
   mat2 m=mat2(cos(b),sin(b),-sin(b),cos(b));
   p.xz=m*(p.xz+vec2(9.6,0.)); normal.xz=m*n.xz;
   p.y+=.06*sin(3.*t);
 }
 if(kind==3){
   float u=p.x*1.54+t*2.1,v=p.z*1.13-t*1.72;
   p.y=.056*sin(u)+.064*sin(v)+.03*sin(2.*v+u);
   normal=normalize(vec3(-.0862*cos(u)-.0462*cos(2.*v+u),1.,-.0723*cos(v)-.0678*cos(2.*v+u)));
 }
 vec3 forward=normalize(vec3(0.,3.1,0.)-eye);
 vec3 right=normalize(cross(forward,vec3(0,1,0)));
 vec3 up=cross(right,forward);
 vec3 q=p-eye; float dist=dot(q,forward);
 gl_Position=vec4(1.125*dot(q,right),2.*dot(q,up),1.002002*dist-.2002002,dist);
 worldPos=p;
}`;
const fragment=`#version 300 es
precision highp float;
precision highp int;
in vec3 normal;
in vec3 color;
in vec3 worldPos;
out vec4 pixel;
uniform vec3 eye;
uniform int kind;
uniform float t;
void main(){
 vec3 sky=vec3(.98,.91,.78);
 if(kind==0){
   vec2 uv=gl_FragCoord.xy/vec2(1280.,720.);
   vec3 base=mix(sky,vec3(.33,.72,.89),smoothstep(.45,1.,uv.y));
   float yaw=.138*t-.6;
   float sun=length((uv-vec2(.5-.5625*sin(yaw)/max(.01,cos(yaw)),.82))*vec2(1.7778,1.));
   float visible=smoothstep(.5,.8,cos(yaw));
   pixel=vec4(mix(base,vec3(1.,.96,.76),visible*(1.-smoothstep(.065,.069,sun)+.17*exp(-sun*9.))),1.);return;
 }
 vec3 dir=eye-worldPos; vec3 v=normalize(dir),N=normalize(normal);
 if(dot(N,v)<0.)N=-N;
 vec3 l=normalize(vec3(.75,1.,.42));
 vec3 base=color*(.69+.35*max(dot(l,N),0.)+.08*N.y);
 if(kind==3){
   float f=pow(1.-max(0.,dot(N,v)),3.);
   float spec=pow(max(0.,dot(N,normalize(l+v))),75.);
   float radial=length(worldPos.xz)+.18*sin(2.*worldPos.x+t);
   base=mix(vec3(.12,.69,.73),vec3(.07,.34,.53),smoothstep(7.,19.,radial));
   base=mix(base,vec3(.99,.97,.85),1.-smoothstep(6.92,7.32,radial));
   base+=.09*N.x+.1*N.z+.14*worldPos.y;
   base=mix(base,vec3(.76,.87,.91),.75*f)+.76*spec;
   float b=.32*t;
   vec2 wake=mat2(cos(b),-sin(b),sin(b),cos(b))*worldPos.xz-vec2(9.6,0.);
   float foam=abs(abs(wake.x)+wake.y*.27-.41)+.05*sin(12.*wake.y+t*6.);
   float trail=(1.-smoothstep(.03,.22,foam))*smoothstep(-5.,-.9,wake.y)*(1.-smoothstep(-.4,0.,wake.y));
   base=mix(base,vec3(.87,.99,.96),trail*.77);
 }
 base=mix(base,sky,smoothstep(21.,72.,length(dir))*.86);
 pixel=vec4(base,1.);
}`;
function create(){
  const opts={alpha:false,antialias:false,depth:true,preserveDrawingBuffer:false};
  gl=canvas.getContext('webgl2',{...opts,failIfMajorPerformanceCaveat:true})||canvas.getContext('webgl2',opts);
  if(!gl||gl.isContextLost()) throw Error('当前浏览器无法运行 WebGL 2，图形专项未测。');
  if(gl.drawingBufferWidth!==width||gl.drawingBufferHeight!==height) throw Error('无法建立固定分辨率的画面，专项未测。');
  const ext=gl.getExtension('WEBGL_debug_renderer_info');
  const renderer=String(ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)).slice(0,180);
  const software=/swiftshader|llvmpipe|softpipe|software|microsoft basic render|lavapipe/i.test(renderer);
  const accel=software?'检测到软件渲染':/nvidia|amd|apple m\d|radeon|intel|geforce|adreno|mali/i.test(renderer)?'检测到图形设备':'无法确认硬件加速状态';
  $('[data-driver]').textContent='WebGL 2 · '+accel+' · '+renderer;
  const program=gl.createProgram(),bufs=[],arrays=[];
  dispose=()=>{
    gl.bindVertexArray(null);gl.bindBuffer(gl.ARRAY_BUFFER,null);gl.useProgram(null);
    for(const b of bufs) gl.deleteBuffer(b);
    for(const a of arrays) gl.deleteVertexArray(a);
    gl.deleteProgram(program);
  };
  for(const [type,src] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
    const s=gl.createShader(type);
    gl.shaderSource(s,src);gl.compileShader(s);gl.attachShader(program,s);gl.deleteShader(s);
  }
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error('着色器初始化失败，专项未测。');
  gl.useProgram(program);gl.enable(gl.DEPTH_TEST);gl.viewport(0,0,width,height);
  const eye=gl.getUniformLocation(program,'eye'),time=gl.getUniformLocation(program,'t'),kind=gl.getUniformLocation(program,'kind');
  const objs=island().map(data=>{
    const vao=gl.createVertexArray(), buffer=gl.createBuffer();
    gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);bufs.push(buffer);arrays.push(vao);
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);
    for(let i=0;i<3;i++){gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,3,gl.FLOAT,false,36,i*12)}
    return [vao,data.length/9];
  });
  function draw(t){
    const a=.138*t+.36;
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.uniform3f(eye,19.5*Math.sin(a),8+2*Math.sin(.23*t),19.5*Math.cos(a));
    gl.uniform1f(time,t);
    objs.forEach(([vao,count],i)=>{
      gl.uniform1i(kind,i);gl.bindVertexArray(vao);gl.drawArrays(gl.TRIANGLES,0,count);
    });
  }
  draw(0);
  const sample=new Uint8Array(4);
  gl.readPixels(640,360,1,1,gl.RGBA,gl.UNSIGNED_BYTE,sample);
  if(gl.getError()!==gl.NO_ERROR || sample[0]+sample[1]+sample[2]===0)
    throw Error('未能确认画面正确输出，专项未测。');
  return {draw,renderer,software};
}
function end(text){
  active=false;cancelAnimationFrame(raf);
  if(dispose){dispose();dispose=null}
  buttons.forEach(b=>b.disabled=false);stop.hidden=true;meter.hidden=true;canvas.hidden=true;
  state.textContent=text;
}
function summarize(data){
  if(data.scene!==scene||![15,120].includes(data.seconds)||data.width!==width||data.height!==height||
      !Number.isFinite(data.ready_ms)||data.ready_ms<=0||!Array.isArray(data.frames_ms)||
      data.frames_ms.length!==(data.seconds===15?1:3)) throw Error('记录版本、时长或格式不符。');
  const rounds=data.frames_ms.map(values=>{
    if(!Array.isArray(values)||values.length<3||values.some(x=>!Number.isFinite(x)||x<=0))
      throw Error('缺少有效帧记录。');
    const elapsed=values.reduce((s,v)=>s+v,0);
    if(elapsed<data.seconds*995||elapsed>data.seconds*1000+5000) throw Error('帧记录时长不完整。');
    const ordered=[...values].sort((a,b)=>a-b);
    return {fps:1000*values.length/elapsed,mid:median(ordered),slow:ordered[Math.ceil(.99*ordered.length)-1],
            stalls:values.filter(x=>x>50).length};
  });
  return {ready:data.ready_ms,fps:median(rounds.map(r=>r.fps)),mid:median(rounds.map(r=>r.mid)),
    slow:median(rounds.map(r=>r.slow)),stalls:rounds.reduce((x,y)=>x+y.stalls,0),rounds};
}
function finish(data){
  const m=summarize(data);
  report=data;
  const tiles=$('.lh-cells');tiles.replaceChildren();
  for(const [name,v,hint] of [
    ['首帧就绪',fmt(m.ready)+' ms','含场景生成与着色器准备'],
    ['平均帧率',fmt(m.fps)+' FPS','多轮时取中位数'],
    ['典型帧时间',fmt(m.mid)+' ms','中位数'],
    ['较慢帧时间',fmt(m.slow)+' ms','第 99 百分位'],
    ['长帧总数',String(m.stalls),'所有轮次合计'],
    ['每轮帧率',m.rounds.map(r=>fmt(r.fps)).join(' / '),'FPS']
  ]){
    const tile=document.createElement('div');tile.className='lh-tile';
    for(const [tag,t] of [['span',name],['b',v],['small',hint]]){
      const node=document.createElement(tag);node.textContent=t;tile.append(node);
    }
    tiles.append(tile);
  }
  if(url) URL.revokeObjectURL(url);
  url=URL.createObjectURL(new Blob([JSON.stringify({...data,summary:m})],{type:'application/json'}));
  $('.lh-export').href=url;
  results.hidden=false;file.value='';relative.textContent='';
  end('已完成 '+m.rounds.length+' 轮。结果只保留在当前页面，需要时请保存记录。');
}
function run(seconds){
  if(active||document.hidden)return;
  buttons.forEach(b=>b.disabled=true);
  results.hidden=true;stop.hidden=false;meter.hidden=false;meter.value=0;canvas.hidden=false;
  active=true;report=null;$('[data-driver]').textContent='';
  state.textContent='正在准备海湾场景…';
  const total=seconds===15?1:3;
  const begin=performance.now();
  try{
    const machine=create();
    const data={scene,width,height,seconds,renderer:machine.renderer,software:machine.software,
                ready_ms:performance.now()-begin,frames_ms:[]};
    let warm=performance.now(),first=null,prev=warm,frames=[],lastUpdate=-1;
    function tick(){
      if(!active)return;
      try{
        const now=performance.now();
        if(gl.isContextLost()) throw Error('图形设备连接已断开，本次成绩已取消。');
        if(now-prev>5000) throw Error('检测到长时间中断，建议保持页面在前台后重测。');
        if(now-warm<2000){
          machine.draw(0);prev=now;
        }else{
          if(first===null){first=now;prev=now}
          else if(now>prev){frames.push(now-prev);prev=now}
          const elapsed=(now-first)/1000;
          if(elapsed>=seconds){
            if(gl.getError()!==gl.NO_ERROR)throw Error('图形设备返回错误，本次未计分。');
            data.frames_ms.push(frames);
            if(data.frames_ms.length===total){finish(data);return}
            first=null;warm=now;frames=[];lastUpdate=-1;
          }else{
            machine.draw(elapsed);
            if(Math.floor(elapsed)!==lastUpdate){
              lastUpdate=Math.floor(elapsed);
              meter.value=(data.frames_ms.length+elapsed/seconds)/total;
              state.textContent='第 '+(data.frames_ms.length+1)+' / '+total+' 轮 · 本轮还剩 '+Math.ceil(seconds-elapsed)+' 秒';
            }
          }
        }
        raf=requestAnimationFrame(tick);
      }catch(err){end(err.message)}
    }
    raf=requestAnimationFrame(tick);
  }catch(err){end(err.message)}
}
buttons.forEach(b=>b.addEventListener('click',()=>run(Number(b.dataset.run))));
stop.addEventListener('click',()=>end('已停止，未生成本次图形成绩。'));
document.addEventListener('visibilitychange',()=>{
  if(active&&document.hidden)end('页面转到后台，已取消测试。回到前台后可重新开始。');
});
canvas.addEventListener('webglcontextlost',e=>{
  e.preventDefault();if(active)end('图形设备连接中断，已取消本次测试。');
});
file.addEventListener('change',async()=>{
  try{
    const f=file.files[0], current=report;
    if(!f||!current)return;
    if(f.size>5*1024*1024)throw Error('文件过大，请选择本页面导出的记录。');
    const ref=JSON.parse(await f.text());
    if(report!==current)return;
    if(!ref||ref.seconds!==current.seconds)throw Error('请选择相同测试模式的记录。');
    const a=summarize(current),b=summarize(ref);
    const score=100*(b.ready/a.ready)**.3*(b.mid/a.mid)**.4*(b.slow/a.slow)**.3;
    if(!Number.isFinite(score))throw Error('无法复算参考记录。');
    relative.textContent='相对预览分 '+fmt(score)+' · 所选记录为 100。'+
      (current.software||ref.software?'有一方检测到软件渲染，请谨慎比较。':'仅供本地对照。');
  }catch(err){relative.textContent=err instanceof SyntaxError?'请选择有效的 JSON 记录。':err.message}
});
})();
</script>'''
