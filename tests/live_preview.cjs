// Run with Node 20+ using node --test tests/live_preview.cjs. No desktop or GPU required.
'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const scene=require('../studio/live_scene.js')();
const raster=require('../studio/live_raster.js')(scene);
const shot={
 id:'S01',frames:96,hold:0,move:'dolly',keys:[],ease:'linear',
 az:-42,end_az:-7,distance:9.7,end_distance:6.5,elevation:16,end_elevation:29,
 target:1.4,end_target:1.2,lens:49,end_lens:55,roll:0,end_roll:12,focus:0,end_focus:0,
 aperture:0,shift:0,shift_y:0,spin:0,spin_end:13,lift:0,lift_end:.1,object_track:[],
 light_level:1,rim:1,lighting:'edge',hue:'#fff0e6',light_angle:115,end_light_angle:42
};
const stage={preset:'headphones',props:[],palette:'pearl',backdrop:'#f8e7dc',floor:'#b65792',accent:'#f3a6a8',
 show_stage:true,scale:1,roughness:.32,color:'AgX',x:0,y:0,z:0,yaw:0};
const render=(s={},g={},frame=48,fine=false,w=256,h=144)=>raster.render({
 s:{...shot,...s},g:{...stage,...g},frame,w,h,fine
});
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,`${a} not close to ${b}`);
const compare=(a,b,label,min=12)=>{
 assert.equal(a.length,b.length);
 let changed=0;
 for(let i=0;i<a.length;i+=4){
  assert.equal(a[i+3],255);
  if(Math.max(...[0,1,2].map(k=>Math.abs(a[i+k]-b[i+k])))>=2)changed++;
 }
 assert.ok(changed>=min,`${label} only changed ${changed} pixels`);
};
test('endpoints, curve, keys, holds, fixed camera and moving light',()=>{
 const a=scene.pose(shot,0),b=scene.pose(shot,95);
 near(a.distance,9.7);near(b.distance,6.5);near(a.lens,49);near(b.lens,55);
 const keyed={...shot,keys:[{f:0,lens:10},{f:60,lens:100},{f:95,lens:110}],hold:35};
 near(scene.pose(keyed,30).lens,55);
 near(scene.pose(keyed,95).lens,100);
 for(const ease of ['linear','ease_in','ease_out','smoother','smooth']){
  const c=scene.pose({...shot,ease,curve_end:.8},95);
  near(c.lens,b.lens);near(c.distance,b.distance);
  near(scene.dot(c.forward,c.vertical),0);near(scene.dot(c.vertical,c.right),0);
  near(Math.hypot(...c.right),1);
 }
 const fixed=scene.pose({...shot,move:'still'},95);
 assert.deepEqual(fixed.eye,a.eye);assert.notDeepEqual(fixed.light,a.light);
 near(scene.pose({...shot,frames:1},0).lens,49);
});
test('rail endpoints, collision and an independent object track',()=>{
 const path={...shot,move:'path',rail:[[1,-5,2],[0,1,2],[2,1,4]],aim:[[0,0,1]],hold:15};
 assert.deepEqual(scene.pose(path,95).eye,[2,1,4]);
 assert.throws(()=>scene.pose({...path,rail:path.aim},1),/重合/);
 const s={...shot,hold:55,object_track:[{f:20,location:[0,0,0]},{f:80,location:[0,0,3]}]};
 const pose=scene.pose(s,50);
 assert.equal(pose.at,40);
 near(scene.point(scene.transforms(stage,s,pose)[1],[0,0,0])[2],1.5);
});
test('camera, lighting, animation and scene changes affect pixels',()=>{
 const source=render().pixels;
 for(const [k,value] of Object.entries({
  az:40,end_az:50,elevation:36,end_elevation:54,distance:6,end_distance:15,target:2.5,end_target:2.9,
  lens:81,end_lens:90,roll:-36,end_roll:50,shift:.13,shift_y:.11,light_level:.2,rim:4,light_angle:0,
  end_light_angle:-122,hue:'#6735ff',spin:65,spin_end:96,lift:.6,lift_end:.8,hold:40,ease:'ease_in'
 }))compare(source,render({[k]:value}).pixels,k);
 for(const [k,value] of Object.entries({
  x:.5,y:.6,z:.7,yaw:57,scale:.5,accent:'#111776',roughness:.86,backdrop:'#891345',show_stage:false,color:'Standard'
 }))compare(source,render({},{[k]:value}).pixels,k);
 const styles=['soft','edge','neon','sun','low'].map(lighting=>render({lighting}).pixels);
 for(let i=1;i<styles.length;i++)compare(styles[i-1],styles[i],'lighting '+i);
 const sharp=render({}, {},0,true).pixels;
 compare(sharp,render({focus:-8,aperture:.5},{},0,true).pixels,'depth of field');
});
test('portrait, extreme close-up, all built-in subjects and props',()=>{
 for(const preset of ['headphones','gallery','sculpture','primitives']){
  const r=render({},{preset},26,true,162,288);
  assert.equal(r.pixels.length,162*288*4);
  assert.ok(r.faces>1000&&new Set(r.pixels).size>25);
 }
 const props=['cube','ring','arch','disc','rod','cone','bead'].map((shape,i)=>({
  shape,size:[.5,.5,.5],color:'#994466',location:[(i-3)*.45,0,1],rotation:[0,0,22],track:[]
 }));
 const p=render({},{preset:'primitives',props},0);
 const q=render({},{preset:'primitives',props:props.map(x=>({...x,color:'#23abca'}))},0);
 compare(p.pixels,q.pixels,'props');
 const nearPlane=render({distance:.05,lens:200},{},0,false,240,240);
 assert.equal(nearPlane.pixels.length,240*240*4);
});
test('releasing asset IDs invalidates the cached proxy and texture',()=>{
 const g={texture:'A1'},base=render({},g);
 assert.ok(base.notes.some(n=>n.includes('贴图')));
 raster.supply('A1',{maps:[{w:1,h:1,data:Buffer.from([20,20,230]).toString('base64')}]});
 const textured=render({},g);
 compare(base.pixels,textured.pixels,'texture');
 assert.deepEqual(textured.notes,[]);
 raster.retain([]);
 assert.deepEqual(render({},g).pixels,base.pixels);
 const model={model:'M',preset:'glb'};
 const waiting=render({},model);
 assert.ok(waiting.notes.some(n=>n.includes('模型')));
 raster.supply('M@0',{error:'模型不可用'});
 assert.deepEqual(render({},model).notes,['模型不可用']);
});
