'use strict';

const CONFIG_NAMES={models:'模型目录',assets:'素材目录',cache:'渲染缓存',exports:'成果目录',blender:'Blender',ffmpeg:'FFmpeg',ffprobe:'ffprobe',llama:'llama-completion',font:'字幕字体'};
const TOOL_KEYS=['blender','ffmpeg','ffprobe','llama','font'];
const CONFIG_TABS={models:'模型与素材',render:'渲染与路径',network:'贞贞与兼容接口',agents:'Agent',updates:'更新与链接'};
let updateBusy=false,updateError='';
function updatePanel(){
 const u=boot.updates;
 const open=name=>btn('openResource',name,'','light compact',name);
 const status=updateBusy?'正在连接 GitHub 并校验版本…':updateError||u.message||'尚未检查更新';
 const controls=u.pending?btn('studioUpdate','取消待安装更新','','light','cancel'):
  btn('studioUpdate','检查更新','history','light','check')+(u.available?btn('studioUpdate','下载 v'+u.available,'','primary','download'):'');
 return row('<h3 class="grow">Nano-Code2video Studio　v'+esc(u.version)+'</h3>'+open('GitHub Releases'))+
  (u.portable?flex(row('<b class="grow">自动更新</b>'+btn('studioUpdate',u.auto?'已开启 · 关闭':'已关闭 · 开启','',u.auto?'pink':'light',u.auto?'disable':'enable'))+
   muted('开启后每天首次启动时从 GitHub 检查并下载新版，核验 SHA-256，下次启动时安装。只替换 app 目录，保留项目、运行环境和模型。此处设置即时生效。')+
   row('<span class="grow" role="status">'+esc(u.pending?'v'+u.pending+' 已就绪，重启工作台安装':status)+'</span>'+(updateBusy?'':controls),'wrap')):muted('源码版请通过 Git 更新，自动更新适用于 Windows 发行包。'))+
  '<hr><h3>T8star 社媒与资源</h3><div class="socialLinks">'+u.links.map(open).join('')+'</div>'+muted('点击链接将使用系统默认浏览器打开。');
}
async function studioUpdate(command){
 if(updateBusy||command==='auto'&&!boot.updates.auto)return;
 const refresh=()=>{const panel=$('#updatePanel');if(panel)panel.innerHTML=updatePanel()};
 updateBusy=true;updateError='';refresh();
 try{
  boot.updates=await rpc('studioUpdate',{command});
  if(boot.updates.pending)toast(boot.updates.message);
  else if(command==='enable')toast('自动更新已开启，下次启动时检查');
 }catch(e){updateError='更新失败 · '+e.message;if(command!=='auto')fail(e)}
 finally{updateBusy=false;refresh()}
}
let configDraft={},configPage='models',credentials={},indexedModels=[],missingModelRoots=[],settingsReturn='';
function syncDraft(){
 const update={updates:[],render:['device','engine'],network:['llm_model','llm_url','cloud_budget','cloud_total','cloud_enabled'],agents:['agent_max_frames'],models:['local_gguf']};
 for(const key of update[configPage]){
  const el=$('#cfg_'+key);if(!el)continue;
  if(el.type==='number'&&(el.value===''||!el.checkValidity())){el.focus();throw Error('请填写有效的'+({cloud_budget:'单次上限',cloud_total:'累计上限',agent_max_frames:'帧数上限'}[key]))}
  configDraft[key]=el.type==='checkbox'?el.checked:el.type==='number'?el.valueAsNumber:el.value;
 }
 for(const alias of ['zzai','compatible']){
  if($('#newKey_'+alias)?.value)credentials[alias]=$('#newKey_'+alias).value.trim();
 }
}
function folderSection(kind){
 const paths=configDraft[kind]||[];
 return `<section class="flexcol">${row('<b class="grow">'+CONFIG_NAMES[kind]+'</b>'+btn('addRoot','添加目录','plus','pink compact',kind))}
 ${paths.map((path,i)=>row(`<span class="grow mono selectable">${esc(path)}</span>`+
 (kind==='models'&&missingModelRoots.includes(path)?tag('目录离线','rose'):'')+
 (i?square('pathUp','up','提高优先级',kind+'|'+i):'')+square('removeRoot','x','移除索引，不会删除文件',kind+'|'+i),'item')).join('')}
 ${muted('默认还会搜索 '+cfg.roots[kind].filter(x=>!cfg.values[kind]?.includes(x)).join('、'))}</section>`;
}
function pathSetting(key){
 const current=configDraft[key],fallback=key==='font'?'跟随系统字体':(cfg.values[key]&&!current?'恢复默认查找':cfg.tools[key]||cfg.paths[key]||'未检测到');
 return row(`<div class="grow"><b>${CONFIG_NAMES[key]}</b><div class="mono muted selectable">${esc(current||fallback)}</div></div>`+(current?small('resetDir','重置',key):'')+btn('pickPath','浏览','folder','light compact',key),'item');
}
function modelSelect(){
 let options=[['','自动 · 优先 Qwen3-1.7B']];
 const v=configDraft.local_gguf;
 for(const x of indexedModels.filter(x=>x.compatible))options.push([x.path,x.path+' · '+fmtSize(x.size)]);
 if(v&&!options.some(o=>o[0]===v))options.push([v,'待重连 · '+v]);
 return `<select id="cfg_local_gguf">${listOpt(options,v)}</select>`;
}
function keySetup(alias,title){
 const state=Object.hasOwn(credentials,alias)?credentials[alias]?'待保存':'待清除':cfg.keys[alias]?'已配置':'未设置';
 return field(title+' · '+state,row(input('newKey_'+alias,'','password','placeholder="输入新密钥，留空保持原设置" autocomplete="new-password"')+small('clearKey','清除',alias)));
}
function settingsPage(which){
 configPage=which;
 const d=configDraft;
 let body='';
 if(which==='models'){
  const active=d.local_gguf,found=indexedModels.find(x=>x.compatible&&x.path===active);
  const auto=indexedModels.filter(x=>x.compatible),first=auto.find(x=>x.name.toLowerCase().includes('qwen3-1.7b'))||auto[0];
  body=row('<b class="grow">Qwen 仅供智能编导使用，拍分镜与导出无需模型</b>'+small('openResource','下载 GGUF ↗','模型下载'))+
   field('本地编导模型',modelSelect())+
   (active&&!found?notice('未找到所选模型。可添加新目录后按文件指纹重连，或重新选择文件。'):
    muted(active?'选定文件后，保存时记录内容指纹供迁移使用。':'自动选择 · '+(first?.path||'尚未发现可选 GGUF')))+
   row(btn('pickModel','选择 GGUF 文件','folder','pink compact')+(cfg.model_link?btn('findModel','按指纹重连','history','light compact'):'')+
    '<span class="grow"></span>'+btn('scanModels','刷新索引','history','light compact'),'wrap')+
   folderSection('models')+muted('按目录顺序只读预览。点击保存后才会更改模型配置，不复制权重。')+
   detail('已发现 '+indexedModels.length+' 个文件 · 查看支持状态',indexedModels.slice(0,250).map(x=>row(`<div class="grow"><b>${esc(x.name)}</b>${muted(x.path)}</div>`+tag(x.status,x.compatible?'ok':''),'item')).join('')||empty('未发现模型'))+
   muted('内置推理使用 Qwen3 聊天模板。发现 GGUF 仅代表通过文件头检查，视觉投影、扩散模型等不能用作文本编导。')+'<hr>'+folderSection('assets');
 }else if(which==='render'){
  body=group([field('默认引擎',select('cfg_engine',ENGINES,d.engine||'cycles')),field('默认设备',select('cfg_device',DEVICES,d.device||'AUTO'))])+
  muted('默认优先使用包内工具。自选程序将在本机运行，请只选择可信的可执行文件。更换目录后，旧缓存和成果仍留在原处。')+
  ['cache','exports',...TOOL_KEYS].map(pathSetting).join('')+
  row(muted('本机资料库 · '+cfg.home)+small('folder','打开','@home'));
 }else if(which==='network'){
  body=check('cfg_cloud_enabled','允许手动调用网络接口（含本机兼容服务）',d.cloud_enabled===true)+
   muted('未开启时可手动编辑、用 GGUF 和本地 Agent。联网后仍需逐次确认发送内容和付费请求。')+
   '<b>贞贞 · api.seedance.nz</b>'+keySetup('zzai','贞贞 API Key')+
   group([field('媒体单次预估上限 / 元',input('cfg_cloud_budget',d.cloud_budget??5,'number','step="any" min="0" max="100000"')),
    field('本资料库累计预估上限 / 元',input('cfg_cloud_total',d.cloud_total??0,'number','step="any" min="0" max="100000"'))])+
   muted('填 0 关闭对应限制。累计统计本资料库所有项目的媒体结算与待结算预留，和其他安装、平台余额分开计算。')+
   notice('上限只约束媒体任务的估价，最终以平台结算为准。编导与审片按 Token 单独计费。')+
   '<b>兼容对话服务</b>'+field('OpenAI 兼容地址 · 含 /v1',input('cfg_llm_url',d.llm_url||'http://127.0.0.1:11434/v1'))+
   keySetup('compatible','独立凭据 · 本机服务可留空')+
   field('默认对话模型 ID · 可在编导页覆盖',input('cfg_llm_model',d.llm_model||''))+
   muted('凭据使用当前 Windows 用户的 DPAPI 加密，两个接口各用独立的密钥。清除本地保存后仍可从环境变量读取。');
 }else if(which==='updates'){
  body='<div class="stack" id="updatePanel">'+updatePanel()+'</div>';
 }else{
  body=field('Agent 单次任务帧数上限',input('cfg_agent_max_frames',d.agent_max_frames??720,'number','min="1" max="100000"'))+
   muted('Agent 通过命令行或 MCP stdio 调用当前安装包。读写权限在启动参数中指定，不启用付费生成工具。')+
   btn('agent','生成本地调用配置','terminal','pink')+btn('cloud','打开云端任务','cloud')+btn('history','项目修订记录','history');
 }
 modal('设置','settings',flex(seg('cfgPage',CONFIG_TABS,which)+body),
  btn('cancelSettings',settingsReturn?'返回创作':'取消')+btn('saveSettings','保存并刷新','save','primary'),705,'settings');
}
async function openSettings(page='models'){
 const active=beginPanelRead();
 const config=await rpc('config');
 if(!active())return;
 const target=['director','cloud'].includes(currentModal)?currentModal:'';
 if(target==='director'){
  brief={provider:val('directorMode'),scope:val('directorShots'),text:val('brief')};
  if($('#directorModel'))brief.model=val('directorModel');
 }
 if(target==='cloud')cloudDraft=cloudForm();
 const draft=copy(config.values);
 const models=page==='models'?await task('model_preview','正在只读索引本机模型…',{models:draft.models||[]}):null;
 if(!active())return;
 settingsReturn=target;cfg=config;configDraft=draft;credentials={};
 if(models){indexedModels=models.items;missingModelRoots=models.missing}
 settingsPage(page);
}
async function loadModels(roots=configDraft.models||[]){
 const data=await task('model_preview','正在只读索引本机模型…',{models:roots});
 indexedModels=data.items;missingModelRoots=data.missing;
}
async function updateRoots(kind,roots){
 if(kind==='models')await loadModels(roots);
 configDraft[kind]=roots;
 settingsPage(configPage);
}
function returnSettings(){
 const target=settingsReturn;settingsReturn='';
 if(target==='director')directorDialog();
 else if(target==='cloud')actions.reviseCloud();
 else closeModal();
}
function agentPanel(){
 modal('本地 Agent 接入','terminal',flex(muted('配置只针对当前解压位置。代码直接运行于本机，无需打开工作台。项目位置移动后请重新生成。')+
 row(check('agentOnly','限当前项目',true)+check('agentWrite','允许写入')+check('agentRender','允许完整渲染'),'wrap')+
 field('配置片段',select('agentFormat',{toml:'Codex · config.toml',claude:'Claude Code · .mcp.json',dsh:'DeepSeek Harness · YAML 补丁',json:'Antigravity · MCP JSON',cli:'PowerShell · 检查能力'},'toml'))+
 area('agentText','','class="mono" readonly style="height:196px"')+
 muted('默认允许读项目、预览修改差异与小样试拍。写入选项允许本地 Agent 确认并应用修改、导出素材。第三方客户端是否使用云模型由其配置决定。')),
 btn('folder','文档','folder','light','@docs')+btn('clipboard','复制配置','copy','primary','agentText'),665,'agent');
 return refreshAgent();
}
let agentGeneration=0;
async function refreshAgent(){
 const seq=++agentGeneration,field=$('#agentText');
 field.value='';
 const result=await call('agent',{restrict:checked('agentOnly'),write:checked('agentWrite'),render:checked('agentRender')});
 if(field.isConnected&&seq===agentGeneration)field.value=result[val('agentFormat')];
}
Object.assign(changeActions,{agentOnly:refreshAgent,agentWrite:refreshAgent,agentRender:refreshAgent,agentFormat:refreshAgent,
 cfg_local_gguf:()=>{syncDraft();settingsPage('models')}});
Object.assign(actions,{
 settings:k=>openSettings(k||'models'),agent:agentPanel,
 studioUpdate,openResource:name=>rpc('external',{name}),
 cfgPage:async k=>{
  syncDraft();
  if(k==='models')await loadModels();
  settingsPage(k)
 },
 addRoot:async k=>{
  syncDraft();const [f]=await pick('folder');if(!f)return;
  const roots=[...(configDraft[k]||[])];if(!roots.includes(f.path))roots.push(f.path);await updateRoots(k,roots)
 },
 removeRoot:x=>{syncDraft();const [k,i]=x.split('|'),a=[...configDraft[k]];a.splice(Number(i),1);return updateRoots(k,a)},
 pathUp:x=>{syncDraft();const [k,i]=x.split('|'),a=[...configDraft[k]],n=Number(i);[a[n-1],a[n]]=[a[n],a[n-1]];return updateRoots(k,a)},
 pickModel:async()=>{
  syncDraft();const [file]=await pick('gguf');if(!file)return;
  const f=await rpc('choose_model',{ticket:file.ticket});
  const roots=[f.parent,...(configDraft.models||[]).filter(v=>v!==f.parent)];
  await loadModels(roots);
  if(!indexedModels.some(x=>x.compatible&&x.path===f.path)){
   await loadModels();throw Error('文件头无效、属于视觉投影，或目录索引已满。请检查 GGUF 文件。');
  }
  configDraft.models=roots;configDraft.local_gguf=f.path;settingsPage('models');
 },
 findModel:async()=>{
  syncDraft();
  const hit=await task('find_model','正在按大小和 SHA-256 核对模型…',{models:configDraft.models||[]});
  await loadModels();configDraft.local_gguf=hit.path;settingsPage('models');toast('内容指纹匹配，保存设置后生效')
 },
 cancelSettings:returnSettings,
 pickPath:async k=>{
  syncDraft();const [f]=await pick(k==='font'?'font':TOOL_KEYS.includes(k)?'tool':'folder');
  if(f){configDraft[k]=f.path;settingsPage(configPage)}
 },
 resetDir:k=>{syncDraft();configDraft[k]='';settingsPage(configPage)},
 scanModels:()=>actions.cfgPage('models'),
 clearKey:k=>{syncDraft();credentials[k]='';settingsPage(configPage)},
 saveSettings:async()=>{
  syncDraft();
  const pin_model=!!configDraft.local_gguf&&!cfg.model_link&&configPage==='models'&&indexedModels.some(x=>x.path===configDraft.local_gguf);
  const model=pin_model||configDraft.local_gguf&&configDraft.local_gguf!==cfg.values.local_gguf;
  cfg=await busy(model?'正在计算 GGUF 内容指纹并保存设置…':'正在保存设置…',id=>rpc('settings',{values:configDraft,credentials,snapshot:cfg.snapshot,pin_model},id),!!model);credentials={};
  closeModal();audioSignature='';
  const current=ref(),owner=workspaceGeneration,epoch=modalEpoch,target=settingsReturn;
  settingsReturn='';
  const checked=await task('inspect','已保存设置，正在重新检查素材…',{},false);
  if(workspaceGeneration!==owner||p.id!==current.project||p.revision!==current.revision)return;
  missing=checked.missing;unknown=checked.unknown;
  if(!await readReports()||workspaceGeneration!==owner||p.id!==current.project||p.revision!==current.revision)return;
  if(epoch!==modalEpoch||dialog.open){updateStatus();return}
  if(!typingField&&!saving&&A.paused&&!livePreview.playing())drawAll();
  else updateStatus();
  settingsReturn=target;returnSettings();
  toast(configPage==='models'?'已保存 · 发现 '+indexedModels.length+' 个模型文件':'已保存本机设置');
 },
});

const FIELD_NAMES={move:'运镜',label:'标题',distance:'起始距离',end_distance:'结束距离',end_lens:'结束焦距',end_roll:'结束翻滚',end_az:'结束方位角',end_elevation:'结束俯仰角',end_target:'结束目标高度',az:'方位角',target:'目标高度',elevation:'俯仰角',lens:'焦距',note:'导演手记',lighting:'灯光',hold:'停顿帧',ease:'曲线',frames:'长度',title:'落版',subtitle:'副标题',rail:'轨道',aim:'目标',keys:'关键帧',rim:'轮廓光',hue:'光色',light_level:'主光强度',light_angle:'起始光角度',end_light_angle:'结束光角度',shift:'水平偏移',shift_y:'垂直偏移',focus:'起始焦点',end_focus:'结束焦点',spin:'起始旋转',spin_end:'结束旋转',lift:'起始高度',lift_end:'结束高度',object_track:'动作轨迹',title_pos:'落版位置',title_from:'首帧',title_to:'结束帧',aperture:'光圈'};
const PROV={rules:'快速指令 · 本机',gguf:'本地 GGUF',zzai:'贞贞对话',compatible:'兼容接口',json:'JSON 修改单'};
const REMOTE=['zzai','compatible'];
let proposal=null,brief={},suggestions=[],chatList=[],directorModels={};
function reviewItems(){
 const seen=new Set();
 return [0,1,2].map(i=>poster(sid,i)).filter(it=>it?.handle&&!seen.has(it.path)&&seen.add(it.path));
}
function outboundPreview(items,prefix){
 return `<div class="mini">${items.map((item,i)=>`<figure data-act="markFile" data-v="${prefix}${i}"><img src="${esc(item.path)}"><figcaption>${check(prefix+i,item.name)}</figcaption></figure>`).join('')}</div>`
}
function syncReviewFile(b,input){
 b.classList.toggle('current',input.checked);
 if($('#allowChat'))$('#allowChat').checked=false;
}
function directorDialog(){
 proposal=null;
 directorModels=brief.provider&&brief.model?{[brief.provider]:brief.model}:{};
 const def=brief.text??('只给 '+sid+' 加一个向左环绕 45° 的版本，末尾停 '+Math.min(8,cur().frames-1)+' 帧');
 modal('智能编导','spark',flex(
  group([field('编导方式',select('directorMode',PROV,brief.provider||'rules')),field('作用范围',select('directorShots',{[sid]:'仅 '+sid+' · '+cur().label,auto:'根据指令识别，未指定则全片',all:'全部镜头'},brief.scope||sid))])+
  '<div id="modelOptions" class="flexcol"></div>'+
  field('创作要求',area('brief',def,'style="height:99px" maxlength="5000"'))+
  row(small('example','运镜与节拍','0')+small('example','产品发布片','1')+small('example','沉浸漫游','2')+small('example','局部修改单','3'),'wrap')+
  '<div id="consent"></div>'+
  row(muted('先检查版本和锁定项，再显示差异。确认前不会修改项目。')+'<span class="grow"></span>'+small('proposals','本地 Agent 提案'))),
  btn('agent','Agent 接入','terminal')+btn('close','关闭')+btn('propose','生成修改建议','spark','primary'),680,'director');
 modelOptions();
}
function modelOptions(){
 const prov=val('directorMode'),remote=REMOTE.includes(prov);
 const previous=$('#directorModel');
 if(previous?.dataset.provider)directorModels[previous.dataset.provider]=previous.value;
 let html='';
 if(remote){
  const model=directorModels[prov]??(cfg.values.llm_model||(prov==='zzai'?boot.default_chat:''));
  html=field(prov==='zzai'?'贞贞模型 ID':'对话模型 ID',row(input('directorModel',model,'text','data-provider="'+prov+'"'+(prov==='zzai'?' list="chatModels"':''))+(prov==='zzai'?small('fetchChat','读取目录'):'')+
  '<datalist id="chatModels">'+chatList.map(s=>`<option value="${esc(s)}"></option>`).join('')+'</datalist>'));
  if(prov==='zzai')html+=row(small('useChatDefault','使用 Qwen Omni Flash')+muted('目录仅列出型号，能否调用取决于账户分组与当前服务。'));
  const source=prov==='zzai'?'https://api.seedance.nz':cfg.values.llm_url||'http://127.0.0.1:11434/v1';
  const items=reviewItems();modalContext.review=items;
  html+=(!cfg.values.cloud_enabled?row(notice('网络功能已关闭。')+small('settings','前往设置','network')):'')+
  detail('选择画面进行单次审片',items.length?outboundPreview(items,'reviewImage')+muted('审片只发送下方文字和勾选的预览图，需要视觉模型。')+btn('review','审阅选中图','camera','light'):muted('请先渲染本地分镜。'));
  const scope=val('directorShots');
  const refs=p.shots.filter(s=>!which(scope)||s.id===scope).map(s=>s.id+' / '+s.label+' / '+seconds(s.frames)+' / '+MOVES[s.move]);
  $('#consent').innerHTML=flex(muted('接口 '+source+'。生成建议发送创作要求、主体类型与所选镜头摘要，不发图片。')+
   detail('查看镜头摘要',muted(refs.join('，')))+check('allowChat','同意本次发送，按所选接口计费 · 最多 1 次回复 / 1600 输出 Token'));
 }else{
  $('#consent').innerHTML='';
  if(prov==='gguf')html=row(muted('离线模式 · '+(cfg.values.local_gguf||'自动查找 GGUF，优先使用 Qwen3-1.7B'))+small('settings','模型路径','models'));
  if(prov==='rules')html=muted('支持推近、拉远、变焦、环绕角度、固定机位、停顿帧、毫米焦距与匀速。多镜可选自动识别，试写「S01推近；S02左绕45度，尾停8帧」。');
  if(prov==='json')html=muted('接受 [{"id":"S02","set":{"hold":8}}]。范围由清单里的镜头 ID 决定，仍需核对差异。');
 }
 $('#modelOptions').innerHTML=html+(prov==='gguf'?'':small('settings','设置本地 Qwen 路径','models'));
}
function briefData(){
 const provider=val('directorMode'),scope=val('directorShots');
 const model=$('#directorModel')?.value.trim()||'';
 const approved=$('#allowChat')?.checked===true;
 if(REMOTE.includes(provider)&&(!approved||!model))throw Error('请填写模型 ID 并确认本次请求');
 brief={text:val('brief').trim(),provider,scope,model};
 return {...brief,approved,ids:scope==='auto'?null:scope==='all'?p.shots.map(s=>s.id):[scope]};
}
function presentProposal(r){
 proposal={...r,project:r.project||p.id};
 const format=x=>esc(typeof x==='string'?MOVES[x]||LIGHT[x]||EASE[x]||x:JSON.stringify(x));
 const changes=r.diff.map(d=>`<div><h3>${esc(d.id)} · ${esc(which(d.id).label)} ${tag(d.render_frames?'影响 '+d.render_frames+' 帧':'只改剪辑或来源','rose')}</h3>
  <table class="table" style="table-layout:fixed"><thead><tr><th style="width:25%">字段</th><th>现在</th><th>建议</th></tr></thead><tbody>
  ${Object.entries(d.fields).map(([k,v])=>`<tr><td>${esc(FIELD_NAMES[k]||k)}</td><td>${format(v.from)}</td><td><b>${format(v.to)}</b></td></tr>`).join('')}</tbody></table></div>`).join('');
 modal('修改预览 · v'+r.revision,'swap',flex(muted('本次修改 '+r.diff.length+' 镜。应用后自动保存上一版。')+
   (changes||empty('没有需要修改的字段。'))+(r.usage?muted('接口用量 '+JSON.stringify(r.usage)):'')),
   (r.source?btn('reviseMatch','重新选择'):btn('reviseBrief','返回修改'))+btn('close','放弃')+(r.diff.length?btn('applyProposal','应用 '+r.diff.length+' 镜','check','primary'):''),690,'proposal');
}
Object.assign(changeActions,{directorMode:modelOptions,directorShots:()=>{if(REMOTE.includes(val('directorMode')))modelOptions()}});
Object.assign(actions,{
 director:()=>{brief={};directorDialog()},
 reviseBrief:directorDialog,
 example:i=>{
  const examples=['只给 '+sid+' 加一个向左环绕 45° 的版本，末尾停 8 帧','玫瑰金耳机的时尚发布片。从安静的轮廓光开始，中间快速切入机械细节，最后留白定格。','清晨进入画廊，沿着墙面向前推近，让阳光渐渐占满画面。',JSON.stringify([{id:sid,set:{end_az:cur().az-45,hold:Math.min(8,cur().frames-1)}}],null,2)];
  $('#brief').value=examples[i];$('#directorMode').value=['rules','gguf','gguf','json'][i];$('#directorShots').value=i==='1'?'all':sid;modelOptions();
 },
 markFile:(id,b)=>{const input=$('#'+id);input.checked=!input.checked;syncReviewFile(b,input)},
 useChatDefault:()=>{
  $('#directorModel').value=boot.default_chat;
  $('#allowChat').checked=false;
 },
 fetchChat:async()=>{
  chatList=await task('list_chat','正在读取贞贞模型列表…',{approved:true});
  $('#chatModels').innerHTML=chatList.map(s=>`<option value="${esc(s)}"></option>`).join('');
  toast('已读取 '+chatList.length+' 个型号，未发送创作内容或发起计费对话');
 },
 propose:async()=>{
  const active=beginPanelRead(),d=briefData(),revision=p.revision;
  if($('#allowChat'))$('#allowChat').checked=false;
  await saveChain;
  if(!active())return;
  if(d.text!==val('brief').trim()||d.provider!==val('directorMode')||d.scope!==val('directorShots')||
     d.model!==($('#directorModel')?.value.trim()||'')||REMOTE.includes(d.provider)&&p.revision!==revision)
   return toast('编导内容或工程已修改，请重新确认');
  const r=await task('propose',d.provider==='gguf'?'本地模型正在规划镜头…':'正在生成并校验差异…',d,!REMOTE.includes(d.provider));
  if(active())presentProposal(r);
 },
 proposals:async()=>{
  const active=beginPanelRead(),revision=p.revision,list=await call('proposals');
  if(!active()||revision!==p.revision)return;
  suggestions=list;
  modal('待审阅的 Agent 提案','terminal',flex(muted('只显示基于当前 v'+p.revision+' 创建的提案。')+(suggestions.map((r,i)=>row(`<b class="grow">${esc(r.diff.map(x=>x.id).join('、'))} · ${date(r.created)}</b>`+small('proposal','审阅',i),'item')).join('')||empty('暂无待处理的提案'))),btn('director','返回')+btn('agent','接入 Agent','terminal','primary'));
 },
 proposal:i=>presentProposal(suggestions[i]),
 applyProposal:async()=>{
  if(!proposal||p.revision!==proposal.revision||proposal.project&&p.id!==proposal.project)throw Error('提案过期，请重新生成');
  const q=await task('apply','正在保存修改…',{changes:proposal.changes,source:proposal.source},false);
  closeModal();accept(q,{selectID:proposal.diff[0].id,seek:true});inspectorTab='cam';drawInspector();toast('已应用，随时可以撤销')
 },
 review:async()=>{
  const d=briefData();
  const files=modalContext.review.filter((x,i)=>checked('reviewImage'+i)).map(x=>x.handle);
  $('#allowChat').checked=false;
  const [reply,usage]=await task('review','正在审阅选中的画面…',{...d,files},false);
  modal('审片建议','camera',flex('<div class="selectable" id="reviewResponse">'+esc(reply)+'</div>'+muted(JSON.stringify(usage))),btn('clipboard','复制','copy','light','reviewResponse')+btn('close','完成','','primary'),680);
 }
});

const CLOUD_STATES={quoted:'已询价',submitting:'提交中 · 请核实',uncertain:'待核实',pending:'处理中',complete:'已生成',failed:'失败',rejected:'未受理'};
const CLOUD_KINDS={video:'视频候选',image:'风格参考图','3d':'GLB 模型'};
let cloudDraft={},cloudHistory=[],lastRequest='',cloudOrigin='';
const cloudContext=()=>JSON.stringify([workspaceGeneration,p.id,sid]);
const imageOnly=model=>model.endsWith('image-to-3d')||model.endsWith('multiview-to-3d');
function referenceType(model=''){
 if(model.endsWith('-i2v'))return 'frames';
 if(model.endsWith('-multi'))return 'clip';
 if(model.startsWith('seedream-'))return 'seedream';
 if(model.includes('-nb-'))return 'nb';
 return model;
}
function cloudForm(){
 return {...cloudDraft,prompt:val('cloudPrompt'),sid,seconds:$('#cloudSeconds')?(val('cloudSeconds')===''?'':num('cloudSeconds')):4,
  resolution:$('#cloudSize')?.value||'',ratio:$('#cloudRatio')?.value||''};
}
function quotePrice(q){
 if(q?.amount==null)return '价格未知';
 return (q.approximate?'约 ':'')+(q.currency||'')+q.amount
}
function cloudPanel(){
 const k=cloudDraft.kind||'video';
 modal('贞贞 · '+sid,'cloud',flex(
  row(tag(cfg.values.cloud_enabled?'已允许联网':'联网关闭',cfg.values.cloud_enabled?'ok':'')+
    tag(cfg.keys.zzai?'已配置凭据':'未配置凭据')+'<span class="grow"></span>'+small('settings','联网与凭据','network')+small('cloudHistory','查看云任务'))+
  group([field('用途',select('cloudKind',CLOUD_KINDS,k)),field('模型',select('cloudModel',Object.fromEntries(boot.models[k].map(m=>[m,m])),cloudDraft.model))])+
  '<div id="parameters" class="flexcol"></div>'+
  field('发送的描述',area('cloudPrompt',cloudDraft.prompt??cur().note,'maxlength="5000"'))+
  '<div id="externalFiles" class="flexcol"></div>'+
  '<div id="sendNotice" class="notice"></div>'),
  '<div class="grow cloudApproval">'+check('allowUpload','同意按清单外发并询价')+'<div id="cloudCheck" role="status"></div></div>'+
  btn('attach','续查已有任务','history')+btn('close','关闭')+btn('estimate','只询价','cloud','primary'),720,'cloud');
 updateModel();
}
function updateModel(){
 const model=val('cloudModel'),kind=val('cloudKind'),kling=model.startsWith('kling-');
 const compatible=cloudDraft.kind===kind;
 const previous=compatible?{seconds:$('#cloudSeconds')?.value,size:$('#cloudSize')?.value,ratio:$('#cloudRatio')?.value}:{};
 const keepFiles=compatible&&referenceType(cloudDraft.model)===referenceType(model);
 const cleared=!keepFiles&&cloudDraft.files?.length;
 let sizes=[''];
 if(kind==='video')sizes=kling?['480p','1080p']:model.includes('flash')?['480p','720p','1080p']:['720p','1080p','4k'];
 if(kind==='image'&&model!=='z-image-t2i')sizes=model==='seedream-v5-flash-i2i'?['1K','1.5K','2K']:model.startsWith('seedream-')?['1K','2K']:['1K','2K','4K'];
 const maxSeconds=kling?45:30;
 let h=kind==='video'?field('时长 / 秒',input('cloudSeconds',Math.max(4,Math.min(maxSeconds,Math.round(cur().frames/p.fps))),'number','min="4" max="'+maxSeconds+'"')):'';
 if(sizes[0])h+=field('分辨率',select('cloudSize',Object.fromEntries(sizes.map(m=>[m,m])),sizes.includes('720p')?'720p':sizes[0]));
 if(model.endsWith('t2v')||model.includes('-nb-')){
  const ratios=['16:9','9:16','1:1','4:3','3:4'];
  const match=ratios.find(v=>{const [w,h]=v.split(':');return p.width*h===p.height*w});
  h+=field('比例',select('cloudRatio',Object.fromEntries(ratios.map(v=>[v,v])),match||'16:9'));
 }
 $('#parameters').innerHTML=h?`<div class="triple">${h}</div>`:'';
 const changes=[];
 if($('#cloudSeconds')&&previous.seconds!==undefined){
  $('#cloudSeconds').value=previous.seconds;
  if(num('cloudSeconds')>maxSeconds)changes.push('此模型最长 '+maxSeconds+' 秒，请调整时长');
 }
 if($('#cloudSize')&&previous.size){
  if(sizes.includes(previous.size))$('#cloudSize').value=previous.size;
  else changes.push('该模型不支持 '+previous.size+'，已改为 '+val('cloudSize'));
 }
 if($('#cloudRatio')&&previous.ratio)$('#cloudRatio').value=previous.ratio;
 if(cleared)changes.push('新模型需要的素材类型不同，已移除外发清单中的 '+cleared+' 项，请重新选择');
 if(changes.length)$('#parameters').insertAdjacentHTML('beforeend',muted(changes.join('。')));
 const images=imageOnly(model),textOnly=/t2i$|t2v$|text-to-3d$/.test(model);
 $('#cloudPrompt').disabled=images;
 $('#cloudPrompt').closest('label').hidden=images;
 $('#sendNotice').textContent=(images?'本模型只发送参考图，不发送文字描述。':textOnly?'本模型只发送当前文字描述和参数。':'本次发送上方描述和清单中的素材。')+
  (textOnly?'':'上传素材会生成临时公网链接（约 24 小时）。')+'询价后需单独确认生成。';
 cloudDraft.kind=kind;cloudDraft.model=model;
 if(!keepFiles||!cloudDraft.files)cloudDraft.files=[];
 cloudDraft.request=uid();
 $('#allowUpload').checked=false;renderFiles();
}
function cloudProblem(){
 // Local feedback only. The Python service validates the payload and actual
 // files again before upload, including format, dimensions and byte limits.
 const m=cloudDraft.model,n=cloudDraft.files.length,text=val('cloudPrompt').trim();
 const clock=$('#cloudSeconds');
 if(clock&&(!clock.value||!clock.checkValidity()))return '请填 4 到 '+clock.max+' 之间的整数秒';
 if(m.endsWith('-i2v')&&(n<1||n>2))return '需要 1 张首帧，尾帧可选';
 if(m.endsWith('-multi')&&n!==1)return '请选择 1 段预演视频';
 if(m.includes('multiview')&&(n<2||n>4))return '请按视角顺序选择 2–4 张图片';
 if(m.endsWith('image-to-3d')){
  const max=m.startsWith('hunyuan3d-')?8:1;
  if(n<1||n>max)return max===1?'请选择 1 张图片':'请选择 1–8 张图片';
 }
 if(m.startsWith('seedream-')){
  if(n<1||n>10)return '请选择 1–10 张参考图';
  if(Array.from(text).length<5)return 'Seedream 需要至少 5 个字的描述';
 }
 if(m.includes('-nb-')&&n>14)return '参考图最多 14 张';
 if(m.endsWith('text-to-3d')&&Array.from(text).length>1024)return '文生 3D 的描述最多 1024 个字';
 if(!text&&!imageOnly(m)&&!(m.endsWith('-i2v')&&!m.startsWith('kling-')))return '请填写要发送的描述';
 return '';
}
function syncEstimate(){
 const status=$('#cloudCheck'),button=$('[data-act=estimate]');
 if(!status||!button)return;
 const reason=cloudProblem();
 status.textContent=reason||'生成前需要再次确认费用';
 status.classList.toggle('bad',!!reason);
 button.disabled=!!reason||!checked('allowUpload');
 button.title=reason||(button.disabled?'请先核对并勾选本次外发授权':'按清单询价，不提交生成');
}
function renderFiles(){
 const m=cloudDraft.model;
 const noFiles=m.endsWith('t2i')||m.endsWith('t2v')||m.endsWith('text-to-3d'),multi=m.endsWith('-multi');
 const purpose=multi?'仅 1 段预演视频':m.endsWith('-i2v')?'第 1 张是首帧，第 2 张是尾帧（可选）':m.includes('multiview')?'2–4 张参考图，依次为正、左、后、右':m.startsWith('hunyuan3d-')?'1–8 张参考图，依次为正、左、右、后、上、下、左前、右前。每张最多 10 MB':m.endsWith('image-to-3d')?'单张参考图':'按顺序添加参考图';
 const views=m.includes('multiview')||m.startsWith('hunyuan3d-')&&m.endsWith('image-to-3d');
 const buttons=(multi?small('useClip','本地预演'):small('useFrames',m.endsWith('-image-to-3d')?'参考画面':cur().frames===1?'用当前帧':'首尾帧'))+
  (views?small('useViews','本项目四向图'):'');
 const slots=m.endsWith('-i2v')?['首帧','尾帧']:m.includes('multiview')?['正','左','后','右']:views?['正','左','右','后','上','下','左前','右前']:[];
 $('#externalFiles').innerHTML=noFiles?muted('该模型只发送文字，无参考文件。'):
 row('<b>外发清单 · '+cloudDraft.files.length+'</b><span class="grow"></span>'+buttons+small('external','选择本地文件'))+
 muted(purpose)+cloudDraft.files.map((x,i)=>row(tag(slots[i]||i+1,'rose')+`<span class="grow selectable">${esc(x.name)}</span>`+
  (i?square('refUp','up','前移参考文件',i):'')+(i+1<cloudDraft.files.length?square('refDown','down','后移参考文件',i):'')+
  square('removeExternal','x','移除',i),'item')).join('');
 $('#allowUpload').checked=false;syncEstimate();
}
function shiftReference(index,step){
 const files=cloudDraft.files,i=Number(index),j=i+step;
 if(!files[i]||!files[j])return;
 [files[i],files[j]]=[files[j],files[i]];
 renderFiles();
}
function summaryTask(r,button=true){
 const status=r.state==='complete'&&!r.output?'已生成 · 待下载':r.state==='pending'&&r.progress>0?'处理中 '+r.progress+'%':CLOUD_STATES[r.state]||r.state;
 const hasBill=r.settled??(r.usage?.amount!=null&&!!r.usage?.currency);
 const settlement=hasBill?'结算 '+quotePrice(r.usage):r.state==='quoted'?'尚未提交':r.state==='rejected'?'提交被拒绝':'结算待查';
 return row(`<div class="grow"><b>${esc(r.model||CLOUD_KINDS[r.kind])} · ${esc(r.sid||'外部')}</b>
 ${muted(date(r.created)+' · 估价 '+quotePrice(r.quote)+' · '+settlement)}
 <div class="mono selectable">${esc(r.task||'本机 '+r.request)}</div></div>`+tag(status,'lilac')+(button?small('cloudDetails','详情',r.request):''),'item');
}
function budgetLine(b){
 if(!b||!Number(b.limit))return '';
 return row(tag('累计上限 ¥ '+b.limit)+tag('已结算 ¥ '+b.settled)+tag('待结算预留 ¥ '+b.reserved)+
  (!b.blocked?tag('可用 ¥ '+b.remaining,'ok'):tag('暂缓付费','rose')),'wrap')+
  (b.blocked?notice('有 '+b.blocked+' 项无法确定预留金额或结算，请先核对任务记录。'):'');
}
function taskDialog(r,afterQuote=false,budget){
 lastRequest=r.request;
 const isQuote=r.state==='quoted',uncertain=['uncertain','submitting'].includes(r.state);
 const valid=isQuote&&r.quote?.estimate_available===true&&r.quote.amount!=null&&typeof r.quote.amount!=='boolean'&&Number.isFinite(+r.quote.amount)&&+r.quote.amount>=0&&['¥','￥','CNY','RMB'].includes(r.quote.currency)&&Date.now()/1000-r.created<=3600;
 const usable=!!r.output;
 modalContext.cloud=r;
 let body=summaryTask(r,false)+
   (r.cap?muted('提交时的预估上限 ¥ '+r.cap):'')+
   (r.error?notice(r.error):'')+
   (uncertain?notice('提交结果不确定。先在平台核对任务和扣费，不会自动重复提交。若已有任务号，选择“绑定任务号”。'):'')+
   (r.output?`<div class="mono selectable">${esc(r.output)}</div>`:'')+
   (r.quote?detail('估价详情','<pre>'+esc(JSON.stringify(r.quote,null,2))+'</pre>'):'');
 let buttons=btn('cloudHistory','任务记录','history');
 if(isQuote&&afterQuote){
  const d=cloudDraft,parts=[CLOUD_KINDS[d.kind],d.kind==='video'?d.seconds+' 秒':'',d.resolution,d.ratio].filter(Boolean);
  body+=muted(parts.join(' · ')+' · 外发文件 '+r.files+' 项 · 询价一小时内有效')+
    (d.prompt&&!imageOnly(d.model)?'<div class="selectable item" style="white-space:pre-wrap;overflow-wrap:anywhere">'+esc(d.prompt)+'</div>':'')+
    d.files.map((x,i)=>muted((i+1)+' · '+x.name)).join('')+budgetLine(budget);
  buttons+=btn('reviseCloud','返回修改','edit');
 }
 if(valid&&afterQuote){
  const amount=Number(r.quote.amount),single=cfg.values.cloud_budget;
  const limited=Number(budget?.limit)>0;
  const over=(single>0&&single<amount)||(limited&&(budget.blocked||Number(budget.remaining)<Math.max(.000001,amount)));
  if(single)body+=muted('本机单次预估上限 ¥ '+single+'。提交时自动使用各项上限中较低的金额。');
  if(over)body+=notice('当前预估上限不足或有待核对的费用，无法提交。你可以先查看任务记录或返回修改。');
  else{
  body+=
   notice('估价不等于最终结算。X-Max-Cost 仅限制预估价，实际扣费可能更高。若需要严格限额，请勿提交。')+
   field('本次预估上限 / 元',input('cap',amount||.000001,'number','min="0.000001" max="100000" step="any" required'))+
   (r.quote.approximate!==false?check('floating','接受估算价格与浮动扣费'):'')+
   check('paid','我已核对本次外发内容和预算，同意付费生成 1 个候选');
  buttons+=btn('submitCloud','确认付费生成','cloud','primary');
  }
 }else if(isQuote)body+=muted(valid?'历史询价仅供核对。重新选择素材并询价后才可生成。':'报价已过期或无法确认人民币金额，已禁用提交。');
 else if(uncertain)buttons+=btn('attach','绑定任务号','history','light',r.request);
 else if(r.task){
  buttons+=btn('queryCloud','查询并下载','import','light',r.request);
  if(r.state==='pending'||r.state==='complete'&&!usable)buttons+=btn('waitCloud',r.state==='pending'?'等待结果':'继续下载','history','primary',r.request);
 }
 if(usable)buttons+=btn('cloudAdd','导入到当前项目','plus','primary',r.request);
 if(r.task&&!usable)body+=muted('停止等待只会结束本机查询，已提交到平台的任务仍可能继续和扣费。');
 modal('云任务 · '+CLOUD_STATES[r.state],'cloud',flex(body),buttons,685,'cloudTask');
 syncPaid();
}
function syncPaid(){
 const b=$('[data-act=submitCloud]');
 if(!b||!$('#paid'))return;
 const ok=$('#cap').checkValidity()&&num('cap')>=Number(modalContext.cloud.quote.amount);
 b.disabled=!ok||!checked('paid')||($('#floating')&&!checked('floating'));
 b.title=!ok?'请核对本次上限':b.disabled?'请向下滚动并勾选本次授权':'仅提交这次确认的内容';
}
Object.assign(changeActions,{
 cloudKind:k=>{$('#cloudModel').innerHTML=opt(Object.fromEntries(boot.models[k].map(x=>[x,x])),'');updateModel()},
 cloudModel:updateModel
});
Object.assign(actions,{
 cloud:async()=>{
  const active=beginPanelRead(),id=sid;
  commitInput();await saveChain;
  if(!active()||sid!==id)return;
  if(saveFault)return actions.saveIssue();
  cloudOrigin=cloudContext();cloudDraft={};cloudPanel()
 },
 useViews:()=>{
  const order=cloudDraft.model.startsWith('hunyuan3d-')?['Front','Left','Right','Back']:['Front','Left','Back','Right'];
  const r=reports.find(r=>r.revision===p.revision&&r.state==='done'&&r.mode==='boards'&&
    order.every(id=>which(id)?.frames===1&&r.shots.some(s=>s.id===id&&s.stills.length===1)));
  if(!r)throw Error('请先从「场景 → 四向参考」新建副本并完成当前版本的四镜分镜渲染');
  cloudDraft.files=order.map(id=>{
   const f=r.shots.find(s=>s.id===id).stills[0];
   return {name:which(id).label+' · '+f.path,job:r.job,sid:id,tag:'stills',index:f.frame};
  });
  renderFiles()
 },
 useFrames:()=>{
  const singleFrame=cloudDraft.model.endsWith('-image-to-3d');
  const pick=i=>poster(sid,i,'stills',!singleFrame,null,true);
  const items=singleFrame?[pick(1)]:cur().frames===1?[pick(0)]:[pick(0),pick(2)];
  if(items.some(x=>!x?.handle||x.handle.demo)||items.length===2&&(items[0].path===items[1].path||items[0].handle.job!==items[1].handle.job))
   throw Error('请先为 '+sid+' 拍摄当前修订 v'+p.revision+' 的分镜图。使用旧画面时请手动选择本地文件。');
  cloudDraft.files=items.map(x=>({name:x.name+' · '+x.path,...x.handle}));renderFiles()
 },
 useClip:()=>{
  const choices=outputChoices(),x=choices[pinIndex(choices,'a',0)];
  if(!x?.from||x.from.revision!==p.revision||!x.info.clip)throw Error('请在单镜选片中选中当前修订的预演，或手动选择本地视频');
  cloudDraft.files=[{job:x.from.job,sid,tag:'clip',name:x.name+' · '+x.info.clip}];renderFiles();
 },
 external:async()=>{
  const active=beginPanelRead(),request=cloudDraft.request,files=await pick('reference');
  if(!active()||request!==cloudDraft.request||!files.length)return;
  for(const f of files)cloudDraft.files.push({...f,name:f.path});
  renderFiles()
 },
 refUp:i=>shiftReference(i,-1),refDown:i=>shiftReference(i,1),
 removeExternal:i=>{cloudDraft.files.splice(i,1);renderFiles()},
 estimate:async()=>{
  if(!checked('allowUpload'))throw Error('请核对本次外发清单并授权');
  const problem=cloudProblem();if(problem)throw Error(problem);
  const active=beginPanelRead(),draft=copy(cloudForm());
  const payload={...draft,prompt:imageOnly(draft.model)?'':draft.prompt,approved:true,ratio:draft.ratio||'16:9'};
  $('#allowUpload').checked=false;syncEstimate();
  const rec=await task('cloud_estimate','正在上传已选文件并询价…',payload,false);
  // A successful quote consumes its request id, even if its panel is dismissed.
  const next=uid();
  if(cloudDraft.request===draft.request)cloudDraft.request=next;
  if(!active())return;
  const bill=await call('cloud_ledger');
  if(!active())return;
  if(JSON.stringify(cloudForm())!==JSON.stringify({...draft,request:next}))
   return toast('上次询价已记入任务记录，当前内容有改动，请重新询价');
  cloudDraft=draft;
  taskDialog(rec,true,bill.budget);
 },
 reviseCloud:()=>{
  if(cloudOrigin!==cloudContext())throw Error('项目或镜头已切换，请重新选择素材');
  const d=copy(cloudDraft);
  cloudPanel();
  for(const [id,k] of [['cloudSeconds','seconds'],['cloudSize','resolution'],['cloudRatio','ratio']]){
  if($('#'+id)&&d[k]!=null)$('#'+id).value=d[k]
  }
  cloudDraft.files=d.files;renderFiles()
 },
 submitCloud:async()=>{
  const r=modalContext.cloud;
  if(!checked('paid'))throw Error('请明确授权本次付费生成');
  if(!$('#cap').checkValidity()||num('cap')<Number(r.quote.amount))throw Error('请填写有效的预估上限，且不低于本次估价');
  if($('#floating')&&!checked('floating'))throw Error('请确认是否接受估算价格与浮动扣费');
  const data={request:r.request,hash:r.payload_hash,cap:num('cap'),approved:true,approximate:$('#floating')?.checked||false};
  $('#paid').checked=false;syncPaid();
  const rec=await task('cloud_submit','正在提交唯一候选，请勿关闭窗口…',data,false);taskDialog(rec)
 },
 cloudHistory:async()=>{
  const active=beginPanelRead();
  const bill=await call('cloud_ledger');
  if(!active())return;
  if(currentModal==='cloud')cloudDraft=cloudForm();
  const back=cloudOrigin===cloudContext()&&cloudDraft.kind?btn('reviseCloud','返回草稿','edit'):'';
  cloudHistory=bill.records;
  const line=(title,b)=>row('<b>'+title+'</b>'+tag('¥ '+b.cny,'rose')+muted(b.count+' 笔已结算 · '+b.pending+' 笔待核对'+(b.other?' · 其他币种 '+b.other+' 笔':'')+(b.conflicts?' · 回执冲突 '+b.conflicts+' 笔':'')),'item');
  const header=line('当前工程',bill.project)+line('本机资料库',bill.all)+budgetLine(bill.budget)+
    muted('仅汇总此资料库的图片、视频和模型任务。同一远端任务只计一次。其他币种、冲突回执和待核对金额不计入合计。完整账单请在平台核对。')+
    (bill.skipped?notice('有 '+bill.skipped+' 份记录无法读取，已保留原件。'):'');
  modal('本机云任务记录','cloud',flex(header+(cloudHistory.map(x=>summaryTask(x)).join('')||empty('暂无历史任务。'))),back+btn('folder','结果目录','folder','light','@cloud')+btn('attach','续查任务','history')+btn('cloud','新候选','plus','primary'),760,'cloudHistory')
 },
 cloudDetails:id=>taskDialog(cloudHistory.find(x=>x.request===id)),
 queryCloud:async request=>taskDialog(await task('cloud_query','正在核对远端状态并下载…',{request})),
 waitCloud:async request=>taskDialog(await task('cloud_wait','正在等待云端结果，停止等待不会取消计费…',{request})),
 cloudAdd:request=>addMedia([{cloud:request}],true),
 attach:request=>{
  const rec=modalContext.cloud;
  modal('绑定已有任务','history',flex(field('任务类型',select('remoteKind',CLOUD_KINDS,request?rec.kind:'video'))+field('平台任务 ID',input('remoteID'))+muted('绑定不会创建新任务，查询时只使用给定的 ID。')),btn('close','取消')+btn('doAttach','绑定','check','primary',request),520)
 },
 doAttach:async request=>{
  const active=beginPanelRead();
  const rec=await call('cloud_attach',{request:request||null,kind:val('remoteKind'),task:val('remoteID').trim()});
  if(active())taskDialog(rec)
 },
 help:()=>modal('Nano-Code2video Studio · '+boot.version,'help',flex(
  '<h3>试一次只改第二镜</h3><p>选中 S02，点「环绕」再点「拍本镜」。点击中帧或尾帧查看机位变化，点「拍全部」检查整组镜头。要看连续运动，切换到「单镜」后点「动态预演」。</p>'+
  row(tag('空格  播放','rose')+tag('← → 逐帧')+tag('G 参考线')+tag('F 专注')+tag('K 相机关键帧')+tag('B 打点')+tag('M 批注')+tag('J 定位')+tag('↑ ↓ 切镜')+tag('I / O 选段')+tag('Shift + 空格 试看选段')+tag('− / + / 0 缩放与复位')+tag('Ctrl Z / Y 撤销与重做'),'wrap')+
  muted('可拖入自包含 GLB、参考图、音频或视频，拖动镜头卡改变顺序。首中尾帧用于检查构图，动态预演用于检查运动。')+
  muted('每次编辑自动保存，项目菜单可重载 Agent 新版本。导出的 MP4、逐镜视频、工程和检查结果在成果库查看。')+
  muted('工具可离线运行。配置模型或外部接口，请在设置里管理路径和授权。')+
  row(btn('agent','本地 Agent','terminal')+btn('cloud','云端任务','cloud')+btn('history','修订历史','history'),'wrap')),
  btn('folder','文档目录','folder','light','@docs')+btn('folder','打开离线手册','help','pink','@guide')+btn('close','开始创作','','primary'),660)
});
