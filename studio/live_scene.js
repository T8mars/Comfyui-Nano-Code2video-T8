'use strict';

// Pure scene math, also used inside the offline software renderer. Coordinates are
// Blender world metres (Z up). Camera animation follows nano_film/blender_scene.py.
function studioLiveScene() {
 const {sin,cos,hypot,PI,min,max}=Math, RAD=PI/180, TAU=PI*2;
 const mix=(x,y,t)=>x+(y-x)*t;
 const add=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]];
 const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
 const mul=(a,k)=>[a[0]*k,a[1]*k,a[2]*k];
 const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
 const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
 const unit=a=>mul(a,1/(hypot(...a)||1));
 const up=[0,0,1], origin=[0,0,0], one=[1,1,1];

 function ease(t,type){
  switch(type){
   case 'smooth':return t*t*(3-2*t);
   case 'smoother':return t*t*t*(t*(t*6-15)+10);
   case 'ease_in':return t*t;
   case 'ease_out':return t*(2-t);
   default:return t;
  }
 }

 function sample(keys,name,f,fallback){
  let prev=null;
  for(const key of keys||[]){
   if(key[name]===undefined)continue;
   if(key.f>=f){
    if(!prev)return key[name];
    const t=(f-prev.f)/(key.f-prev.f);
    return Array.isArray(key[name]) ? key[name].map((x,i)=>mix(prev[name][i],x,t)) : mix(prev[name],key[name],t);
   }
   prev=key;
  }
  return prev ? prev[name] : fallback;
 }

 function rail(points,u){
  const end=points.length-1;
  if(!end)return points[0];
  if(end===1)return points[0].map((x,i)=>mix(x,points[1][i],u));
  const i=min(end-1,Math.floor(end*u)),t=u*end-i;
  return [0,1,2].map(j=>{
   const a=points[max(0,i-1)][j],b=points[i][j],c=points[i+1][j],d=points[min(i+2,end)][j];
   return (2*b+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t)*0.5;
  });
 }

 function pose(s,f){
  const end=max(0,s.frames-1-s.hold),at=min(end,max(f,0)),phase=s.curve_end??1;
  const t=end?ease(at/end*phase,s.ease)/ease(phase,s.ease):0;
  // A fixed camera still allows moving the key light and the subject.
  const u=s.move==='still'?0:t;
  const val=k=>sample(s.keys,k,at,mix(s[k],s['end_'+k],u));
  const a=val('az')*RAD,e=val('elevation')*RAD,d=val('distance'),roll=val('roll')*RAD;
  const target=s.move==='path'?rail(s.aim,u):[0,0,val('target')];
  const eye=s.move==='path'?rail(s.rail,u):add(target,[d*sin(a)*cos(e),-d*cos(a)*cos(e),d*sin(e)]);
  const delta=sub(target,eye),distance=hypot(...delta);
  if(!Number.isFinite(distance)||distance<0.01)throw Error('相机与目标重合，请调整机位或轨道');
  const forward=unit(delta);
  let right=unit(cross(forward,up));
  if(hypot(...right)<1e-6)right=[1,0,0];
  right=add(mul(right,cos(roll)),mul(cross(right,forward),sin(roll)));
  const vertical=cross(right,forward);
  const angle=mix(s.light_angle,s.end_light_angle,t)*RAD;
  return {eye,target,forward,right,vertical,distance,t,at,az:s.move==='path'?Math.atan2(eye[0],-eye[1])/RAD:a/RAD,
   lens:val('lens'),roll:val('roll'),focus:val('focus'),
   light:[4*sin(angle),-4*cos(angle),5.1], frame:f};
 }

 // Row-major affine matrices, with XYZ Euler rotations in degrees.
 function transform(t=origin,r=origin,s=one){
  const a=r[0]*RAD,b=r[1]*RAD,c=r[2]*RAD,x=cos(a),y=cos(b),z=cos(c),u=sin(a),v=sin(b),w=sin(c);
  return [z*y*s[0],(z*v*u-w*x)*s[1],(z*v*x+w*u)*s[2],t[0],
          w*y*s[0],(w*v*u+z*x)*s[1],(w*v*x-z*u)*s[2],t[1],
          -v*s[0],y*u*s[1],y*x*s[2],t[2]];
 }
 function combine(a,b){
  const m=[];
  for(let i=0;i<12;i+=4)for(let j=0;j<4;j++){
   m.push(a[i]*b[j]+a[i+1]*b[4+j]+a[i+2]*b[8+j]+(j===3?a[i+3]:0));
  }
  return m;
 }
 const point=(m,p)=>[0,4,8].map(i=>m[i]*p[0]+m[i+1]*p[1]+m[i+2]*p[2]+m[i+3]);
 function transforms(g,s,c){
  const anim=(track,loc,rot,scale)=>transform(
     sample(track,'location',c.frame,loc), sample(track,'rotation',c.frame,rot),
     mul(scale,sample(track,'scale',c.frame,1)));
  const root=anim(s.object_track,[0,0,mix(s.lift,s.lift_end,c.t)],[0,0,mix(s.spin,s.spin_end,c.t)],one);
  const body=combine(root,transform([g.x,g.y,g.z],[0,0,g.yaw],mul(one,g.scale)));
  return [transform(),body,...g.props.map(p=>combine(body,anim(p.track,p.location,p.rotation,
   p.shape==='arch'||p.shape==='glb'?p.size:one)))];
 }
 // Indexed parametric surfaces store position, unit normal and UV per vertex.
 function grid(n,m,at){
  const v=new Float32Array(8*(n+1)*(m+1)),t=new Uint32Array(6*n*m);
  let a=0,b=0;
  for(let j=0;j<=m;j++)for(let i=0;i<=n;i++){
   const u=i/n,w=j/m,pt=at(u,w,i,j);
   v.set(pt,a);v[a+6]=u;v[a+7]=w;a+=8;
   if(i<n&&j<m){
    const k=j*(n+1)+i;
    t[b++]=k;t[b++]=k+1;t[b++]=k+n+1;
    t[b++]=k+n+1;t[b++]=k+1;t[b++]=k+n+2;
   }
  }
  return {v,t};
 }

 function sphere([a,b,c],n){
  return grid(n,Math.ceil(n/2),(u,w)=>{
   const x=cos(TAU*u)*sin(PI*w),y=sin(TAU*u)*sin(PI*w),z=cos(PI*w);
   return [a*x/2,b*y/2,c*z/2,...unit([x/a,y/b,z/c])];
  });
 }

 function ring([a,b,c],n,m){
  return grid(n,m,(u,w)=>{
   const x=cos(TAU*u),y=sin(TAU*u),z=cos(TAU*w),r=.442+.058*z;
   return [r*a*x,r*b*y,.058*c*sin(TAU*w),...unit([z*x/a,z*y/b,sin(TAU*w)/c])];
  });
 }

 function roundBox(size,bevel,steps){
  const halves=mul(size,.5),radius=min(...halves,bevel),inner=halves.map(x=>x-radius);
  const axis=halves.map((l,i)=>{
   if(!radius)return [-l,l];
   const half=Array.from({length:steps+1},(_,j)=>inner[i]+radius*j/steps);
   return half.map(x=>-x).reverse().concat(half);
  });
  const sides=[];
  for(let i=0;i<3;i++)for(const sign of [-1,1]){
   const j=(i+1)%3,k=(i+2)%3;
   sides.push(grid(axis[j].length-1,axis[k].length-1,(_u,_v,a,b)=>{
    const p=[];p[i]=halves[i]*sign;p[j]=axis[j][a];p[k]=axis[k][b];
    const q=p.map((v,n)=>max(-inner[n],min(v,inner[n])));
    let normal=unit(sub(p,q));if(!radius)normal[i]=sign;
    return [...add(q,mul(normal,radius)),...normal];
   }));
  }
  return sides;
 }

 function cylinder([a,b,c],radius,cone,n,k){
  const rx=a*.5,ry=b*.5,h=c*.5,r=min(radius,rx*.995,ry*.995,h*.995);
  const profile=[];
  for(const sign of [-1,1]){
   const x=cone&&sign>0?rx*.02:rx,y=cone&&sign>0?ry*.02:ry;
   const cap=[0,0,h*sign,0,sign];
   if(sign===-1)profile.push(cap);
   for(let j=0;j<=k;j++){
    const angle=sign*PI*.5*(sign===1?j/k:1-j/k);
    profile.push([x-r*(1-cos(angle)),y-r*(1-cos(angle)),sign*(h-r)+r*sin(angle),cos(angle),sin(angle)]);
   }
   if(sign===1)profile.push(cap);
  }
  return grid(n,profile.length-1,(u,w,i,j)=>{
   const [x,y,z,nx,nz]=profile[j],co=cos(u*TAU),si=sin(u*TAU);
   return [co*x,si*y,z,...unit([co*nx*ry/rx,si*nx,nz+(cone ? .98*ry/c*nx:0)])];
  });
 }

 function band(r,z,depth,lo,hi,thick,offset,n,steps){
  const profile=[],b=min(thick*.48,depth*.41);
  for(let k=0;k<4;k++)for(let j=0;j<=steps;j++){
   const t=(k+j/steps)*PI/2,x=cos(t),y=sin(t);
   profile.push([(k===0||k===3?thick-b:b)+b*x,(k<2?1:-1)*(depth*.5-b)+b*y,x,y]);
  }
  profile.push(profile[0]);
  const shell=grid(n,profile.length-1,(u,w,i,j)=>{
   const [dr,dy,nx,ny]=profile[j],angle=RAD*mix(lo,hi,u),x=cos(angle),y=sin(angle);
   return [(r+dr)*x,offset+dy,z+(r+dr)*y,nx*x,ny,nx*y];
  });
  const cap=(angle,dir)=>grid(1,profile.length-1,(u,w,i,j)=>{
   const [dr,dy]=profile[j],x=cos(angle),y=sin(angle),a=r+mix(thick*.5,dr,u);
   return [a*x,offset+dy*u,z+a*y,-y*dir,0,x*dir];
  });
  return [shell,cap(lo*RAD,-1),cap(hi*RAD,1)];
 }

 function tube(path,radius,n,k,axis,closed=true){
  const rings=[];
  for(let i=0;i<=n;i++){
   const t=i/n;
   const d=unit(sub(path(closed?t+.0001:min(1,t+.0001)),path(closed?t-.0001:max(0,t-.0001))));
   const a=unit(cross(d,axis)),b=cross(d,a);
   rings.push([path(t),a,b]);
  }
  return grid(n,k,(u,v,i)=>{
   const [p,a,b]=rings[i],normal=add(mul(a,cos(v*TAU)),mul(b,sin(v*TAU)));
   return [...add(p,mul(normal,radius)),...normal];
  });
 }

 function cove(n,k){
  const prof=[[0,-.01,0,1],[4,-.01,0,1]];
  for(let i=0;i<=k;i++){
   const t=i*PI/2/k;
   prof.push([10+5*sin(t),4.99-5*cos(t),-sin(t),cos(t)]);
  }
  prof.push([15,30,-1,0]);
  return grid(n,prof.length-1,(u,w,i,j)=>{
   const [r,z,a,b]=prof[j],x=cos(TAU*u),y=sin(TAU*u);
   return [x*r,y*r,z,a*x,a*y,b];
  });
 }

 function build(g,assets,fine){
  const meshes=[],warn=new Set(),I=transform();
  const busy=g.props.length>20;
  const steps=fine?4:2,radial=fine?64:28,tubes=fine?12:6;
  const put=(surface,mat,group=1,local=I,shadow=true)=>{
   for(const mesh of Array.isArray(surface)?surface:[surface]){
    meshes.push({...mesh,mat,group,local,shadow});
   }
  };
  function form(shape,pos,size,mat,group=1,r=0,rot=origin,parent=I,shadow=true){
   const compact=busy&&group>=2;
   const count=compact?(fine?28:16):radial,bevel=compact?2:steps;
   const n=max(fine?16:8,Math.round(min(1,max(...size)*1.8)*count));
   const surface=shape==='cube'?roundBox(size,r,bevel):
     shape==='ring'?ring(size,count,compact?8:fine?18:9):shape==='bead'?sphere(size,n):
     cylinder(size,r,shape==='cone',n,r?bevel:1);
   put(surface,mat,group,combine(parent,transform(pos,rot)),shadow);
  }

  function headphones(){
   const arc=(mat,r,depth,l,h,thick,y=0)=>put(band(r,1.47,depth,l,h,thick,y,
    max(8,Math.round((h-l)*(fine ? .4:.16))),steps),mat);
   arc('accent',1.057,.392,-4,184,.096);
   arc('soft',.964,.346,19,161,.098);
   for(const [a,b] of [[-2,28],[152,182]])arc('metal',1.045,.36,a,b,.08);
   for(const y of [-.185,.185])arc('copper',1.088,.022,3,177,.02,y);
   for(const side of [-1,1]){
    const m=transform([side*.966,0,.783],[0,9*side,side>0?-18:198]);
    const pad=(x,r,d,mat,b=.02,y=0,z=0)=>form('disc',[x,y,z],[r*1.23,r,d],mat,1,b,[0,90,0],m);
    const seam=(x,r,rad,mat)=>put(tube(t=>[x,r*cos(t*TAU),1.23*r*sin(t*TAU)],rad,radial,tubes,[1,0,0]),mat,1,m);
    pad(-.149,.71,.048,'inner');
    put(grid(radial,fine?24:12,(u,v)=>{
     const a=TAU*u,b=TAU*v,x=cos(b),y=sin(b);
     return [-.238+.156*y,(.364+.135*x)*cos(a),(.5+.135*x)*sin(a),...unit([.865*y,x*cos(a),x*sin(a)])];
    }),'soft',1,m);
    seam(-.15,.486,.009,'dark');
    pad(-.038,1.012,.23,'metal',.087);
    pad(.037,1.018,.031,'dark',.012);
    pad(.148,1.01,.215,'accent',.1);
    seam(.203,.469,.012,'copper');
    pad(.241,.824,.031,'metal',.014);
    pad(.252,.785,.039,'ceramic',.018);
    seam(.267,.373,.0058,'copper');
    [.084,.17,.248,.136,.075].forEach((h,i)=>form('cube',[.278,(i-2)*.043,0],[.013,.022,h],'copper',1,
     fine ? .006:0,origin,m));
    if(fine)for(let i=0;i<9;i++){
     const a=1.5*PI+(i-4)*.037;
     pad(.276,.012,.008,'dark',.002,.31*cos(a),.378*sin(a));
    }
    form('cube',[.055,-.491,-.046],[.08,.055,.197],'metal',1,.025,origin,m);
    form('bead',[.06,-.507,.105],[.026,.021,.022],'signal',1,0,origin,m);
    form('cube',[1.11*side,0,1.37],[.099,.285,.38],'metal',1,.046);
    form('cube',[1.11*side,0,1.492],[.126,.325,.065],'dark',1,.024);
    form('rod',[1.155*side,0,1.31],[.125,.125,.04],'copper',1,.015,[0,90,0]);
    for(const sign of [-1,1]){
     const a=[side*1.11,sign*.085,1.29],b=point(m,[.035,sign*.494,.012]),c=[side*1.11,sign*.56,1.36];
     put(tube(t=>add(add(mul(a,(1-t)**2),mul(b,t*t)),mul(c,2*t*(1-t))),.032,fine?22:11,tubes,[1,0,0],false),'metal');
    }
   }
  }

  function sculpture(){
   for(let i=0;i<3;i++){
    const m=transform([0,0,1.4],[39+22*i,-30+39*i,i*1.14/RAD]);
    put(tube(t=>[1.13*cos(t*TAU),1.13*sin(t*TAU),0],i ? .028:.062,fine?100:48,tubes,up),
        ['accent','metal','glow'][i],1,m);
    form('bead',[1.13,0,0],[.27,.27,.27],['glow','accent','metal'][i],1,0,origin,m);
   }
   form('bead',[0,0,1.4],[1.18,1.18,1.18],'accent');
   put(tube(t=>[.75*cos(TAU*t),.75*sin(TAU*t),1.4+.14*cos(6*TAU*t)],.015,fine?160:64,tubes,up),'glow');
  }

  function gallery(){
   for(let i=-3;i<=3;i++){
    const y=i*2.9;
    for(const sign of [-1,1]){
     form('cube',[sign*3.18,y,1.6],[.45,.75,3.3],'white',0,fine ? .055:0);
     form('cube',[sign*2.94,y-.25,1.58],[.018,.05,3],'glow',0);
    }
    put(band(2.96,3.2,.75,0,180,.45,y,fine?48:20,steps),'white',0);
    put(band(2.945,3.2,.047,0,180,.015,y-.25,fine?48:20,1),'glow',0);
   }
   for(const y of [-13,13]){
    form('cube',[0,y,3.2],[12,.25,7],'white',0);
    form('ring',[0,y*.98,2.4],[4,4,1],'metal',0,0,[90,0,0]);
   }
  }

  let budget=0;
  function external(key,group){
   let model=assets.get(key);
   if(!model&&group===1){
    const proxy=[...assets.keys()].find(k=>k.startsWith(g.model+'@')&&assets.get(k)?.parts);
    if(proxy){model=assets.get(proxy);warn.add('正在更新底座')}
   }
   if(!model?.parts?.length || budget+model.faces>250000){
    // Make a missing or over-budget asset unambiguous, even in a large prop layout.
    warn.add(model?.error||(!model?'正在读取模型':'复杂道具使用占位'));
    for(const z of [.16,2.64])form('ring',[0,0,z],[2,2,.35],'proxy',group);
    for(const x of [-.88,.88])form('rod',[x,0,1.4],[.03,.03,2.48],'proxy',group);
    return;
   }
   budget+=model.faces;
   if(model.note)warn.add(model.note);
   for(const p of model.parts)put(p,p.material,group);
  }

  if(g.show_stage){
   put(cove(radial,fine?16:8),'back',0,I,false);
   if(g.preset!=='gallery'){
    form('disc',[0,0,.035],[3.95,3.95,.085],'floor',0,.035,origin,I,false);
    form('disc',[0,0,.092],[4.08,4.08,.098],'white',0,.038,origin,I,false);
    form('ring',[0,0,.056],[4.02,4.02,.23],'metal',0,0,origin,I,false);
   }
  }
  switch(g.preset){
   case 'headphones':headphones();break;
   case 'gallery':gallery();sculpture();break;
   case 'sculpture':sculpture();break;
   case 'glb':external(g.model+'@'+(g.glb_floor_percent||0),1);break;
   default:
    if(!g.props.length){
     form('cube',[0,0,1.02],[1.47,1.47,1.47],'accent',1,.18,[0,.26/RAD,.60/RAD]);
     form('ring',[0,0,1.5],[2.7,2.7,1.7],'metal',1,0,[1.2/RAD,.25/RAD,-.5/RAD]);
    }
  }
  g.props.forEach((p,i)=>{
   if(p.shape==='glb')external(p.model+'@0',i+2);
   else if(p.shape==='arch')put(band(.9,0,.2,0,180,.1,0,fine?46:20,steps),'prop'+i,i+2);
   else form(p.shape,origin,p.size,'prop'+i,i+2,p.shape==='cube' ? .037:0);
  });
  return {meshes,warn};
 }

 return {pose,transforms,transform,combine,point,build,cross,dot,unit,sub,mul,add,mix};
}

if(typeof module!=='undefined'&&module.exports)module.exports=studioLiveScene;
