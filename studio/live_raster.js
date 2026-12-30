'use strict';

// A small deterministic CPU rasterizer. The editor sends frame descriptions, never
// pixel operations. No WebGL, external resources or runtime shader compilation.
function studioLiveRaster(scene){
 const {combine,cross,sub,unit,dot}=scene;
 const {min,max,sqrt,floor}=Math,near=.015,far=500;
 const cache=new Map(),assets=new Map(),tables=new Map();
 let widths=0,heights=0,N=0,S=0,Z,ID,X,Y,H,U,V,shadow;
 let buffer=new Float32Array(0);
 const M=112,contact=new Float32Array(M*M),scratch=new Float32Array(M*M);
 let overhead=new Float32Array(0);
 const rgb=hex=>[1,3,5].map(i=>((parseInt(hex.slice(i,i+2),16)/255+.055)/1.055)**2.4);
 const gamma=new Float32Array(256);
 for(let i=0;i<256;i++)gamma[i]=((i/255+.055)/1.055)**2.4;

 function tone(mode){
  let lut=tables.get(mode);
  if(lut)return lut;
  lut=new Uint8ClampedArray(32768);
  for(let i=0;i<lut.length;i++){
   const x=i/2048;
   // Shoulder and midtone approximations. The final color transform runs in Blender.
   const y=mode==='Standard'?x:mode==='Filmic'?x*(1.43*x+.27)/(x*(1.38*x+.86)+.14):x/(.87+x)*1.07;
   lut[i]=255*(y<=.0031308?12.92*y:1.055*y**(1/2.4)-.055);
  }
  tables.set(mode,lut);return lut;
 }

 function makeMaterial(color,metal,rough,emit=0,texture=null){
  const [r,g,b]=typeof color==='string'?rgb(color):color;
  return {r,g,b,metal,rough,alpha:.005+rough**4,emit,texture};
 }
 function materials(g){
  const m=makeMaterial;
  const table={
   accent:m(g.accent,.34,g.roughness,0,assets.get(g.texture)?.texture),
   metal:m('#dba793',.84,.25),dark:m('#291f28',.42,.38),soft:m(g.palette==='pearl'?'#67505b':'#283347',.08,.6),
   glow:m(g.accent,.22,.2,2),floor:m(g.floor,.14,.4),back:m(g.backdrop,.06,.45),white:m(g.backdrop,.06,.45),
   ceramic:m('#faede2',.18,.24),inner:m('#392f3a',.07,.68),copper:m('#eba47d',.93,.18),
   signal:m('#fff7eb',.04,.17,2),proxy:m('#ff367d',.05,.45,.6)
  };
  for(let i=0;i<g.props.length;i++)table['prop'+i]=m(g.props[i].color,.24,.32);
  return table;
 }

 function lights(g,s,c){
  const result=[],k=({soft:1,edge:.7,sun:1.45,neon:.52,low:.24})[s.lighting]*s.light_level;
  const area=(p,size,power,color)=>{
   if(power<=0&&result.length)return;
   const [r,g,b]=rgb(color),d=unit(sub([0,0,1.14],p));
   result.push({x:p[0],y:p[1],z:p[2],nx:d[0],ny:d[1],nz:d[2],r,g,b,radius:size*size*.25,energy:power/10});
  };
  area(c.light,s.lighting==='sun'?1.6:4.6,530*k,s.hue);
  area([2.4,-3.7,2.9],5,150*k,'#cae5ff');
  area([-.6,1.9,6.5],3.4,290*k,'#fff9ef');
  area([-2,3,4.2],2.7,520*s.rim*s.light_level,s.lighting==='neon'?g.accent:'#ffded3');
  if(s.lighting==='neon')area([2.5,1.6,1.8],2,390,'#69dcff');
  if(g.preset==='gallery')for(const y of [-6,0,6])area([-1.7,y,4.6],3,420,'#ffeece');
  return result;
 }

 function allocate(w,h,res){
  if(w!==widths||h!==heights){
   widths=w;heights=h;N=w*h;
   Z=new Float32Array(N);ID=new Uint16Array(N);
   X=new Float32Array(N);Y=new Float32Array(N);H=new Float32Array(N);
   U=new Float32Array(N);V=new Float32Array(N);
  }
  if(res!==S){S=res;shadow=new Float32Array(S*S)}
  Z.fill(1/far);ID.fill(0);shadow.fill(-1e8);contact.fill(0);
 }

 // Perspective-correct deferred normals and UVs. Pixel centres use integer coordinates.
 function triangle(v,a,b,c,id){
  const x0=v[a],y0=v[a+1],x1=v[b],y1=v[b+1],x2=v[c],y2=v[c+1];
  const left=max(0,Math.ceil(min(x0,x1,x2))),right=min(widths-1,floor(max(x0,x1,x2)));
  if(left>right)return;
  const top=max(0,Math.ceil(min(y0,y1,y2))),bottom=min(heights-1,floor(max(y0,y1,y2)));
  if(top>bottom)return;
  const ax=x1-x0,ay=y1-y0,bx=x2-x0,by=y2-y0,det=ax*by-bx*ay;
  if(Math.abs(det)<.0001)return;
  const k=1/det,dx1=by*k,dy1=-bx*k,dx2=-ay*k,dy2=ax*k;
  for(let y=top;y<=bottom;y++){
   let f=(left-x0)*dx1+(y-y0)*dy1,g=(left-x0)*dx2+(y-y0)*dy2;
   let p=widths*y+left;
   for(let x=left;x<=right;x++,p++,f+=dx1,g+=dx2){
    const e=1-f-g;
    if(f<-.000001||g<-.000001||e<-.000001)continue;
    const z=e*v[a+2]+f*v[b+2]+g*v[c+2];
    if(z<=Z[p])continue;
    ID[p]=id;Z[p]=z;
    X[p]=e*v[a+3]+f*v[b+3]+g*v[c+3];
    Y[p]=e*v[a+4]+f*v[b+4]+g*v[c+4];
    H[p]=e*v[a+5]+f*v[b+5]+g*v[c+5];
    U[p]=e*v[a+6]+f*v[b+6]+g*v[c+6];
    V[p]=e*v[a+7]+f*v[b+7]+g*v[c+7];
   }
  }
 }
 function cast(v,a,b,c,map,size){
  const x0=v[a],y0=v[a+1],x1=v[b],y1=v[b+1],x2=v[c],y2=v[c+1];
  const left=max(0,Math.ceil(min(x0,x1,x2))),right=min(size-1,floor(max(x0,x1,x2)));
  if(left>right)return;
  const top=max(0,Math.ceil(min(y0,y1,y2))),bottom=min(size-1,floor(max(y0,y1,y2)));
  if(top>bottom)return;
  const ax=x1-x0,ay=y1-y0,bx=x2-x0,by=y2-y0,det=ax*by-bx*ay;
  if(Math.abs(det)<.0001)return;
  const k=1/det,dx1=by*k,dy1=-bx*k,dx2=-ay*k,dy2=ax*k;
  const z0=v[a+2],dz1=v[b+2]-z0,dz2=v[c+2]-z0;
  for(let y=top;y<=bottom;y++){
   let f=(left-x0)*dx1+(y-y0)*dy1,g=(left-x0)*dx2+(y-y0)*dy2;
   let p=y*size+left;
   for(let x=left;x<=right;x++,p++,f+=dx1,g+=dx2){
    if(f>=0&&g>=0&&f+g<=1)map[p]=max(map[p],z0+f*dz1+g*dz2);
   }
  }
 }

 // A small overhead projection gives stage contacts even with a back light.
 // The nearest surfaces darken the floor most; two box passes soften the edges.
 function soften(){
  for(const r of [2,3])for(let axis=0;axis<2;axis++){
   const src=axis?scratch:contact,dst=axis?contact:scratch;
   const scale=1/(2*r+1);
   for(let y=0;y<M;y++){
    let sum=0;
    for(let x=-r;x<M;x++){
     if(x+r<M)sum+=src[y*M+x+r];
     if(x>r)sum-=src[y*M+x-r-1];
     if(x>=0)dst[x*M+y]=sum*scale;
    }
   }
  }
 }
 function grounding(x,y){
  const u=(x+4)*(M/8),v=(y+4)*(M/8);
  if(u<0||v<0||u>=M-1||v>=M-1)return 1;
  const i=floor(v)*M+floor(u),a=u-floor(u),b=v-floor(v);
  const amount=(1-a)*((1-b)*contact[i]+b*contact[i+M])+a*((1-b)*contact[i+1]+b*contact[i+M+1]);
  return 1-.58*amount;
 }

 // Clip triangles that cross the camera plane, including the surrounding cove.
 const clipped=new Float32Array(32);
 function clip(v,a,b,c,id,cam){
  let n=0,last=c;
  for(const p of [a,b,c]){
   const z=v[p+13],before=v[last+13];
   if((z>=near)!==(before>=near)){
    const t=(near-before)/(z-before),j=n*8;
    clipped[j]=cam.cx+cam.f*(v[last+11]+(v[p+11]-v[last+11])*t)/near;
    clipped[j+1]=cam.cy-cam.f*(v[last+12]+(v[p+12]-v[last+12])*t)/near;
    clipped[j+2]=1/near;
    for(let i=3;i<=7;i++){
     const l=v[last+i]*(before>=near?before:1),h=v[p+i]*(z>=near?z:1);
     clipped[j+i]=(l+(h-l)*t)/near;
    }
    n++;
   }
   if(z>=near){
    for(let i=0;i<8;i++)clipped[n*8+i]=v[p+i];
    n++;
   }
   last=p;
  }
  if(n>=3)triangle(clipped,0,8,16,id);
  if(n===4)triangle(clipped,0,16,24,id);
 }
 function project(part,m,id,c,l){
  const v=part.v,t=part.t,eye=c.eye,right=c.right,up=c.vertical,front=c.forward;
  // All editable transforms are rotations with independent scale axes. Correct the
  // normal matrix for non-uniformly scaled props without inverting a matrix per vertex.
  const sx=1/(m[0]**2+m[4]**2+m[8]**2),sy=1/(m[1]**2+m[5]**2+m[9]**2),sz=1/(m[2]**2+m[6]**2+m[10]**2);
  if(buffer.length<v.length*2)buffer=new Float32Array(v.length*2);
  const casts=l.stage&&part.group!==0&&part.shadow;
  if(casts&&overhead.length<v.length*2)overhead=new Float32Array(v.length*2);
  const q=buffer,size=S/8;
  let inFrame=false;
  for(let j=0,i=0;j<v.length;j+=8,i+=16){
   const a=v[j],b=v[j+1],d=v[j+2];
   const x=a*m[0]+b*m[1]+d*m[2]+m[3],y=a*m[4]+b*m[5]+d*m[6]+m[7],z=a*m[8]+b*m[9]+d*m[10]+m[11];
   const dx=x-eye[0],dy=y-eye[1],dz=z-eye[2];
   const depth=front[0]*dx+front[1]*dy+front[2]*dz;
   const vx=right[0]*dx+right[1]*dy+right[2]*dz,vy=up[0]*dx+up[1]*dy+up[2]*dz;
   const inv=depth>=near?1/depth:1;
   if(depth>=near)inFrame=true;
   q[i]=c.cx+c.f*vx*inv;q[i+1]=c.cy-c.f*vy*inv;q[i+2]=inv;
   const u=v[j+3]*sx,w=v[j+4]*sy,h=v[j+5]*sz;
   q[i+3]=(m[0]*u+m[1]*w+m[2]*h)*inv;
   q[i+4]=(m[4]*u+m[5]*w+m[6]*h)*inv;
   q[i+5]=(m[8]*u+m[9]*w+m[10]*h)*inv;
   q[i+6]=v[j+6]*inv;q[i+7]=v[j+7]*inv;
   q[i+8]=S*.5+(l.x[0]*x+l.x[1]*y+l.x[2]*z)*size;
   q[i+9]=S*.5+(l.y[0]*x+l.y[1]*y+l.y[2]*z)*size;
   q[i+10]=l.z[0]*x+l.z[1]*y+l.z[2]*z;
   q[i+11]=vx;q[i+12]=vy;q[i+13]=depth;
   if(casts){
    overhead[i]=(x+4)*M/8;overhead[i+1]=(y+4)*M/8;
    overhead[i+2]=1/(1+2.4*Math.abs(z-l.floor));
   }
  }
  if(!inFrame&&!part.shadow)return;
  for(let j=0;j<t.length;j+=3){
   const a=t[j]*16,b=t[j+1]*16,d=t[j+2]*16;
   if(part.shadow)cast(q,a+8,b+8,d+8,shadow,S);
   if(casts)cast(overhead,a,b,d,contact,M);
   if(q[a+13]>=near&&q[b+13]>=near&&q[d+13]>=near)triangle(q,a,b,d,id);
   else if(q[a+13]>=near||q[b+13]>=near||q[d+13]>=near)clip(q,a,b,d,id,c);
  }
 }

 function visibility(x,y,z,l,detail,sun){
  const u=S*.5+(x*l.x[0]+y*l.x[1]+z*l.x[2])*S/8,v=S*.5+(x*l.y[0]+y*l.y[1]+z*l.y[2])*S/8;
  if(min(u,v,S-1-u,S-1-v)<5)return 1;
  const t=x*l.z[0]+y*l.z[1]+z*l.z[2]+(detail ? .034:.067);
  const p=Math.round(v)*S+Math.round(u);
  if(!detail)return 1-.14*((shadow[p]>t)+(shadow[p+1]>t)+(shadow[p-1]>t)+(shadow[p+S]>t)+(shadow[p-S]>t));
  let occluded=0;
  const r=sun?1:2;
  for(let i=-2*r;i<=2*r;i+=r)for(let j=-2*r;j<=2*r;j+=r)occluded+=shadow[p+i*S+j]>t;
  return 1-.78*occluded/25;
 }

 function envIndex(map,x,y,z){
  // The equirectangular longitude wraps, latitude clamps at the poles.
  const u=.5-Math.atan2(y,x)/6.283185307,v=.5-Math.asin(min(1,max(-1,z)))/3.141592654;
  return (min(map.h-1,floor(v*map.h))*map.w+floor((u-floor(u))*map.w))*3;
 }

 function shade(g,s,c,l,mats,quality){
  const lut=tone(g.color),pixels=new Uint8ClampedArray(N*4),lighting=lights(g,s,c),sun=s.lighting==='sun';
  const bg=rgb(g.backdrop),tint=rgb(g.accent),world=assets.get(g.env)?.environment;
  const ambient=s.lighting==='low' ? .12:.45,neon=s.lighting==='neon';
  const ex=c.eye[0],ey=c.eye[1],ez=c.eye[2],f=c.forward,r=c.right,u=c.vertical;
  const strength=world?.average||bg;
  const room=min(1,.04+max(...strength)),contrast=(s.lighting==='low'?.58:1)*room;
  const w=widths,h=heights;
  for(let y=0,i=0;y<h;y++){
   const q=(c.cy-y)/c.f;
   const qx=f[0]+u[0]*q,qy=f[1]+u[1]*q,qz=f[2]+u[2]*q;
   for(let x=0;x<w;x++,i++){
    const a=(x-c.cx)/c.f,vx=qx+r[0]*a,vy=qy+r[1]*a,vz=qz+r[2]*a;
    const iv=1/sqrt(vx*vx+vy*vy+vz*vz);
    const depth=1/Z[i],m=mats[ID[i]];
    let red,green,blue;
    if(!m){
     const k=world?envIndex(world,vx*iv,vy*iv,vz*iv):0,b=world?world.data:bg;
     red=b[k]*ambient;green=b[k+1]*ambient;blue=b[k+2]*ambient;
    }else{
     const px=ex+vx*depth,py=ey+vy*depth,pz=ez+vz*depth;
     let nx=X[i],ny=Y[i],nz=H[i];
     const len=1/(sqrt(nx*nx+ny*ny+nz*nz)||1);
     const norm=(nx*vx+ny*vy+nz*vz)>0?-len:len;
     nx*=norm;ny*=norm;nz*=norm;
     const incidence=max(0,-(nx*vx+ny*vy+nz*vz)*iv),fresnel=(1-incidence)**4;
     let cr=m.r,cg=m.g,cb=m.b;
     if(m.texture){
      const tex=m.texture,tu=U[i]*depth,tv=V[i]*depth;
      const index=3*(floor((tv-floor(tv))*tex.h)*tex.w+floor((tu-floor(tu))*tex.w)),data=tex.data;
      cr=gamma[data[index]]*(m.tint?cr:1);cg=gamma[data[index+1]]*(m.tint?cg:1);cb=gamma[data[index+2]]*(m.tint?cb:1);
     }
     const metallic=m.metal,rough=m.rough,shiny=1-rough,dielectric=1-metallic;
     let ao=l.stage&&(m.back||m===mats.stage)&&nz>.8?grounding(px,py):1;
     if(quality&&x>5&&y>5&&x<w-5&&y<h-5){
      // Short screen-space contact term for the joints and inset geometry.
      const edge=Z[i]*1.009;
      ao-=.055*((Z[i+4]>edge)+(Z[i-4]>edge)+(Z[i+4*w]>edge)+(Z[i-4*w]>edge));
     }
     const bounce=ambient*(.78+.20*nz),sky=contrast*(.02+.04*max(0,nz));
     let dr=bounce*strength[0]+sky,dg=bounce*strength[1]+sky,db=bounce*strength[2]+sky;
     let sr=0,sg=0,sb=0;
     if(m.back&&g.preset!=='gallery'){
      const wall=max(0,min(1,(py-3)*.17))*(.6+.4*max(0,1-Math.abs(pz-3)*.12));
      const wash=wall*lighting[0].energy*.017;
      dr+=wash*tint[0];dg+=wash*tint[1];db+=wash*tint[2];
     }
     for(let j=0;j<lighting.length;j++){
      const light=lighting[j],dx=light.x-px,dy=light.y-py,dz=light.z-pz;
      const rr=dx*dx+dy*dy+dz*dz+.000001,inv=1/sqrt(rr);
      const cosine=-(dx*light.nx+dy*light.ny+dz*light.nz)*inv;
      if(cosine<=0)continue;
      const nl=(nx*dx+ny*dy+nz*dz)*inv,extent=light.radius/(rr+light.radius);
      if(nl+extent*.55<=0)continue;
      let power=light.energy*cosine/(rr+light.radius);
      if(j===0&&power>0){
       const vis=visibility(px,py,pz,l,quality,sun);
       power*=vis*1.18;
       if(m.back||m===mats.stage)ao*=1-(1-vis)*min(.42,light.energy*.006);
      }
      const diffuse=power*max(0,(nl+extent*.55)/(1+.55*extent));
      dr+=diffuse*light.r;dg+=diffuse*light.g;db+=diffuse*light.b;
      if(nl<=0)continue;
      const hvx=dx*inv-vx*iv,hvy=dy*inv-vy*iv,hvz=dz*inv-vz*iv;
      const nh=nx*hvx+ny*hvy+nz*hvz;
      const nh2=min(1,nh*nh/(hvx*hvx+hvy*hvy+hvz*hvz+.000001));
      const alpha=m.alpha+extent*.28;
      const denom=1+nh2*(alpha-1);
      const spec=alpha*power*nl/(denom*denom*(.6+2.7*incidence));
      sr+=spec*light.r;sg+=spec*light.g;sb+=spec*light.b;
     }
     // Soft studio reflections and grazing highlights. A supplied HDR map controls
     // the environment, including reflected color, even with a visible stage.
     const refl=2*incidence,rz=vz*iv+refl*nz;
     const studio=(.24+.55*max(0,1-Math.abs(rz-.35)*2.4))*contrast;
     if(world){
      const k=envIndex(world,vx*iv+refl*nx,vy*iv+refl*ny,rz);
      const gain=ambient*(.3+.7*shiny);
      sr+=world.data[k]*gain;sg+=world.data[k+1]*gain;sb+=world.data[k+2]*gain;
     }else{
      sr+=studio;sg+=studio*.93;sb+=studio*(neon?1.42:.96);
     }
     const base=dielectric*(.052+.11*shiny*shiny),edge=fresnel*(.36+.4*shiny);
     const energy=(.92-.77*metallic)*(1-edge*.44);
     const reflection=(.35+.75*shiny);
     red=ao*(cr*dr*energy+sr*(base+cr*metallic+edge)*reflection)+cr*m.emit;
     green=ao*(cg*dg*energy+sg*(base+cg*metallic+edge)*reflection)+cg*m.emit;
     blue=ao*(cb*db*energy+sb*(base+cb*metallic+edge)*reflection)+cb*m.emit;
    }
    const j=i*4;
    pixels[j]=lut[min(32767,max(0,red*2048))|0];
    pixels[j+1]=lut[min(32767,max(0,green*2048))|0];
    pixels[j+2]=lut[min(32767,max(0,blue*2048))|0];pixels[j+3]=255;
   }
  }
  return pixels;
 }

 function focusBlur(pixels,c,s){
  if(s.aperture<=.01)return;
  const lens=c.lens/1000,F=max(.01,c.distance+c.focus);
  const strength=lens*lens*widths/(.072*s.aperture*max(.005,F-lens));
  if(strength<.06)return;
  const src=pixels.slice();
  // A bounded circle of confusion, sampled on a golden-angle spiral.
  const offsets=Array.from({length:16},(_,i)=>[Math.cos(i*2.39996)*sqrt((i+.5)/16),Math.sin(i*2.39996)*sqrt((i+.5)/16)]);
  for(let i=0;i<N;i++){
   const rad=min(13,Math.abs(F*Z[i]-1)*strength);
   if(rad<.6)continue;
   const x=i%widths,y=floor(i/widths),j=i*4;
   let r=src[j],g=src[j+1],b=src[j+2],samples=1;
   for(let n=0;n<offsets.length;n++){
    const point=offsets[n],tx=Math.round(x+rad*point[0]),ty=Math.round(y+rad*point[1]);
    if(tx<0||ty<0||tx>=widths||ty>=heights)continue;
    const k=ty*widths+tx;
    if(Z[k]>Z[i]*1.04&&Math.abs(F*Z[k]-1)*strength<rad*.7)continue;
    r+=src[k*4];g+=src[k*4+1];b+=src[k*4+2];samples++;
   }
   pixels[j]=r/samples;pixels[j+1]=g/samples;pixels[j+2]=b/samples;
  }
 }

 function render({g,s,frame,w,h,fine}){
  const c=scene.pose(s,frame),objects=scene.transforms(g,s,c);
  c.f=w*c.lens/36;c.cx=w*(.5-s.shift)-.5;c.cy=h*.5+w*s.shift_y-.5;
  const key=JSON.stringify([fine,g.preset,g.show_stage,g.model,g.glb_floor_percent,
    g.props.map(p=>[p.shape,p.size,p.model])]);
  if(!cache.has(key)){
   if(cache.size>=4)cache.delete(cache.keys().next().value);
   cache.set(key,scene.build(g,assets,fine));
  }
  const {meshes,warn}=cache.get(key),notes=new Set(warn);
  if(g.env&&!assets.get(g.env)?.environment)notes.add(assets.get(g.env)?.error||'正在读取环境光');
  if(g.texture&&!assets.get(g.texture)?.texture)notes.add(assets.get(g.texture)?.error||'正在读取贴图');
  if(c.eye[2]<.02||g.preset==='gallery'&&Math.abs(c.eye[0])>2.91)notes.add('机位可能越界');
  allocate(w,h,fine?512:192);
  const l={z:unit(sub(c.light,[0,0,1.14])),stage:g.show_stage,floor:g.preset==='gallery'?-.01:.141};
  l.x=unit(cross(l.z,[0,0,1]));l.y=cross(l.x,l.z);
  const table=materials(g),mats=[null],ids=new Map();
  table.back.back=true;
  mats.stage=table.white;
  let faces=0;
  for(const part of meshes){
   let id=ids.get(part.mat);
   if(!id){
    const m=typeof part.mat==='string'?table[part.mat]:part.mat;
    id=mats.length;mats.push(m);ids.set(part.mat,id);
   }
   project(part,combine(objects[part.group],part.local),id,c,l);
   faces+=part.t.length/3;
  }
  if(l.stage)soften();
  const pixels=shade(g,s,c,l,mats,fine);
  if(fine)focusBlur(pixels,c,s);
  return {w,h,pixels,faces,notes:[...notes],lens:c.lens,distance:c.distance};
 }
 const binary=(s,Type)=>{
  const str=atob(s),bytes=new Uint8Array(str.length);
  for(let i=0;i<str.length;i++)bytes[i]=str.charCodeAt(i);
  return new Type(bytes.buffer);
 };
 function supply(key,asset){
  const textures=(asset.maps||[]).map(m=>({...m,data:binary(m.data,Uint8Array)}));
  if(asset.parts){
   for(const item of asset.parts){
    item.v=binary(item.v,Float32Array);item.t=binary(item.t,Uint32Array);
    const m=item.material;
    item.material=makeMaterial(m.rgb,m.metal,m.rough,m.emit,textures[m.map]);
    item.material.tint=true;
   }
  }else if(asset.environment){
   const e=asset.environment;e.data=binary(e.data,Float32Array);
  }else if(textures.length)asset.texture=textures[0];
  delete asset.maps;
  assets.set(key,asset);cache.clear();
 }
 function retain(keys){
  for(const key of assets.keys())if(!keys.includes(key)){assets.delete(key);cache.clear()}
 }
 return {render,supply,retain};
}

if(typeof module!=='undefined'&&module.exports)module.exports=studioLiveRaster;
