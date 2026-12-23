// Local files are untrusted. Render all imported values as text, never as markup or links.
(() => {
'use strict';
const byId = id => document.getElementById(id);
const result = byId('compare-result'), clear = byId('clear-results');
const scenes = {code:'改代码',web:'做网页',game:'模拟闯关',io:'整理文件'};
const fmt = (v,s='',d=1) => v == null ? '未记录' : v.toLocaleString('zh-CN',{maximumFractionDigits:d}) + s;
const good = x => Number.isFinite(x) && x >= 0;
const pos = x => good(x) && x > 0;
const label = x => typeof x === 'string' && x.trim() && x.length < 512;
const hash = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x);
const equal = (x,y) => good(x) && good(y) && Math.abs(x-y) < 1e-8;
const length = (arr,n) => Array.isArray(arr) && arr.length === n;
const sum = arr => arr.reduce((s,x)=>s+x,0);
const median = arr => {
 const a=arr.slice().sort((x,y)=>x-y), n=a.length;
 return (a[Math.floor((n-1)/2)] + a[Math.floor(n/2)])/2;
};
class ReportError extends Error {}
function check(ok,msg='记录不完整或汇总有误。请重新选择原始 result.json。'){
 if (!ok) throw new ReportError(msg);
}
function hardware(doc) {
 const r=doc.replay, s=doc.summary, short=r.mode==='quick';
 const n=short?3:7, seconds=short?15:900;
 check(short || r.mode==='standard','请选择 2.0 的短测或长测记录。');
 check(r.rule==='2.0-replay.1' && hash(r.fingerprint) && label(r.python));
 check(r.duration_s===seconds && pos(r.elapsed_s) && r.elapsed_s>=seconds && length(r.rounds,n));
 check((s.score===null && s.reference_sha256===null) ||
      (Number.isSafeInteger(s.score) && s.score>0 && hash(s.reference_sha256)));
 const cpu=doc.preflight.cpu_median;
 check(cpu===null || (good(cpu) && cpu<=100));
 for (const scene of Object.keys(scenes)){
   const t=r.metrics[scene], bins=r.bins[scene];
   check(length(bins,seconds) && bins.every(v=>Number.isInteger(v) && v>=0 && v<100000));
   for(const key of ['solo_ms','four_ms']){
     const xs=r.rounds.map(row=>row[scene][key]);
     check(xs.every(pos) && equal(median(xs), t[key]));
   }
   const first=short?sum(bins.slice(0,5))/5:sum(bins.slice(60,360))/300;
   const end=short?sum(bins.slice(10))/5:sum(bins.slice(600))/300;
   check(first>0 && end>0 && equal(t.early_tps,first) && equal(t.sustained_tps,end));
   check(equal(4000/t.four_ms,t.four_tps) && equal(100*end/first,t.retention_pct));
 }
 let base=null;
 if(s.score!==null){
   const names=Object.keys(scenes);
   check(length(s.ratios,3) && s.ratios.every(pos));
   for(const key of names)check(length(s.scene_ratios[key],3) && s.scene_ratios[key].every(pos));
   const weighted=[.4,.35,.25].map((w,i)=>{
     const avg=sum(names.map(key=>Math.log(s.scene_ratios[key][i])))/names.length;
     check(equal(Math.exp(avg),s.ratios[i]));
     return w*avg;
   });
   check(Math.abs(1e6*Math.exp(sum(weighted))-s.score)<=.500001,'分项和总分不一致。请重新选择原始记录。');
   base=names.flatMap(key=>{
     const [a,b,c]=s.scene_ratios[key],t=r.metrics[key];
     return [a*t.solo_ms,t.four_tps/b,t.sustained_tps/c];
   });
   check(base.every(pos));
 }
 const env=doc.environment, stats=doc.monitor?.stats, device=doc.monitor?.device;
 const sensor=(key,stat)=>good(stats?.[key]?.[stat])?stats[key][stat]:null;
 const health={
   gpu:label(device?.gpu)?device.gpu:null, ram:sensor('ram_gib','median'),
   free:sensor('available_gib','min'), disk:sensor('disk_free_gib','min'),
   cpuTemp:sensor('cpu_c','max'), gpuTemp:sensor('gpu_c','max')
 };
 return {type:'hardware',title:[env.cpu,env.os,env.arch].filter(label).join(' · ') || '本机报告',
   description:short?'本机短测 · 3 轮':'本机长测 · 7 轮', cpu, score:s.score,
   health,base,reference:s.reference_sha256, mode:r.mode,rule:r.rule,python:r.python,fingerprint:r.fingerprint, metrics:r.metrics};
}
function agentLevel(row,m,k) {
 const s=row.summary, times=[], ids=[], costs=[];
 const failed=new Set(), latency=[], first=[];
 let calls=0,limited=0;
 let actual=0, scored=0;
 check(s.k===k && [1,2,4,8].includes(k) && k<=m.questions && length(row.runs,m.repeats));
 for(const batch of row.runs){
   check(length(batch,k));
   let duration=0, adjusted=0;
   const seen=new Set();
   for(const lane of batch){
     check(length(lane,m.questions/k));
     let end=0,extra=0;
     for (const task of lane){
       const {offset,seconds,id,passed,category,cost_usd}=task;
       check(typeof id==='string' && /^(code|web|game)-0[1-8]$/.test(id) && category===id.split('-')[0] && !seen.has(id));
       seen.add(id); ids.push(id);
       check(good(seconds) && good(offset) && offset+1e-5>=end && typeof passed==='boolean');
       end=offset+seconds;
       check(good(end));
       if(passed){check(seconds<=m.timeout);times.push(seconds)}
       else {extra+=Math.max(0,m.timeout-seconds);failed.add(id)}
       check(Array.isArray(task.traces) && task.traces.length<=2);
       for(const trace of task.traces){
         calls++;
         if(trace.status===429)limited++;
         if(good(trace.connect_ms))latency.push(trace.connect_ms);
         if(good(trace.first_ms))first.push(trace.first_ms);
       }
       costs.push(cost_usd);
     }
     duration=Math.max(duration,end); adjusted=Math.max(adjusted,end+extra);
   }
   check(pos(duration));
   actual+=duration; scored+=adjusted;
 }
 const passed=times.length, count=m.questions*m.repeats;
 check(new Set(ids).size===m.questions);
 check(pos(actual) && pos(scored) && s.count===count && s.passed===passed && equal(s.points,100*passed/count));
 check(equal(s.actual_per_hour,3600*passed/actual) && equal(s.scored_per_hour,3600*passed/scored));
 return {passed,count,points:s.points,actual:s.actual_per_hour,adjusted:s.scored_per_hour,
   stable:m.repeats===3?100*(m.questions-failed.size)/m.questions:null,
   connect:latency.length?median(latency):null,first:first.length?median(first):null,
   limited:calls?limited:null,median:passed?median(times):null,cost:passed && costs.every(good) ? sum(costs)/passed:null,ids:ids.join('/')};
}
function agents(doc){
 const m=doc.manifest;
 check(label(m.model) && label(m.harness) && label(m.provider) && typeof m.profile==='string' && m.profile.length<=180);
 check(['sample','trial','full'].includes(m.scale));
 const [q,n]={sample:[1,1], trial:[8,2], full:[24,3]}[m.scale];
 check(m.questions===q && m.repeats===n && hash(m.suite) && m.schedule==='2.0-r1');
 check(good(m.timeout) && m.timeout>=1 && m.timeout<=3600);
 check((m.max_usd===null && m.track==='等时') || (pos(m.max_usd) && m.track==='外部预算声明'));
 check(Array.isArray(m.levels) && m.levels.length>0 && m.levels.length<=4 &&
   new Set(m.levels).size===m.levels.length && length(doc.outcomes,m.levels.length));
 const levels=new Map(m.levels.map((k,i)=>[k,agentLevel(doc.outcomes[i],m,k)]));
 return {type:'agents', title:m.model+' · '+m.harness, description:q+' 题 × '+n+' 轮 · '+m.track, m,levels};
}
function parse(text){
 const doc=JSON.parse(text);
 check(doc && ['2.0.0','2.0.1'].includes(doc.app_version),'请使用 LebotBench 2.0.0 或 2.0.1 生成的 result.json。');
 if(doc.kind==='hardware')return hardware(doc);
 if(doc.kind==='agents')return agents(doc);
 throw new ReportError('暂只支持本机跑分和 AI 自动测试，不支持手动答题或本地推理专项。');
}
function element(tag,content){
 const el=document.createElement(tag);
 if(content!=null)el.textContent=content;
 return el;
}
function note(text,ok=false){
 const p=element('p',text); p.className=ok?'msg good':'msg';result.append(p);
}
function table(title,a,b,rows){
 const t=element('table');t.className='compare-table';
 const header=t.createTHead().insertRow();
 for(const col of [title,'A','B']){
   const th=element('th',col); th.scope='col';header.append(th);
 }
 const body=t.createTBody();
 for(const [key,get] of rows){
   const row=body.insertRow(), th=element('th',key);th.scope='row';
   row.append(th,element('td',get(a)),element('td',get(b)));
 }
 result.append(t);
}
function computers(a,b){
 check(a.mode===b.mode,'短测和长测的时长不同。请用相同模式再测一次。');
 check(['rule','python','fingerprint','reference'].every(f=>a[f]===b[f]),
       '工作内容、运行环境版本或参考机数据不同。请用同一版安装包和基准重测。');
 check(a.base===null || a.base.every((v,i)=>equal(v,b.base[i])),'两份报告的参考速度不一致，请使用相同的基准重测。');
 note(a.description+' · 测试方法一致。先看开始前电脑有多忙，再比较速度。',true);
 const rows=[['开始前 CPU 占用',v=>fmt(v.cpu,'%')]];
 if(a.score!==null)rows.push(['开发参考分',v=>fmt(v.score,' 分',0)]);
 table('本机测试',a,b,rows);
 const conditions=[
   ['内存总量','ram',' GiB'],['可用内存最低值','free',' GiB'],['磁盘剩余空间','disk',' GiB'],
   ['显卡','gpu',''],['CPU 最高温度','cpuTemp',' ℃'],['显卡最高温度','gpuTemp',' ℃']
 ].filter(([,key])=>a.health[key]!==null || b.health[key]!==null)
   .map(([name,key,unit])=>[name,v=>key==='gpu'?(v.gpu||'未记录'):fmt(v[key],unit)]);
 if(conditions.length)table('运行环境',a.health,b.health,conditions);
 for(const [key,title] of Object.entries(scenes)){
   table(title,a.metrics[key],b.metrics[key],[
     ['做一份用时',v=>fmt(v.solo_ms,' 毫秒')],['四份一起做',v=>fmt(v.four_tps,' 份/秒')],
     ['结束时的速度',v=>fmt(v.sustained_tps,' 份/秒',2)],['结束时 / 开始时',v=>fmt(v.retention_pct,'%')]]);
 }
 result.append(element('p','做一份用时越短越好，每秒完成的份数越多越好。最后一行低于 100% 表示结束时变慢了，原因还要结合负载和温度判断。各系统统计可用内存的方法有差异，Mac 显示估计值。'));
}
function combinations(a,b){
 const group=['suite','schedule','scale','timeout','max_usd','track','questions','repeats'];
 check(group.every(key=>a.m[key]===b.m[key]),'题目、轮数、单题时限或预算不同。请统一这些条件后重测。');
 const common=[1,2,4,8].filter(k=>a.levels.has(k)&&b.levels.has(k));
 check(common.length,'两次测试同时做的题数不同。请都选逐题做，或都选同时做相同数量的题。');
 check(common.every(k=>a.levels.get(k).ids===b.levels.get(k).ids),'两份报告的发题顺序不一致，无法按同一组比较。');
 const budget=a.m.max_usd===null?'':' 单题预算 '+fmt(a.m.max_usd,' 美元',6)+'。';
 note(a.description+' · 每题限时 '+a.m.timeout+' 秒。'+budget+'只列出双方都测过的并发档位。',true);
 table('组合设置',a.m,b.m,[['模型',v=>v.model],['工具',v=>v.harness],['服务',v=>v.provider],['配置',v=>v.profile||'未填写'],
   ['输出上限',v=>good(v.max_tokens)?fmt(v.max_tokens,' tokens',0):'外部工具控制']]);
 for(const k of common){
   table(k+' 路同时做',a.levels.get(k),b.levels.get(k),[
     ['通过题次',v=>v.passed+' / '+v.count],['通过率',v=>fmt(v.points,'%')],
     ...(a.m.repeats===3?[['三次全对的题占比',v=>fmt(v.stable,'%')]]:[]),
     ['成功用时中位数',v=>v.median===null?'无通过':fmt(v.median,' 秒',2)],
     ['按实际用时折算',v=>fmt(v.actual,' 题/小时')],['按计分用时折算',v=>fmt(v.adjusted,' 题/小时')],
     ['每次成功成本',v=>!v.passed?'无通过':fmt(v.cost,' 美元',5)],
     ...[['连接耗时中位数','connect',' 毫秒'],['首字等待中位数','first',' 毫秒'],['服务限流次数','limited',' 次']]
        .filter(([,key])=>a.levels.get(k)[key]!==null || b.levels.get(k)[key]!==null)
        .map(([name,key,unit])=>[name,v=>fmt(v[key],unit)])]);
 }
 result.append(element('p','计分时，未通过的题至少按整段时限计算。这里比较的是整套组合，无法把差距单独归给模型或工具。'+
   (a.m.scale==='full'?'':'当前题量只适合试跑。')));
}
const slots=['one','two'].map(id=>{
 const input=byId('file-'+id), name=byId('name-'+id), desc=byId('desc-'+id);
 return {input,name,desc,box:input.closest('label'),initial:[name.textContent,desc.textContent],version:0};
});
function show(){
 result.replaceChildren();
 clear.hidden=!slots.some(s=>s.used);
 const [a,b]=slots.map(s=>s.data);
 if(!a||!b)return;
 try{
   check(a.type===b.type,'两份报告类型不同。请选择两份电脑报告，或两份 AI 自动测试报告。');
   if(a.type==='hardware')computers(a,b);else combinations(a,b);
   result.append(element('p','这里核对了记录内的分组、计时和汇总，无法验证文件来源或实际作答过程。'));
 }catch(err){
   result.replaceChildren();note(err instanceof ReportError?err.message:'记录异常，无法对比。');
 }
}
function load(slot,file){
 if(!file)return;
 const revision=++slot.version;
 slot.used=true;slot.data=null;slot.box.classList.remove('loaded','bad');
 slot.name.textContent='读取中…';slot.desc.textContent='';show();
 function fail(message){
   if(revision!==slot.version)return;
   slot.box.classList.add('bad');slot.name.textContent='请重新选择文件';slot.desc.textContent=message;
 }
 if(file.size>64*1024*1024)return fail('报告过大。请选择 64 MB 以内的原始记录。');
 const reader=new FileReader();
 reader.onerror=()=>fail('读取失败，请重新选择。');
 reader.onload=()=>{
   if(revision!==slot.version)return;
   try{
     slot.data=parse(reader.result);
     slot.name.textContent=slot.data.title;slot.desc.textContent=slot.data.description;
     slot.box.classList.add('loaded');show();
   }catch(err){
     fail(err instanceof ReportError?err.message:'无法读取。请直接选择报告文件夹里的 result.json。');
   }
 };
 reader.readAsText(file);
}
for(const slot of slots){
 const {input,box}=slot;
 input.onchange=()=>{load(slot,input.files[0]);input.value=''};
 box.ondragover=e=>{e.preventDefault();box.classList.add('hover')};
 box.ondragleave=()=>box.classList.remove('hover');
 box.ondrop=e=>{e.preventDefault();box.classList.remove('hover');load(slot,e.dataTransfer.files[0])};
}
clear.onclick=()=>{
 for(const slot of slots){
   slot.version++;slot.used=false;slot.data=null;slot.input.value='';
   slot.box.classList.remove('loaded','bad','hover');
   [slot.name.textContent,slot.desc.textContent]=slot.initial;
 }
 show();slots[0].input.focus();
};
})();
