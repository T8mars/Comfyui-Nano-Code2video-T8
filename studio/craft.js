'use strict';
// Session-only navigation. No playback state or uncommitted ranges enter the project.
let scaleLevel=0,span=null,rangeLoop=null,matchDraft=null;
function resetWorkspace(){
 scaleLevel=0;span=null;matchDraft=null;rangeLoop=null;loop=false;boardLayer='stills';comparison={};
 $('[data-act=loop]').classList.remove('active');
 $('#trackWrap').scrollLeft=0;
}
function layoutRuler(){
 const wrap=$('#trackWrap'),track=$('#tracks'),ruler=$('#ruler');
 if(!wrap.clientWidth)return;
 const width=wrap.clientWidth-14,n=total();
 const pixels=Math.round(Math.min(15500,width*2**scaleLevel));
 track.style.minWidth=pixels+'px';
 $('#zoomLabel').textContent=fmt(pixels/width,1)+'×';
 $('[data-act=zoomTl][data-v="-1"]').disabled=scaleLevel===0;
 $('[data-act=zoomTl][data-v="1"]').disabled=pixels>=15500||scaleLevel>=5;
 const step=[...new Set([1,2,5,10,15,...[1,2,3,5,10,15,20,30,60,120,300,600,900,1800,3600,7200,14400,28800,43200].map(x=>x*p.fps)])]
  .sort((a,b)=>a-b).find(k=>k*pixels/n>=81)||n;
 const label=f=>step<p.fps||f%p.fps?tc(f):tc(f).split(':').slice(0,2).join(':');
 const ticks=[];
 for(let f=0;f<n;f+=step)if((n-f)*pixels/n>=77)ticks.push(f);
 ruler.innerHTML=[...ticks,n].map(f=>`<span style="left:${f/n*100}%">${label(f)}</span>`).join('');
 ruler.style.setProperty('--tick',step/n*100/(step>=5?5:step)+'%');
}
function followFrame(force=false){
 if(!p||tracking)return;
 const w=$('#trackWrap'),track=$('#tracks'),x=frame*track.clientWidth/total();
 if(w.scrollWidth<=w.clientWidth||!w.clientWidth)return;
 const rel=x-w.scrollLeft;
 if(force||rel<0||rel>w.clientWidth-18)w.scrollLeft=Math.max(0,x-w.clientWidth*(A.paused ? .45 : .14));
}
function zoomTimeline(dir,pointer){
 const wrap=$('#trackWrap'),track=$('#tracks'),r=track.getBoundingClientRect();
 const under=pointer===undefined?null:clamp((pointer-r.left)/r.width,0,1);
 scaleLevel=dir?clamp(scaleLevel+dir,0,Math.min(5,Math.ceil(Math.log2(15500/Math.max(1,wrap.clientWidth-14))))):0;
 layoutRuler();
 if(under===null)followFrame(true);
 else wrap.scrollLeft+=track.getBoundingClientRect().left+under*track.clientWidth-pointer;
 drawWave();
}
function jumpDialog(){
 pauseAtFrame();
 const items=p.shots.map(s=>[s.id,s.id+' · '+s.label+'  /  '+s.frames+' 帧']);
 modal('定位画面','timeline',flex(
  row(tag(p.fps+' fps','lilac')+tag('全片 '+total()+' 帧')+muted('当前 '+sid+' 内第 '+local()+' 帧'))+
  field('时间基准',`<select id="jumpBase">${listOpt([['','全片 · 从 0 开始'],...items],'')}</select>`)+
  field('帧号或时间码 · 分:秒:帧',input('jumpValue',frame,'text','autocomplete="off" maxlength="20"'))+
  '<div class="callout" id="jumpPreview"></div>'+muted('按 Enter 定位。键盘 ↑ ↓ 切换镜头，Home 和 End 定到本镜首尾。')),
  btn('close','取消')+btn('seekInput','定位','timeline','primary'),480,'jump');
 const inp=$('#jumpValue');
 $('#jumpBase').onchange=()=>{inp.value=val('jumpBase')===sid?local():val('jumpBase')?0:frame;updateJump();inp.select()};
 inp.oninput=updateJump;
 inp.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('#modalFoot [data-act=seekInput]').click()}};
 updateJump();inp.focus();inp.select();
}
function jumpValue(){
 const base=val('jumpBase'),v=val('jumpValue').trim().replaceAll('：',':'),n=base?which(base).frames:total();
 if(!/^\d+(?::\d{1,2}:\d{1,3})?$/.test(v))throw Error('输入帧号，或使用 分:秒:帧');
 const [m,s,f]=v.split(':').map(Number);
 if(s>=60||f>=p.fps)throw Error('秒应小于 60，帧应小于 '+p.fps);
 const at=s===undefined?m:(m*60+s)*p.fps+f;
 if(!Number.isSafeInteger(at)||at<0||at>=n)throw Error('可定位范围为 0 – '+(n-1)+' 帧');
 return at+(base?start(base):0);
}
function updateJump(){
 const el=$('#jumpPreview'),btn=$('[data-act=seekInput]');
 try{
  const at=jumpValue(),s=where(at);
  el.textContent=tc(at)+'    ·    第 '+at+' 帧    ·    '+s.id+' 内第 '+(at-start(s.id))+' 帧';
  btn.disabled=false;
 }catch(e){el.textContent=e.message;btn.disabled=true}
}
function cancelSpanLoop(){
 if(!rangeLoop)return;
 rangeLoop=null;
 $('[data-act=loop]').classList.toggle('active',loop);
 $('[data-act=loop]').title='循环播放';
}
function activeSpan(){
 if(span&&(span.pid!==p.id||span.fps!==p.fps||span.length!==which(span.id)?.frames)){
  span=null;cancelSpanLoop();
 }
 return span?.id===sid?span:null;
}
function updateSpan(){
 const a=activeSpan(),mark=$('#selection'),open=$('#rangeBtn');
 if(rangeLoop&&(!a||A.hidden&&view!=='live'||start()+a.first!==rangeLoop.first||a.end+start()!==rangeLoop.end))cancelSpanLoop();
 mark.hidden=!a;open.classList.toggle('active',!!a);
 const label=a?a.first+'–'+(a.end-1)+' 帧':'选段';
 if($('#rangeName').textContent!==label)$('#rangeName').textContent=label;
 if(a){
  mark.style.left=(start()+a.first)*100/total()+'%';
  mark.style.width=(a.end-a.first)*100/total()+'%';
  open.title=sid+' 选段 '+a.first+'–'+(a.end-1)+' 帧 · 点击试看或导出';
 }else open.title='本镜选段 · I 标首帧，O 标尾帧';
}
function saveSpan(first,end){
 if(!Number.isInteger(first)||!Number.isInteger(end)||first<0||first>=end||end>cur().frames)
  throw Error('请输入本镜内有效的首尾帧，末帧不能早于首帧');
 cancelSpanLoop();
 span={pid:p.id,id:sid,length:cur().frames,fps:p.fps,first,end};
 updateSpan();
}
function markSpan(first){
 pauseAtFrame();
 const current=activeSpan(),at=local();
 const l=first?at:(current&&current.first<=at?current.first:0);
 const r=first?(current&&current.end>at?current.end:cur().frames):at+1;
 saveSpan(l,r);
 $('#rangeBtn').title+=' · Shift + 空格试看';
}
function readSpan(){
 const first=$('#selFirst').valueAsNumber,end=$('#selLast').valueAsNumber+1;
 if(!Number.isInteger(first)||!Number.isInteger(end)||first<0||first>=end||end>cur().frames)
   throw Error('请填写 0 到 '+(cur().frames-1)+' 之间的首尾帧，末帧不能早于首帧');
 return {first,end};
}
function canPlaySpan(r){
 if(view==='live')return true;
 return !A.hidden&&playbackLength>0&&previewFps===p.fps&&start()+r.first>=playbackStart&&start()+r.end<=playbackStart+playbackLength;
}
function previewSpan(){
 const info=$('#selInfo'),watch=$('#spanWatch'),go=$$('#modalFoot [data-act^="span"]');
 try{
  const r=readSpan();
  info.textContent='全片第 '+(start()+r.first)+'–'+(start()+r.end-1)+' 帧   ·   '+(r.end-r.first)+' 帧   ·   '+seconds(r.end-r.first);
  watch.textContent=view==='live'?'按当前镜头参数循环播放实时 3D 草图。':canPlaySpan(r)?'试看使用屏幕上已选的画面。修改后先预演选段，即可检查新的结果。':'当前预览没有覆盖选段。先用本机预演选段。';
  go.forEach(b=>b.disabled=b.dataset.act==='spanWatch'&&!canPlaySpan(r));
 }catch(e){info.textContent=e.message;watch.textContent='';go.forEach(b=>b.disabled=true)}
}
function rangeDialog(){
 pauseAtFrame();
 const r=activeSpan()||{first:0,end:cur().frames};
 const attrs='required min="0" max="'+(cur().frames-1)+'" step="1"';
 const at=(id,label,n)=>field(label,row(input(id,n,'number',attrs)+small('spanAt','用当前帧',id)));
 modal(sid+' · 选段','film',flex(row(tag('当前 '+local()+' 帧','rose')+muted('本镜 0–'+(cur().frames-1)+' 帧 · '+p.fps+' fps')+'<span class="grow"></span>'+small('clearSpan','清除选段'))+
  group([at('selFirst','首帧 · 包含',r.first),at('selLast','末帧 · 包含',r.end-1)])+
  '<div id="selInfo" class="callout mono"></div><div id="spanWatch" class="quiet"></div>'+
  muted('在时间线上用 I、O 标记首尾，Shift + 空格循环试看。选段只在本次编辑中保留，不会裁掉镜头。')),
  btn('spanSave','标记')+btn('spanWatch','循环试看','loop')+btn('spanExport','导出选段','export')+
  btn('spanRender','预演选段','clap','primary'),620,'range');
 for(const x of $$('#selFirst,#selLast'))x.oninput=previewSpan;
 previewSpan();
}
function restartRange(){
 if(!rangeLoop)return;
 const first=rangeLoop.first;
 seekFrame(first);
 if(view==='live'){livePreview.start();return}
 A.play().then(()=>{if(rangeLoop&&!A.paused&&!$('#stageB').hidden)return B.play()}).catch(e=>{if(e.name!=='AbortError')fail(e)});
}
function playSpan(){
 const r=activeSpan();
 if(!r)throw Error('先在当前镜头用 I、O 标记选段');
 if(!canPlaySpan(r))throw Error('请先预演选段，或切到覆盖该区间的版本');
 if(rangeLoop&&(!A.paused||livePreview.playing())){pauseAtFrame();cancelSpanLoop();return}
 A.pause();B.pause();
 rangeLoop={first:start()+r.first,end:start()+r.end};
 $('[data-act=loop]').classList.add('active');
 $('[data-act=loop]').title='停止选段循环';
 restartRange();
}
function acceptSpan(){
 const r=readSpan();saveSpan(r.first,r.end);closeModal();
}
function handleTimelineKeys(e,key){
 if(e.metaKey||e.altKey||e.ctrlKey)return false;
 const jumpShot=delta=>{const index=clamp(p.shots.indexOf(cur())+delta,0,p.shots.length-1);scrub(start(p.shots[index].id))};
 const f={'j':jumpDialog,'i':()=>markSpan(true),'o':()=>markSpan(false),'home':()=>scrub(start()),
   'end':()=>scrub(start()+cur().frames-1),'arrowup':()=>jumpShot(-1),'arrowdown':()=>jumpShot(1),
   '-':()=>zoomTimeline(-1),'+':()=>zoomTimeline(1),'=':()=>zoomTimeline(1),'0':()=>zoomTimeline(0),
   ' ':e.shiftKey?playSpan:null,'escape':rangeLoop?()=>{pauseAtFrame();cancelSpanLoop()}:null}[key];
 if(typeof f!=='function')return false;
 e.preventDefault();
 if(!e.repeat||['arrowup','arrowdown'].includes(key))Promise.resolve().then(f).catch(fail);
 return true;
}
Object.assign(actions,{
 jump:jumpDialog,seekInput:()=>{const f=jumpValue();closeModal();scrub(f);followFrame(true)},
 zoomTl:v=>zoomTimeline(Number(v)),
 range:rangeDialog,spanSave:acceptSpan,
 spanAt:id=>{$('#'+id).value=local();previewSpan()},
 clearSpan:()=>{cancelSpanLoop();span=null;updateSpan();closeModal()},
 spanWatch:()=>{acceptSpan();playSpan()},
 spanRender:()=>{acceptSpan();return render({mode:'movie',quality:'draft',ids:[sid],section:[span.first,span.end]})},
 spanExport:()=>{acceptSpan();return exportPanel(false,[span.first,span.end])},
});

const matchLabels={camera:'相机与关键帧',light:'灯光',object:'主体动作',titles:'落版文字与位置'};
function matchPanel(){
 if(p.shots.length<2)throw Error('请先添加目标镜头，再复用参数');
 const src=which(matchDraft.source),candidates=p.shots.filter(s=>s.id!==src.id);
 const options=Object.entries(matchLabels).map(([key,title])=>check('match_'+key,title,matchDraft.groups.includes(key)));
 const targets=candidates.map((s,i)=>{
  const locked=s.locks.filter(g=>['camera','light','object','edit'].includes(g)).map(g=>LOCKS[g]);
  return '<label class="item targetShot"><input type="checkbox" data-match="'+esc(s.id)+'" '+(matchDraft.targets.includes(s.id)?'checked':'')+'>'+
   '<img alt="" src="'+esc(poster(s.id).path)+'"><div class="grow"><b class="cut">'+esc(s.id+' · '+s.label)+'</b>'+
   muted(s.frames+' 帧'+(s.replacement?' · 替换中':''))+'</div>'+(locked.length?tag('已锁 '+locked.join('、')):'')+'</label>';
 });
 modal('复用镜头参数','copy',flex(
  row('<img alt="" src="'+esc(poster(src.id).path)+'"><div class="grow"><b>'+esc(src.id+' · '+src.label)+'</b>'+
   muted('来源 · '+src.frames+' 帧 · '+MOVES[src.move])+'</div>'+tag('保留各镜时长','rose'),'item matchOrigin')+
  group(options)+muted('按目标时长换算关键帧和落版区间。不会替换视频、镜头名称、手记或音乐。已有替换视频的镜头需切回本地场景才能看到运镜。')+
  row('<b class="grow">应用到哪些镜头</b>'+small('matchAll','全选','on')+small('matchAll','清空','off'))+
  '<div class="targetList">'+targets.join('')+'</div><div id="matchHint"></div>'),
  btn('close','取消')+btn('matchPreview','预览差异','swap','primary'),620,'match');
 $$('#modalBody input[type=checkbox]').forEach(el=>el.oninput=updateMatch);
 updateMatch();
}
function updateMatch(){
 const groups=Object.keys(matchLabels).filter(k=>checked('match_'+k));
 const targets=$$('[data-match]:checked').map(el=>el.dataset.match);
 Object.assign(matchDraft,{groups,targets});
 const locked=targets.filter(id=>groups.some(k=>which(id).locks.includes(k==='titles'?'edit':k)));
 $('#matchHint').innerHTML=muted('已选 '+targets.length+' 镜 · '+groups.length+' 组参数。'+
    (locked.length?'含锁定项 '+locked.join('、')+'，涉及改动时会阻止整批写入。':'应用后可一次撤销，每个改动的镜头保留上一版。'));
 $('[data-act=matchPreview]').disabled=!groups.length||!targets.length;
}
const deliveryLabels={active:'精简工程',nfilm:'完整备份',srt:'SRT 字幕',json:'镜头表'};
const deliveryText={
 active:'包含当前剪辑、可编辑 3D 场景及其关联原件。已移除候选版本、导演手记和批注，保留镜头名、标题与素材原名。',
 nfilm:'包含项目、所有已登记素材、候选版本、导演手记和批注。',
 json:'只导出镜头表及登记信息，包含文件名、指纹和批注。接收方需准备同一批素材。',
 srt:'按全片时间码导出主副标题，UTF-8 编码。字幕不包含文字样式、导演手记或批注。'
};
function handoff(mode){
 const data=modalContext.handoff,active=new Set(data.active),missing=data.missing;
 const all=Object.keys(p.assets),needed=mode==='active'?data.active:mode==='nfilm'?all:[];
 const exclude=all.filter(id=>!active.has(id)),unavailable=needed.filter(id=>missing.includes(id));
 const assets=ids=>ids.map(id=>row(tag(KIND[p.assets[id].kind])+'<span class="grow selectable">'+esc(p.assets[id].name)+'</span>'+
  (missing.includes(id)?tag('缺件','rose'):'')+muted(p.assets[id].sha.slice(0,10)),'item')).join('');
 let body=seg('delivery',deliveryLabels,mode)+muted(deliveryText[mode]);
 if(mode==='srt'){
  body+=data.titles.length?data.titles.map(x=>row(tag(x.shot,'rose')+'<span class="mono">'+tc(x.first)+' – '+tc(x.end)+'</span><b class="grow selectable">'+esc(x.text)+'</b>','item')).join('')+
    muted('区间不含结束帧。MP4 若已带落版，请先关闭外部播放器的自动字幕，避免叠字。'):empty('请在剪辑面板中填写主标题或副标题。');
 }else if(mode==='json'){
  body+=row(tag(p.shots.length+' 个镜头')+tag(all.length+' 条素材登记'))+muted('不含模型权重、云端访问凭据或原始媒体。');
 }else{
  body+=row(tag('带走 '+needed.length+' 个原件','rose')+tag('候选 '+(mode==='active'?0:Object.values(p.takes).reduce((n,g)=>n+g.length,0)))+
    tag('批注 '+(mode==='active'?0:p.comments.length)))+
    (needed.length?notice('原文件包含选段以外的内容和原始元数据。分享前请检查清单与授权。'):'')+
    (data.unknown.length?notice('项目含扩展字段，精简包仍会保留。请核对 '+data.unknown.join('、')):'')+
    (unavailable.length?notice('缺少 '+unavailable.length+' 个所需原件，请在素材栏完成定位。'):'')+
    (needed.length?'<div class="targetList">'+assets(needed)+'</div>':muted('无需外部素材。'))+
    (mode==='active'&&exclude.length?detail('不会打包的素材 · '+exclude.length,assets(exclude)):'');
 }
 modal('交付文件 · v'+p.revision,'export',flex(body),
  btn('export','返回')+btn('pack','导出'+deliveryLabels[mode],'export','primary',mode),665,'handoff');
 $('[data-act=pack]').disabled=!!unavailable.length||mode==='srt'&&!data.titles.length;
}
Object.assign(actions,{
 match:async()=>{
  const active=beginPanelRead(),shot=sid;
  await saveChain;
  if(!active()||shot!==sid)return;
  if(saveFault?.draft)throw Error('请先处理未保存的修改');
  matchDraft={...ref(),source:sid,groups:[inspectorTab==='light'?'light':inspectorTab==='cut'?'titles':'camera'],targets:[]};
  matchPanel();
 },
 matchAll:v=>{$$('[data-match]').forEach(el=>el.checked=v==='on');updateMatch()},
 matchPreview:async()=>{
  updateMatch();
  if(p.id!==matchDraft.project||p.revision!==matchDraft.revision)throw Error('项目已变化，请重新选择镜头');
  const rec=await task('match','正在核对时长和锁定项…',matchDraft,false);
  presentProposal(rec);
 },
 reviseMatch:matchPanel,
 handoff:async()=>{
  const active=beginPanelRead();
  await saveChain;
  if(!active())return;
  if(saveFault)throw Error('请先检查顶部未保存的修改');
  modalContext.handoff=await task('handoff','正在检查交付内容…');
  missing=modalContext.handoff.missing;drawLeft();updateStatus();
  handoff('active');
 },
 delivery:handoff
});
