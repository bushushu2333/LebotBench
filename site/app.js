(() => {
'use strict';
const $=id=>document.getElementById(id);
const D=JSON.parse($('data').textContent);
const num=(n,d=0)=>Number(n).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const icon=id=>`<svg class="ic" aria-hidden="true"><use href="#${id}"/></svg>`;
function hardware(k) {
 const dark=k==='hp',apple=k==='mac',tower=k==='ryzen',gold=k==='dgx';
 const color=apple?['#fafbfd','#bec0c3','#868b90','#e3e4e7']:gold?['#ffedc5','#caa463','#967543','#e9c388']:['#5f605e','#262829','#111314','#464849'];
 const [a,b,c,d]=color, id='device'+k;
 const top=gold?13:apple?12:17;
 const holes=Array.from({length:gold?25:18},(_,i)=>`<path d="M${14+i*2.75} 28v13" stroke="${gold?'#654d2c':'#0b0b0b'}" stroke-width="1.2"/>`).join('');
 const flat=`<path d="M9 24Q9 21 14 19L23 ${top}Q26 ${top-2} 31 ${top-2}H73Q78 ${top-2} 80 ${top+1}L89 22V40Q89 46 82 46H16Q9 46 9 40Z" fill="url(#${id}a)"/>
 <rect x="9" y="22" width="80" height="25" rx="5" fill="url(#${id}b)" stroke="${c}" stroke-width=".7"/>
 ${apple?'<rect x="28" y="33" width="7" height="2.6" rx="1.3" fill="#404449"/><rect x="40" y="33" width="7" height="2.6" rx="1.3" fill="#404449"/><circle cx="64" cy="34" r="1.7" fill="#343636"/><circle cx="81" cy="31" r=".95" fill="#fff"/>':holes}
 ${dark?'<rect x="68" y="31" width="5" height="7" rx="1" fill="#121212"/><circle cx="80" cy="34" r="2.2" fill="#151617" stroke="#686969"/><circle cx="80" cy="34" r=".9" fill="#87ddff"/>':''}
 ${gold?'<path d="M11 27H86M11 31H86M11 35H86M11 39H86M11 43H86" stroke="#fbd89e" stroke-width=".65"/><rect x="73" y="29" width="11" height="10" rx="2" fill="#b59561"/><path d="m75 34 3-2 4 2-4 2z" fill="#594226"/>':''}`;
 const standing=`<path d="m34 8 12-5h26v48l-12 7H34z" fill="url(#${id}a)"/><rect x="30" y="8" width="32" height="50" rx="3" fill="url(#${id}b)"/><path d="m62 9 10-5v46L62 57" fill="#191a1c"/><path d="M36 15h19" stroke="#767679" stroke-width="2"/><circle cx="54" cy="21" r="1.65" fill="#ffae63"/><g stroke="#151517" stroke-width="1.5">${Array.from({length:8},(_,i)=>`<path d="M35 ${31+i*3}h21"/>`).join('')}</g>`;
 return `<svg class="hardware" viewBox="0 0 100 64" aria-hidden="true"><defs><linearGradient id="${id}a" x2="0.8" y2="1"><stop stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient><linearGradient id="${id}b" x2="1" y2=".2"><stop stop-color="${c}"/><stop offset=".15" stop-color="${d}"/><stop offset=".8" stop-color="${b}"/><stop offset="1" stop-color="${c}"/></linearGradient></defs><ellipse cx="50" cy="${tower?57:48}" rx="${tower?25:39}" ry="3.5" fill="#292522" opacity=".12"/>${tower?standing:flat}</svg>`;
}
const modes = {
 score:{title:'开发参考分',tab:'综合分',svg:'ranks',unit:'万分',fmt:m=>num(m.score/10000,2),value:m=>m.score,note:'点开电脑名称，查看每项用时和测试时电脑有多忙。'},
 code:{title:'改一份要多久',tab:'改一份代码',svg:'code',unit:'毫秒',fmt:m=>num(m.solo,1),value:m=>1/m.solo,note:'修好订单里的优惠计算，再检查价格算得对不对。用时越短越快。'},
 multi:{title:'每秒共完成几份',tab:'同时改四份',svg:'layers',unit:'份/秒',fmt:m=>num(m.multi,1),value:m=>m.multi,note:'四份代码同时改、同时检查。看每秒一共完成多少份，越多越快。'},
 game:{title:'模拟闯关用时',tab:'模拟闯关',svg:'pad',unit:'毫秒',fmt:m=>num(m.game,1),value:m=>1/m.game,note:'模拟角色跳跃、捡道具、碰到障碍，核对每关的结果。画面流畅度可在本地报告里单独测。'},
 web:{title:'做网页用时',tab:'做网页',svg:'globe',unit:'毫秒',fmt:m=>num(m.web,1),value:m=>1/m.web,note:'把 1,200 件商品筛选、排序，做成多页列表，再检查每个按钮。用时越短越快。'},
 io:{title:'整理文件用时',tab:'整理文件',svg:'folder',unit:'毫秒',fmt:m=>num(m.io,1),value:m=>1/m.io,note:'还原项目文件，把 128 个小文件里的内容整理成可搜索的目录。用时越短越快。'}
};
const archiveModes = {
 score:{...modes.score,tab:'综合表现',title:'旧版综合分',note:'旧版测量内容和权重与 2.0 不同。只可在这张历史表里比较。'},
 code:{...modes.code,tab:'修改代码',title:'修好一处问题',fmt:m=>num(m.solo),note:'独立计时的交叉检查。定位错误、修好后打包并通过 240 项检查。'},
 multi:{...modes.multi,tab:'批量处理',title:'每秒完成',unit:'个任务',fmt:m=>num(m.multi),note:'同时运行 32 组小任务，搜索文件、改代码并保存结果。每秒完成的任务越多越好。'},
 web:{...modes.web,tab:'操作网页',title:'处理四张表',fmt:m=>num(m.web),note:'在浏览器里操作四张表，共进行 160 组新增、修改、筛选和删除。用时越短越好。'}
};
const referenceNote='短测暂以 Mac mini M4 为 100 万分参考。三次校准开始前，CPU 占用为 16.0% 至 22.6%。';
let archive=false;
const mini=(title,value)=>`<div><small>${title}</small><b>${value}</b></div>`;
function details(m) {
 if(archive)return `<div class="more-inner"><p>${m.note} 两次得分分别为 ${num(m.first/1e4,2)} 万和 ${num(m.repeat/1e4,2)} 万，相差 ${num(Math.abs(m.repeat/m.first-1)*100,1)}%。</p>
 <div class="minirows">${mini('修好一处代码问题',num(m.solo)+' 毫秒')}${mini('32 组一起跑',num(m.multi)+' 个 / 秒')}${mini('浏览器操作',num(m.web)+' 毫秒')}${mini('10 分钟按时完成',m.ontime===100?'100%':num(m.ontime,3)+'%')}</div></div>`;
 return `<div class="more-inner"><p>三次得分在 ${num(m.low/10000,2)} 万到 ${num(m.high/10000,2)} 万之间。本次开始前 CPU 占用 ${num(m.pre,1)}%。四类工作一起跑 15 秒，后 5 秒的速度相当于前 5 秒的 ${num(m.retention,1)}%。想判断长时间工作会不会变慢，请单独跑长测。</p>
 <div class="minirows">${mini(modes.code.tab,num(m.solo,1)+' 毫秒')}${mini(modes.multi.tab,num(m.multi,1)+' 份 / 秒')}${mini(modes.web.tab,num(m.web,1)+' 毫秒')}${mini(modes.game.tab,num(m.game,1)+' 毫秒')}${mini(modes.io.tab,num(m.io,1)+' 毫秒')}</div></div>`;
}
function draw(k) {
 const m=(archive?archiveModes:modes)[k], sorted=D[archive?'legacy':'current'].machines.slice().sort((a,b)=>m.value(b)-m.value(a));
 document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===k));
 $('columns').hidden=!sorted.length;
 if(!sorted.length) {
   $('list').innerHTML='<div class="empty"><b>2.0 短测结果尚未发布</b><p>下载桌面版跑一次本机短测，或切换至旧版存档查看历史实测。</p></div>';
   $('unitnote').textContent=m.note;
   return;
 }
 const max=m.value(sorted[0]);
 $('columns').innerHTML=`<span>顺序</span><span>电脑型号</span><span>相对速度</span><span>${m.title}</span><span></span>`;
 $('list').innerHTML=sorted.map((r,i)=>`<div class="machine"><button type="button" class="device" aria-expanded="false" aria-controls="details-${r.id}">
 <span class="rankid">${String(i+1).padStart(2,'0')}</span><span class="ident">${hardware(r.id)}<span><strong>${r.name}</strong><small>${r.spec}</small></span></span>
 <span class="track" aria-hidden="true"><span class="fill" style="width:${100*m.value(r)/max}%"></span></span>
 <span class="measure">${m.fmt(r)}<small>${m.unit}</small></span>${icon('chev')}</button>
 <div class="more" hidden id="details-${r.id}">${details(r)}</div></div>`).join('');
 $('unitnote').textContent=m.note;
}
function edition(which) {
 archive=which==='legacy';
 const tab=archive?archiveModes:modes, data=D[which];
 document.querySelectorAll('[data-edition]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.edition===which));
 $('modes').innerHTML=Object.entries(tab).map(([key,field])=>`<button type="button" data-mode="${key}" aria-pressed="false">${icon(field.svg)}${field.tab}</button>`).join('');
 $('rank-title').textContent=archive?'旧版实测存档':'电脑实测';
 $('board-intro').textContent=archive?'仅保留 0.2 时代的测法和数据，分数不能与 2.0 混用。':'改代码、做网页、模拟闯关、整理文件。选一项，看看哪台电脑更快。';
 $('dateline').textContent=data.machines.length?`${data.date}　·　${data.machines.length} 台实测`:'2.0　·　本机短测';
 $('baseinfo').textContent=archive?data.note+' 每台测两次，共 14 轮。':referenceNote+(data.machines.length?' 每台另测三次，取总分居中的那次展示各项数据。展开可看波动范围，后台负载各不相同。':'');
 draw('score');
}
$('modes').addEventListener('click',e=>{const b=e.target.closest('button[data-mode]');if(b)draw(b.dataset.mode)});
document.querySelectorAll('[data-edition]').forEach(b=>b.addEventListener('click',()=>edition(b.dataset.edition)));
$('list').addEventListener('click',e=>{
 const b=e.target.closest('button.device');if(!b)return;
 const el=$(b.getAttribute('aria-controls'));
 el.hidden=!el.hidden;
 b.setAttribute('aria-expanded',String(!el.hidden));
});
edition('current');

const comparisons={
 computer:{label:'同样的活，哪台电脑做得快？',status:'本机短测',variable:'电脑和系统',control:'项目、操作顺序、工具版本和检查标准',
   text:'让每台电脑用同样的步骤改代码、做网页、模拟闯关、整理文件。全程离线，省去了等网络和模型回复的时间。',action:'查看电脑实测',href:'#rank'},
 model:{label:'给同一组题，哪个模型答对的更多？',status:'尚未发布模型排名',variable:'模型服务',control:'同一电脑、同版工具、同一题库、时限与权限',
   text:'让同一款工具分别调用两个模型，比较限时合格率和用时。若账号额度、推理档位或服务线路无法对齐，就按两套组合来比较。',action:'查看模型接入方法',href:'@@GITHUB@@/blob/@@VERSION@@/AGENTS-BENCH.md'},
 harness:{label:'同一个模型，配哪个工具做得又快又准？',status:'尚未发布工具排名',variable:'AI 编程工具',control:'同一电脑、模型版本、题库、时限、线路、配额和工具权限',
   text:'让两款编程工具用同一个模型做同一组题，比做对了多少、花了多久。工具只能用自家模型时，请选「整套一起换」。',action:'查看工具接入方法',href:'@@GITHUB@@/blob/@@VERSION@@/AGENTS-BENCH.md'},
 system:{label:'同样的时间，哪套搭配能完成更多任务？',status:'尚未发布组合排名',variable:'电脑、模型、工具、线路和套餐',control:'题目、评分标准、时限、同时处理的题数和预算',
   text:'电脑、模型和工具都能换。用相同的时间和预算做同一组题，先看做对几题，再看花了多久、花了多少钱。',action:'比较两份本地报告',href:'#compare'}
};
function perspective(key) {
 const f=comparisons[key];
 document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.view===key));
 $('fair-detail').innerHTML=`<div><span class="fair-status">${f.status}</span><h3>${f.label}</h3><p>${f.text}</p><a class="textlink" href="${f.href}" ${f.href.startsWith('#')?'':'target="_blank" rel="noopener noreferrer"'}>${f.action}${icon(f.href.startsWith('#')?'arrow':'external')}</a></div>
 <div class="fair-key"><div>${icon('switch')}<div><small>换什么</small><strong>${f.variable}</strong></div></div><div>${icon('check')}<div><small>哪些保持不变</small><strong>${f.control}</strong></div></div></div>`;
}
$('perspectives').addEventListener('click',e=>{const b=e.target.closest('button[data-view]');if(b)perspective(b.dataset.view)});
perspective('computer');
const downloads=$('downloads'),platforms=$('platforms');
function currentSystem(nav) {
 const ua=nav.userAgent||'',hint=nav.userAgentData||{},platform=hint.platform||nav.platform||'';
 if(hint.mobile||/Android|iPad|iPhone|iPod|CrOS/i.test(ua)||(/Mac/i.test(platform)&&nav.maxTouchPoints>1))return '';
 if(/Mac/i.test(platform)||/Macintosh/i.test(ua))return 'mac';
 if(/^Win/i.test(platform)||/Windows NT/i.test(ua))return 'win';
 if(/Linux/i.test(platform)||/Linux/i.test(ua))return 'linux';
 return '';
}
function currentArch(os,nav,hint={}) {
 if(hint.bitness==='32')return '';
 if(hint.architecture==='arm'&&hint.bitness==='64')return 'arm64';
 if(hint.architecture==='x86'&&hint.bitness==='64')return 'x64';
 // Safari may report Intel on both types of Mac.
 if(os==='mac')return '';
 const raw=(nav.platform||'')+' '+(nav.userAgent||'');
 if(/arm64|aarch64/i.test(raw))return 'arm64';
 if(/x86_64|amd64|x64|Win64|WOW64/i.test(raw))return 'x64';
 return '';
}
function markPackage(section,arch) {
 const selected=section.querySelector('[data-arch="'+arch+'"]');
 for(const link of section.querySelectorAll('a'))link.classList.toggle('recommended',link===selected);
 section.querySelector('.suggestion').textContent=selected?'推荐版本已标出':'本机系统';
}
function showDownloads(){
 const os=currentSystem(navigator);
 const section=platforms.querySelector('[data-system="'+os+'"]');
 if(section){
  section.classList.add('current');
  platforms.prepend(section);
  markPackage(section,currentArch(os,navigator));
  const hints=navigator.userAgentData;
  if(hints&&typeof hints.getHighEntropyValues==='function'){
   hints.getHighEntropyValues(['architecture','bitness']).then(h=>markPackage(section,currentArch(os,navigator,h))).catch(()=>{});
  }
 }
 if(!downloads.open)downloads.showModal();
 downloads.scrollTop=0;
}
for(const b of document.querySelectorAll('[aria-controls="downloads"]'))b.addEventListener('click',showDownloads);
downloads.querySelector('.dismiss').addEventListener('click',()=>downloads.close());
downloads.addEventListener('click',e=>{
 if(e.target!==downloads)return;
 const r=downloads.getBoundingClientRect();
 if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)downloads.close();
});
const dialog=$('panel'),inside=$('inside');

function show(html){
 inside.innerHTML=html;
 if(!dialog.open)dialog.showModal();
 dialog.scrollTop=0;
}
function closePanel(){
 if(dialog.open)dialog.close();
}
$('close').onclick=closePanel;
dialog.addEventListener('cancel',e=>{e.preventDefault();closePanel()});
dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientY<r.top||e.clientX>r.right||e.clientY>r.bottom)closePanel()}});
function how() {
 if(archive) {
   show(`<h2 id="paneltitle">旧版分数怎么看？</h2>
   <p>${D.legacy.note} 每台电脑测两次，合并 14 轮后取各项中位数。以下比例仅用于旧版。</p>
   <dl><div><dt>同时处理多个任务</dt><dd>30%</dd></div><div><dt>按顺序完成一件事</dt><dd>25%</dd></div><div><dt>查代码、编译和测试</dt><dd>20%</dd></div><div><dt>从资料里找答案</dt><dd>15%</dd></div><div><dt>在网页上操作表格</dt><dd>10%</dd></div></dl>
   <p>“修改代码”单独计时。连续 10 分钟测试中，32 组任务各自每秒执行 4 次，250 毫秒内完成就算按时。两项都不计入旧版总分。</p>
   <p class="tiny">旧版和 2.0 测试内容不同，不能直接比较分数。</p>
   <button class="outline" data-act="close">知道了</button>`);
   return;
 }
 show(`<h2 id="paneltitle">2.0 开发分怎么算？</h2>
 <p>${referenceNote} 每一项都取三次测量的中位数。参考机重新跑分时，成绩也会随负载变化。</p>
 <dl><div><dt>单独做一份工作</dt><dd>40%</dd></div><div><dt>四份同类工作一起做</dt><dd>35%</dd></div><div><dt>四类工作连续运行</dt><dd>25%</dd></div></dl>
 <p>改代码、做网页、模拟闯关、整理文件，每项都测单独做一份和四份一起做的速度。热身后测三轮，取中间成绩。再让四项工作一起跑 15 秒，按最后 5 秒的速度计分。</p>
 <p>每种速度先和参考机相比，四类工作取几何平均，再按上面的比例计算加权几何平均。120 万表示这组固定工作的综合速度比参考值快约 20%。</p>
 <p class="tiny">本机分数只反映当时的电脑表现。模型答题质量、显卡实时渲染和网络延迟都另看。</p>
 <a class="outline" href="@@GITHUB@@/blob/@@VERSION@@/METHOD.md" target="_blank" rel="noopener noreferrer">完整评测方法${icon('external')}</a>`);
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(!b)return;
 if(b.dataset.open==='rules')how();
 if(b.dataset.act==='close')closePanel();
});
})();
