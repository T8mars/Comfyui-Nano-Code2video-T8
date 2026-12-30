'use strict';
const $=q=>document.querySelector(q), $$=q=>Array.from(document.querySelectorAll(q));
const esc=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const copy=v=>structuredClone(v);
const uid=()=>crypto.randomUUID().replaceAll('-','').slice(0,18);
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const pad=(n,l=2)=>String(n).padStart(l,'0');
const fmt=(x,digits=2)=>Number(Number(x).toFixed(digits));
const date=x=>new Date(typeof x==='number'?x*1000:x).toLocaleString('zh-CN',{hour12:false});
const url=x=>x?(/^[a-z]:/i.test(x)?'file:///'+x.replaceAll('\\','/').split('/').map((v,i)=>i?encodeURIComponent(v):v).join('/'):x):'';
const paths={
 folder:'M3 7V5a2 2 0 012-2h5l3 3h6a2 2 0 012 2v2M3 8h18l-2 12H4L2 8Z',
 plus:'M5 12h14M12 5v14',minus:'M5 12h14',down:'m6 9 6 6 6-6',right:'m9 6 6 6-6 6',left:'m15 6-6 6 6 6',up:'m6 15 6-6 6 6',
 undo:'M3 10h12a6 6 0 010 12H9M3 10l6-6M3 10l6 6',redo:'M21 10H9a6 6 0 000 12h6M21 10l-6-6m6 6-6 6',
 check:'m5 12 4 4L19 6',x:'M6 6l12 12M6 18 18 6',stop:'M6 6h12v12H6Z',
 terminal:'M3 4h18v16H3zM7 9l3 3-3 3m6 0h4',cloud:'M7 18a5 5 0 01-1-9.9 6 6 0 0111.8 1.3A4.4 4.4 0 0118 18Z',
 settings:'M4 5h16M4 12h16M4 19h16M8 3v4M16 10v4M10 17v4',
 export:'M12 15V3m-5 5 5-5 5 5M4 14v5a2 2 0 002 2h12a2 2 0 002-2v-5',
 import:'M12 3v12m-5-5 5 5 5-5M4 14v5a2 2 0 002 2h12a2 2 0 002-2v-5',
 guide:'M8 3v18M16 3v18M3 8h18M3 16h18',
 expand:'M4 9V4h5M15 4h5v5m0 6v5h-5M9 20H4v-5',collapse:'M9 4v5H4m11-5v5h5m-5 11v-5h5M9 20v-5H4',
 loop:'M4 10V8a3 3 0 013-3h12m-3-3 3 3-3 3m4 6v2a3 3 0 01-3 3H5m3-3-3 3 3 3',
 prev:'M6 5v14m12-13L9 12l9 6Z',next:'M18 5v14M6 6l9 6-9 6Z',play:'M7 4l12 8-12 8Z',pause:'M8 5v14M16 5v14',
 sound:'M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 010 8M19 5a10 10 0 010 14',mute:'M3 9h4l5-4v14l-5-4H3zM16 10l5 5M16 15l5-5',
 comment:'M5 4h14a2 2 0 012 2v10a2 2 0 01-2 2h-8l-5 4v-4H5a2 2 0 01-2-2V6a2 2 0 012-2ZM8 9h8m-8 4h5',
 layers:'m12 3 10 5-10 5L2 8ZM2 12l10 5 10-5M2 16l10 5 10-5',
 camera:'M4 7h3l2-3h6l2 3h3a2 2 0 012 2v9a2 2 0 01-2 2H4a2 2 0 01-2-2V9a2 2 0 012-2Zm12 6a4 4 0 11-8 0 4 4 0 018 0Z',
 grid:'M4 4h6v6H4zm10 0h6v6h-6zM4 14h6v6H4zm10 0h6v6h-6z',
 clap:'M3 10h18v10H3ZM3 10 2 5l18-3 1 5-18 3Zm3-5 4 4m2-5 4 4',
 timeline:'M3 6h18M5 10h8v4H5zm11 0h4v4h-4zM5 18h15M10 3v4',
 ratio:'M3 5h18v14H3zM7 10V8h3m4 8h3v-2',
 beat:'M3 18h18M7 18 10 4h4l3 14M9 13h6M12 15l7-10',
 music:'M9 17V5l12-2v12M9 17a3.5 3 0 11-7 0 3.5 3 0 017 0Zm12-2a3.5 3 0 11-7 0 3.5 3 0 017 0ZM9 9l12-2',
 stack:'M8 5h13M8 12h13M8 19h13M3 5h.2M3 12h.2M3 19h.2',film:'M3 4h18v16H3ZM7 4v16M17 4v16M3 9h4m-4 6h4M17 9h4m-4 6h4',
 wave:'M3 10v4M8 6v12M12 3v18M16 8v8M21 10v4',
 help:'M22 12a10 10 0 11-20 0 10 10 0 0120 0ZM9 9a3 3 0 116 0c0 2-3 2-3 5m0 3h.1',
 spark:'M10 5c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8ZM19 2v6m-3-3h6',
 lock:'M5 10h14v11H5ZM8 10V7a4 4 0 018 0v3M12 14v3',unlock:'M5 10h14v11H5ZM8 10V7a4 4 0 018-1M12 14v3',
 copy:'M9 9h11v12H9zM5 15H3V3h12v2',trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
 history:'M3 11a9 9 0 119 10 9 9 0 01-8-5m-1-5V5m0 6h5m4-4v6l4 2',
 cube:'M12 2 3 7v10l9 5 9-5V7ZM3 7l9 5 9-5M12 12v10',
 orbit:'M20 10A9 5 0 104 16a9 5 0 0015-1M20 5v5h-5M12 8v8',
 dolly:'M4 20 20 4m-9 0h9v9M4 10V4h4m12 12v4h-6',
 pull:'M20 4 4 20m0-9v9h9M4 8V4h6m10 10v6h-4',
 zoom:'M16 10a6 6 0 11-12 0 6 6 0 0112 0Zm-2 4 7 7M7 10h6M10 7v6',
 still:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6M9 12h6M12 9v6',
 save:'M4 4h13l3 3v13H4ZM8 4v6h8V4M8 20v-6h8v6',
 edit:'M4 16 16 4l4 4L8 20l-5 1Zm10-9 3 3',swap:'m4 8 4-4M4 8l4 4M4 8h16m0 8-4-4m4 4-4 4m4-4H4'
};
function ic(name){
 return paths[name]?`<svg viewBox="0 0 24 24" fill="${name==='play'?'currentColor':'none'}" stroke="currentColor" stroke-width="${name==='pause'?3.6:1.8}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`:'';
}
const action=(name,text='',icon='',cls='',title='',data='')=>`<button data-act="${name}" data-v="${esc(data)}" class="${cls}" ${title?'title="'+esc(title)+'"':''}>${ic(icon)}${esc(text)}</button>`;
const btn=(name,text,icon='',cls='light',v='')=>action(name,text,icon,'btn '+cls,'',v);
const small=(name,text,v='')=>action(name,text,'','link','',v);
const square=(name,icon,title,v='')=>action(name,'',icon,'square',title,v);
const tag=(t,cls='')=>`<span class="tag ${cls}">${esc(t)}</span>`;
const opt=(options,v)=>Object.entries(options).map(([key,label])=>`<option value="${esc(key)}" ${String(v)===key?'selected':''}>${esc(label)}</option>`).join('');
const listOpt=(items,v)=>items.map(o=>`<option value="${esc(o[0])}" ${String(v)===String(o[0])?'selected':''}>${esc(o[1])}</option>`).join('');
const field=(label,html)=>`<label class="field"><span>${esc(label)}</span>${html}</label>`;
const input=(id,v='',type='text',attrs='')=>`<input id="${id}" type="${type}" value="${esc(v)}" ${attrs}>`;
const select=(id,options,v)=>`<select id="${id}">${opt(options,v)}</select>`;
const check=(id,label,v=false)=>`<label class="check"><input type="checkbox" id="${id}" ${v?'checked':''}>${esc(label)}</label>`;
const area=(id,v='',attrs='')=>`<textarea id="${id}" ${attrs}>${esc(v)}</textarea>`;
const flex=html=>`<div class="flexcol">${html}</div>`;
const row=(html,cls='')=>`<div class="row ${cls}">${html}</div>`;
const muted=t=>`<div class="quiet">${esc(t)}</div>`;
const notice=t=>`<div class="notice">${esc(t)}</div>`;
const empty=t=>`<div class="empty">${esc(t)}</div>`;
const group=(arr,n=2)=>`<div class="${n===3?'triple':'pair'}">${arr.join('')}</div>`;
const seg=(name,options,value)=>`<div class="seg">${tabs(name,options,value)}</div>`;
function tabs(name,opts,val){return Object.entries(opts).map(([k,v])=>action(name,v,'',k===val?'active':'','',k)).join('')}
const val=id=>$('#'+id).value, num=id=>Number(val(id)), checked=id=>$('#'+id).checked;

const MOVES={dolly:'推近',pull:'拉远',orbit:'环绕',zoom:'变焦',still:'固定',path:'轨道',custom:'自定义'};
const SUBJECTS={headphones:'耳机',gallery:'光廊',sculpture:'引力雕塑',primitives:'几何体',glb:'外部模型'};
const PRESETS={product:'声场 · 耳机发布片',music:'引力 · 节拍雕塑',walk:'光廊 · 空间漫游',blank:'空白 · 几何搭景'};
const QUALITIES={draft:'草稿 · 640 px / 3 采样',preview:'预览 · 960 px / 8 采样',final:'精渲 · 原画幅 / 32 采样',master:'母版 · 原画幅 / 96 采样'};
const ENGINES={cycles:'Cycles',eevee:'EEVEE'};
const DEVICES={AUTO:'自动选择',CPU:'CPU',OPTIX:'NVIDIA OptiX',CUDA:'NVIDIA CUDA',HIP:'AMD HIP'};
const MODES={movie:'动态影片',boards:'分镜表',frame:'单帧',scene:'Blender 工程'};
const JOBS={queued:'排队中',running:'执行中',done:'已完成',cancelled:'已停止',interrupted:'中断',failed:'失败'};
const KIND={texture:'图片',audio:'音轨',env:'环境光',video:'视频',glb:'模型'};
const FIT={stretch:'变速适配',trim:'裁切',freeze:'不足定格',loop:'循环'};
let desk, boot, cfg, p, sid, projects=[], reports=[], missing=[], unknown=[], score, audioSignature='',pins={}, frame=0;
let leftTab='list', inspectorTab='cam', view='movie', boardLayer='stills', focus=false, loop=false, comparison={}, selectedRender='';
let pending=new Map(), actions={}, changeActions={}, jobs={}, undo=[], redo=[], saveChain=Promise.resolve(), saving=0, busyId='', currentModal='', modalContext={}, dragID=null;
let saveFault=null, typingField=null, refreshInspectorLater=false;
let modalEpoch=0;
let panelRequest=0,reportRequest=0,appliedReports=0;
// Read-only panels can resolve out of order on slower storage. Only show the
// latest request if the user is still at the same project and dialog.
function beginPanelRead(){
 const owner=workspaceGeneration,epoch=modalEpoch,ticket=++panelRequest;
 return ()=>owner===workspaceGeneration&&epoch===modalEpoch&&ticket===panelRequest;
}
const panelWrites=new Set();
const A=$('#a'), B=$('#b'), dialog=$('#dialog');
const cur=()=>p.shots.find(s=>s.id===sid)||p.shots[0];
const which=id=>p.shots.find(s=>s.id===id);
const total=(project=p)=>project.shots.reduce((t,s)=>t+s.frames,0);
function start(id=sid){let n=0;for(const s of p.shots){if(s.id===id)return n;n+=s.frames}return 0}
function where(f=frame){let at=0;for(const s of p.shots){if(f<at+s.frames)return s;at+=s.frames}return p.shots.at(-1)}
const local=()=>clamp(frame-start(),0,cur().frames-1);
const seconds=(f,fps=p.fps)=>fmt(f/fps)+' s';
const tc=(f,fps=p.fps)=>[Math.floor(f/(60*fps)),Math.floor(f/fps)%60,Math.floor(f%fps)].map(x=>pad(x)).join(':');
const ref=()=>({project:p.id,revision:p.revision});
const isLocked=k=>cur().locks.includes(k);
const preset=()=>({headphones:'product',sculpture:'music',gallery:'walk',primitives:'blank'}[p.scene.preset]||'blank');
const stamp=(q=p)=>JSON.stringify([q.id,q.audio,q.audio_offset,total(q),q.fps]);
function toast(msg,bad=false){
 // Keep notices short-lived and leave the timeline beneath them clickable.
 if(!bad)$$('#toasts .toast:not(.error)').forEach(el=>el.remove());
 else $$('#toasts .toast.error').filter(el=>el.textContent===String(msg)).forEach(el=>el.remove());
 const node=document.createElement('div');node.className='toast'+(bad?' error':'');node.textContent=String(msg);
 $('#toasts').append(node);node.onclick=()=>node.remove();setTimeout(()=>node.remove(),bad?8500:3300);
}
function fail(e){toast(e.message||String(e),true)}
function rpc(action,data={},id=uid()){
 if(saveFault?.draft&&['new','copy','four_views','import','practice','restore','recover','apply','media','export'].includes(action))
  return Promise.reject(Error('请先处理顶部未保存的修改'));
 return new Promise((resolve,reject)=>{pending.set(id,{resolve,reject});desk.call(JSON.stringify({action,data,id}))});
}
function call(op,data={}){return rpc(op,{...ref(),...data})}
async function busy(label,fn,canStop=true){
 if(busyId)throw Error('上一个任务尚未结束');
 busyId=uid();$('#busyLabel').textContent=label;$('#busy').hidden=false;
 $('[data-act=interrupt]').hidden=!canStop;
 try{return await fn(busyId)}finally{$('#busy').hidden=true;busyId=''}
}
const task=(op,label,data={},stop=true)=>busy(label,id=>rpc(op,{...ref(),...data},id),stop);
function overlayTarget(){
 const target=dialog.open?dialog:document.body;
 for(const id of ['#busy','#toasts'])target.append($(id));
}
function modal(title,icon,html,buttons='',width=600,id=''){
 livePreview.pause();
 if(currentModal==='motion')delete modalContext.motion;
 modalEpoch++;dialog.removeAttribute('aria-busy');
 $$('#modalBody video,#modalBody audio').forEach(m=>m.pause());
 if(currentModal==='settings'&&id!=='settings')credentials={};
 if(!dialog.open)$$('#toasts .toast:not(.error)').forEach(el=>el.remove());
 A.pause();B.pause();currentModal=id;
 $('#modalTitle').innerHTML=ic(icon)+esc(title);$('#modalBody').innerHTML=html;
 $('#modalBody').scrollTop=0;$('#modalFoot').innerHTML=buttons;
 dialog.style.setProperty('--mw',width+'px');
 if(!dialog.open)dialog.showModal();overlayTarget();
}
function closeModal(){
 if(currentModal==='motion')delete modalContext.motion;
 modalEpoch++;dialog.removeAttribute('aria-busy');
 $$('#modalBody video,#modalBody audio').forEach(m=>m.pause());
 if(currentModal==='settings'){
  credentials={};
  $$('#modalBody input[type=password]').forEach(el=>el.value='');
 }
 if(dialog.open)dialog.close();currentModal='';overlayTarget()
}
// A dismissed panel cannot reopen itself or dismiss its successor on a delayed save.
async function commitPanel(write,finish=closeModal){
 const epoch=modalEpoch,id=p.id,visible=dialog.open;
 if(panelWrites.has(epoch))return;
 panelWrites.add(epoch);
 const controls=visible?$$('#modalBody :is(input,select,button,textarea),#modalFoot button')
   .filter(el=>!el.disabled&&el.dataset.act!=='close'):[];
 let status;
 try{
  if(visible){
   dialog.setAttribute('aria-busy','true');
   status=document.createElement('small');status.textContent=' · 保存中…';$('#modalTitle').append(status);
   controls.forEach(el=>el.disabled=true);
  }
  const result=await write();
  if(modalEpoch===epoch&&p.id===id&&dialog.open===visible)return await finish(result);
 }finally{
  panelWrites.delete(epoch);
  if(modalEpoch===epoch){
   status?.remove();dialog.removeAttribute('aria-busy');
   controls.forEach(el=>{if(el.isConnected)el.disabled=false});
  }
 }
}
function confirmAction(title,text,fn,label='确认'){
 modalContext.confirm=fn;
 modal(title,'help',`<p>${esc(text)}</p>`,btn('close','取消')+btn('confirm',label,'','primary'),430,'confirm');
}
function saved(text='已保存',error=false){
 const failed=saveFault&&p?.id===saveFault.project&&!saving;
 if(typingField&&!saving)text='编辑中';
 if(failed){text='未保存';error=true}
 $('#saved').dataset.act=failed?'saveIssue':'history';
 $('#saved').title=failed?'查看未保存的修改':'修订记录';
 $('#saved').innerHTML=ic(error?'help':saving?'history':'check')+esc(text);
 $('#saved').classList.toggle('bad',error);
 $('[data-act=undo]').disabled=!undo.length;$('[data-act=redo]').disabled=!redo.length;
}
// The user can already be typing in the next input while the previous edit is on disk.
function markPending(){
 return rpc('dirty',{value:!!(typingField||saving||saveFault?.draft)});
}
function rejectedField(id,slot,message){
 // Keep failed validation in the same order as disk writes. A previous slow
 // save must not turn an invalid edit into an apparently successful render.
 if(p.id!==id||saveFault?.draft)return;
 clearRejected();
 saveFault={project:id,revision:p.revision,slot,message};
 saved();
}
function clearRejected(){
 if(!saveFault?.slot)return;
 const msg=saveFault.message;
 $$('#toasts .toast.error').filter(el=>el.textContent===msg||el.textContent===msg+' 已保留原值。').forEach(el=>el.remove());
 saveFault=null;
}
function submitField(el){
 if(typingField===el)typingField=null;
 if(!el.isConnected||el.disabled){livePreview.release(el);markPending();return}
 if(!el.checkValidity()){
  const id=p.id,slot=fieldSlot(el),message=fieldMessage(el,el.validationMessage||'请填写有效的数值');
  el.value=el.defaultValue;livePreview.release(el);
  markPending();fail(Error(message+' 已保留原值。'));
  return serial(()=>rejectedField(id,slot,message));
 }
 const token=livePreview.input(el);
 return handleField(el).finally(()=>livePreview.release(el,token));
}
function commitInput(){
 const el=typingField;
 if(!el)return;
 // Native blur fires change synchronously. Programmatic inputs also need a fallback.
 el.blur();
 if(typingField===el)submitField(el)?.catch(fail);
}
function serial(fn){
 const current=saveChain.then(fn);saveChain=current.catch(()=>{});return current;
}
function remember(){
 undo.push(p);if(undo.length>60)undo.shift();redo=[];
}
function accept(q,{rememberUndo=true,selectID='',seek=false,reset=false,previewMove='',viewEpoch}={}){
 const old=p,prior=sid;
 if(rememberUndo&&p&&q.revision!==p.revision)remember();
 const offset=p?local():0;
 // A manual choice of an earlier render belongs to that edit only.
 if(p&&(p.id!==q.id||p.revision!==q.revision))selectedRender='';
 p=q;
 if(reset||saveFault?.project===q.id&&saveFault.revision!==q.revision){clearRejected();saveFault=null}
 if(selectID)sid=selectID;
 if(!which(sid))sid=p.shots[0].id;
 frame=start()+clamp(seek?0:offset,0,cur().frames-1);
 if(reset){undo=[];redo=[];frame=0;sid=cur().id}
 else if(prior===sid)livePreview.accept(old,previewMove,viewEpoch);
 drawAll();
}
function edit(fn,opts={}){
 opts={viewEpoch:livePreview.epoch(),...opts};
 const id=p.id,chosen=sid;
 saving++;saved('保存中');markPending();
 return serial(async()=>{
  let changed;
  try{
   if(id!==p.id)throw Error('项目已切换，修改未提交');
   const fault=saveFault?.draft?saveFault:null;
   if(fault&&(!opts.inline||fault.project!==id||fault.revision!==p.revision))
    throw Error('上次修改尚未保存，请点击顶部「未保存」处理');
   // Several blur events can be waiting when the first save discovers a conflict.
   // Keep editing the local draft, without writing over the other window.
   const base=fault?fault.draft:p;
   const q=copy(base),s=q.shots.find(x=>x.id===chosen);
   if(opts.inline&&!s)throw Error('草稿中没有这个镜头，请先处理顶部未保存的修改');
   changed=await fn(q,s)||q;
   if(JSON.stringify(changed)===JSON.stringify(base)){
    if(opts.slot&&saveFault?.slot===opts.slot)clearRejected();
    if(opts.previewMove===sid&&opts.viewEpoch===livePreview.epoch())livePreview.move();
    return;
   }
   if(fault){
    const draft=await call('validateDraft',{data:changed});
    if(fault!==saveFault||p.id!==id)throw Error('草稿已切换，修改未提交');
    fault.draft=draft;
    fault.count=(fault.count||1)+1;
    toast('修改已加入本机草稿，请点击顶部「未保存」另存为副本');
    return;
   }
   const result=await rpc('save',{data:changed});
   if(p.id!==id)return;
   clearRejected();saveFault=null;
   if(opts.analysis)applyWave(opts.analysis,stamp(result));
   accept(result,opts);
   if(opts.msg)toast(opts.msg);
  }catch(e){
   if(p.id===id&&!saveFault?.draft&&changed&&e.retryable){
    const message=e.message||String(e);
    const draft=changed&&e.retryable?changed:null;
    saveFault={project:id,revision:p.revision,message,draft};
   }else if(opts.slot){
    e.message=fieldMessage(opts.field,e.message||String(e));
    rejectedField(id,opts.slot,e.message);
   }
   drawAll();throw e
  }finally{saving--;saved(saving?'保存中':'已保存');if(!saving)markPending()}
 })
}
function travel(reverse=false){
 return serial(async()=>{
 if(saveFault?.draft)throw Error('请先处理未保存的修改');
 const src=reverse?redo:undo,dst=reverse?undo:redo;
 if(!src.length)return;
 const q=src.at(-1),nr=p.revision,id=p.id;
 // Restore a complete saved revision; undoing a lock or asset addition is explicit.
 const r=await call('restore',{target:q.revision});
 if(p.id!==id||p.revision!==nr)return;
 missing=r.missing||[];unknown=r.unknown||[];
 src.pop();dst.push(p);accept(r.project,{rememberUndo:false});
 })
}
function activate(r){
 if(saveFault?.draft||typingField)throw Error('请先处理顶部未保存的修改');
 workspaceGeneration++;
 closeModal();projects=r.projects;reports=r.reports;missing=r.missing||[];unknown=r.unknown||[];
 livePreview.reset();
 A.pause();B.pause();selectedRender='';pins={};view=livePreview.initial(r.project);leftTab='list';inspectorTab='cam';
 resetWorkspace();sid=r.project.shots[0].id;audioSignature='';score=null;accept(r.project,{reset:true,rememberUndo:false});
 if(missing.length||unknown.length)showIssues();
}
async function readReports(){
 const owner=workspaceGeneration,ticket=++reportRequest,results=await call('reports');
 if(owner!==workspaceGeneration)return false;
 if(ticket>appliedReports){reports=results;appliedReports=ticket}
 return true;
}
async function refreshReports(){
 if(await readReports())drawAll()
}
// A blur can finish saving between pointerdown and click. Replacing the pressed
// control would make Chromium drop that click. Keep it alive through release.
let pressedControl=null,paintPending=false;
function holdPaint(){
 if(!pressedControl?.node.isConnected)return false;
 paintPending=true;
 return true;
}
function releaseControl(e){
 const press=pressedControl;
 if(!press||e?.pointerId!=null&&e.pointerId!==press.pointer)return;
 if(e?.type==='pointerup'){
  // No click follows a release outside the original target.
  setTimeout(()=>{if(pressedControl===press)releaseControl()},0);
  return;
 }
 pressedControl=null;
 if(paintPending)setTimeout(()=>{if(paintPending&&!pressedControl)drawAll()},0);
}
function drawAll(){
 if(holdPaint())return;
 paintPending=false;
 $('#name').textContent=p.name;$('#name').title=p.name+' · v'+p.revision;
 $('#ratio').textContent=p.width+' × '+p.height;
 $('#tlInfo').textContent=total()+' 帧  ·  '+p.fps+' fps  ·  '+seconds(total());
 $('#commentCount').textContent=p.comments.length||'批注';
 $('#duration').textContent=' / '+tc(total());
 saved(saving?'保存中':'已保存');
 drawLeft();drawInspector();drawTracks();drawViewer();updateStatus();
 if(stamp()!==audioSignature)refreshWave();
}
function setShot(id,{position=null,seek=true,scroll=false}={}){
 if(!which(id))return;
 const changed=sid!==id;sid=id;
 const requested=start()+clamp(position??0,0,cur().frames-1);
 frame=requested;
 if(changed){
  $$('.shot,.clip').forEach(n=>n.classList.toggle(n.classList.contains('clip')?'active':'current',n.dataset.sid===sid));
  drawInspector();
  if(scroll)$('#shots .current')?.scrollIntoView({block:'nearest'});
 }
 if((changed&&view!=='movie')||(seek&&view!=='live'&&(view==='board'||A.hidden)))drawViewer();
 // A note, key, or ruler click has an exact project position. A partial preview
 // must never silently move the edit cursor to its first or last frame.
 if(seek&&position!==null&&!A.hidden&&(view==='shot'||view==='compare')&&
    (requested<playbackStart||requested>=playbackStart+playbackLength)){
  const i=outputChoices().findIndex(x=>x.from?.params.fps===p.fps&&
    x.info.frames[0]<=requested-start()&&requested-start()<x.info.frames[1]);
  frame=requested;
  if(i>=0){view='shot';pinChoice('a',outputChoices()[i])}
  else view='board';
  drawViewer();
  toast(i>=0?'已切到包含该帧的单镜预览':'该帧在预览区间外，已定位到分镜板');
 }
 if(seek)seekFrame(frame);else drawTime();
}

function templateShot(id,k=preset()){
 const source=boot.presets[k],s=source.shots.find(x=>x.id===id);
 return p.scene.preset!=='glb'&&s&&p.fps===source.fps&&s.frames===which(id)?.frames?s:null;
}
function outputChoices(id=sid){
 const options=[];
 for(const r of reports){
   if(r.state!=='done'||r.params?.fps!==p.fps)continue;
   const s=r.shots.find(s=>s.id===id);
   if(!s?.proxy)continue;
   const [first,last]=s.frames,partial=first>0||last<(s.length??which(id)?.frames);
   if(first>=which(id)?.frames)continue;
   const span=partial?' · 帧 '+first+'–'+(last-1):'';
   const media=r.shots.length===1&&r.proxy?r.proxy:s.proxy;
   options.push({path:url(media),name:'v'+r.revision+' · '+r.params.w+'×'+r.params.h+span+' · '+r.job.slice(9,15),from:r,info:s,partial});
 }
 const k=preset(),demo=templateShot(id,k);
 if(p.scene.preset!=='glb'&&demo&&(k==='product'||boot.movies.includes(k))){
  options.push({path:'media/'+(k==='product'?'':k+'-')+id+'.webm',name:'内置样片 · '+id,demo,info:{frames:[0,demo.frames]}});
  if(k==='product'&&id==='S02'&&boot.alternate?.id===id&&p.takes[id]?.some(t=>t.id==='orbit-left-45'))
   options.push({path:'media/S02b.webm',name:'内置样片 · 左环绕 45°',demo:boot.alternate,info:{frames:[0,boot.alternate.frames]}});
 }
 return options;
}
let viewerChoices=[];
const clipKey=x=>x.from?'job:'+x.from.job:'demo:'+x.path;
function pinChoice(key,x){
 if(!x)throw Error('没有可用的预览，请刷新成果列表');
 if(!Object.hasOwn(pins,sid))pins[sid]={};
 pins[sid][key]=clipKey(x);
}
function pinIndex(choices,key,fallback){
 const value=pins[sid]?.[key];
 const index=typeof value==='number'?value:choices.findIndex(x=>clipKey(x)===value);
 return index>=0&&index<choices.length?index:fallback;
}
function changePreview(side,index){
 const choice=resolveChoice(viewerChoices,index),other=side==='a'?'b':'a';
 if(view==='compare'&&pins[sid]?.[other]===clipKey(choice)){
  // Selecting the opposite clip swaps sides, keeping both versions visible.
  const prev=viewerChoices[pinIndex(viewerChoices,side,side==='a'?0:1)];
  if(prev)pinChoice(other,prev);
 }
 pinChoice(side,choice);drawViewer();
}
function resolveChoice(list,i){
 const x=list?.[Number(i)];
 const live=x&&outputChoices().find(v=>clipKey(x)===clipKey(v));
 if(!live)throw Error('这版预览已经变更，请刷新后重新选片');
 return live;
}
function clips(r){return r?.shots.map(s=>s.id).join(',')}
const boardPositions=s=>s.frames===1?[0]:s.frames===2?[0,2]:[0,1,2];
const boardFrame=(s,i)=>[0,Math.floor(s.frames/2),s.frames-1][i];
function preferredStill(s,shot){
 if(!s||!shot)return null;
 const frames=shot.stills.map(x=>x.frame??x.index).filter(f=>f>=0&&f<s.frames);
 if(!frames.length)return null;
 const middle=Math.floor((shot.length??s.frames)/2);
 return frames.reduce((a,b)=>Math.abs(a-middle)<=Math.abs(b-middle)?a:b);
}
function chooseShot(id){
 const shot=view==='board'?poster(id)?.report?.shots.find(s=>s.id===id):null;
 setShot(id,{position:preferredStill(which(id),shot)})
}
function poster(id,idx=1,type='stills',completeOnly=false,at=null,currentOnly=false,onlyJob=''){
 const shot=which(id);
 if(!shot)return null;
 const target=boardFrame(shot,idx);
 const rs=onlyJob?[reports.find(r=>r.job===onlyJob)]:selectedRender?[reports.find(r=>r.job===selectedRender),...reports]:reports;
 for(const r of rs){
  if(!r||r.state!=='done'||currentOnly&&r.revision!==p.revision)continue;
  const s=r.shots.find(x=>x.id===id);if(!s)continue;
  const images=type==='stills'?s.stills:s.passes;
  if(!images?.length)continue;
  const number=x=>x.frame??x.index;
  const startFrame=number(images[0]),endFrame=number(images.at(-1));
  const full=startFrame===0&&endFrame===shot.frames-1&&(s.length??shot.frames)===shot.frames;
  if(completeOnly&&!full)continue;
  if(at!==null&&(at<startFrame||at>endFrame))continue;
  let m=images[Math.min(idx,images.length-1)];
  if(completeOnly){
   m=images.find(x=>number(x)===target);
   if(!m)continue;
  }else if(at!==null){
   m=images.reduce((best,x)=>Math.abs(number(x)-at)<Math.abs(number(best)-at)?x:best);
  }
  if(type!=='stills'&&!m[type])continue;
  return {path:url(type==='stills'?m.path:m[type]),name:'v'+r.revision+' · '+id+' / '+pad(m.frame??m.index,4),report:r,
          handle:{job:r.job,sid:id,tag:type,index:m.frame??m.index}};
 }
 if(type!=='stills'||onlyJob)return null;
 const kind=preset(),s=templateShot(id,kind);
 if(!s)return {path:'unshot.svg',name:'待试拍 · '+id,missing:true,handle:null};
 return {path:'media/'+kind+'-'+s.id+'-'+idx+'.webp',name:'模板参考 · '+s.id,handle:kind==='product'?{demo:true,sid:s.id,index:idx}:null};
}
function drawLeft(){
 $('#leftTabs').innerHTML=tabs('left',{list:'分镜',assets:'素材',templates:'模板'},leftTab);
 const el=$('#shots'),scroll=el.scrollTop;
 if(leftTab==='list'){
  el.innerHTML=row(`<b>镜头表 · ${pad(p.shots.length)}</b>${row(small('match','复用')+small('sequence','管理')+square('project','settings','项目设置'),'shotTools')}`,'sideTop')+
   p.shots.map(s=>`<div class="shot ${s.id===sid?'current':''}" draggable="true" data-sid="${s.id}" data-act="choose" data-v="${s.id}">
     <div class="thumb"><img src="${esc(poster(s.id).path)}" draggable="false"><em>${s.id}</em></div>
     <div class="grow"><b class="label cut" title="${esc(s.label)}">${esc(s.label||'未命名')}</b><div class="subline">${s.replacement?'替换片段':MOVES[s.move]} · ${seconds(s.frames)}${s.locks.length?ic('lock'):''}</div></div>
     <div class="sop">${square('dup','copy','复制镜头',s.id)+square('del','trash','删除镜头',s.id)}</div></div>`).join('')+
    action('add','添加镜头','plus','addShot');
 }else if(leftTab==='templates'){
  el.innerHTML=flex(Object.entries(PRESETS).map(([k,v])=>`<div class="tile" data-act="new" data-v="${k}">
   <img src="media/${k}-S01-1.webp"><div class="row"><b class="cut">${v}</b></div></div>`).join(''));
 }else drawAssets(el);
 el.scrollTop=scroll;
 $('#leftFoot').innerHTML=`<div class="aiCard" data-act="director"><b>${ic('spark')}智能编导${ic('right')}</b><span>用一句话改运镜、灯光和节奏</span></div>`;
}
function drawTracks(){
 const n=total();
 layoutRuler();
 $('#film').innerHTML=p.shots.map(s=>`<div class="clip ${s.id===sid?'active':''}" data-sid="${s.id}" style="width:${s.frames/n*100}%" title="${esc(s.id+'  '+s.label)}">
 <div class="clipBody"><img src="${esc(poster(s.id).path)}" draggable="false"><span class="cut"><b>${esc(s.id)}<span class="clipName">　${esc(s.label)}</span></b><br><small><span class="clipName">${seconds(s.frames)} · </span>${s.frames} 帧</small></span></div></div>`).join('');
 $('#markers').innerHTML=p.beats.filter(f=>f<n).map((f,i)=>`<i class="beat ${i%4===0?'strong':''}" style="left:${f/n*100}%"></i>`).join('')+
 p.comments.map((x,i)=>which(x.shot)?`<i class="marker notePin" data-act="gotoNote" data-v="${i}" style="left:${(start(x.shot)+Math.min(x.f,which(x.shot).frames-1))/n*100}%" title="${esc(x.text)}"></i>`:'').join('')+
 p.shots.map(s=>{const a=start(s.id);return s.keys.map(k=>`<i class="marker camKey" data-act="jumpKey" data-v="${s.id}|${k.f}" style="left:${(a+k.f)/n*100}%" title="${s.id} · 相机第 ${k.f} 帧"></i>`).join('')}).join('');
 for(const [i,k] of [['#vl','sequence'],['#al','audio']]){
  const on=p.locks.includes(k);$(i).innerHTML=ic(on?'lock':'unlock');$(i).parentElement.classList.toggle('active',on)
 }
 drawWave();drawTime();
}
function drawWave(){
 const canvas=$('#waveform'),c=canvas.getContext('2d'),w=canvas.width=Math.min(15500,Math.round(canvas.clientWidth*devicePixelRatio)),h=canvas.height=Math.round(canvas.clientHeight*devicePixelRatio);
 if(!score?.wave?.length||!p.audio||w===0)return;
 const data=score.wave,dx=Math.max(1,Math.round(devicePixelRatio*2.8));
 const gradient=c.createLinearGradient(0,0,w,0);gradient.addColorStop(0,'#7998ed');gradient.addColorStop(1,'#9a92ed');c.fillStyle=gradient;
 for(let x=0;x<w;x+=dx){
  const a=Math.floor(x/w*data.length),b=Math.ceil((x+dx)/w*data.length);
  const line=Math.max(2,h*.86*Math.max(...data.slice(a,b))**.8);
  c.fillRect(x,(h-line)/2,Math.max(1,dx*.68),line);
 }
}
function applyWave(r,signature){
 audioSignature=signature;score=r;$('#bpm').textContent=r.bpm?fmt(r.bpm)+' BPM · ':'';drawWave();
}
async function refreshWave(force=false){
 const sign=audioSignature=stamp();score=null;$('#bpm').textContent='';
 try{
  const r=(!force&&p.audio==='builtin'&&total()/p.fps===12&&!p.audio_offset&&p.fps===24)?boot.score:await call('analyze');
  if(sign!==stamp())return;
  applyWave(r,sign);return r;
 }catch(e){fail(e)}
}

let playbackStart=0,playbackLength=0,previewFps=24,frameRequest=0,tracking=false;
let offsetA=0,offsetB=0;
function drawViewer(){
 cancelSpanLoop();
 A.pause();B.pause();
 const single=view==='shot'||view==='compare',compare=view==='compare',isBoard=view==='board',n=total();
 $('#viewTabs').innerHTML=tabs('view',{live:'实时 3D',movie:'全片',shot:'单镜',board:'分镜板',compare:'A/B 对比'},view);
 $('#viewTabs [data-v=live]').title='实时预览本镜的运镜、场景、光影与动作 · 空格播放';
 $('#mute').disabled=view==='live';
 $('#play').title=view==='live'?'播放 / 暂停本镜 · 空格':'播放 / 暂停 空格';
 $('[data-act=draft]').title=['live','shot','compare'].includes(view)?'动态预演当前镜头':'动态预演全部镜头';
 if(view==='live'){
  viewerChoices=[];playbackLength=0;
  $('#alternates').hidden=true;$('#alternates').innerHTML='';
  $('#stageB').hidden=true;$('#players').classList.remove('blend');
  $('#unshot').hidden=true;$('#still').hidden=true;
  A.hidden=true;bindMedia(A,'');bindMedia(B,'');
  livePreview.show();drawTime();sizeGuides();
  return;
 }
 livePreview.hide();
 $('#viewInfo').textContent=cur().id+'  ·  '+p.width+' × '+p.height+'  /  '+p.fps+' fps';
 const choices=outputChoices(),alt=$('#alternates'),label=$('#mediaLabel'),badge=$('#playerBadge');
 viewerChoices=choices;
 const full=r=>r.state==='done'&&r.proxy&&r.params.fps===p.fps&&clips(r)===p.shots.map(s=>s.id).join(',')&&
  r.shots.every(s=>!s.frames[0]&&s.frames[1]===which(s.id).frames&&s.frames[1]===(s.length??which(s.id).frames));
 const movie=reports.find(r=>r.job===selectedRender&&full(r))||reports.find(full);
 const template=boot.presets[preset()];
 const sample=(preset()==='product'||boot.movies.includes(preset()))&&p.shots.length===template.shots.length&&
  p.shots.every((s,i)=>s.id===template.shots[i].id&&templateShot(s.id));
 const movieName=preset()==='product'?'aura':preset();
 let source=single?choices[0]:movie?{path:url(movie.proxy),from:movie}:sample?{path:'media/'+movieName+'.webm'}:null;
 let badgeText='',sub='',other=null;
 offsetA=offsetB=0;
 alt.hidden=true;alt.innerHTML='';$('#stageB').hidden=true;$('#players').classList.remove('blend');
 if(compare){
   const ai=pinIndex(choices,'a',0);
   const wanted=pinIndex(choices,'b',ai===0?1:0);
   const bi=wanted===ai?(ai===0?1:0):wanted;
   source=choices[ai];
   if(choices.length>=2){
    pinChoice('a',source);pinChoice('b',choices[bi]);
    $('#stageB').hidden=false;alt.hidden=false;
    const options=Object.fromEntries(choices.map((o,i)=>[i,o.name]));
    alt.innerHTML='A'+select('compareA',options,ai)+'B'+select('compareB',options,bi)+
       action('blend',comparison.blend?'并排':'叠看','layers','compact')+
       (comparison.blend?input('opacity',comparison.opacity??50,'range','min="0" max="100"'):'')+btn('chooseTake','采用 B','','light compact');
    $('#players').classList.toggle('blend',!!comparison.blend);$('#players').style.setProperty('--opacity',(comparison.opacity??50)/100);
    other=choices[bi];
    const [a0,a1]=source.info?.frames||[0,96],[b0,b1]=other.info?.frames||[0,96];
    if(Math.max(a0,b0)>=Math.min(a1,b1,cur().frames)||(source.from?.params.fps||24)!==(other.from?.params.fps||24)){
     sub='两版需要相同帧率和重合的帧区间，请重新选片';other=null;
     $('#stageB').hidden=true;bindMedia(B,'');$('#players').classList.remove('blend');
     $('#alternates [data-act=chooseTake]').disabled=true;
    }else{
     bindMedia(B,other.path);
     badgeText='B  /  '+other.name;
    }
   }else sub='先为当前镜头渲染两个版本，再逐帧比较';
 }else if(single&&choices.length>1){
  const i=pinIndex(choices,'a',0);source=choices[i];pinChoice('a',source);
  alt.hidden=false;alt.innerHTML='选片'+select('compareA',Object.fromEntries(choices.map((o,i)=>[i,o.name])),i)+small('takes','管理版本');
 }
 if(!compare||choices.length<2)bindMedia(B,'');
 const still=$('#still'),unshot=$('#unshot');
 unshot.hidden=true;
 if(isBoard||!source){
  const positions=boardPositions(cur());
  const nearest=at=>positions.reduce((a,b)=>Math.abs(boardFrame(cur(),a)-at)<=Math.abs(boardFrame(cur(),b)-at)?a:b);
  const idx=nearest(local()),color=poster(sid,idx,'stills',false,local());
  let item=boardLayer==='stills'?color:poster(sid,idx,boardLayer,false,local(),false,color.report?.job);
  if(!item){
   item=color;boardLayer='stills';
   sub='本次拍摄没有该控制图，已显示彩色画面。可在导出中勾选分层通道';
  }
  still.hidden=!!item.missing;A.hidden=true;bindMedia(A,'');
  if(item.missing){
   still.removeAttribute('src');
   unshot.hidden=false;
   $('#unshotName').textContent=cur().label||sid;
   $('#unshotFrame').textContent='镜头内第 '+local()+' 帧  ·  '+p.fps+' fps';
  }else still.src=item.path;
  playbackLength=0;
  label.textContent=item.name;
  alt.hidden=false;
  const highlighted=item.report?nearest(item.handle.index):idx;
  const captured=item.report?.shots.find(s=>s.id===sid);
  const available=captured&&(boardLayer==='stills'?captured.stills:captured.passes.filter(x=>x[boardLayer]));
  const indices=available?.map(x=>x.frame??x.index).filter(f=>f<cur().frames);
  const exact=indices?.length&&(indices.length!==positions.length||positions.some((i,k)=>boardFrame(cur(),i)!==indices[k]));
  const triplet=exact?indices.map(f=>{
   const pic=poster(sid,idx,boardLayer,false,f,false,item.report.job);
   if(!pic)return '';
   return '<button data-act="stillFrame" data-v="'+item.report.job+'|'+f+'" class="'+(item.handle.index===f?'active':'')+'"><img src="'+esc(pic.path)+'" alt="">第 '+f+' 帧</button>';
  }).join(''):positions.map(i=>{
   const text=cur().frames===1?'单帧':['首帧','中帧','尾帧'][i];
   const pic=item.report&&poster(sid,i,boardLayer,true,null,false,item.report.job);
   const image=pic?'<img src="'+esc(pic.path)+'" alt="">':'';
   return '<button data-act="stillPos" data-v="'+i+'" class="'+(highlighted===i?'active':'')+'">'+image+text+'</button>';
  }).join('');
  alt.innerHTML='<div class="seg triplet">'+triplet+'</div>'+
    select('boardLayer',{stills:'彩色画面',depth:'深度',normal:'法线',mask:'遮罩',motion:'运动矢量'},boardLayer)+action('contact','总览','grid','compact');
  if(!isBoard)sub='还没有匹配当前时间线的预演，请先试拍或渲染';
  else if(item.report&&item.report.revision!==p.revision)sub='历史画面 v'+item.report.revision+' · 点「拍本镜」查看当前版本';
  else if(item.report&&item.handle.index!==local())sub='分镜参考在第 '+item.handle.index+' 帧，当前定位在第 '+local()+' 帧';
  else if(item.report?.mode==='boards')badgeText=(MOVES[cur().move]||'自定义')+' · 静帧';
  $('#play').disabled=true;
 }else{
  still.hidden=true;A.hidden=false;$('#play').disabled=false;
  const r=source.from;
  previewFps=r?.params.fps||24;
  const [a0,a1]=single?(source.info?.frames||[0,96]):[0,total()];
  const [b0,b1]=other?(other.info?.frames||[0,96]):[a0,a1];
  const first=Math.max(a0,b0),last=Math.min(a1,b1,single?cur().frames:total());
  playbackStart=single?start()+first:0;
  playbackLength=Math.max(1,last-first);
  offsetA=first-a0;offsetB=first-b0;
  if((source.partial||other?.partial)&&!sub)sub='分段预览 · 镜头内第 '+first+'–'+(last-1)+' 帧';
  const name=r?'渲染 v'+r.revision:'内置样片';
  label.textContent=single?(compare?'A  /  ':'')+sid+'  ·  '+name:name+'  ·  '+(r?r.params.w+' × '+r.params.h:preset()==='product'?'AURA':PRESETS[preset()]);
  if(!sub&&r&&r.revision!==p.revision)sub='正在预览 v'+r.revision+'，当前项目为 v'+p.revision;
  if(!sub&&!r&&livePreview.initial(p)==='live')sub='这是模板样片，点「实时 3D」看当前场景，或点「动态预演」查看新版本';
  bindMedia(A,source.path);
  seekFrame(frame);
 }
 $('#screenHint').hidden=!sub;$('#screenHint').textContent=sub;
 badge.textContent=badgeText;badge.hidden=!badgeText;
 $('#guides').style.setProperty('--aspect',p.width+'/'+p.height);
 drawTime();sizeGuides();
}
function sizeGuides(){
 const box=$('#stageA').getBoundingClientRect(),ratio=view==='live'?p.width/p.height:A.videoWidth&&!A.hidden?A.videoWidth/A.videoHeight:$('#still').naturalWidth/$('#still').naturalHeight||p?.width/p?.height||16/9;
 $('#guides').style.width=Math.min(box.width,box.height*ratio)+'px';$('#guides').style.height=Math.min(box.height,box.width/ratio)+'px';
}
function bindMedia(el,src){
 if((el.getAttribute('src')||'')===src)return;
 el.pause();
 if(src)el.src=src;else el.removeAttribute('src');
 el.load();
}
function drawTime(){
 $('#clock').textContent=tc(frame);
 $('#clock').title='全片 '+frame+' 帧  ·  '+sid+' 内 '+local()+' 帧';
 $('#needle').style.left=frame/total()*100+'%';
 updateSpan();followFrame();
 $('#viewInfo').textContent=view==='live'?sid+'  ·  '+(MOVES[cur().move]||'自定义'):sid+'  ·  '+pad(local(),3)+' / '+pad(cur().frames-1,3)+' 帧';
 if(view==='live')livePreview.sync();
}
function seekFrame(f){
 frame=clamp(Math.round(f),0,total()-1);
 if(!A.hidden){
  if(view==='shot'||view==='compare')frame=clamp(frame,playbackStart,Math.min(total(),playbackStart+playbackLength)-1);
  const pos=Math.max(0,(frame-playbackStart)/previewFps);
  for(const el of [A,B]){
   if(el===B&&$('#stageB').hidden)continue;
   if(el.readyState>=1)el.currentTime=Math.min(pos+(el===A?offsetA:offsetB)/previewFps+.0008,Math.max(0,el.duration-.005));
  }
 }
 drawTime();
}
function scrub(f){
 livePreview.pause();
 if(rangeLoop&&(f<rangeLoop.first||f>=rangeLoop.end))cancelSpanLoop();
 A.pause();B.pause();f=clamp(Math.round(f),0,total()-1);
 const s=where(f),diff=sid!==s.id;
 setShot(s.id,{position:f-start(s.id),scroll:diff});
}
function syncPlayhead(onPause=false){
 if(A.hidden||!previewFps||!playbackLength)return;
 const part=Math.max(0,Math.floor(A.currentTime*previewFps+.005)-offsetA);
 if((part>=playbackLength||rangeLoop&&part+playbackStart>=rangeLoop.end)&&!onPause){stopOrRepeat();return}
 const f=clamp(playbackStart+Math.min(part,playbackLength-1),0,total()-1);
 if(f!==frame){
  frame=f;
  if(view==='movie'&&where().id!==sid){const s=where();setShot(s.id,{position:f-start(s.id),seek:false,scroll:true})}
  drawTime();
 }
 const target=A.currentTime+(offsetB-offsetA)/previewFps;
 if(!$('#stageB').hidden&&!B.ended&&Math.abs(target-B.currentTime)>.055)B.currentTime=Math.max(0,target);
}
function playTick(){
 if(A.paused||A.hidden)return;
 syncPlayhead();
 if(!A.paused)frameRequest=requestAnimationFrame(playTick);
}
function pauseAtFrame(){
 livePreview.pause();
 if(A.hidden||A.paused)return;
 A.pause();B.pause();syncPlayhead(true);seekFrame(frame);
}
function stopOrRepeat(){
 A.pause();B.pause();
 if(rangeLoop){restartRange();return}
 if(loop){scrub(playbackStart);playToggle().catch(fail)}
 else scrub(Math.min(playbackStart+playbackLength-1,playbackStart+Math.round(A.duration*previewFps)-offsetA-1));
}
async function playToggle(){
 if(view==='live'){livePreview.toggle();return}
 if(A.hidden){actions.contact();return}
 if(!A.paused){pauseAtFrame();return}
 if(rangeLoop){
  if(frame>=rangeLoop.end-1||frame<rangeLoop.first)seekFrame(rangeLoop.first);
 }else if(A.ended||frame>=playbackStart+playbackLength-1)scrub(playbackStart);
 try{await A.play();if(!$('#stageB').hidden)await B.play()}
 catch(e){if(e.name!=='AbortError')throw Error('无法播放预览，请重新预演或在成果目录中查看 MP4')}
}
function bindPlayer(){
 A.onplay=()=>{if(view==='live')return;$('#play').innerHTML=ic('pause');cancelAnimationFrame(frameRequest);playTick()};
 // Qt may throttle animation callbacks when video is composited in another
 // surface. Media time keeps tracking the clip even in a background window.
 A.ontimeupdate=()=>{if(p&&!A.paused)syncPlayhead()};
 A.onpause=()=>{if(view!=='live')$('#play').innerHTML=ic('play');cancelAnimationFrame(frameRequest);B.pause()};
 A.onended=()=>{if(view!=='live')stopOrRepeat()};
 for(const el of [A,B]){
  el.onloadedmetadata=()=>{sizeGuides();if(p)seekFrame(frame)};
  el.onerror=()=>{if(el.hasAttribute('src')){ $('#screenHint').hidden=false;$('#screenHint').textContent='预览不可用，请在「成果库 → 详情」重建预览'}};
 }
 $('#still').onload=sizeGuides;
 $('#screen').addEventListener('click',e=>{if(!e.target.closest('[data-act]'))playToggle().catch(fail)});
 const track=$('#tracks');
 track.addEventListener('wheel',e=>{
  if(!e.ctrlKey||!e.deltaY||!p)return;
  e.preventDefault();zoomTimeline(e.deltaY<0?1:-1,e.clientX);
 },{passive:false});
 let lastWidth=-1;
 new ResizeObserver(([e])=>{
  if(lastWidth===e.contentRect.width)return;
  lastWidth=e.contentRect.width;requestAnimationFrame(()=>{if(p){layoutRuler();followFrame()}});
 }).observe($('#trackWrap'));
 function drag(e){const rect=track.getBoundingClientRect();scrub((e.clientX-rect.x)*total()/rect.width)}
 track.onpointerdown=e=>{if(e.button===0&&!e.target.closest('[data-act]')){tracking=true;track.setPointerCapture(e.pointerId);drag(e)}};
 track.onpointermove=e=>{if(tracking)drag(e)};
 track.onlostpointercapture=()=>tracking=false;
 track.onpointerup=()=>tracking=false;
 new ResizeObserver(()=>{if(p){drawWave();sizeGuides()}}).observe($('#wave'));
 new ResizeObserver(sizeGuides).observe($('#screen'));
}

const stageLabel={ratio:'调整画幅',shot:'读取镜头',prepare:'校验缓存',waiting:'等待设备',building:'搭建场景',engine:'选择渲染器',warnings:'检查构图',saved:'保存场景',frame:'渲染',control:'分层输出',ready:'画面就绪',encode:'编码镜头',compose:'混音合成',review:'解码检查',complete:'整理文件'};
const localJobs=()=>Object.values(jobs).filter(j=>['running','queued'].includes(j.state)).concat([...pendingJobs.values()]);
function activeJob(){
 const list=localJobs();
 return list.find(j=>!j.stopping&&j.state==='running')||list.find(j=>!j.stopping)||list[0]
}
let workspaceGeneration=0;
const pendingJobs=new Map(),earlyEvents=new Map();
const previewPosition=()=>JSON.stringify([workspaceGeneration,p.id,sid,view,frame,selectedRender,pins[sid]]);
function stopJob(id){
 const j=jobs[id]||pendingJobs.get(id);
 if(!j||!['running','queued'].includes(j.state))return toast('任务已结束');
 if(j.stopping)return;
 if(j.project!==p.id)return confirmAction('停止其他工程的任务','将停止「'+(j.name||j.project)+'」的'+(MODES[j.options.mode]||'续渲')+'，已算出的画面会保留。',()=>{closeModal();return actions.cancelJob(id)},'停止任务');
 return actions.cancelJob(id);
}
async function cancelLocal(id){
 const intent=pendingJobs.get(id),j=intent||jobs[id];
 if(j?.stopping)return;
 if(j){j.stopping=true;updateStatus()}
 try{
  if(!intent||intent.sent)await rpc('cancel',intent?{rid:id}:{job:id});
  toast(intent&&!intent.sent?'已取消待提交任务':'已请求停止');
 }catch(e){
  if(j){j.stopping=false;updateStatus()}
  throw e;
 }
}
function updateStatus(){
 const job=activeJob(),count=localJobs().length;
 $('#jobCount').textContent=count||'';$('#stop').hidden=!job;$('#progress').hidden=!job;
 if(!job){
  $('#status').textContent=missing.length?'有 '+missing.length+' 项素材待定位':(cfg.values.cloud_enabled?'本地渲染 · 允许手动联网':'本地模式')+'  ·  '+(cfg.values.engine==='eevee'?'EEVEE':'Cycles')+'  /  '+(cfg.values.device||'AUTO')+'   ·   v'+p.revision;
  return;
 }
 const e=job.event||{},part=job.part||{},label=MODES[job.options.mode]||'续渲';
 const phase=pendingJobs.has(job.id)?(job.sent?'正在提交':'等待保存'):stageLabel[e.stage]||'排队中';
 $('#status').textContent=[job.project===p.id?'':'其他工程「'+(job.name||job.project)+'」',label,job.ratio||'',e.shot||part.shot||'',part.number?part.number+'/'+part.count:'',job.stopping?'正在停止':phase,e.device||'',e.cached?'复用 '+e.cached+' 帧':''].filter(Boolean).join('  ·  ');
 $('#stop').title='停止「'+(job.name||job.project)+'」的'+label;
 $('#stop').disabled=!!job.stopping;
 $('#progress').textContent=e.total?e.done+' / '+e.total+'  ·  '+Math.round(100*e.done/e.total)+'%':'查看进度';
 $('#progress').style.setProperty('--done',(e.total?100*e.done/e.total:0)+'%');
 if(currentModal==='jobs'&&$('#jobLive'))$('#jobLive').textContent=$('#status').textContent+'  '+$('#progress').textContent;
}
async function render(options){
 const owner=workspaceGeneration,source=modalEpoch,shot=sid,mode=view,at=frame;
 commitInput();
 const barrier=saveChain,request=JSON.stringify([owner,options]);
 if([...pendingJobs.values()].some(x=>x.request===request&&x.barrier===barrier&&!x.stopping)){
  toast('同一任务已在队列中');return;
 }
 const id=uid(),intent={id,options,request,barrier,project:p.id,name:p.name,state:'queued'};
 pendingJobs.set(id,intent);updateStatus();
 try{
  await barrier;
  if(intent.stopping)return;
  if(owner!==workspaceGeneration)throw Error('已经切换工程，请重新选择任务');
  if(saveFault){
   if(!dialog.open&&source===modalEpoch)return actions.saveIssue();
   throw Error('修改未保存，未加入队列。请先点击顶部「未保存」检查最近一次修改');
  }
  // The just-committed edit may have shortened the requested shot. Preserve
  // the captured target even if the user has since selected another shot.
  if(options.mode==='frame'){
   const target=which(options.ids[0]);
   if(!target)throw Error('原镜头已移除，请重新选择');
   options.frame=clamp(options.frame,0,target.frames-1);
  }
  const signature=JSON.stringify([ref(),options]);
  if(localJobs().some(x=>x.signature===signature&&!x.stopping)){toast('同一任务已在队列中');return}
  const origin=sid===shot&&view===mode&&frame===at&&source===modalEpoch?previewPosition():null;
  intent.signature=signature;intent.sent=true;updateStatus();
  const j=await rpc('render',{...ref(),...options},id);
  pendingJobs.delete(id);
  jobs[j.id]={...j,signature,origin,stopping:intent.stopping};
  if(!intent.stopping&&owner===workspaceGeneration&&source===modalEpoch&&dialog.open)closeModal();
  updateStatus();
  if(!intent.stopping)toast('已加入队列 · '+MODES[j.options.mode]+'  v'+j.revision);
  if(earlyEvents.has(j.id)){const ev=earlyEvents.get(j.id);earlyEvents.delete(j.id);jobEvent(ev)}
 }catch(e){
  if(!intent.stopping||e.message!=='任务已取消')throw e;
 }finally{
  pendingJobs.delete(id);
  if(!pendingJobs.size)earlyEvents.clear();
  updateStatus();
  if(currentModal==='jobs')actions.jobs().catch(fail);
 }
}
function jobEvent(raw){
 const ev=JSON.parse(raw),j=jobs[ev.job];
 if(!j){if(ev.job&&pendingJobs.size)earlyEvents.set(ev.job,raw);return}
 if(ev.project!==j.project)return;
 if(ev.event){
  if(ev.event.stage==='ratio'){j.part=null;j.ratio=ev.event.num_ratios>1?ev.event.ratio+' '+ev.event.index+'/'+ev.event.num_ratios:''}
  j.state='running';j.event=ev.event;if(ev.event.stage==='shot')j.part=ev.event;updateStatus();return
 }
 j.state=ev.cancelled?'cancelled':ev.error?'failed':'done';updateStatus();
 if(ev.error){toast(ev.error,!ev.cancelled)}
 else{
  const r=ev.report;
  const stats=r.batch||r;
  const summary=stats.count>1?stats.count+' 个画幅 · '+(stats.retained?'沿用 '+stats.retained+' 个 · ':''):'';
  toast((p.id===j.project?'':'「'+(j.name||j.project)+'」')+MODES[r.mode]+'完成 · '+summary+'新渲 '+stats.rendered+' 帧，复用 '+stats.reused+' 帧');
  if(p.id===ev.project){
   const generation=workspaceGeneration;
   readReports().then(loaded=>{
    if(!loaded||p.id!==ev.project||workspaceGeneration!==generation)return;
    if(j.stopping||dialog.open||p.revision!==r.revision||typingField||saving||busyId||tracking||!A.paused||livePreview.playing()||view==='compare'||previewPosition()!==j.origin)return;
    if(!reports.some(x=>x.job===r.job))return;
    selectedRender=r.job;
    if(r.mode!=='scene'){
     if(r.mode==='boards'){
      if(!r.shots.some(s=>s.id===sid))sid=r.shots[0].id;
      frame=start()+Math.floor(cur().frames/2);
     }else if(r.shots.length===1){sid=r.shots[0].id;frame=start()+r.shots[0].frames[0];if(r.mode==='frame')frame=start()+r.shots[0].stills[0].frame}
     else {sid=p.shots[0].id;frame=0}
     view=r.mode==='movie'?(r.shots.length>1?'movie':'shot'):'board';boardLayer='stills';
     if(view==='shot')pins[sid]={a:'job:'+r.job};
    }
    drawAll();
   }).catch(fail);
  }
 }
 if(currentModal==='jobs')actions.jobs().catch(fail);
}
function reorder(id,target){
 if(id===target)return;
 return edit(q=>{
  const from=q.shots.findIndex(x=>x.id===id),at=q.shots.findIndex(x=>x.id===target);
  if(from<0||at<0)throw Error('镜头已移除，请重新拖动');
  q.shots.splice(at,0,q.shots.splice(from,1)[0]);
 });
}
function bind(){
 $$('[data-icon]').forEach(el=>el.outerHTML=ic(el.dataset.icon));
 bindPlayer();
 document.addEventListener('pointerdown',e=>{
  if(!e.isPrimary||e.button!==0)return;
  const node=e.target.closest('[data-act],summary,label.check,.liveKnob');
  if(node?.closest('#left,#right,#viewTabs,#alternates,#markers')){
   pressedControl={node,pointer:e.pointerId};
  }
 },true);
 document.addEventListener('pointerup',releaseControl,true);
 document.addEventListener('click',releaseControl,true);
 document.addEventListener('pointercancel',releaseControl,true);
 document.addEventListener('dragend',releaseControl,true);
 window.addEventListener('blur',releaseControl);
 document.addEventListener('click',e=>{
  const b=e.target.closest('[data-act]');
  if(!b||b.disabled)return;
  const name=b.dataset.act,fn=actions[name];
  if(!fn)return fail(Error('找不到操作 '+name));
  if(name==='markFile'&&e.target.closest('label')){
   if(e.target.type==='checkbox')syncReviewFile(b,e.target);
   return;
  }
  if(['comment','gotoNote','beat','frame','boards','boardsAll','prev','next','export','options','takes','director','cloud','visualKey','jumpKey','match','range','jump','choose','motion'].includes(name))pauseAtFrame();
  Promise.resolve().then(()=>fn(b.dataset.v||'',b)).catch(fail);
 });
 document.addEventListener('change',e=>{
  const el=e.target;
  if(el.dataset.field){
   try{submitField(el)?.catch(fail)}catch(err){fail(err)}
   return
  }
  Promise.resolve().then(()=>{
   if(changeActions[el.id])return changeActions[el.id](el.value,el);
   if(el.dataset.change&&changeActions[el.dataset.change])return changeActions[el.dataset.change](el.value,el);
  }).catch(fail);
 });
 document.addEventListener('focusin',e=>{
  if(e.target.matches('#inspector [data-field],.liveKnob'))pauseAtFrame();
 });
 document.addEventListener('focusout',e=>{
  if(e.target.matches('#inspector [data-field]')){
   if(e.target===typingField)submitField(e.target)?.catch(fail);
   requestAnimationFrame(()=>{if(refreshInspectorLater&&!document.activeElement.closest('#inspector')&&!dialog.open)drawInspector()});
  }
 });
 document.addEventListener('input',e=>{
  if(e.target.matches('#inspector [data-field]')){
   if(typingField!==e.target){typingField=e.target;saved();markPending()}
   livePreview.input(e.target);
  }
  if(e.target.matches('#brief,#directorModel')&&$('#allowChat'))$('#allowChat').checked=false;
  if(e.target.matches('#cloudPrompt,#parameters input,#parameters select')&&$('#allowUpload'))$('#allowUpload').checked=false;
  if(e.target.matches('#cloudPrompt,#parameters input,#parameters select,#allowUpload'))syncEstimate();
  if(e.target.matches('#cap,#floating')&&$('#paid'))$('#paid').checked=false;
  if(e.target.matches('#cap,#floating,#paid'))syncPaid();
  if(e.target.id==='opacity'){
   comparison.opacity=Number(e.target.value);
   $('#players').style.setProperty('--opacity',comparison.opacity/100)
  }
 });
 document.addEventListener('dragstart',e=>{
  let b=e.target.closest('.shot');if(!b)return;
  dragID=b.dataset.sid;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',dragID);
 });
 document.addEventListener('dragover',e=>{const b=e.target.closest('.shot');if(dragID&&b){e.preventDefault();b.classList.add('dragOver')}});
 document.addEventListener('dragleave',e=>e.target.closest('.shot')?.classList.remove('dragOver'));
 document.addEventListener('dragend',()=>{dragID=null;$$('.dragOver').forEach(el=>el.classList.remove('dragOver'))});
 document.addEventListener('drop',e=>{const b=e.target.closest('.shot');if(dragID&&b){e.preventDefault();Promise.resolve(reorder(dragID,b.dataset.sid)).catch(fail)}});
 dialog.addEventListener('cancel',e=>{e.preventDefault();if(!busyId)actions.close()});
 document.addEventListener('keydown',e=>{
  if(!p||dialog.open||busyId||e.isComposing)return;
  if(e.ctrlKey&&e.key.toLowerCase()==='s'&&e.target.matches?.('[data-field],.liveKnob')){
   e.preventDefault();actions.saveNow().catch(fail);return;
  }
  const key=e.key.toLowerCase();
  if(e.target.matches?.('input,select,textarea,[contenteditable]')){
   // Range controls keep native arrows, Home and End. Transport and marker
   // keys must still work after scrubbing or adjusting the scene.
   if(!e.target.matches('.liveKnob,#liveCursor')||
      !e.ctrlKey&&![' ','i','o','escape'].includes(key))return;
  }
  if(handleTimelineKeys(e,key))return;
  const name=(e.ctrlKey?{z:e.shiftKey?'redo':'undo',y:'redo',s:'saveNow',n:'new'}:{' ':'play',arrowleft:'prev',arrowright:'next',m:'comment',b:'beat',k:'visualKey',f:'expand',g:'guide',escape:focus?'expand':null})[key];
  if(name){e.preventDefault();if(['comment','beat','prev','next'].includes(name))pauseAtFrame();Promise.resolve(actions[name]()).catch(fail)}
 })
}
Object.assign(actions,{
 close:()=>currentModal==='settings'?returnSettings():closeModal(),confirm:()=>{closeModal();return modalContext.confirm()},choose:chooseShot,
 left:id=>{leftTab=id;drawLeft()},view:id=>{livePreview.manual();view=id;drawViewer()},
 liveAt:i=>scrub(start()+boardFrame(cur(),Number(i))),
 play:playToggle,prev:()=>scrub(frame-1),next:()=>scrub(frame+1),
 mute:()=>{A.muted=!A.muted;$('#mute').innerHTML=ic(A.muted?'mute':'sound')},
 loop:()=>{if(rangeLoop){cancelSpanLoop();return}loop=!loop;$('[data-act=loop]').classList.toggle('active',loop)},
 guide:()=>{$('#guides').hidden=!$('#guides').hidden;$('[data-act=guide]').classList.toggle('active',!$('#guides').hidden)},
 expand:()=>{focus=!focus;document.body.classList.toggle('focus',focus);sizeGuides()},
 stillPos:i=>{frame=start()+boardFrame(cur(),i);drawViewer()},
 stillFrame:v=>{
  const [job,at]=v.split('|');
  selectedRender=job;scrub(start()+Number(at));
 },
 blend:()=>{comparison.blend=!comparison.blend;drawViewer()},
 undo:()=>travel(),redo:()=>travel(true),saveNow:async()=>{commitInput();await saveChain;if(saveFault)return actions.saveIssue();toast('自动保存 · 修订 v'+p.revision)},
 saveIssue:async()=>{
  commitInput();await saveChain;
  if(!saveFault)return;
  const f=saveFault;
  modal('修改未保存','help',flex(notice(f.message)+muted(f.draft?'本机草稿保留了 '+(f.count||1)+' 次修改。可以重试或另存为独立副本，原工程保持最新修订。':'本次输入未生效，当前显示的是上一次成功保存的内容。')),
    (f.draft?btn('close','返回')+btn('discardDraft','放弃修改并刷新')+btn('retryDraft','重试')+btn('forkDraft','另存为副本','copy','primary'):btn('fixField','返回修改')+btn('dismissFault','保留原值','check','primary')),530)
 },
 fixField:()=>{
  const slot=saveFault?.slot;closeModal();
  const input=$$('#inspector [data-field]:enabled').find(el=>fieldSlot(el)===slot);
  if(input){input.focus();input.select?.()}
 },
 dismissFault:()=>{if(!saveFault?.draft){clearRejected();saved();closeModal()}},
 discardDraft:()=>confirmAction('放弃这次未保存的修改','将从本机重新载入已保存的修订。',async()=>{
   const r=await call('open');saveFault=null;rpc('dirty',{value:false});activate(r)
 },'放弃并刷新'),
 retryDraft:async()=>{
  if(!saveFault?.draft)return;
  const result=await task('save','重试保存…',{data:saveFault.draft},false);
  saveFault=null;rpc('dirty',{value:false});accept(result);closeModal();
 },
 forkDraft:async()=>{
  if(!saveFault?.draft)return;
  const id=sid,at=local();
  const result=await task('forkDraft','保留为工程副本…',{data:saveFault.draft},false);
  saveFault=null;rpc('dirty',{value:false});activate(result);setShot(id,{position:at,scroll:true});toast('修改已保存到副本，原工程没有覆盖')
 },
 draft:()=>render({mode:'movie',quality:'draft',ids:['live','shot','compare'].includes(view)?[sid]:null}),
 frame:()=>render({mode:'frame',quality:'preview',ids:[sid],frame:local()}),
 boards:()=>render({mode:'boards',quality:'draft',ids:[sid]}),
 boardsAll:()=>render({mode:'boards',quality:'draft'}),
 stop:()=>{const j=activeJob();if(j)return stopJob(j.id)},
 terminate:async()=>{
  commitInput();
  const count=localJobs().length;
  if(!count&&saveFault?.draft)return actions.saveIssue();
  const note=count?'本窗口共有 '+count+' 个执行中或排队的渲染任务。终止后保留已完成的帧，可在任务面板续渲。':'当前没有执行中或排队的本地渲染任务。';
  modal('终止与退出','stop',flex('<p>'+esc(note)+'</p>'+muted('退出只关闭本工作台。已经提交的云端任务可能继续运行并计费。')),
   btn('close','返回编辑')+(count?btn('stopQueue','终止全部任务','stop','danger'):'')+btn('leaveStudio','退出工作台','','primary'),510,'terminate');
 },
 stopQueue:async()=>{
  const targets=localJobs().filter(j=>!j.stopping),source=modalEpoch;
  for(const j of targets)j.stopping=true;
  updateStatus();
  try{await rpc('stopAll')}catch(e){
   for(const j of targets)j.stopping=false;
   updateStatus();throw e
  }
  if(source===modalEpoch&&currentModal==='terminate')closeModal();
  updateStatus();toast('已请求终止本窗口的渲染队列');
 },
 leaveStudio:async()=>{
  const source=modalEpoch;
  await saveChain;
  if(currentModal!=='terminate'||source!==modalEpoch)return;
  if(saveFault?.draft)return actions.saveIssue();
  closeModal();await rpc('exitStudio');
 },
 interrupt:()=>rpc('cancel',{rid:busyId}),
 folder:id=>call('folder',id?.startsWith('@')?{area:id.slice(1)}:{job:id}),
 clipboard:id=>rpc('clipboard',{text:$('#'+id).value??$('#'+id).textContent}).then(()=>toast('已复制')),
});
Object.assign(changeActions,{
 boardLayer:v=>{boardLayer=v;drawViewer()},
 compareA:v=>changePreview('a',v),
 compareB:v=>changePreview('b',v)
});
function init(){
 bind();
 new QWebChannel(qt.webChannelTransport,async channel=>{
  desk=channel.objects.desk;
  desk.response.connect(raw=>{
   const msg=JSON.parse(raw),req=pending.get(msg.id);
   if(!req)return;pending.delete(msg.id);msg.error?req.reject(Object.assign(Error(msg.error),{retryable:msg.retryable})):req.resolve(msg.result);
  });
  desk.event.connect(jobEvent);desk.dropped.connect(raw=>dropFiles(JSON.parse(raw)).catch(fail));
  try{
   boot=await rpc('boot');
   document.body.classList.toggle('softwareUI',boot.softwareUI===true);
   cfg=boot.config;activate(boot);$('#splash').remove();document.body.dataset.ready='yes';
   if(boot.updates?.auto&&boot.updates.portable&&!boot.updates.pending)setTimeout(()=>studioUpdate('auto'),5000);
   if(cfg.warning)toast(cfg.warning,true);
   if(boot.recoverable?.length)toast('发现 '+boot.recoverable.length+' 个无法直接打开的项目，请到左上角项目列表恢复历史副本。',true);
  }catch(e){document.body.dataset.failed='yes';if($('#splashText'))$('#splashText').textContent=e.message;console.error(e.stack)}
 });
}
window.addEventListener('DOMContentLoaded',init);
