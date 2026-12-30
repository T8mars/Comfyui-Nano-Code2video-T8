'use strict';
const EASE={smooth:'平滑',smoother:'缓入缓出',ease_in:'先慢后快',ease_out:'先快后慢',linear:'匀速'};
const LIGHT={soft:'柔光棚',edge:'逆光轮廓',neon:'霓虹',sun:'日光',low:'暗调'};
const TONES={pearl:'珍珠',ink:'深海',iris:'鸢尾',sand:'暖沙',mint:'薄荷'};
const LOCKS={camera:'相机',light:'灯光',object:'动作',edit:'剪辑',source:'替换'};
const SHAPES={cube:'方块',bead:'球形',ring:'圆环',rod:'圆柱',disc:'圆盘',cone:'锥形',arch:'拱门',glb:'外部 GLB'};
const assetsOf=k=>Object.fromEntries(Object.entries(p.assets).filter(([id,a])=>a.kind===k).map(([id,a])=>[id,a.name]));
const assetOpts=(kind,def='无')=>({'':def,...assetsOf(kind)});
function bindField(k,title,type='number',args='',scope='shot'){
 const obj=scope==='p'?p:scope==='scene'?p.scene:cur(),v=obj[k]??'',group=Object.keys(boot.groups).find(g=>boot.groups[g].includes(k));
 const locked=scope==='scene'?p.locks.includes('scene'):scope==='p'?p.locks.includes('audio')&&(k==='volume'||k==='audio_offset'||k==='audio'):isLocked(group)||k==='frames'&&p.locks.includes('sequence');
 const data=`data-field="${k}" data-scope="${scope}" ${locked?'disabled':''}`;
 let html;
 if(type==='textarea')html=`<textarea ${data} ${args}>${esc(v)}</textarea>`;
 else if(type==='checkbox')return `<label class="check"><input type="checkbox" ${v?'checked':''} ${data}>${esc(title)}</label>`;
 else if(type==='select')html=`<select ${data}>${opt(args,v)}</select>`;
 else html=`<input type="${type}" ${data} ${args} ${type==='number'?'step="any" '+(k!=='glb_floor_percent'?'required':''):''} value="${esc(v)}">`;
 const item=title?field(title,html):html;
 return type==='number'&&!locked?liveAdjustment(k,v,item,title||args.match(/aria-label="([^"]+)"/)?.[1]):item;
}
const sf=(k,t,y='number',args='')=>bindField(k,t,y,args,'scene');
const pf=(k,t,y='number',args='')=>bindField(k,t,y,args,'p');
function cameraInput(k,label,unit,ending){
 const s=cur(),field=ending?'end_'+k:k;
 const rail=s.move==='path'&&['az','elevation','distance','target'].includes(k);
 const reason=rail?'轨道':s.keys.some(x=>Object.hasOwn(x,k))?'关键帧':
  ending&&(s.frames===1||s.frames===s.hold+1||s.move==='still')?'同起点':'';
 const name=label+(ending?'终点':'起点')+' '+(unit||'');
 if(reason)return `<input disabled data-field="${field}" aria-label="${name}" title="${name} · ${reason}" class="fromTrack" value="${reason}">`;
 return bindField(field,'','number',`aria-label="${name}"`);
}
const pairTable=arr=>`<div class="pairtable"><span>相机参数</span><span>起点</span><span>终点</span>${arr.map(([k,t,u])=>
 `<span>${t} <span class="unit">${u||''}</span></span>`+cameraInput(k,t,u,false)+cameraInput(k,t,u,true)).join('')}</div>`;
function motionSummary(s){
 if(s.frames===1)return '单帧镜头';
 if(s.hold===s.frames-1)return '全程停顿';
 if(s.move==='path')return '轨道 · '+s.rail.length+' 点';
 if(s.keys.length)return s.keys.length+' 个关键帧';
 if(s.move==='still')return '固定机位';
 const fields={dolly:'distance',pull:'distance',zoom:'lens',orbit:'az'};
 let k=fields[s.move];
 if(!k||s[k]===s['end_'+k])k=Object.keys(keyNames).find(v=>s[v]!==s['end_'+v]);
 if(!k)return '起终点相同';
 return fmt(s[k],3)+' → '+fmt(s['end_'+k],3)+' '+keyNames[k].split(' ').at(-1);
}
function detail(name,content){return `<details><summary>${esc(name)}</summary>${flex(content)}</details>`}
function cameraPanel(){
 const s=cur();
 return `<div class="row space"><b>运镜方式</b>${small('visualKey',s.keys.length?'关键帧 · '+s.keys.length:'定关键帧 K')}${small('keys','轨道与 JSON')}</div>
 <div class="moves">${['dolly','pull','orbit','zoom','still'].map(k=>action('move',MOVES[k],k,s.move===k?'active':'','切换会重建运镜并清空自定义轨道',k)).join('')}</div>`+
 row('<span id="motionBrief" class="grow cut" title="'+esc(motionSummary(s))+'">'+esc(motionSummary(s))+'</span>'+small('motion','运镜检查'),'motionStrip')+
 (s.frames===1?muted('当前镜头只有一帧。增加镜头长度后可查看运镜变化。'):
  s.hold===s.frames-1?notice('尾部停顿占满镜头，所有帧使用同一机位。请减少停顿帧数。'):'')+
 (s.move==='path'?muted('机位由轨道和目标点控制，点「轨道与 JSON」编辑。'):'')+
 (s.keys.length?muted('标为「关键帧」的参数由关键帧控制。定位到目标帧后按 K 编辑。'):'')+
 (s.move==='still'&&s.frames>s.hold+1&&!isLocked('camera')?row(muted('未设键的终点跟随起点。')+small('freeCamera','编辑终点'),'space'):'')+
 pairTable([['az','方位','°'],['elevation','俯仰','°'],['distance','距离','m'],['lens','焦距','mm'],['target','目标高','m']])+
 group([bindField('ease','速度曲线','select',EASE),bindField('hold','尾部停顿 / 帧','number','min="0"')])+
 detail('构图偏移、翻滚与景深',group([bindField('shift','水平偏移'),bindField('shift_y','垂直偏移')])+
 pairTable([['roll','翻滚','°'],['focus','焦点偏移','m']])+bindField('aperture','光圈 F 值，0 关闭景深'))+
 btn('lockShot',isLocked('camera')?'解除相机锁定':'锁定相机',isLocked('camera')?'lock':'unlock','light','camera');
}
const keyNames={az:'方位 °',elevation:'俯仰 °',distance:'距离 m',lens:'焦距 mm',target:'目标高 m',roll:'翻滚 °',focus:'焦点偏移 m'};
function motionPlan(rows){
 const points=rows.flatMap(r=>[r.position,r.target]);
 const bounds=k=>{
  const a=points.map(v=>v[k]),low=Math.min(...a),high=Math.max(...a);
  return [(low+high)/2,high-low];
 };
 const [cx,w]=bounds(0),[cy,h]=bounds(1),scale=Math.min(252/Math.max(w,.01),128/Math.max(h,.01));
 const xy=v=>[150+(v[0]-cx)*scale,84-(v[1]-cy)*scale];
 const path=(field,cls)=>`<polyline class="${cls}" points="${rows.map(r=>xy(r[field]).join(',')).join(' ')}"/>`;
 $('#motionMap').innerHTML=path('target','aimPath')+path('position','camPath')+
  '<line id="sight"/><circle id="aimMark" r="4"/><circle id="camMark" r="5.5"/>';
 return r=>{
  const [x,y]=xy(r.position),[a,b]=xy(r.target);
  for(const [id,cx,cy] of [['camMark',x,y],['aimMark',a,b]]){
   $('#'+id).setAttribute('cx',cx);$('#'+id).setAttribute('cy',cy);
  }
  for(const [name,v] of Object.entries({x1:x,y1:y,x2:a,y2:b}))$('#sight').setAttribute(name,v);
 };
}
function motionPlot(rows,key,last){
 const values=rows.map(r=>r[key]),low=Math.min(...values),high=Math.max(...values);
 const x=f=>last?20+260*f/last:150;
 const y=v=>high-low<1e-8?84:135-103*(v-low)/(high-low);
 const d=rows.map(r=>x(r.frame)+','+y(r[key])).join(' ');
 $('#motionCurve').innerHTML=`<polyline class="camPath" points="${d}"/>
  <text x="15" y="18">${high-low<1e-8?'恒定 ':''}${fmt(high,3)}</text><text x="15" y="158">${high-low<1e-8?'':fmt(low,3)}</text>
  <line id="curveLine" y1="24" y2="144"/><circle id="curveMark" r="5"/>`;
 return r=>{
  for(const k of ['x1','x2'])$('#curveLine').setAttribute(k,x(r.frame));
  $('#curveMark').setAttribute('cx',x(r.frame));$('#curveMark').setAttribute('cy',y(r[key]));
 };
}
async function openMotion(){
 const active=beginPanelRead(),id=sid;
 await saveChain;
 if(!active()||sid!==id)return;
 if(saveFault)return actions.saveIssue();
 const shot=cur(),at=local(),revision=p.revision;
 const rows=await call('motion_preview',{sid:id,frame:at});
 if(!active()||sid!==id||shot!==cur()||revision!==p.revision||at!==local())return;
 const last=shot.frames-1,middle=Math.floor(shot.frames/2);
 const changed=key=>rows.some(r=>Math.abs(r[key]-rows[0][key])>1e-8);
 const moves=field=>rows.some(r=>r[field].some((v,i)=>Math.abs(v-rows[0][field][i])>1e-8));
 const tracks={distance:'距离 / m',lens:'焦距 / mm',roll:'翻滚 / °',focus:'焦点偏移 / m'};
 if(shot.move!=='path')Object.assign(tracks,{az:'方位 / °',elevation:'俯仰 / °'});
 const primary={orbit:'az',zoom:'lens',pull:'distance',dolly:'distance'}[shot.move];
 const key=primary&&changed(primary)?primary:Object.keys(tracks).find(changed)||'distance';
 const notes=[];
 if(shot.replacement)notes.push('动态影片使用替换视频，以下为原 3D 场景的运镜。');
 if(!last)notes.push('本镜只有一帧。');
 else if(!moves('position')&&!moves('target')&&!changed('lens')&&!changed('roll'))
  notes.push('采样机位、朝向和焦距没有变化。'+(changed('focus')?'焦点偏移有变化。':'可调整运镜或关键帧。'));
 if(shot.hold)notes.push('从第 '+(last-shot.hold)+' 帧起固定，尾部停顿 '+shot.hold+' 帧。');
 const collision=rows.find(r=>r.distance<.01);
 if(collision)notes.push('第 '+collision.frame+' 帧机位与目标重合，请调整轨道再拍摄。');
 const pills=boardPositions(shot).map(i=>btn('motionAt',last?['首帧','中帧','尾帧'][i]:'单帧','','light compact',String([0,middle,last][i]))).join('');
 const chart=(code,label)=>`<svg id="${code}" viewBox="0 0 300 168" role="img" aria-label="${label}"></svg>`;
 modal(id+' · 运镜检查','camera',flex(
  row(tag(MOVES[shot.move],'rose')+tag(EASE[shot.ease])+muted(shot.frames+' 帧 · '+p.fps+' fps · '+rows.length+' 个采样点')+'<span class="grow"></span>'+tag('v'+revision))+
  (notes.length?notice(notes.join(' ')):'')+
  '<div class="pair motionCharts"><section>'+row('<b class="grow">俯视轨迹</b><span class="cameraDot">机位</span><span class="aimDot">目标</span>')+chart('motionMap','相机和目标的俯视轨迹')+'</section>'+
  '<section>'+row('<b class="grow" id="motionValue"></b><select aria-label="运镜参数" id="motionTrack">'+opt(tracks,key)+'</select>')+chart('motionCurve','参数随镜头帧的变化')+'</section></div>'+
  row('<b id="motionNumber"></b><div class="grow">'+input('motionSlider',rows.findIndex(r=>r.frame===at),'range','aria-label="选择采样帧" min="0" max="'+(rows.length-1)+'" step="1"')+'</div>'+pills,'motionSeek')+
  '<div class="motionStats" id="motionStats" role="status"></div>'+
  muted('这里按工程参数计算机位。静态分镜取首、中、尾帧，点「定位到此帧」可回到时间线编辑。')),
  btn('close','返回')+btn('motionSeek','定位到此帧','timeline')+btn('boards','拍本镜','grid','primary'),720,'motion');
 const map=motionPlan(rows),slider=$('#motionSlider');
 let plot=motionPlot(rows,key,last);
 function show(){
  const r=rows[Number(slider.value)];
  map(r);plot(r);
  const k=val('motionTrack');
  $('#motionValue').textContent=fmt(r[k],3)+' '+tracks[k].split(' ').at(-1);
  $('#motionNumber').textContent='第 '+r.frame+' 帧';
  slider.setAttribute('aria-valuetext','第 '+r.frame+' 帧');
  $$('#modalBody [data-act=motionAt]').forEach(b=>b.classList.toggle('active',Number(b.dataset.v)===r.frame));
  $('#motionStats').innerHTML=[['距离',r.distance,'m'],['焦距',r.lens,'mm'],['机位高度',r.position[2],'m'],['目标高度',r.target[2],'m']]
   .map(([name,v,unit])=>'<div><small>'+name+'</small><b>'+fmt(v,3)+' '+unit+'</b></div>').join('');
 }
 slider.disabled=!last;slider.oninput=show;
 $('#motionCurve').onclick=e=>{
  const rect=e.currentTarget.getBoundingClientRect();
  const frame=clamp(((e.clientX-rect.left)/rect.width*300-20)/260,0,1)*last;
  slider.value=rows.reduce((best,r,i)=>Math.abs(r.frame-frame)<Math.abs(rows[best].frame-frame)?i:best,0);
  show();
 };
 $('#motionTrack').onchange=()=>{plot=motionPlot(rows,val('motionTrack'),last);show()};
 modalContext.motion={id,revision,rows,show};show();
}
Object.assign(actions,{
 motionAt:f=>{
  const m=modalContext.motion;
  $('#motionSlider').value=m.rows.findIndex(row=>row.frame===Number(f));m.show()
 },
 motionSeek:()=>{
  const m=modalContext.motion;
  if(sid!==m.id||p.revision!==m.revision)throw Error('镜头已改变，请重新检查');
  const f=m.rows[num('motionSlider')].frame;
  closeModal();scrub(start()+f);followFrame(true);
 }
});
async function keyPanel(at){
 pauseAtFrame();
 const active=beginPanelRead(),id=sid;
 await saveChain;
 if(!active()||sid!==id)return;
 const shot=cur(),d=await call('camera_at',{sid:id,frame:at});
 if(!active()||sid!==id||cur()!==shot)return;
 const f=d.frame,point=shot.keys.find(x=>x.f===f),locked=isLocked('camera');
 modalContext.keyEditor={id,frame:f,revision:p.revision,channels:Object.keys(d.values)};
 const fields=Object.entries(d.values).map(([k,v])=>row(check('pin_'+k,keyNames[k],false)+input('cam_'+k,+v.toFixed(6),'number','step="any" aria-label="'+keyNames[k]+'"'),'item'));
 const keys=shot.keys.map(x=>action('jumpKey',pad(x.f,4),'',x.f===f?'btn primary':'btn light',Object.keys(x).slice(1).map(k=>keyNames[k]).join(' · '),id+'|'+x.f)).join('');
 const info=(locked?notice('相机已锁定，可定位和查看参数。请先解除锁定再修改。'):'')+
   (f!==at?notice('处于尾部停顿，显示最后一个运动帧。'):'')+
   (shot.move==='path'?muted('机位和目标点由轨道控制，可以在这里调节镜头和对焦。'):'');
 modal(id+' · 相机关键帧','camera',flex(
   row(tag('第 '+pad(f,4)+' 帧','rose')+tag(point?'已有关键帧':'插入新帧','lilac')+'<span class="grow"></span>'+muted('可编辑 0 – '+d.end))+
   info+'<div class="keyChannels">'+group(fields)+'</div>'+
   muted('直接改数值会选中对应参数。只写入勾选项。首次为该参数设键时会保留起止值，键与键之间线性过渡。')+
   (keys?detail('定位已有关键帧 · '+shot.keys.length,row(keys,'wrap')):'')+
   (point?muted('本帧已记录 '+Object.keys(point).filter(k=>k!=='f').map(k=>keyNames[k]).join('、')):'')),
   btn('close','返回')+(locked?'':(point?btn('removeKey','删除本帧','trash'):'')+btn('saveKey','写入关键帧','check','primary')),605,'cameraKey');
 for(const k of Object.keys(d.values)){
  const el=$('#cam_'+k);
  const pin=$('#pin_'+k);
  el.disabled=pin.disabled=locked;
  el.oninput=el.onchange=()=>{pin.checked=true};
 }
}
async function writeCameraKey(remove=false){
 const {id,frame:f,revision,channels}=modalContext.keyEditor;
 if(id!==sid||p.revision!==revision)throw Error('镜头已改变，请重新选择关键帧');
 const values=remove?null:{};
 if(!remove){
  for(const k of channels.filter(k=>checked('pin_'+k))){
   if(!val('cam_'+k)||!Number.isFinite(num('cam_'+k)))throw Error('请填写有效值 '+keyNames[k]);
   values[k]=num('cam_'+k);
  }
  if(!Object.keys(values).length)throw Error('请勾选要记录的相机参数');
 }
 await commitPanel(()=>edit(()=>call('camera_key',{sid:id,frame:f,values})),()=>{
  closeModal();setShot(id,{position:f});toast((remove?'已删除':'已写入')+'第 '+f+' 帧 · 试拍可查看效果');
 });
}
function scenePanel(){
 const g=p.scene,subject={...SUBJECTS};
 if(!g.model)delete subject.glb;
 return row(tag('全片共享','rose')+small('lockScene',p.locks.includes('scene')?'解锁场景':'锁定场景')+small('pickMedia','导入素材'),'space')+
 sf('preset','主体类型','select',subject)+sf('model','外部模型 · GLB','select',assetOpts('glb','内置几何体'))+
 (g.preset==='glb'?sf('glb_floor_percent','清除独立底座 · 底部高度 %','number','min="0" max="25" placeholder="0 · 关闭"')+
  muted('适用于静态 GLB。只移除整体在此高度以下的独立部分，不切开相连网格。建议从 5% 试拍，设 0 恢复。'):'')+
 `<div class="palette">${Object.entries(boot.palette).map(([k,colors])=>`<button data-act="palette" data-v="${k}" class="${g.palette===k?'active':''}"><span class="swatch">${colors.map(color=>`<i style="background:${color}"></i>`).join('')}</span>${TONES[k]}</button>`).join('')}</div>`+
 group([sf('accent','主色','color'),sf('backdrop','布景','color'),sf('floor','地台','color')],3)+
 group([sf('scale','缩放'),sf('yaw','朝向 / °')])+group([sf('x','位移 X'),sf('y','位移 Y'),sf('z','离地 Z')],3)+
 sf('show_stage','保留展示台','checkbox')+
 detail('材质、贴图与环境',sf('texture','纹理贴图','select',assetOpts('texture'))+sf('env','HDRI 文件','select',assetOpts('env'))+
 group([sf('roughness','粗糙度 0–1'),sf('seed','采样种子')])+sf('color','色彩管理','select',{AgX:'AgX',Standard:'Standard',Filmic:'Filmic'}))+
 group([btn('props','道具 · '+g.props.length,'cube'),btn('viewSetup','四向参考','grid')])+
 muted('场景改动影响所有本地镜头，替换视频保持原样。');
}
function lampAngles(s,offset){
 const scene=studioLiveScene();
 const limit=x=>Math.round((((x+180)%360+360)%360-180)*10)/10;
 const a=scene.pose(s,0).az,b=scene.pose(s,s.frames-1).az;
 const first=limit(a+offset);
 let delta=s.move==='path'?limit(b-a):b-a;
 if(Math.abs(first+delta)>3600)delta=limit(delta);
 return [first,Math.round((first+delta)*10)/10];
}
function lampPanel(){
 const s=cur();
 const buttons=[[0,'顺光'],[90,'侧光'],[180,'逆光']].map(([angle,name])=>{
  let coords=null;
  try{coords=lampAngles(s,angle)}catch{/* A coincident rail point needs correction before alignment. */}
  const active=coords&&s.light_angle===coords[0]&&s.end_light_angle===coords[1];
  return `<button data-act="lamp" data-v="${angle}" class="${active?'active':''}" ${isLocked('light')||!coords?'disabled':''} title="${coords?'按首尾机位设置主光角度 '+coords[0]+'° → '+coords[1]+'°，保留强度和光色':'请先修正重合的轨道机位'}">${name}</button>`;
 }).join('');
 return `<div class="row lampRow"><span>灯位</span><div class="seg">${buttons}</div></div>`;
}
function lightPanel(){
 const s=cur(),still=s.hold===s.frames-1;
 function motionField(k,label,track){
  const controlled=track&&s.object_track.some(x=>Object.hasOwn(x,track));
  const end=k.startsWith('end_')||k.endsWith('_end');
  if(controlled||end&&still)return field(label,`<input disabled class="fromTrack" value="${controlled?'动作关键帧':'同起点'}">`);
  return bindField(k,label);
 }
 return row('<b>摄影棚布光</b>'+small('lockShot',isLocked('light')?'解除锁定':'锁定灯光','light'),'space')+
 group([bindField('lighting','方案','select',LIGHT),bindField('hue','光色','color')])+
 lampPanel()+
 group([bindField('light_level','主光强度'),bindField('rim','轮廓光强度')])+
 group([bindField('light_angle','入射角 / °'),motionField('end_light_angle','结束角 / °')])+
 '<hr>'+row('<b>主体动作</b>'+small('lockShot',isLocked('object')?'解除锁定':'锁定动作','object'),'space')+
 group([motionField('spin','起始旋转 / °','rotation'),motionField('spin_end','结束旋转 / °','rotation'),
  motionField('lift','起始高度 / m','location'),motionField('lift_end','结束高度 / m','location')])+
 btn('objectKeys','动作关键帧 · '+cur().object_track.length,'timeline')+
 muted('灯光和动作只应用到当前镜头。');
}
function cutPanel(){
 return bindField('label','镜头名称','text','maxlength="120"')+
 row(`<div class="grow">${bindField('frames','长度 / 帧','number','min="1" max="14400"')}</div>`+btn('retime',seconds(cur().frames)+' · 变时','timeline','light'),'')+
 bindField('note','导演手记','textarea','style="height:66px"')+
 bindField('intentional_hold','定格是有意的','checkbox')+
 row('<b>落版文字</b>'+small('titleClear','清空'),'space')+
 bindField('title','主标题','text')+bindField('subtitle','副标题','text')+
 bindField('title_pos','位置','select',{left:'左侧',right:'右侧',center:'居中',bottom:'下方'})+
 group([bindField('title_from','开始帧'),bindField('title_to','结束帧 · 0 到尾')])+
 muted('只改字时复用原画面，按相同质量重新导出即可。')+
 '<hr>'+bindField('replacement','视频替换','select',assetOpts('video','本地 3D 渲染'))+
 bindField('fit','时长适配','select',FIT)+
 (cur().replacement?row(muted(fmt(cur().source_in||0,3)+' s → '+(cur().source_out?fmt(cur().source_out,3)+' s':'片尾'))+
  btn('asset','选取素材区间','timeline','light compact',cur().replacement),'space'):'')+
 btn('pickMedia','导入替换素材','import');
}
function drawInspector(){
 if(holdPaint())return;
 const el=$('#inspector'),pos=el.scrollTop,opened=$$('#inspector details[open] summary').map(e=>e.textContent);
 const owner=[p.id,sid,inspectorTab].join('|');
 const tune=owner===el.dataset.owner&&document.activeElement.matches('.liveKnob:focus-visible')?document.activeElement.dataset.tune:'';
 if(owner===el.dataset.owner&&document.activeElement.matches('#inspector input[type=number],#inspector input[type=text],#inspector textarea')){
  refreshInspectorLater=true;return;
 }
 el.dataset.owner=owner;refreshInspectorLater=false;
 $('#insTitle').innerHTML=tag(sid,'rose')+`<b class="cut grow" title="${esc(cur().label)}">${esc(cur().label||'未命名')}</b>`+
   small('retime',seconds(cur().frames))+square('locks',cur().locks.length?'lock':'unlock','分组锁定')+square('dup','copy','复制镜头',sid);
 $('#insTabs').innerHTML=tabs('ins',{cam:'相机',scene:'场景',light:'光效动作',cut:'剪辑'},inspectorTab);
 el.innerHTML=flex((cur().replacement&&inspectorTab!=='cut'?notice('当前使用替换视频。实时 3D 只预览原场景，导出仍使用替换视频。'):'')+
   ({cam:cameraPanel,scene:scenePanel,light:lightPanel,cut:cutPanel})[inspectorTab]());
 $$('#inspector details').forEach(el=>el.open=opened.includes(el.querySelector('summary').textContent));
 el.scrollTop=pos;
 if(tune)el.querySelector('[data-tune="'+tune+'"]')?.focus({preventScroll:true});
}
function fieldSlot(el){
 return [el.dataset.scope==='shot'?sid:'',el.dataset.scope,el.dataset.field].join('|');
}
function fieldMessage(el,message){
 const name=el.getAttribute('aria-label')||el.closest('label')?.querySelector('span')?.textContent;
 if(!name)return message;
 const k=el.dataset.field;
 return name+' · '+(message.startsWith(k+' ')?message.slice(k.length+1):message);
}
function handleField(el){
 const {scope,field:k}=el.dataset,v=el.type==='checkbox'?el.checked:el.type==='number'?el.valueAsNumber:el.value;
 const opts={inline:true,slot:fieldSlot(el),field:el};
 if(k==='frames')return edit((q,s)=>call('retimeDraft',{data:q,sid:s.id,frames:v,method:'stretch'}),opts);
 return edit((q,s)=>{
  const obj=scope==='scene'?q.scene:scope==='p'?q:s;
  if(k==='replacement'&&v!==s.replacement){
   saveTake(q,s,'替换前');
   delete s.source_in;delete s.source_out;
  }
  obj[k]=v;
  if(scope==='scene')syncSceneField(obj,k,v);
 },opts);
}
function toggle(list,v){if(list.includes(v))list.splice(list.indexOf(v),1);else list.push(v)}
function saveTake(q,s,name){
 if(!Object.hasOwn(q.takes,s.id))q.takes[s.id]=[];
 q.takes[s.id].push({id:uid(),name,shot:copy(s)})
}
function newID(project){
 const used=new Set([...project.shots.map(s=>s.id),...Object.keys(project.takes),
  ...reports.flatMap(r=>r.shots.map(s=>s.id))].map(id=>id.toUpperCase()));
 let i=1;
 while(used.has('S'+pad(i)))i++;
 return 'S'+pad(i);
}
function addShot(id){
 const opts={seek:true};
 return edit(q=>{
  const newId=newID(q),source=id?q.shots.find(x=>x.id===id):boot.presets.blank.shots[0];
  if(!source)throw Error('要复制的镜头已移除');
  opts.selectID=newId;
  const s=copy(source);s.id=newId;s.label=id?(s.label+' · 副本').slice(0,120):'新镜头';s.locks=[];
  if(!id)s.frames=4*q.fps;
  const pos=id?q.shots.findIndex(s=>s.id===id)+1:q.shots.length;q.shots.splice(pos,0,s);
 },opts).then(()=>$('#shots .current')?.scrollIntoView({block:'nearest'}));
}

function showIssues(){
 modal('工程检查','help',flex((missing.length?notice('缺少 '+missing.length+' 项素材。可在设置添加素材目录，或重新导入相同文件。')+
  missing.map(id=>row(tag(p.assets[id].kind)+esc(p.assets[id].name))).join(''):tag('未发现缺件','ok'))+
  (unknown.length?notice('保留了以下无法识别的字段，编辑器不会解释其内容。')+'<pre>'+esc(unknown.join('\n'))+'</pre>':'')+
  muted('工程格式 '+p.schema+'  ·  '+Object.keys(p.assets).length+' 项外部素材  ·  '+p.shots.length+' 个镜头')),
  btn('pickMedia','重新定位','import')+btn('settings','设置路径','settings')+btn('close','完成','','primary'));
}
function trackEditor(name,obj,help,callback){
 modalContext.track=callback;
 modal(name,'timeline',flex(muted(help)+area('jsonEditor',JSON.stringify(obj,null,2),'class="mono" style="height:270px" spellcheck="false"')+muted('帧从 0 开始。坐标单位为米，角度单位为度。保存前会检查字段和范围。')),
  btn('close','取消')+btn('applyKeys','检查并应用','check','primary'),620,'track');
}
function objectEditor(i=-1){
 const prop=copy(p.scene.props[i]||{shape:'bead',location:[1.8,0,.45],size:[.4,.4,.4],rotation:[0,0,0],color:p.scene.accent,track:[]});
 modalContext.propIndex=i;
 modalContext.propRows=p.scene.props;
 const coord=(key,name)=>field(name,group(prop[key].map((x,j)=>input(key+j,x,'number','step="any"')),3));
 const model=select('propModel',assetOpts('glb','内置造型'),prop.model||'');
 modal('道具 · '+(i<0?'添加':i+1),'cube',flex(group([field('造型',select('propShape',SHAPES,prop.shape)),field('颜色',input('propColor',prop.color,'color'))])+field('外部道具 · 选择 GLB 造型时需要',model)+
   coord('location','位置 · X / Y / Z')+coord('size','尺寸或缩放 · X / Y / Z')+coord('rotation','旋转 · X / Y / Z')+
   field('动作轨迹 · 可选',area('propTrack',JSON.stringify(prop.track||[]),'class="mono"'))+
   muted('示例 [{"f":0,"location":[1,0,1]},{"f":24,"location":[2,0,1]}]')),
   btn('props','返回')+btn('propSave','保存道具','check','primary'));
}
function checkRow(rows,source,i){
 if(!source?.[i]||JSON.stringify(rows)!==JSON.stringify(source))
  throw Error('列表已更新，请重新打开后再操作');
}
function sequence(){
 const pos=currentModal==='sequence'?$('#modalBody').scrollTop:0;
 modal('管理分镜','film',flex(muted('镜头 ID 保持不变。也可直接拖动左侧镜头卡排序。')+p.shots.map((s,i)=>`<div class="item">
  <img src="${esc(poster(s.id).path)}"><div class="grow"><b>${esc(s.id+'  '+s.label)}</b>${muted(tc(start(s.id))+' · '+s.frames+' 帧  ·  '+MOVES[s.move])}</div>
  ${i?square('moveUp','up','前移',s.id):''}${i<p.shots.length-1?square('moveDown','down','后移',s.id):''}
  ${square('dup','copy','复制',s.id)}${square('del','trash','删除',s.id)}</div>`).join('')),
  btn('lockSequence',p.locks.includes('sequence')?'解除顺序锁定':'锁定顺序与时长','lock')+btn('close','完成','','primary'),640,'sequence');
 $('#modalBody').scrollTop=pos;
}
async function shiftOrder(id,delta){
 // Each consecutive click moves by one position in the latest saved order.
 const owner=p.id;
 await edit(q=>{
  const i=q.shots.findIndex(s=>s.id===id);
  if(i<0||i+delta<0||i+delta>=q.shots.length)return;
  q.shots.splice(i+delta,0,q.shots.splice(i,1)[0]);
 });
 if(owner===p.id&&dialog.open&&currentModal==='sequence'){
  sequence();
  $('#modalBody [data-act=dup][data-v="'+id+'"]')?.closest('.item')?.scrollIntoView({block:'nearest'});
 }
}
function projectForm(create,kind='product'){
 const src={...(create?boot.presets[kind]:p)};
 if(create&&currentModal==='new'){
  const previous=boot.presets[modalContext.preset];
  for(const [key,field] of Object.entries({name:'projectName',width:'projectWidth',height:'projectHeight',fps:'projectFps'})){
   if(val(field)!==String(previous[key]))src[key]=val(field);
  }
 }
 modalContext.preset=kind;
 const chooser=create?`<div class="tileGrid">${Object.entries(PRESETS).map(([k,v])=>`<div data-act="new" data-v="${k}" class="tile ${kind===k?'current':''}">
  <img src="media/${k}-S01-1.webp">${row('<b>'+esc(v)+'</b>'+tag(boot.presets[k].shots.length+' 镜头'),'space')}</div>`).join('')}</div>`:'';
 modal(create?'从模板开始':'项目设置',create?'plus':'settings',flex(chooser+field('项目名称',input('projectName',src.name,'text','maxlength="100"'))+
  group([field('宽度',input('projectWidth',src.width,'number')),field('高度',input('projectHeight',src.height,'number')),field('帧率',input('projectFps',src.fps,'number'))],3)+
  row([['1280x720','16:9'],['720x1280','9:16'],['1080x1080','1:1'],['1920x1080','1080p'],['3840x2160','4K']].map(([k,v])=>btn('size',v,'','light compact',k)).join(''),'wrap')+
  (create?muted('项目和每次修改都会自动保存在本机。'):field('修改帧率时',select('projectTiming',{duration:'保持片长 · 同步换算镜头、关键帧、批注和节拍',frames:'保留帧数 · 改变播放速度，节拍按音乐时间换算'},'duration'))+
  muted('非整数帧按切点取整。不能容纳一整帧的镜头会提示调整。竖屏建议重新试拍。'))),
  (create?(boot.practice?btn('practice','练习工程','layers','pink'):'')+btn('import','导入项目','import'):btn('inspect','检查素材','check')+btn('history','修订历史','history'))+
  btn(create?'create':'editProject',create?'创建项目':'保存设置','check','primary'),create?640:560,create?'new':'project');
}
function projectValues(){
 return {name:val('projectName').trim(),width:num('projectWidth'),height:num('projectHeight'),fps:num('projectFps')};
}
async function pick(kind){return await rpc('pick',{kind})}
function switchProject(action,label,data={},after){
 const owner=workspaceGeneration,epoch=modalEpoch;
 return commitPanel(async()=>{
  await saveChain;
  if(epoch!==modalEpoch||owner!==workspaceGeneration)return;
  if(saveFault?.draft){await actions.saveIssue();return}
  return task(action,label,data,false)
 },result=>{
  if(!result||owner!==workspaceGeneration)return;
  activate(result);
  return after?.()
 });
}
function importProject(item){
 return switchProject('import','正在校验项目和素材…',{ticket:item.ticket},()=>toast('已作为独立副本导入'));
}
function editLock(group,global=false){
 return edit((q,s)=>{toggle(global?q.locks:s.locks,group)}).then(()=>{if(currentModal==='sequence')sequence()})
}
function clipTake(s,choice){
 const q=copy(choice);
 q.locks=s.locks;
 return q;
}
Object.assign(actions,{
 viewSetup:()=>{
  modal('四向参考图','grid',flex(
   muted('复制当前主体和道具，去除展台与环境贴图，用统一背景拍摄四张正方形参考图。生成独立项目，原片与音轨保留在原工程。')+
   field('参考图顺序',select('viewOrder',{tripo:'Tripo · 正面、左侧、背面、右侧',hunyuan:'混元 · 正面、左侧、右侧、背面'},'tripo'))+
   group([field('方图尺寸',select('viewSize',{'512':'512 px','1024':'1024 px','2048':'2048 px'},'1024')),
          field('相机距离 / m',input('viewDistance',8.8,'number','min=".5" max="500" step=".1"')),
          field('目标高度 / m',input('viewTarget',1.4,'number','min="-100" max="100" step=".05"'))],3)+
   muted('全程本地拍摄。完成后在分镜总览检查构图。若要生成 3D，在贞贞中选多视图型号，再点击「本项目四向图」。')),
   btn('close','取消')+btn('createViews','建副本并试拍','camera','primary'),610,'viewSetup')
 },
 createViews:async()=>{
  const args={order:val('viewOrder'),size:num('viewSize'),distance:num('viewDistance'),target:num('viewTarget')};
  await switchProject('four_views','正在准备四向副本…',args,()=>{
   view='board';boardLayer='stills';drawAll();
   if(!missing.length)return render({mode:'boards',quality:'final',samples:12});
  })
 },
 ins:id=>{inspectorTab=id;$('#inspector').scrollTop=0;drawInspector()},
 add:()=>addShot(),dup:async id=>{await addShot(id);if(currentModal==='sequence')sequence()},
 del:id=>{
  if(p.shots.length===1)throw Error('请至少保留一个镜头');
  confirmAction('删除 '+id,'该镜头会从时间线移除，历史修订可恢复。',()=>edit(q=>{
   q.shots=q.shots.filter(x=>x.id!==id);q.comments=q.comments.filter(x=>x.shot!==id);delete q.takes[id];
  }),'删除');
 },
 sequence,moveUp:id=>shiftOrder(id,-1),moveDown:id=>shiftOrder(id,1),
 lockSequence:()=>editLock('sequence',true),lockAudio:()=>editLock('audio',true),lockScene:()=>editLock('scene',true),
 lockShot:k=>editLock(k),locks:()=>{
  modal('锁定 · '+sid,'lock',flex(muted('锁定项同时对手动编辑、智能编导和本地 Agent 生效。')+
   Object.entries(LOCKS).map(([k,t])=>check('lock'+k,t,isLocked(k))).join('')+'<hr>'+
   check('globalScene','全片主体与材质',p.locks.includes('scene'))+check('globalSeq','镜头顺序和时长',p.locks.includes('sequence'))+check('globalAudio','音轨与节拍',p.locks.includes('audio'))),
   btn('close','取消')+btn('saveLocks','保存','lock','primary'),440)
 },
 saveLocks:async()=>{
  const locks=Object.keys(LOCKS).filter(k=>checked('lock'+k)),global=['scene','sequence','audio'].filter((k,i)=>checked(['globalScene','globalSeq','globalAudio'][i]));
  await commitPanel(()=>edit((q,s)=>{s.locks=locks;q.locks=global}))
 },
 move:move=>{
  if(isLocked('camera'))throw Error('相机已锁定，请先解除锁定再切换运镜');
  const shot=cur(),project=p.id,revision=p.revision;
  const apply=()=>edit((q,s)=>{
   if(q.id!==project||s?.id!==shot.id)throw Error('镜头已切换，请重新选择运镜');
   if((s.keys.length||s.rail.length||s.aim.length)&&q.revision!==revision)
    throw Error('相机轨迹已经变更，请重新选择运镜');
   return call('move',{sid:s.id,move});
  },{previewMove:shot.id});
  if(shot.keys.length||shot.rail.length||shot.aim.length)
   return confirmAction('切换为「'+MOVES[move]+'」',shot.id+' 的自定义相机关键帧和轨道会被替换。可在修订记录里找回。',apply,'切换运镜');
  return apply();
 },
 palette:k=>edit(q=>{const [accent,backdrop,floor]=boot.palette[k];Object.assign(q.scene,{palette:k,accent,backdrop,floor})}),
 lamp:value=>{
  if(isLocked('light'))throw Error('请先解锁灯光');
  pauseAtFrame();
  if(view!=='live'){view='live';drawViewer()}
  return edit((q,s)=>{
   if(!s||s.locks.includes('light'))throw Error('请确认当前镜头和灯光锁定状态');
   [s.light_angle,s.end_light_angle]=lampAngles(s,Number(value));
  });
 },
 freeCamera:()=>edit((q,s)=>{
  if(s.move!=='still'||s.locks.includes('camera'))throw Error('请确认当前机位和锁定状态');
  for(const k of Object.keys(keyNames))if(!s.keys.some(point=>Object.hasOwn(point,k)))s['end_'+k]=s[k];
  s.move='custom';
 },{msg:'已切到自定义运镜，可修改终点参数'}),
 motion:openMotion,
 titleClear:()=>edit((q,s)=>{s.title=s.subtitle=''}),
 visualKey:()=>keyPanel(local()),
 jumpKey:v=>{const [id,f]=v.split('|');pauseAtFrame();setShot(id,{position:Number(f),scroll:true});return keyPanel(Number(f))},
 saveKey:()=>writeCameraKey(),removeKey:()=>writeCameraKey(true),
 keys:()=>{
  const {keys,rail,aim}=cur();
  trackEditor('摄影机关键帧与轨道',{keys,rail,aim},'相机键例 [{"f":0,"az":0,"lens":50},{"f":48,"az":80,"lens":75}]。rail 填至少两个 [X,Y,Z] 相机点，aim 填观察点。清空路径恢复自由运镜。',v=>{
   if(!v||!Array.isArray(v.rail)||!Array.isArray(v.aim)||!Array.isArray(v.keys))throw Error('请保留 keys、rail 和 aim 三个数组');
   return edit((q,s)=>{s.keys=v.keys;s.rail=v.rail;s.aim=v.aim;s.move=v.rail.length?'path':v.keys.length?'custom':s.move==='path'?'custom':s.move});
  });
 },
 objectKeys:()=>trackEditor('主体动作',cur().object_track,'示例 [{"f":0,"location":[0,0,0],"scale":1},{"f":48,"rotation":[0,0,90],"scale":1.2}]',v=>edit((q,s)=>{s.object_track=v})),
 applyKeys:()=>commitPanel(()=>modalContext.track(JSON.parse(val('jsonEditor')))),
 props:()=>{modalContext.propRows=p.scene.props;modal('场景道具','cube',flex((p.scene.props.length?p.scene.props.map((v,i)=>row(`<span style="color:${esc(v.color)}">${ic('cube')}</span><div class="grow">${SHAPES[v.shape]} · ${esc(v.location.join(' / '))}</div>`+square('editProp','edit','修改道具',i)+square('delProp','trash','移除道具',i),'item')).join(''):empty('可添加几何体、独立 GLB 和动作轨迹。'))),btn('close','完成')+btn('editProp','添加道具','plus','primary','-1'),520)},
 editProp:id=>{
  if(Number(id)>=0)checkRow(p.scene.props,modalContext.propRows,Number(id));
  objectEditor(Number(id))
 },
 delProp:i=>{
  const rows=modalContext.propRows;
  return commitPanel(()=>edit(q=>{checkRow(q.scene.props,rows,i);q.scene.props.splice(Number(i),1)}),actions.props)
 },
 propSave:async()=>{
  const vec=k=>[0,1,2].map(i=>num(k+i));
  const prop={shape:val('propShape'),location:vec('location'),rotation:vec('rotation'),size:vec('size'),color:val('propColor'),track:JSON.parse(val('propTrack'))};
  if(prop.shape==='glb')prop.model=val('propModel');
  const i=modalContext.propIndex,rows=modalContext.propRows;
  await commitPanel(()=>edit(q=>{
   if(i===-1)q.scene.props.push(prop);
   else{checkRow(q.scene.props,rows,i);q.scene.props[i]=prop}
  }),actions.props)
 },
 retime:()=>modal(sid+' · 修改时长','timeline',flex(field('新长度 / 帧',input('retFrames',cur().frames,'number'))+field('运动处理',select('retMethod',{stretch:'拉伸 · 重新分布关键帧',speed:'保持原速度 · 裁短或延长定格'},'stretch'))+muted('帧率 '+p.fps+' fps。复杂关键帧和轨道镜头裁短请使用拉伸。')),btn('close','取消')+btn('doRetime','应用','','primary'),440),
 doRetime:()=>{const frames=num('retFrames'),method=val('retMethod');return commitPanel(()=>edit((q,s)=>call('retimeDraft',{data:q,sid:s.id,frames,method})))},
 new:k=>projectForm(true,PRESETS[k]?k:'product'),project:()=>projectForm(false),
 size:s=>{[$('#projectWidth').value,$('#projectHeight').value]=s.split('x')},
 create:()=>switchProject('new','正在新建项目…',{kind:modalContext.preset,...projectValues()}),
 editProject:async()=>{
  const data=projectValues(),timing=val('projectTiming'),prev=p.fps,at=frame;
  await commitPanel(()=>edit(async q=>{
    if(q.fps!==data.fps)q=await call('conform',{fps:data.fps,timing});
    return Object.assign(q,data)
  }),()=>{
   if(timing==='duration'&&prev!==p.fps)scrub(clamp(Math.round(at*p.fps/prev),0,total()-1));
   closeModal()
  });
 },
 inspect:async()=>{const r=await task('inspect','正在校验素材指纹…');missing=r.missing;unknown=r.unknown;showIssues()},
 import:async()=>{const items=await pick('exchange');if(items.length)await importProject(items[0])},
 practice:()=>switchProject('practice','正在打开练习素材和镜头版本…',{},()=>{
  setShot('S02');actions.view('compare');toast('已建练习副本 · 打开批注查看练习步骤');
 }),
 projects:async()=>{
  const active=beginPanelRead();
  await saveChain;
  if(!active())return;
  if(saveFault?.draft)return actions.saveIssue();
  const list=await rpc('projects');
  if(!active())return;
  const rescue=await rpc('recoverable');
  if(!active())return;
  projects=list;modalContext.rescue=rescue;
  const old=rescue.length?notice('部分项目无法直接打开。可以用最后一份可读的修订恢复副本，原文件会保留。')+rescue.map((x,i)=>row(`<b class="grow">${esc(x.name)} · v${x.revision}</b>`+small('recover','恢复副本',i),'item')).join(''):'';
  modal('本机项目','folder',flex(old+projects.map(x=>`<div class="item hover ${x.id===p.id?'current':''}" data-act="open" data-v="${x.id}">
  ${ic('clap')}<div class="grow"><b class="cut">${esc(x.name)}</b>${muted(x.count+' 镜头 · '+x.width+' × '+x.height+' · v'+x.revision+' · '+date(x.updated))}</div>
  ${x.id===p.id?tag('当前 · 点击重载','rose'):ic('right')}</div>`).join('')),
   btn('project','当前设置','settings')+btn('copyProject','另存副本','copy')+btn('import','导入','import')+btn('new','新建','plus','primary'),680)
 },
 open:id=>switchProject('open','正在打开并检查素材…',{project:id}),
 recover:async index=>{
  const x=modalContext.rescue[index];
  await switchProject('recover','正在检查历史修订…',{project:x.id,revision:x.revision},
   ()=>toast('已恢复为独立副本，原文件保留在资料库'))
 },
 copyProject:()=>{
  const id=sid,at=local();
  return switchProject('copy','正在创建项目副本…',{},()=>setShot(id,{position:at,scroll:true}))
 },
 history:async()=>{
  const active=beginPanelRead();
  await saveChain;if(!active())return;
  const h=await call('history');
  if(!active())return;
  modal('修订历史','history',flex(muted('显示最近 200 次保存，恢复后会生成新的修订。')+h.map(x=>row(tag('v'+x.revision,'lilac')+`<div class="grow">${esc(x.name)}${muted(date(x.updated)+' · '+x.shots+' 镜头 · '+x.frames+' 帧')}</div>`+(p.revision===x.revision?tag('当前','rose'):small('restore','恢复',x.revision)),'item')).join('')),btn('close','完成'),580)
 },
 restore:id=>confirmAction('恢复 v'+id,'整个项目将恢复到这一版，当前内容保留在历史记录中。',()=>switchProject('restore','正在恢复项目修订…',{target:Number(id)}),'恢复')
});

function drawAssets(el){
 el.innerHTML=row('<b>已登记 · '+Object.keys(p.assets).length+'</b>'+small('inspect','检查缺件'),'sideTop')+
 flex(btn('pickMedia','导入素材','import','pink long')+btn('catalog','浏览素材目录','folder','light long')+
 Object.entries(p.assets).map(([id,a])=>`<div class="item hover" data-act="asset" data-v="${id}">
 <div class="grow"><b class="cut" title="${esc(a.name)}">${esc(a.name)}</b>${tag(KIND[a.kind])} ${tag(a.ext)} ${missing.includes(id)?tag('缺件','rose'):''}</div>${ic('right')}</div>`).join('')+
 muted('可将 GLB、纹理、HDR 环境图、音乐或视频拖入窗口。默认引用原文件，导出工程包可带走所有已登记素材。'));
}
async function addMedia(items,copyFiles=false){
 if(!items.length)return;
 await saveChain;
 const ids=new Set(Object.keys(p.assets));
 const updated=await task('media','正在识别文件并校验指纹…',{items,copy:copyFiles},false);
 const added=Object.keys(updated.assets).filter(k=>!ids.has(k));
 leftTab='assets';accept(updated);
 missing=(await call('inspect')).missing;drawLeft();
 closeModal();
 const found=items.length===1?Object.keys(updated.assets).find(k=>updated.assets[k].name===items[0].name):null;
 if(added.length===1||found)await actions.asset(added[0]||found);
 else toast('新增 '+added.length+' 项素材，重复文件按内容合并');
}
async function dropFiles(items){
 if(busyId||dialog.open)throw Error('请先完成或关闭当前面板，再拖入文件');
 commitInput();
 if(items.length===1&&/\.(nfilm|json)$/i.test(items[0].name))return importProject(items[0]);
 return addMedia(items);
}
const fmtSize=n=>n>=1073741824?fmt(n/1073741824)+' GB':n>=1048576?fmt(n/1048576)+' MB':Math.ceil(n/1024)+' KB';
function fileList(){
 const query=val('fileQuery').toLowerCase();
 const files=modalContext.files.filter(x=>x.path.toLowerCase().includes(query));
 $('#files').innerHTML=files.slice(0,160).map(x=>row(`<div class="grow"><b>${esc(x.name)}</b>${muted(x.root+' · '+fmtSize(x.size))}</div>`+small('fileAdd','导入',x.ticket),'item')).join('')||
 empty('未找到素材，可从设置中添加目录。');
 $('#fileCount').textContent=files.length+' 项'+(files.length>160?' · 显示前 160 项':'');
}
function snapshots(){
 const s=cur(),list=Object.hasOwn(p.takes,sid)?p.takes[sid]:[];
 modalContext.takeChoices=outputChoices();
 modal(sid+' · 候选版本','layers',flex(row(input('takeName',s.label+' · v'+p.revision)+btn('saveTake','保存当前参数','plus','pink'))+
 muted('候选保存当前镜头参数及其视频来源。场景、全片音乐和其他镜头不受影响。')+
 (list.length?list.slice().reverse().map(x=>row(`<div class="grow"><b>${esc(x.name)}</b>${muted((x.shot.replacement?'视频':MOVES[x.shot.move])+' · '+x.shot.frames+' 帧 · '+fmt(x.shot.lens)+' mm')}</div>`+btn('useTake','恢复','','light compact',x.id)+square('delTake','trash','丢弃快照',x.id),'item')).join(''):empty('还没有命名的候选。'))+
 '<hr><b>可播放的版本</b>'+modalContext.takeChoices.map((x,i)=>row(`<div class="grow">${esc(x.name)}</div>`+small('watchTake','播放',i)+(x.from?small('takeFrom','采用参数',i):''),'item')).join('')+
 muted('A/B 按镜头内帧号同步，播放重合区间。使用“采用 B”可切换到 B 的镜头参数。')),
 btn('pickMedia','导入视频','import')+btn('ab','A/B 对比','swap','primary'),590,'takes');
}
function useCandidate(s,name){
 return commitPanel(()=>edit((q,old)=>{
  saveTake(q,old,name);
  for(const c of q.comments)if(c.shot===old.id&&s.frames!==old.frames)
   c.f=clamp(Math.round(c.f*(s.frames-1)/Math.max(1,old.frames-1)),0,s.frames-1);
  q.shots[q.shots.indexOf(old)]=clipTake(old,s);
 },{msg:'已更新 '+sid+'，上一版已保留'}),()=>{closeModal();view='shot';drawViewer()});
}
function audioPanel(){
 const locked=p.locks.includes('audio');
 modal('音乐与卡点','music',flex(field('音轨',select('soundTrack',{'':'静音',builtin:'内置原创 · Pulse / 120 BPM',...assetsOf('audio')},p.audio))+
  group([field('音量 · 0–4',input('soundVolume',p.volume,'number','step=".02"')),field('偏移 / 秒 · 负数裁去开头',input('soundOffset',p.audio_offset,'number','step=".01"'))])+
  (locked?notice('音轨已锁定，请从镜头锁定面板解锁后再修改。'):muted('更换音乐或偏移后会清空旧节拍，选择“应用并分析”重新估算，可用 B 键校正。'))+
  row(btn('applySound','应用并分析','wave','pink')+btn('pickMedia','添加本地音乐','import')+(score?.bpm?tag(fmt(score.bpm)+' BPM','lilac'):''),'wrap')+
  '<hr>'+field('节拍所在帧 · 逗号分隔',area('beatList',p.beats.join(', '),'class="mono"'))+
  row(field('每镜拍数',input('beatEvery',4,'number','min="1" max="32"'))+btn('doSnap','按节拍调整镜头','beat','light'),'end')+
  muted('卡点保留全片时长，末镜吸收剩余时长。更换歌曲不会自动改动镜头。')),
  btn('close','关闭')+btn('saveSound','保存音乐与打点','check','primary'),620,'audio');
 if(locked)$$('#modalBody input,#modalBody textarea,#modalBody select,[data-act=saveSound],[data-act=doSnap],[data-act=applySound]').forEach(x=>x.disabled=true);
}
function clearOldBeats(){
 const changed=val('soundTrack')!==p.audio||num('soundOffset')!==p.audio_offset;
 $('#beatList').value=changed?'':p.beats.join(', ');
}
Object.assign(changeActions,{soundTrack:clearOldBeats,soundOffset:clearOldBeats});
function readSound(analysis=false){
 const beats=analysis?[]:val('beatList').split(/[,，\s]+/).filter(Boolean).map(Number);
 if(beats.some(x=>!Number.isInteger(x)||x<0||x>=total()))throw Error('节拍请填写全片范围内的整数帧号');
 if(!val('soundVolume')||!val('soundOffset'))throw Error('请填写音量和偏移量');
 return {volume:num('soundVolume'),audio_offset:num('soundOffset'),audio:val('soundTrack'),beats:Array.from(new Set(beats)).sort((a,b)=>a-b)};
}
async function analyzeSound(sound){
 const opts={};
 await edit(async()=>{
  const result=await task('analyze_sound','正在分析音乐，成功后一起保存…',{sound});
  opts.analysis=result.analysis;
  return result.data;
 },opts);
 if(opts.analysis)applyWave(opts.analysis,stamp());
 audioPanel();
}
let rangeCycle=0;
function rangeEditor(id,info){
 const s=cur(),same=s.replacement===id;
 const attrs='required min="0" step="any" max="'+Math.min(86400,info.duration+.00051)+'"';
 return flex(
  row('<b>素材选段</b>'+tag(fmt(info.duration,3)+' 秒 · '+fmt(info.fps,3)+' fps')+small('rangeReset','恢复整段'),'space')+
  row('<output class="mono" id="sourceClock">0.000 s</output><div class="source-track grow">'+
      input('sourceCursor',0,'range','min="0" max="'+info.duration+'" step="0.001" aria-label="素材播放位置（秒）"')+'</div>'+
      small('rangeSeek','到入点','in')+small('rangeSeek','到出点','out'))+
  group([field('入点 / 秒',row(input('sourceIn',same?s.source_in||0:0,'number',attrs)+small('rangeMark','设为入点','sourceIn'))),
         field('出点 / 秒 · 0 到片尾',row(input('sourceOut',same?s.source_out||0:0,'number',attrs)+small('rangeMark','设为出点','sourceOut')))])+
  row(btn('rangePlay','试看选段','play','light compact')+'<span id="sourceSummary" class="quiet grow"></span>')+
  field('适配镜头 '+seconds(s.frames),select('videoFit',FIT,s.fit))+
  muted('在预览中拖动播放头，再设入点或出点。出点处的画面不进入选段。成片沿用项目配乐。'));
}
function readRange(){
 const a=num('sourceIn'),b=num('sourceOut'),duration=modalContext.video.duration;
 if(!$('#sourceIn').checkValidity()||!$('#sourceOut').checkValidity()||a>=duration)
  throw Error('入点和出点须在素材时长内');
 const end=b?Math.min(b,duration):duration;
 if(end<=a)throw Error('出点必须晚于入点，填 0 表示直到片尾');
 return {a,b,end,span:end-a};
}
function rangeSummary(){
 const label=$('#sourceSummary'),apply=$('#modalFoot [data-act=useMedia]'),bar=$('.source-track');
 apply.disabled=false;label.classList.remove('bad');
 bar.style.setProperty('--start','0%');bar.style.setProperty('--end','0%');
 try{
  const {a,end,span}=readRange(),duration=cur().frames/p.fps;
  bar.style.setProperty('--start',100*a/modalContext.video.duration+'%');
  bar.style.setProperty('--end',100*end/modalContext.video.duration+'%');
  let detail='',fit=val('videoFit');
  if(fit==='trim'&&span+.00051<duration)throw Error('选段短于镜头，请改为变速、定格或循环');
  if(fit==='stretch')detail=' · 播放速度 '+fmt(span/duration,3)+'×';
  else if(span<duration)detail=fit==='loop'?' · 循环至镜尾':' · 末帧定格 '+fmt(duration-span,3)+' 秒';
  else detail=' · 使用前 '+fmt(duration,3)+' 秒';
  label.textContent='选取 '+fmt(span,3)+' 秒'+detail;
 }catch(e){label.textContent=e.message;label.classList.add('bad');apply.disabled=true}
}
function comments(){
 modalContext.noteRows=p.comments;
 modal('时间码批注','comment',flex(row(tag(sid,'rose')+tag('第 '+local()+' 帧')+tag(tc(frame)))+row(input('noteText','','text','placeholder="在当前画面记一条修改意见"')+btn('noteAdd','添加','plus','pink'))+
 (p.comments.length?p.comments.map((x,i)=>row(small('gotoNote',x.shot+' · '+tc(start(x.shot)+x.f),i)+`<span class="grow selectable">${esc(x.text)}</span>`+square('delNote','trash','删除',i),'item')).join(''):empty('按 M 可在当前帧添加批注。'))),btn('close','完成'),570,'comment');
 $('#noteText').onkeydown=e=>{
  if(e.key==='Enter'&&!e.isComposing&&!e.repeat){
   e.preventDefault();$('#modalBody [data-act=noteAdd]').click()
  }
 };
 $('#noteText').placeholder='输入批注，按 Enter 添加';
 $('#noteText').focus();
}
Object.assign(actions,{
 pickMedia:async()=>addMedia(await pick('media')),
 catalog:async()=>{
  modalContext.files=await task('index','正在索引本地素材…',{kind:'assets'});
  modal('本地素材库','folder',flex(input('fileQuery','','search','placeholder="按文件名或目录筛选"')+row('<span id="fileCount" class="grow quiet"></span>'+check('keepFile','同时复制到资料库'))+'<div class="list" id="files"></div>'),btn('settings','设置目录','settings')+btn('close','完成'),710);
  $('#fileQuery').oninput=fileList;fileList();
 },
 fileAdd:id=>addMedia([modalContext.files.find(x=>x.ticket===id)],checked('keepFile')),
 asset:async id=>{
  const x=p.assets[id],r=await task('asset','正在检查媒体…',{id});let preview='';
  if(r.image)preview=`<img class="bigPreview" src="${esc(url(r.image))}">`;
  if(r.proxy)preview=`<video class="bigPreview" id="sourcePlayer" controls src="${esc(url(r.proxy))}"></video>`;
  const name={audio:'用作音轨',glb:'设为主体',texture:'设为纹理',env:'设为环境',video:'替换 '+sid}[x.kind];
  const meta=muted(KIND[x.kind]+'  /  '+x.ext)+'<div class="selectable mono">'+esc(r.path)+'</div>'+
    (r.info?'<pre>'+esc(JSON.stringify(r.info,null,2))+'</pre>':'')+muted('SHA-256  '+x.sha);
  modal(x.name,'layers',flex(preview+(r.proxy?rangeEditor(id,r.info)+detail('媒体信息与路径',meta):meta)),
    btn('close','关闭')+(x.kind==='texture'?btn('reference','构图参考','camera','light',id):'')+btn('useMedia',name,'check','primary',id),r.proxy?740:650,'asset');
  modalContext.image=r.image;
  if(r.proxy){
   modalContext.video=r.info;
   const player=$('#sourcePlayer'),cursor=$('#sourceCursor'),clock=$('#sourceClock');
   const updateClock=()=>{cursor.value=player.currentTime;clock.textContent=player.currentTime.toFixed(3)+' s'};
   cursor.oninput=()=>{rangeCycle++;player.pause();player.currentTime=Number(cursor.value);updateClock()};
   player.ontimeupdate=player.onseeked=updateClock;
   $$('#sourceIn,#sourceOut,#videoFit').forEach(el=>el.oninput=()=>{rangeCycle++;player.pause();rangeSummary()});
   if(num('sourceIn')>0)player.currentTime=num('sourceIn');
   rangeSummary();
  }
 },
 rangeSeek:mark=>{
  const {a,end}=readRange(),player=$('#sourcePlayer');
  rangeCycle++;player.pause();player.currentTime=mark==='in'?a:end;
 },
 rangeReset:()=>{$('#sourcePlayer').pause();$('#sourceIn').value=0;$('#sourceOut').value=0;rangeSummary()},
 rangeMark:id=>{
  const player=$('#sourcePlayer');player.pause();
  $('#'+id).value=fmt(Math.min(modalContext.video.duration,player.currentTime),6);rangeSummary();
 },
 rangePlay:async()=>{
  const {a,end}=readRange(),player=$('#sourcePlayer');
  const run=++rangeCycle;
  player.currentTime=a;
  await player.play();
  function watch(){
   if(run!==rangeCycle||!dialog.open||!player.isConnected||player.paused)return;
   if(player.currentTime>=end){player.pause();player.currentTime=end;return}
   requestAnimationFrame(watch);
  }
  watch();
 },
 reference:()=>{closeModal();A.pause();if(view==='live'){view='board';drawViewer()}$('#still').hidden=false;$('#still').src=url(modalContext.image);A.hidden=true;$('#stageB').hidden=true;$('#mediaLabel').textContent='构图参考 · 不参与渲染';$('#play').disabled=true;$('#screenHint').hidden=true},
 useMedia:async id=>{
  const k=p.assets[id].kind,fit=k==='video'?val('videoFit'):null;
  const range=k==='video'?readRange():null;
  if(k==='audio')return analyzeSound({audio:id,audio_offset:0,volume:p.volume,beats:[]});
  if(range&&fit==='trim'&&range.span+.00051<cur().frames/p.fps)throw Error('选段短于镜头');
  await commitPanel(()=>edit((q,s)=>{
    if(k==='glb'){q.scene.preset=k;if(q.scene.model!==id)delete q.scene.glb_floor_percent;q.scene.model=id}
    else if(k==='video'){
     if(s.replacement===id&&s.fit===fit&&(s.source_in||0)===range.a&&(s.source_out||0)===range.b)return;
     saveTake(q,s,'替换前 · v'+q.revision);s.replacement=id;s.fit=fit;
     delete s.source_in;delete s.source_out;
     if(range.a)s.source_in=range.a;
     if(range.b)s.source_out=range.b;
    }
    else q.scene[k]=id;
  }),()=>{closeModal();toast('素材已应用，重新预演即可查看')});
 },
 takes:snapshots,ab:()=>{closeModal();actions.view('compare')},
 saveTake:()=>{const name=val('takeName').trim()||'版本 '+p.revision;return commitPanel(()=>edit((q,s)=>saveTake(q,s,name)),snapshots)},
 delTake:id=>commitPanel(()=>edit((q,s)=>{q.takes[s.id]=q.takes[s.id].filter(x=>x.id!==id)}),snapshots),
 useTake:id=>useCandidate(p.takes[sid].find(x=>x.id===id).shot,'恢复前 · v'+p.revision),
 watchTake:i=>{pinChoice('a',resolveChoice(modalContext.takeChoices,i));closeModal();actions.view('shot')},
 takeFrom:async i=>{
  const choice=resolveChoice(currentModal==='takes'?modalContext.takeChoices:viewerChoices,i);
  const owner=[p.id,p.revision,sid];let s;
  if(choice.from)s=await task('render_shot','正在读取所选版本…',{job:choice.from.job,sid},false);
  else s=choice.demo;
  if(owner[0]!==p.id||owner[1]!==p.revision||owner[2]!==sid||s.id!==sid)throw Error('镜头已改变，请重新选片');
  await useCandidate(s,'切换前 · v'+p.revision);
  if(owner[0]===p.id&&owner[2]===sid){pins[sid]={a:clipKey(choice)};drawViewer()}
 },
 chooseTake:()=>actions.takeFrom(val('compareB')),
 comment:comments,noteAdd:async()=>{
  const text=val('noteText').trim(),obj={shot:sid,f:local(),text};
  if(!text)throw Error('请输入批注内容');
  await commitPanel(()=>edit((q,s)=>{
   if(!s)throw Error('镜头已移除，请重新选择');
   q.comments.push({...obj,f:Math.min(obj.f,s.frames-1)})
  }),comments)
 },
 delNote:i=>{
  const rows=modalContext.noteRows;
  return commitPanel(()=>edit(q=>{checkRow(q.comments,rows,i);q.comments.splice(i,1)}),comments)
 },
 gotoNote:(i,source)=>{
  // Only the modal has a snapshot. Timeline markers follow the current revision.
  if(!source?.closest('#markers'))checkRow(p.comments,modalContext.noteRows,i);
  const x=p.comments[i];
  if(!x||!which(x.shot))throw Error('批注所在镜头已移除');
  if(dialog.open)closeModal();
  setShot(x.shot,{position:x.f,scroll:true});
 },
 audio:audioPanel,beat:()=>{
  const at=frame;
  return edit(q=>{toggle(q.beats,at);q.beats.sort((a,b)=>a-b)})
 },
 applySound:()=>analyzeSound(readSound(true)),
 saveSound:()=>{const d=readSound();return commitPanel(()=>edit(q=>{Object.assign(q,d)}))},
 doSnap:async()=>{
  const sound=readSound(),every=num('beatEvery');
  await commitPanel(()=>edit(()=>call('snap',{every,sound})))
 }
});

const RATIOS=['original','16:9','9:16','1:1','4:5','4:3'];
async function exportPanel(preview=false,section=null){
 const active=beginPanelRead(),id=sid;
 commitInput();
 await saveChain;
 if(!active()||sid!==id)return;
 if(saveFault)return actions.saveIssue();
 const scope=['live','shot','compare'].includes(view)&&preview?'shot':'full';
 modal(preview?'自定义预演':'渲染与导出','export',flex(
  group([field('交付内容',select('outMode',{movie:'MP4 影片 + 逐镜素材',boards:'分镜表 + 首中尾帧',frame:'当前帧 · '+sid+' / '+local(),scene:'可编辑场景 · Blender'},'movie')),
   field('范围',select('outScope',{full:'全片 · '+total()+' 帧',shot:'当前镜头 · '+sid,section:'当前镜头的一段'},scope))])+
  `<div id="outSection" hidden>${group([field('起始帧',input('outFirst',0,'number','min="0" required')),field('结束帧 · 不包含',input('outLast',cur().frames,'number','min="1" required'))])}</div>`+
  group([field('质量',select('outQuality',QUALITIES,preview?'draft':'final')),field('采样覆盖 · 0 跟随质量',input('outSamples',0,'number','min="0" max="1024" required'))])+
  group([field('渲染器',select('outEngine',ENGINES,cfg.values.engine||'cycles')),field('Cycles 设备',select('outDevice',DEVICES,cfg.values.device||'AUTO'))])+
  '<b>输出画幅</b>'+row(RATIOS.map((r,i)=>check('ratio'+i,i?r:'原始 · '+p.width+' × '+p.height,!i)).join(''),'wrap')+
  '<div class="callout" id="outSummary" role="status"></div>'+
  field('分层通道 · 纯几何，不含布景',select('outLayers',{none:'不输出',key:'首中尾 · 深度 / 法线 / 遮罩 / 运动矢量',all:'每帧分层 · 占用较多磁盘'},'none'))+
  row(check('outKeep','保留 RGB 序列')+check('outGLB','额外导出主体 GLB',false),'wrap')+
  muted('按画幅顺序执行。每次创建独立成果目录，包含可编辑 .blend 和本次项目快照。替换视频只参与动态影片，控制图来自原 3D 场景。')+
  `<div class="callout">${row('<b>仅交付项目</b><span class="grow"></span>'+small('handoff','精简工程 / 字幕 / 完整备份'))}查看会随包带走的素材，或单独导出 SRT 落版字幕。工程包不包含模型权重。</div>`
 ),btn('outputs','成果库','folder')+btn('handoff','交付文件','layers')+btn('close','取消')+btn('outRun','加入渲染队列','clap','primary'),680,'export');
 $$('#modalBody input,#modalBody select').forEach(el=>el.addEventListener('input',outVisibility));
 if(section){
  $('#outScope').value='section';$('#outFirst').value=section[0];$('#outLast').value=section[1];
 }
 outVisibility();
}
function outVisibility(){
 const mode=val('outMode'),scope=$('#outScope');
 scope.querySelector('[value="section"]').disabled=mode!=='movie';
 if(mode==='frame'||mode!=='movie'&&scope.value==='section'){
  if(scope.value!=='shot')scope.dataset.restore=scope.value;
  scope.value='shot';
 }else if(scope.dataset.restore&&scope.value==='shot'&&(mode==='movie'||scope.dataset.restore==='full')){
  scope.value=scope.dataset.restore;delete scope.dataset.restore;
 }else if(scope.value==='full')delete scope.dataset.restore;
 $('#outSection').hidden=mode!=='movie'||scope.value!=='section';
 scope.disabled=mode==='frame';
 $('#outLayers').disabled=mode==='scene';$('#outKeep').disabled=mode!=='movie';
 $('#outDevice').disabled=val('outEngine')==='eevee';
 const note=$('#outSummary'),button=$('[data-act=outRun]');
 try{
  const opts=collectJob(),shots=opts.ids?[cur()]:p.shots;
  const range=opts.section;
  const subject=range?sid+' 第 '+range[0]+'–'+(range[1]-1)+' 帧':mode==='frame'?sid+' 第 '+opts.frame+' 帧':opts.ids?sid:'全片 '+shots.length+' 镜';
  const frames=range?range[1]-range[0]:shots.reduce((n,x)=>n+x.frames,0);
  const amount=mode==='movie'?frames+' 帧 · '+seconds(frames):mode==='scene'?shots.length+' 个场景':mode==='frame'?'1 帧':shots.reduce((n,x)=>n+Math.min(x.frames,3),0)+' 张分镜';
  note.textContent=subject+'　·　'+opts.ratios.length+' 个画幅，每个画幅 '+amount;
  note.className='callout';button.disabled=false;
 }catch(e){
  note.textContent=e.message;note.className='notice';button.disabled=true;
 }
}
function collectJob(){
 const mode=val('outMode'),scope=val('outScope');
 const samples=$('#outSamples').valueAsNumber;
 if(!Number.isInteger(samples)||samples<0||samples>1024)throw Error('采样数请填 0 到 1024 的整数，填 0 跟随质量。');
 const opts={mode,quality:val('outQuality'),samples:num('outSamples'),engine:val('outEngine'),device:val('outDevice'),
 ids:mode==='frame'||scope!=='full'?[sid]:null,ratios:RATIOS.filter((r,i)=>checked('ratio'+i)),
 controls:mode==='scene'?false:({key:true,all:'all',none:false})[val('outLayers')],glb:checked('outGLB'),keep_frames:mode==='movie'&&checked('outKeep')};
 if(!opts.ratios.length)throw Error('至少选择一种画幅');
 if(mode==='frame')opts.frame=local();
 if(mode==='movie'&&scope==='section'){
  opts.section=[$('#outFirst').valueAsNumber,$('#outLast').valueAsNumber];
  if(!opts.section.every(Number.isInteger)||opts.section[0]<0||opts.section[0]>=opts.section[1]||opts.section[1]>cur().frames)throw Error('请填写完整整数区间。起始帧从 0 开始，结束帧须大于起始帧且不超过 '+cur().frames+'。');
 }
 return opts;
}
function viewReport(job,back='outputs'){
 const r=reports.find(x=>x.job===job);
 if(!r)throw Error('该成果已移走或不在当前列表，请刷新成果库');
 const info=r.qc?.streams;
 const body=flex(row(tag('v'+r.revision,'rose')+tag(r.params.w+' × '+r.params.h)+tag(r.params.fps+' fps')+tag(r.params.engine+' / '+r.params.samples+' 采样'))+
  (r.proxy?`<video class="bigPreview" src="${esc(url(r.proxy))}" controls></video>`:r.board?`<img class="bigPreview" src="${esc(url(r.board))}">`:'')+
  (info?`<div class="callout">${esc(info.format+'  ·  解码 '+info.decoded+' 帧  ·  '+fmt(info.duration)+' s  ·  '+(info.audio?info.audio+' / '+fmt(info.audio_duration)+' s':'无音轨'))}<br>${esc(r.qc.visual_review)}</div>`+
  (r.qc.findings?.length?'<pre>'+esc(JSON.stringify(r.qc.findings,null,2))+'</pre>':''):'')+
  (r.missing?.length?notice('缺件 '+r.missing.join(', ')):'')+
  (r.missing_files?.length?notice('成果文件缺失 '+r.missing_files.join('、')):'')+
  (r.needs_proxy?notice('预览缓存缺失。可以直接从现有 MP4 恢复，不重新渲染场景。'):'')+
  r.shots.map(s=>`<div class="item"><div class="grow"><b>${esc(s.id)} · ${s.source==='replacement'?'替换视频':esc(s.engine.device||'本地')} </b>${muted('新渲 '+s.rendered+' 帧  ·  复用 '+s.reused+' 帧 · '+s.elapsed+' s')}
   ${s.controls_rendered||s.controls_reused?muted('分层新渲 '+s.controls_rendered+' 帧  ·  复用 '+s.controls_reused+' 帧'):''}
   ${s.warnings?.count?notice('构图检查提示 '+s.warnings.count+' 项')+row((s.warnings.first||[]).slice(0,4).map(w=>small('warningFrame',(w.type==='camera_step'?'机位或焦距突变':'机位接近边界')+' · 第 '+w.frame+' 帧',s.id+'|'+w.frame)).join(''),'wrap'):''}</div>
   ${s.proxy&&which(s.id)?small('playShot','预览',job+'|'+s.id):''}${s.stills.length&&which(s.id)?small('lookStills','查看分层',job+'|'+s.id):''}</div>`).join('')+
   `<div class="mono selectable">${esc(r.folder)}</div>`);
 modal(MODES[r.mode]+' · '+job,'clap',body,btn(back==='jobs'?'jobs':'outputs','返回')+(r.mode==='movie'?btn('restorePreview','重建预览','history','light',job):'')+btn('folder','打开成果目录','folder','primary',job),790,'viewReport');
}
function resultLinks(job){
 const ids=job.results||[],ratios=job.options.ratios||['original'];
 if(!ids.length)return '';
 const links=ids.map((id,i)=>{
  const ratio=ratios[i],label=ratio==='original'?'原画幅':ratio;
  return small('jobReport',ratios.length===1?'查看':label+(job.retained?.includes(ratio)?' · 沿用':''),id)
 });
 return row(links.join(''),'wrap')
}
function contact(){
 const square=p.shots.length===4&&p.shots.every(s=>s.frames===1);
 const list=(square?'<div class="fourGrid">':'')+p.shots.map(s=>`<div><b>${esc(s.id+'  '+s.label)}</b><div class="mini" style="--count:${Math.min(3,s.frames)}">${boardPositions(s).map(i=>{
  const x=poster(s.id,i,boardLayer,true);if(!x)return empty('请先拍摄控制图');
  return `<figure data-act="lookFrame" data-v="${s.id}|${i}|${esc(x.report?.job||'')}"><img src="${esc(x.path)}"><figcaption>${esc(x.name)}</figcaption></figure>`
 }).join('')}</div></div>`).join('')+(square?'</div>':'');
 modal('分镜总览','grid',flex(seg('boardType',{stills:'画面',depth:'深度',normal:'法线',mask:'遮罩',motion:'运动矢量'},boardLayer)+(boardLayer==='motion'?muted('当前像素到下一帧的位移。颜色表示方向，越亮越快，静止及背景为黑色。原始四通道保存在 EXR。'):'')+list),btn('close','返回')+btn('controlJob','渲染含控制图的分镜表','grid','primary'),1080,'contact');
}
Object.assign(changeActions,{outScope:outVisibility,outEngine:outVisibility,outMode:outVisibility});
Object.assign(actions,{
 export:()=>exportPanel(false),options:()=>exportPanel(true),outRun:()=>render(collectJob()),
 pack:async format=>{
  await saveChain;
  const review=modalContext.handoff;
  if(currentModal==='handoff'&&(!review||review.project!==p.id||review.revision!==p.revision))throw Error('项目已改变，请重新检查交付内容');
  const dest=await task('export','正在导出并检查文件…',{format},false);
  modal('已导出项目','check',flex(muted(deliveryText[format])+
  `<div class="mono selectable" id="packagePath">${esc(dest)}</div>`),btn('clipboard','复制路径','copy','light','packagePath')+btn('folder','打开目录','folder','primary',dest.split(/[\\/]/).at(-2)));
 },
 outputs:async()=>{
  const active=beginPanelRead();
  if(!await readReports()||!active())return;
  const list=reports.filter(r=>r.state==='done').map(r=>row(`<div class="grow"><b>${MODES[r.mode]}  ·  v${r.revision}  ·  ${r.params.w} × ${r.params.h}</b>
   ${muted(r.job+'  ·  '+r.shots.length+' 镜  ·  新渲 '+r.rendered+' / 复用 '+r.reused+' 帧')}</div>`+
   (r.needs_proxy?small('restorePreview','恢复预览',r.job):'')+small('viewReport','详情',r.job)+square('folder','folder','打开目录',r.job),'item')).join('');
  modal('成果库','folder',flex(muted('当前项目最近 40 个批次，含 Agent 在此资料库生成的成果。')+(list||empty('还没有完成的任务，先试拍一帧。'))),btn('folder','项目成果目录','folder')+btn('export','导出','export','primary'),680,'outputs');
 },
 viewReport,
 restorePreview:async job=>{
  const id=p.id,r=await task('restore_preview','正在从本地 MP4 重建播放预览…',{job});
  if(p.id!==id)return;
  reports=reports.map(item=>item.job===job?r:item);
  selectedRender=job;drawAll();viewReport(job);toast('已重建可用片段的预览');
 },
 warningFrame:arg=>{const [id,f]=arg.split('|');if(!which(id))throw Error('当前版本中没有该镜头');closeModal();setShot(id,{position:Number(f),scroll:true});inspectorTab='cam';drawInspector()},
 playShot:arg=>{
  const [job,id]=arg.split('|'),choice=outputChoices(id).find(x=>x.from?.job===job);
  if(!which(id)||!choice)throw Error('当前镜头长度、帧率或预览文件已变化，可直接打开成果目录查看原片');
  view='shot';closeModal();pins[id]={a:clipKey(choice)};setShot(id,{position:choice.info.frames[0],scroll:true});drawViewer()
 },
 lookStills:arg=>{
  const [job,id]=arg.split('|'),s=which(id);
  const position=preferredStill(s,reports.find(r=>r.job===job)?.shots.find(x=>x.id===id));
  if(position===null)throw Error('此批次的画面已缺失或超出当前镜头长度，请打开成果目录查看原图');
  selectedRender=job;boardLayer='stills';view='board';closeModal();setShot(id,{position,scroll:true})
 },
 jobs:async()=>{
  const active=beginPanelRead();
  const list=await call('jobs');
  if(!active())return;
  const waiting=[...pendingJobs.values()];
  const elsewhere=Object.values(jobs).filter(j=>j.project!==p.id&&['running','queued'].includes(j.state));
  modal('渲染队列','stack',flex(`<div class="callout" id="jobLive">${esc($('#status').textContent)}</div>`+
  waiting.map(j=>row(`<span class="grow">${esc(j.name)} · ${MODES[j.options.mode]||'续渲'}</span>`+tag(j.stopping?'正在停止':j.sent?'正在提交':'等待保存')+(j.stopping?'':small('stopOther','取消',j.id)),'item')).join('')+
  (elsewhere.length?'<b>其他工程 · 本窗口</b>'+elsewhere.map(j=>row(`<span class="grow">${esc(j.name||j.project)} · ${MODES[j.options.mode]} · v${j.revision}</span>`+tag(JOBS[j.state])+small('stopOther','停止',j.id),'item')).join(''):'')+
  '<b>当前工程 · '+esc(p.name)+'</b>'+
  (list.map(j=>row(`<div class="grow"><b>${MODES[j.options.mode||'movie']}  ·  v${j.revision} · ${esc(JOBS[j.state]||j.state)}</b>
    ${muted(date(j.created)+' · '+(j.options.ids?.join(', ')||'全片')+(j.options.section?' · 第 '+j.options.section[0]+'–'+(j.options.section[1]-1)+' 帧':'')+' · '+QUALITIES[j.options.quality||'preview'])}
    ${resultLinks(j)}${j.error?`<details><summary>查看原因</summary><pre>${esc(j.error)}</pre></details>`:''}</div>`+
   (j.external?tag('其他窗口执行中'):j.continued?tag('已续渲'):j.state==='done'?'':['running','queued'].includes(j.state)?(jobs[j.id]?.stopping?tag('正在停止'):small('cancelJob','停止',j.id)):small('retry','续渲',j.id)),'item')).join('')||(waiting.some(j=>j.project===p.id)?'':empty('这个工程还没有任务。')))+
   muted('停止会保留已生成的帧。续渲使用原修订，已完成且文件齐全的画幅会沿用，其余画幅单独导出。')),
   btn('jobs','刷新','history')+btn('outputs','成果库','folder')+btn('close','完成','','primary'),680,'jobs');
 },
 jobReport:async id=>{
  const active=beginPanelRead();
  const report=await call('report',{job:id});
  if(!active()||currentModal!=='jobs')return;
  const i=reports.findIndex(x=>x.job===id);
  if(i>=0)reports[i]=report;else reports.push(report);
  viewReport(id,'jobs')
 },
 stopOther:stopJob,
 cancelJob:cancelLocal,
 retry:retry=>render({retry}),
 contact,boardType:id=>{boardLayer=id;contact()},
 controlJob:()=>render({mode:'boards',quality:'draft',controls:true}),
 lookFrame:arg=>{const [id,i,job]=arg.split('|');closeModal();selectedRender=job||'';view='board';setShot(id);actions.stillPos(i)}
});
