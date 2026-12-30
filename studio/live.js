'use strict';

// Values in the number boxes keep their full precision. The sliders are for quick
// framing and can be used together with the original numeric input.
const liveRanges={
 az:[-180,180,1],elevation:[-89,89,1],distance:[.05,20,.05],lens:[8,150,1],target:[-2,5,.01],
 shift:[-1,1,.005],shift_y:[-1,1,.005],roll:[-180,180,1],focus:[-6,6,.05],aperture:[0,22,.1],
 light_level:[0,5,.05],rim:[0,5,.05],light_angle:[-180,180,1],
 spin:[-360,360,1],lift:[-2,4,.01],scale:[.01,4,.01],yaw:[-180,180,1],
 x:[-4,4,.01],y:[-4,4,.01],z:[-2,4,.01],roughness:[0,1,.01],glb_floor_percent:[0,25,.5]
};
function liveAdjustment(key,value,control,label){
 const range=liveRanges[key.replace(/^end_|_end$/g,'')];
 if(!range)return control;
 const v=Number(value)||0,[a,b,increment]=range;
 const tiny=key==='scale'&&v<a;
 const lo=tiny ? .001 : Math.min(a,Math.floor(v)),hi=Math.max(b,Math.ceil(v)),step=tiny ? .001 : increment;
 return `<div class="fineTune">${control}<input class="liveKnob" type="range" data-tune="${key}" aria-label="${esc(label||key)} 滑动调节" min="${lo}" max="${hi}" step="${step}" value="${v}" style="--pos:${100*(v-lo)/(hi-lo)}%"></div>`;
}
function syncSceneField(g,k,v){
 if(k==='model'){g.preset=v?'glb':'primitives';delete g.glb_floor_percent}
 if(k==='preset'&&v!=='glb'){g.model='';delete g.glb_floor_percent}
 if(k==='glb_floor_percent'&&!v)delete g.glb_floor_percent;
 if(['accent','backdrop','floor'].includes(k))g.palette='custom';
}

// Worker code is composed only of these bundled function declarations. Project
// data is transferred as structured messages; the worker has no file or RPC API.
function studioLiveWorker(sceneFactory,rasterFactory){
 const engine=rasterFactory(sceneFactory());
 self.onmessage=({data:d})=>{
  try{
   if(d.op==='retain'){engine.retain(d.keys);return}
   if(d.op==='asset'){engine.supply(d.key,d.asset);return}
   const t=performance.now(),r=engine.render(d);
   self.postMessage({...r,ticket:d.ticket,ms:performance.now()-t},[r.pixels.buffer]);
  }catch(error){
   if(d.op==='asset')engine.supply(d.key,{error:'素材解析失败，使用简化预览'});
   else self.postMessage({ticket:d.ticket,error:error.message});
  }
 };
}

const livePreview=(()=>{
 const canvas=$('#liveCanvas'),controls=$('#liveControls'),cursor=$('#liveCursor'),badge=$('#playerBadge');
 const context=canvas.getContext('2d',{alpha:false,willReadFrequently:true});
 const shotKeys=()=>[...boot.groups.camera,...boot.groups.light,...boot.groups.object,
  'title','subtitle','title_pos','title_from','title_to'];
 const drafts=new Map(),loaded=new Set(),failures=new Set();
 const thumb=document.createElement('canvas');
 const thumbContext=thumb.getContext('2d',{alpha:false,willReadFrequently:true});
 let worker=null,fallback=null,inflight=null,next=null,owner='',epoch=0,version=0,ticket=0;
 let refine=0,resize=0,dispose=0,raf=0,assetDelay=0,loading=null,desired=new Map();
 let last='',lastRendered='',fastSize=384,background=true,drag=null;
 let configuration='',serial=0,revision='',miniature=null;
 const active=()=>view==='live'&&!controls.hidden&&owner===p.id+'/'+sid;
 const viewKey=()=>p.id+'/'+sid;
 function ensure(){
  if(worker||fallback)return;
  if(background){
   let url;
   try{
    const src=['"use strict";(',studioLiveWorker.toString(),')(',studioLiveScene.toString(),',',studioLiveRaster.toString(),');'];
    url=URL.createObjectURL(new Blob(src,{type:'text/javascript'}));
    const w=new Worker(url,{name:'Studio live preview'});
    worker=w;
    w.onmessage=e=>{if(w===worker)receive(e.data)};
    w.onerror=e=>{e.preventDefault();if(w===worker)recover()};
    w.onmessageerror=()=>{if(w===worker)recover()};
    return;
   }catch{background=false}
   finally{if(url)URL.revokeObjectURL(url)}
  }
  fallback=studioLiveRaster(studioLiveScene());
 }
 function recover(){
  background=false;disposeEngine();
  if(active())sync(true);
 }
 function post(d){
  ensure();
  if(worker){worker.postMessage(d);return}
  if(d.op==='retain'){fallback.retain(d.keys);return}
  if(d.op==='asset'){fallback.supply(d.key,d.asset);return}
  // Rare webviews without worker support still have a bounded still preview.
  const engine=fallback;
  setTimeout(()=>{
   if(engine!==fallback||d.ticket!==inflight?.ticket)return;
   if(!active()){inflight=null;return}
   try{receive({...engine.render(d),ticket:d.ticket})}
   catch(e){receive({error:e.message,ticket:d.ticket})}
  },0);
 }
 function cancelRead(){
  clearTimeout(assetDelay);
  if(loading){rpc('cancel',{rid:loading.rid}).catch(()=>{});loading=null}
 }
 function disposeEngine(){
  cancelRead();clearTimeout(refine);clearTimeout(dispose);clearTimeout(resize);
  worker?.terminate();worker=fallback=inflight=next=null;
  loaded.clear();failures.clear();desired.clear();last=lastRendered='';
 }
 // Only the backend resolves a catalog ID. At most one conversion is running,
 // and no data from a previous project can arrive in the next project.
 function assets(g){
  const want=new Map();
  function add(id,cutoff){
   if(!id)return;
   const key=cutoff==null?id:id+'@'+cutoff;
   want.set(key,{project:p.id,id,sha:p.assets[id]?.sha,cutoff:cutoff||0});
  }
  if(g.preset==='glb')add(g.model,g.glb_floor_percent||0);
  add(g.texture);add(g.env);
  for(const item of g.props)if(item.shape==='glb')add(item.model,0);
  // Do not discard a perfectly good mesh while the user is adjusting its
  // bottom cutoff. Replace it only once its successor has been decoded.
  if(g.preset==='glb'&&!loaded.has(g.model+'@'+(g.glb_floor_percent||0))){
   const prior=[...loaded].find(k=>k.startsWith(g.model+'@')&&!failures.has(k));
   if(prior&&!want.has(prior))want.set(prior,desired.get(prior));
  }
  if(want.size===desired.size&&[...want.keys()].every(key=>desired.has(key)))return;
  desired=want;
  if(loading&&!want.has(loading.key))cancelRead();
  for(const k of loaded)if(!want.has(k)){loaded.delete(k);failures.delete(k)}
  post({op:'retain',keys:[...want.keys()]});
  clearTimeout(assetDelay);
  if(drag===null||!$('[data-tune=glb_floor_percent]:active'))assetDelay=setTimeout(readNext,100);
 }
 async function readNext(){
  if(!active()||loading)return;
  const item=[...desired].find(([k,req])=>req&&!loaded.has(k));
  if(!item)return;
  const [key,request]=item,rid=uid();
  loading={key,rid};
  let data;
  try{
   if(loaded.size>=12)throw Error('模型较多，部分道具使用占位');
   if(!request.sha)throw Error('素材未关联，请在素材库重新链接');
   data=await rpc('live_asset',request,rid);
  }catch(e){data={error:e.message||'预览素材不可用'}}
  if(loading?.rid!==rid)return;
  loading=null;
  if(!active()||!desired.has(key))return;
  if(data.error)failures.add(key);
  loaded.add(key);
  post({op:'asset',key,asset:data});
  version++;sync(true);readNext();
 }
 function snapshot(){
  const g={...p.scene},s={...cur()};
  for(const d of drafts.values()){
   if(d.project!==p.id||d.scope==='shot'&&d.shot!==sid)continue;
   if(d.scope==='shot')s[d.key]=d.value;
   else{g[d.key]=d.value;syncSceneField(g,d.key,d.value)}
  }
  return {s,g,frame:local()};
 }
 function updateThumb(){
  if(!miniature||miniature.key!==last||!active())return;
  for(const image of $$('.shot.current .thumb img,.clip.active .clipBody img')){
   if(!image.dataset.still)image.dataset.still=image.getAttribute('src');
   if(image.getAttribute('src')!==miniature.url)image.src=miniature.url;
   image.title='实时草图 · '+sid+' 第 '+local()+' 帧';
  }
 }
 function restoreThumb(){
  for(const img of $$('img[data-still]')){
   img.src=img.dataset.still;delete img.dataset.still;img.removeAttribute('title');
  }
  miniature=null;
 }
 function dims(fine){
  const ratio=p.width/p.height;
  let side=fastSize;
  if(fine){
   const stage=$('#stageA');
   const fit=Math.min(stage.clientWidth/p.width,stage.clientHeight/p.height)*Math.max(p.width,p.height);
   side=clamp(Math.round(fit*Math.min(devicePixelRatio||1,1.5)*1.34),720,1088);
  }
  if(!background)side=fine?384:256;
  return {w:Math.max(2,Math.round(side*Math.min(1,ratio))),h:Math.max(2,Math.round(side/Math.max(1,ratio)))};
 }
 function submit(d){
  if(!active())return;
  if(inflight){next=d;return}
  inflight=d;
  post(d);
 }
 function refineSoon(){
  clearTimeout(refine);
  if(raf||drag!==null||!active())return;
  refine=setTimeout(()=>{
   if(!active()||raf||drag!==null)return;
   const d={...snapshot(),...dims(true),ticket:++ticket,fine:true,owner,key:last};
   if(lastRendered===last+':'+d.w+'x'+d.h&&!inflight)return;
   submit(d);
  },background?150:290);
 }
 function sync(force=false){
  if(!active())return;
  const f=local(),s=cur();
  cursor.value=f;
  cursor.style.setProperty('--pos',100*f/Math.max(s.frames-1,1)+'%');
  const at=pad(f,3)+' / '+pad(s.frames-1,3);
  if($('#livePosition').textContent!==at)$('#livePosition').textContent=at;
  cursor.setAttribute('aria-valuetext','第 '+f+' 帧');
  for(const b of $('#liveMarks').children)b.classList.toggle('active',boardFrame(s,+b.dataset.v)===f&&!b.hidden);
  const source=[owner,p.revision,version].join(':');
  let state;
  if(revision!==source||force){
   state=snapshot();
   // A successful save replaces the draft with identical values. Keep the
   // already detailed frame instead of flashing a low-resolution copy.
   const current=JSON.stringify([p.width,p.height,state.s,state.g]);
   if(configuration!==current||force){configuration=current;serial++}
   revision=source;
  }
  const key=[owner,serial,f].join(':');
  if(key===last){updateThumb();return}
  last=key;
  state??=snapshot();
  ensure();
  canvas.dataset.quality='pending';
  canvas.setAttribute('aria-busy','true');
  if($('#liveQuality').textContent!=='快速预览')$('#liveQuality').textContent='快速预览';
  $('#liveQuality').classList.remove('settled');
  assets(state.g);
  submit({...state,...dims(false),ticket:++ticket,owner,key,fine:false});
  refineSoon();
 }
 function title(d){
  const {s,g,w,h,frame:f}=d;
  if(f<s.title_from||f>=(s.title_to||s.frames))return;
  const x=({left:.22,right:.775}[s.title_pos]||.5)*w,y=(s.title_pos==='bottom'?.84:.48)*h;
  const scale=Math.min(w/1.4,h),limit=w*(['left','right'].includes(s.title_pos)?.375:.84);
  context.textBaseline='middle';context.textAlign='center';
  context.fillStyle=['ink','iris'].includes(g.palette)?'#fff6f0':'#482e3c';
  for(const [content,offset,size,weight] of [[s.title,0,.115,700],[s.subtitle,.096,.028,400]]){
   if(!content)continue;
   const value=content.replace(/[\r\n]/g,' ');
   const font=px=>context.font=weight+' '+Math.max(px,1)+'px "Microsoft YaHei UI","Segoe UI",sans-serif';
   font(scale*size);
   const width=context.measureText(value).width;
   if(width>limit)font(scale*size*limit/width);
   context.fillText(value,x,y+offset*scale,limit);
  }
 }
 function message(notes){
  const hint=$('#screenHint');
  const note=[cur().replacement?'当前使用替换视频，此处只预览原 3D 场景':'',...notes].filter(Boolean).join(' · ');
  if(hint.textContent!==note)hint.textContent=note;
  hint.hidden=!note;
 }
 function receive(r){
  const d=inflight;
  if(!d||d.ticket!==r.ticket)return;
  inflight=null;
  const queued=next;next=null;
  // While scrubbing, an input can arrive faster than one render. Show each
  // completed quick frame, but never show an obsolete refinement or a different shot.
  const streaming=!d.fine&&!r.error&&queued&&!queued.fine&&queued.owner===owner;
  if(active()&&d.owner===owner&&(d.key===last||streaming)){
   if(d.key===last)canvas.setAttribute('aria-busy','false');
   if(r.error){
    canvas.hidden=true;badge.hidden=true;lastRendered='';restoreThumb();
    message([r.error]);$('#liveQuality').textContent='暂不可用';
   }else{
    if(canvas.width!==r.w)canvas.width=r.w;
    if(canvas.height!==r.h)canvas.height=r.h;
    context.putImageData(new ImageData(r.pixels,r.w,r.h),0,0);title(d);
    canvas.hidden=false;
    canvas.dataset.frame=d.frame;canvas.dataset.shot=d.s.id;
    canvas.dataset.quality=d.fine?'fine':'quick';
    canvas.dataset.renderer=background?'worker':'compat';
    lastRendered=d.fine?d.key+':'+d.w+'x'+d.h:'';
    const label=fmt(r.lens,1)+' mm · '+fmt(r.distance,2)+' m';
    badge.hidden=false;if(badge.textContent!==label)badge.textContent=label;
    const quality=!background?'兼容预览':d.fine?'已细化':'快速预览';
    if($('#liveQuality').textContent!==quality)$('#liveQuality').textContent=quality;
    $('#liveQuality').classList.toggle('settled',d.fine);
    message(r.notes);
    if(d.fine&&!d.s.replacement&&!loading&&!failures.size){
     thumb.width=160;thumb.height=90;
     thumbContext.fillStyle='#302934';thumbContext.fillRect(0,0,160,90);
     const k=Math.min(160/r.w,90/r.h),w=k*r.w,h=k*r.h;
     thumbContext.drawImage(canvas,(160-w)/2,(90-h)/2,w,h);
     miniature={key:d.key,url:thumb.toDataURL('image/jpeg',.86)};updateThumb();
    }
    if(!d.fine&&r.ms>58&&fastSize>288)fastSize-=32;
    else if(!d.fine&&r.ms<20&&fastSize<448)fastSize+=16;
   }
  }
  if(queued&&active()&&queued.owner===owner)submit(queued);
 }
 function show(){
  clearTimeout(dispose);pause();
  const change=owner!==viewKey();
  if(change){
   restoreThumb();
   owner=viewKey();last=lastRendered='';
   canvas.hidden=true;badge.hidden=true;
   $('#liveQuality').textContent='准备中';$('#liveQuality').classList.remove('settled');
   message([]);
  }
  controls.hidden=false;
  $('#mediaLabel').textContent='实时 3D · 近似光影';
  $('#viewer').classList.add('isLive');
  $('#guides').style.setProperty('--aspect',p.width+'/'+p.height);
  const s=cur();
  $('#play').innerHTML=ic('play');$('#play').disabled=s.frames===1;
  cursor.max=s.frames-1;cursor.disabled=s.frames===1;
  for(const b of $('#liveMarks').children)b.hidden=!boardPositions(s).includes(+b.dataset.v);
  if(!loading&&desired.size>loaded.size)readNext();
 }
 function hide(){
  if(controls.hidden)return;
  pause();owner='';last=lastRendered='';next=null;drag=null;cancelRead();clearTimeout(refine);
  if(inflight)inflight.owner='';
  controls.hidden=canvas.hidden=true;restoreThumb();
  $('#viewer').classList.remove('isLive');
  dispose=setTimeout(disposeEngine,30000);
 }
 function reset(){
  hide();disposeEngine();drafts.clear();epoch++;version++;fastSize=384;configuration=revision='';
 }
 function pause(){
  if(!raf)return;
  cancelAnimationFrame(raf);raf=0;
  $('#play').innerHTML=ic('play');
  refineSoon();
 }
 function play(){
  if(!active())return;
  pause();clearTimeout(refine);
  const first=rangeLoop?.first??start(),end=rangeLoop?.end??(start()+cur().frames);
  if(frame<first||frame>=end-1)seekFrame(first);
  if(end-first<=1)return;
  const from=frame,t0=performance.now(),range=rangeLoop;
  const tick=now=>{
   if(!active()||range!==rangeLoop||document.hidden){pause();return}
   const f=from+Math.floor(Math.max(0,now-t0)*p.fps/1000);
   if(f>=end&&!range&&!loop){pause();seekFrame(end-1);return}
   const target=first+(f-first)%(end-first);
   if(frame!==target)seekFrame(target);
   raf=requestAnimationFrame(tick);
  };
  $('#play').innerHTML=ic('pause');raf=requestAnimationFrame(tick);
 }
 function move(){
  pause();frame=start()+boardFrame(cur(),1);view='live';drawViewer();
 }
 function accept(old,moveShot,editEpoch){
  if(!old||old.id!==p.id||editEpoch!=null&&editEpoch!==epoch)return;
  if(moveShot===sid){
   frame=start()+boardFrame(cur(),1);view='live';return;
  }
  const previous=old.shots.find(s=>s.id===sid),s=cur();
  if(previous&&(JSON.stringify(old.scene)!==JSON.stringify(p.scene)||
   shotKeys().some(k=>JSON.stringify(previous[k])!==JSON.stringify(s[k]))||
   old.width!==p.width||old.height!==p.height||previous.replacement&&!s.replacement))view='live';
 }
 function sliderPosition(input){
  const slider=input.closest('.fineTune')?.querySelector('.liveKnob');
  if(!slider||!Number.isFinite(input.valueAsNumber))return;
  slider.value=input.value;
  slider.style.setProperty('--pos',100*(+slider.value-slider.min)/(slider.max-slider.min)+'%');
 }
 function input(el){
  if(!p||el.disabled)return;
  const {field:key,scope}=el.dataset;
  if(scope!=='scene'&&(scope!=='shot'||!shotKeys().includes(key)))return;
  const n=el.type==='number',value=n?el.valueAsNumber:el.type==='checkbox'?el.checked:el.value;
  if(!el.validity.valid||n&&!Number.isFinite(value)){
   if(drafts.delete(el)){version++;if(active())sync()}
   return;
  }
  sliderPosition(el);pause();
  const previous=drafts.get(el);
  if(previous&&previous.value===value)return previous;
  const draft={key,scope,value,project:p.id,shot:sid};
  const fresh=!drafts.has(el),before=frame;
  drafts.set(el,draft);version++;
  const {s}=snapshot();
  if(fresh&&scope==='shot'){
   // End values often leave frame 0 unchanged. Show the frame being edited,
   // while global offsets, lighting presets and scene edits keep the playhead.
   const k=key.replace(/^end_|_end$/g,'');
   if(k!==key)frame=start()+s.frames-1;
   else if((Object.hasOwn(keyNames,k)&&s.move!=='still')||['spin','lift','light_angle'].includes(k))frame=start();
   else if(key==='ease')frame=start()+Math.floor(Math.max(0,s.frames-1-s.hold)/3);
   else if(key==='hold')frame=start()+clamp(Math.round(s.frames-1-s.hold),0,s.frames-1);
  }
  if(['title','subtitle','title_from','title_to','title_pos'].includes(key)&&
     (local()<s.title_from||local()>=(s.title_to||s.frames)))frame=start()+clamp(Math.round(s.title_from),0,s.frames-1);
  if(view!=='live'){view='live';drawViewer()}
  else if(frame!==before)drawTime();
  else sync();
  return draft;
 }
 function release(el,token){
  if(!drafts.has(el)||token&&drafts.get(el)!==token)return;
  const d=drafts.get(el);drafts.delete(el);
  const obj=d.scope==='scene'?p.scene:which(d.shot);
  if(obj?.[d.key]!==d.value){
   version++;
   if(el.isConnected&&!saveFault?.draft&&obj)el.value=obj[d.key]??'';
   sliderPosition(el);
   if(active())sync();
  }
 }
 function manual(){
  epoch++;
  if(!failures.size)return;
  for(const key of failures)loaded.delete(key);
  failures.clear();
 }
 function adjust(ev){
  const slider=ev.target;
  if(!slider.matches('.liveKnob'))return;
  const peer=slider.closest('.fineTune').querySelector('[data-field]');
  if(!peer||peer.disabled)return;
  peer.value=slider.value;
  peer.dispatchEvent(new Event(ev.type,{bubbles:true}));
 }
 document.addEventListener('pointerdown',e=>{
  if(e.button===0&&e.isPrimary&&e.target.matches('.liveKnob,#liveCursor,#tracks *')){
   drag=e.pointerId;clearTimeout(refine);
  }
 },true);
 function finished(e){
  if(drag===null||e.pointerId!=null&&drag!==e.pointerId)return;
  drag=null;refineSoon();
  if(active()&&!loading&&desired.size>loaded.size)readNext();
 }
 window.addEventListener('pointerup',finished,true);
 window.addEventListener('pointercancel',finished,true);
 window.addEventListener('blur',finished);
 document.addEventListener('input',adjust);
 document.addEventListener('change',adjust);
 cursor.addEventListener('input',()=>scrub(start()+Number(cursor.value)));
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
 new ResizeObserver(()=>{
  clearTimeout(resize);
  if(active())resize=setTimeout(refineSoon,75);
 }).observe($('#stageA'));
 function initial(q){
  if(q.shots[0].replacement&&reports.some(r=>r.revision===q.revision&&r.proxy&&r.state==='done'))return 'movie';
  const template=Object.values(boot.presets).find(r=>r.scene.preset===q.scene.preset);
  if(!template||q.revision>1||q.width!==template.width||q.height!==template.height||
     q.fps!==template.fps||JSON.stringify(q.scene)!==JSON.stringify(template.scene)||
     JSON.stringify(q.shots)!==JSON.stringify(template.shots))return 'live';
  return 'movie';
 }
 return {sync,reset,show,hide,initial,move,pause,start:play,toggle:()=>raf?pause():play(),
  playing:()=>!!raf,accept,input,release,manual,epoch:()=>epoch};
})();
