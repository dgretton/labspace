// Spatial inspection only. These transforms never relabel or rewrite evidence.
import {validateMeasurement} from './measurement.mjs';
const finite3=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const hash=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
const add=(a,b)=>a.map((x,i)=>x+b[i]),sub=(a,b)=>a.map((x,i)=>x-b[i]),mul=(a,s)=>a.map(x=>x*s),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const matrix=v=>Array.isArray(v)&&v.length===3&&v.every(finite3);
function jointPose(p){
 const C=p?.pose_covariance_left,R=p?.rotation,t=p?.translation_mean,A=p?.translation_axes,T=p?.translation_covariance;
 if(!Array.isArray(C)||C.length!==6||C.some(row=>!Array.isArray(row)||row.length!==6||!row.every(Number.isFinite))||!matrix(R)||!finite3(t)||!matrix(T)||!matrix(A))throw Error('Malformed joint pose');
 const work=C.map(row=>[...row]),scale=Math.max(1,...C.flat().map(Math.abs)),tol=1e-12*scale;
 for(let i=0;i<6;i++)for(let j=0;j<6;j++)if(Math.abs(C[i][j]-C[j][i])>tol)throw Error('Asymmetric joint covariance');
 for(let i=0;i<6;i++){if(work[i][i]<-tol)throw Error('Indefinite joint covariance');if(work[i][i]<=tol){if(work[i].slice(i+1).some(x=>Math.abs(x)>tol))throw Error('Invalid null covariance');continue;}for(let j=i+1;j<6;j++)for(let k=i+1;k<6;k++)work[j][k]-=work[j][i]*work[i][k]/work[i][i];}
 const [x,y,z]=t,J=[[0,z,-y,1,0,0],[-z,0,x,0,1,0],[y,-x,0,0,0,1]];
 for(let i=0;i<3;i++)for(let j=0;j<3;j++){const predicted=J[i].reduce((s,a,k)=>s+a*C[k].reduce((q,b,l)=>q+b*J[j][l],0),0);if(Math.abs(predicted-T[i][j])>1e-10*scale||Math.abs(T[i][j]-A.reduce((s,a)=>s+a[i]*a[j],0))>1e-10*scale||Math.abs(dot(R[i],R[j])-(i===j?1:0))>1e-8)throw Error('Joint pose covariance or rotation differs');}
 const det=R[0][0]*(R[1][1]*R[2][2]-R[1][2]*R[2][1])-R[0][1]*(R[1][0]*R[2][2]-R[1][2]*R[2][0])+R[0][2]*(R[1][0]*R[2][1]-R[1][1]*R[2][0]);if(Math.abs(det-1)>1e-8)throw Error('Improper joint pose');
}
const rotate=(r,p)=>r.map(row=>dot(row,p));
export const displayContext=value=>value?.projection?.target??value?.context;
export const displayPoint=(value,p)=>value?.projection?add(rotate(value.projection.rotation,p),value.projection.translation_mean):p;
// The row always remains in its original reference; display values are separate.
export function displayedOriginals(value){
 if(!value)return [];
 return [...value.points.map(row=>({row,context:value.context,point:displayPoint(value,row.point),predicted:row.predicted?displayPoint(value,row.predicted):null,projected:!!value.projection})),...(value.overlay?.points??[]).map(row=>({row,context:value.overlay.context,point:row.point,predicted:row.predicted,projected:false}))];
}
function validatePage(page,features,ids,bindings=null){
 if(!page||!Array.isArray(page.points)||page.points.length>256||!Number.isInteger(page.offset)||page.offset<0||!Number.isInteger(page.total)||page.total!==page.context.count||page.total>10000||page.offset>page.total||(page.offset>0&&page.offset===page.total)||page.points.length!==Math.min(256,page.total-page.offset)||page.next_offset!==(page.offset+page.points.length<page.total?page.offset+page.points.length:null))throw Error('Malformed spatial page');
 for(const r of page.points){if(!r.id||ids.has(r.id)||!finite3(r.point)||(r.predicted!==null&&!finite3(r.predicted))||typeof r.used!=='boolean'||typeof r.clock!=='string'||typeof r.time_ns!=='string'||!Array.isArray(r.sources)||typeof r.entity!=='string'||typeof r.slot!=='string'||(r.used&&(!r.feature||(bindings?bindings[r.entity]?.[r.slot]!==r.feature:!features[r.feature]))))throw Error('Malformed original point');ids.add(r.id);}
 if(bindings)for(const r of page.points){
  const q=r.model_point;
  if(!q||Object.keys(q).sort().join(',')!=='axes_m,basis,covariance_m2,feature,frame,mean,nullity,state'||q.basis!=='joint'||q.frame!==page.context.numerical_frame||q.feature!==r.feature||!['observable','underconstrained','unavailable'].includes(q.state))throw Error('Point query binding differs');
  if(q.state==='observable'){
   if(!r.used||q.nullity!==0||!finite3(q.mean)||!matrix(q.covariance_m2)||!matrix(q.axes_m))throw Error('Malformed joint point');
   const c=q.covariance_m2,a=q.axes_m,tol=1e-12*Math.max(1,...c.flat().map(Math.abs));
   for(let i=0;i<3;i++)for(let j=0;j<3;j++)if(Math.abs(c[i][j]-c[j][i])>tol||Math.abs(c[i][j]-a.reduce((s,r)=>s+r[i]*r[j],0))>tol)throw Error('Invalid joint point covariance');
  }else if(q.mean!==null||q.covariance_m2!==null||q.axes_m!==null||(q.state==='unavailable'?q.nullity!==null:!r.used||![1,2,3].includes(q.nullity)))throw Error('Unsupported joint point must be withheld');
 }
}
function validateDirections(page,ids,bindings){
 const rows=page.directions??[],count=page.context?.direction_count??0;
 if(!Array.isArray(rows)||rows.length!==count||count>128||count<0||(!bindings&&count))throw Error('Direction count differs');
 const mat=(v,n,m)=>Array.isArray(v)&&v.length===n&&v.every(r=>Array.isArray(r)&&r.length===m&&r.every(Number.isFinite));
 const positive=c=>{const n=c?.length;if(!Number.isInteger(n)||n<1||n>64||!mat(c,n,n))return false;const a=c.map(r=>[...r]);for(let i=0;i<n;i++){for(let j=0;j<n;j++)if(Math.abs(c[i][j]-c[j][i])>1e-12)return false;if(!(a[i][i]>0))return false;for(let j=i+1;j<n;j++)for(let k=i+1;k<n;k++)a[j][k]-=a[j][i]*a[i][k]/a[i][i];}return true;};
 for(const r of rows){
  if(r.kind!=='unit-direction'||typeof r.id!=='string'||!r.id||ids.has(r.id)||!finite3(r.direction)||Math.abs(dot(r.direction,r.direction)-1)>1e-10||!mat(r.tangent_basis,3,2)||!mat(r.covariance_rad2,2,2)||!positive(r.covariance_rad2)||typeof r.time_ns!=='string'||! /^-?\d+$/.test(r.time_ns)||BigInt(r.time_ns)<-(2n**63n)||BigInt(r.time_ns)>=2n**63n||typeof r.clock!=='string'||!r.clock||typeof r.model_id!=='string'||!r.model_id||!Array.isArray(r.sources)||!r.sources.length||r.sources.some(x=>typeof x!=='string'||!x)||new Set(r.sources).size!==r.sources.length||typeof r.used!=='boolean'||typeof r.entity!=='string'||typeof r.slot!=='string'||(r.used&&bindings[r.entity]?.[r.slot]!==r.feature))throw Error('Malformed original direction');
  for(const k of ['origin','frame','acquisition','reference','generation'])if(r[k]!==page.context[k])throw Error('Direction context differs');
  for(let i=0;i<2;i++){const a=r.tangent_basis.map(x=>x[i]);if(Math.abs(dot(a,r.direction))>1e-10)throw Error('Direction chart is not tangent');for(let j=0;j<2;j++)if(Math.abs(dot(a,r.tangent_basis.map(x=>x[j]))-(i===j?1:0))>1e-10)throw Error('Direction chart is not orthonormal');}
  if(!Array.isArray(r.shared)||r.shared.length>16||new Set(r.shared.map(t=>t.id)).size!==r.shared.length||r.shared.some(t=>typeof t.id!=='string'||!t.id||!positive(t.covariance)||!mat(t.loading,2,t.covariance.length)))throw Error('Malformed shared direction uncertainty');
  const q=r.model_direction;
  if(!q||Object.keys(q).sort().join(',')!=='basis,covariance_rad2,feature,frame,mean,nullity,state,tangent_basis'||q.basis!=='joint'||q.frame!==page.context.numerical_frame||q.feature!==r.feature||!['observable','underconstrained','unavailable'].includes(q.state))throw Error('Direction query binding differs');
  if(q.state==='observable'){
   if(!r.used||q.nullity!==0||!finite3(q.mean)||Math.abs(dot(q.mean,q.mean)-1)>1e-10||!mat(q.tangent_basis,3,2)||!mat(q.covariance_rad2,2,2))throw Error('Malformed joint direction');
   for(let i=0;i<2;i++){const a=q.tangent_basis.map(x=>x[i]);if(Math.abs(dot(a,q.mean))>1e-10)throw Error('Query chart is not tangent');for(let j=0;j<2;j++)if(Math.abs(dot(a,q.tangent_basis.map(x=>x[j]))-(i===j?1:0))>1e-10)throw Error('Query chart is not orthonormal');}
   const [[a,b],[c,d]]=q.covariance_rad2,scale=Math.max(1,Math.abs(a),Math.abs(b),Math.abs(c),Math.abs(d)),tol=1e-12*scale;
   if(Math.abs(b-c)>tol||(a+d-Math.hypot(a-d,b+c))/2< -tol)throw Error('Invalid joint angular covariance');
  }else if(q.mean!==null||q.tangent_basis!==null||q.covariance_rad2!==null||(q.state==='unavailable'?q.nullity!==null:!r.used||![1,2].includes(q.nullity)))throw Error('Unsupported joint direction must be withheld');
  ids.add(r.id);
 }
}
export class SpatialView {
 constructor(){this.value=null;this.received=0;this.duration=0;this.error='';this.selected=null;}
 clear(reason=''){this.value=null;this.error=reason;}
 accept(value,state,now,duration){
  const p=state.posterior(now),s=state.value?.spatial,known=p?.interpretation.kind==='known-continuous';
  if(!p||s?.state!=='available'||value?.format!=='labspace-spatial-scene-v1'||JSON.stringify(value.binding)!==JSON.stringify(state.value.binding)||value.basis_sha256!==p.basis_sha256||value.model_sha256!==p.model_sha256||!hash(value.context?.key)||!s.contexts.some(c=>JSON.stringify(c)===JSON.stringify(value.context))||value.geometry_sha256!==s.geometry_sha256||(known?(value.policy!=='known-continuous'||value.condition!=='declared'||value.probability!==null):(!Object.hasOwn(p.probabilities,value.condition)||value.probability!==p.probabilities[value.condition]))||value.best!==p.best)throw Error('Spatial evidence binding differs');
  if(Object.keys(value.features??{}).length>1024||!Array.isArray(value.objects)||value.objects.length>128)throw Error('Malformed spatial bounds');
  if(known){if(!value.pose_status||!(value.pose_status.nullity===null||Number.isInteger(value.pose_status.nullity)&&value.pose_status.nullity>=0&&value.pose_status.nullity<=6)||typeof value.pose_status.state!=='string')throw Error('Malformed observability');if(value.frame_pose){if(value.pose_status.nullity!==0||value.frame_pose.basis!=='joint')throw Error('Underconstrained joint geometry');jointPose(value.frame_pose);}if(value.projection)jointPose(value.projection);}
  const ids=new Set(),bindings=known?p.interpretation.bindings:null;validatePage(value,value.features,ids,bindings);validateDirections(value,ids,bindings);
  if(value.overlay!==null&&value.overlay!==undefined){
   if(!value.projection||value.overlay.context?.key===value.context.key||JSON.stringify(value.overlay.context)!==JSON.stringify(value.projection.target))throw Error('Overlay reference differs');
   validatePage(value.overlay,value.features,ids,bindings);validateDirections(value.overlay,ids,bindings);
  }
  validateMeasurement(value);
  if(Object.values(value.features).some(v=>!finite3(v)))throw Error('Malformed scene features');
  let count=0;for(const obj of value.objects){if(!obj.id||typeof obj.label!=='string'||typeof obj.provenance!=='string'||!Array.isArray(obj.segments))throw Error('Malformed scene object');count+=obj.segments.length;for(const line of obj.segments)if(!Array.isArray(line)||line.length!==2||!line.every(finite3))throw Error('Malformed object segment');}if(count>4096)throw Error('Object expansion exceeded');
  if(value.frame_pose){const f=value.frame_pose;if(!finite3(f.translation_mean)||!Array.isArray(f.translation_axes)||f.translation_axes.length!==3||!f.translation_axes.every(finite3)||f.reference!==value.context.reference||f.generation!==value.context.generation)throw Error('Frame pose binding differs');}
  else if(Object.keys(value.features).length||value.objects.length||value.points.some(p=>p.predicted!==null))throw Error('Unbound context has projected geometry');
  if(value.projection){
   const r=value.projection,R=r.rotation,C=r.translation_covariance,A=r.translation_axes;
   if((!known&&!value.frame_pose)||!s.contexts.some(c=>JSON.stringify(c)===JSON.stringify(r.target))||!matrix(R)||!matrix(C)||!matrix(A)||(!known&&!matrix(r.source_target_covariance))||!finite3(r.translation_mean)||!(known?['joint']:['prior','conditioned']).includes(r.source_basis)||!(known?['joint']:['prior','conditioned']).includes(r.target_basis)||(value.frame_pose&&r.source_basis!==value.frame_pose.basis))throw Error('Malformed reference comparison');
   const det=R[0][0]*(R[1][1]*R[2][2]-R[1][2]*R[2][1])-R[0][1]*(R[1][0]*R[2][2]-R[1][2]*R[2][0])+R[0][2]*(R[1][0]*R[2][1]-R[1][1]*R[2][0]);
   if(Math.abs(det-1)>1e-8)throw Error('Comparison rotation is not proper');
   for(let i=0;i<3;i++)for(let j=0;j<3;j++)if(Math.abs(dot(R[i],R[j])-(i===j?1:0))>1e-8||Math.abs(C[i][j]-C[j][i])>1e-10||Math.abs(C[i][j]-A.reduce((sum,axis)=>sum+axis[i]*axis[j],0))>1e-10*Math.max(1,Math.abs(C[i][j])))throw Error('Malformed comparison covariance or rotation');
  }
  this.value=structuredClone(value);this.received=now;this.duration=Math.max(0,duration);this.error='';if(!ids.has(this.selected))this.selected=null;
 }
 current(state,now){const p=state.posterior(now);return this.value&&p&&this.value.basis_sha256===p.basis_sha256&&this.duration+Math.max(0,now-this.received)<=5000?this.value:null;}
}
const cross=(point,size)=>point.flatMap((_,i)=>{const a=[...point],b=[...point];a[i]-=size;b[i]+=size;return [...a,...b];});
export function geometry(value,selected=null){
 if(!value)return {geometry:[],markers:[]};
 const groups=[],markers=[];
 groups.push({color:[1,.7,.25,1],vertices:Object.values(value.features).flatMap(p=>cross(p,.009))});
 for(const obj of value.objects){groups.push({color:[.35,.75,.65,1],vertices:obj.segments.flat(2)});if(obj.segments.length&&markers.length<6)markers.push({point_m:obj.segments[0][0],label:obj.label});}
 if(value.projection){for(const g of groups){const moved=[];for(let i=0;i<g.vertices.length;i+=3)moved.push(...displayPoint(value,g.vertices.slice(i,i+3)));g.vertices=moved;}for(const m of markers)m.point_m=displayPoint(value,m.point_m);}
 const originals=displayedOriginals(value),chosen=originals.find(p=>p.row.id===selected);
 for(const projected of [false,true])for(const used of [false,true])groups.push({color:!used?[.5,.55,.6,1]:projected?[1,.55,.2,1]:[.2,.8,1,1],vertices:originals.filter(p=>p.projected===projected&&p.row.used===used&&p.row.id!==selected).flatMap(p=>cross(p.point,.006))});
 if(chosen){groups.push({color:[1,1,.45,1],vertices:cross(chosen.point,.015)});markers.push({point_m:chosen.point,label:chosen.row.entity+' / '+chosen.row.slot});if(chosen.predicted){groups.push({color:[1,.45,.85,1],vertices:[...chosen.point,...chosen.predicted]});markers.push({point_m:chosen.predicted,label:chosen.row.feature});}}
 const fallback=Object.values(value.features)[0],at=value.policy==='known-continuous'?(value.projection?.translation_mean??value.frame_pose?.translation_mean):chosen?.predicted??(fallback?displayPoint(value,fallback):null),axes=value.projection?.translation_axes??value.frame_pose?.translation_axes;
 if(at&&axes){const vertices=[];for(const [a,b] of [[0,1],[1,2],[2,0]])for(let j=0;j<40;j++)for(const angle of [j/40*Math.PI*2,(j+1)/40*Math.PI*2])vertices.push(...add(at,add(mul(axes[a],Math.cos(angle)),mul(axes[b],Math.sin(angle)))));groups.push({color:[.6,.45,.85,1],vertices});}
 return {geometry:groups.filter(g=>g.vertices.length),markers};
}
export function bounds(value){const points=[...displayedOriginals(value).map(p=>p.point),...[...Object.values(value.features),...value.objects.flatMap(o=>o.segments.flat())].map(p=>displayPoint(value,p))];if(!points.length)return {center:[0,0,0],radius:.5};const lo=[0,1,2].map(k=>Math.min(...points.map(p=>p[k]))),hi=[0,1,2].map(k=>Math.max(...points.map(p=>p[k])));return {center:mul(add(lo,hi),.5),radius:Math.max(.1,Math.hypot(...sub(hi,lo))*.5)};}
export function pickRay(value,origin,direction){let best=null,score=Infinity;for(const p of displayedOriginals(value)){const d=sub(p.point,origin),along=dot(d,direction);if(along<=0)continue;const distance=Math.hypot(...sub(d,mul(direction,along))),tolerance=Math.max(.012,along*.012);if(distance<tolerance&&distance/tolerance<score){best=p.row.id;score=distance/tolerance;}}return best;}
// A bounded pointing aid, not a physical point radius or uncertainty gate.
export function pickReach(value,ray,offset=[0,0,0],maximum=ray?.range){
 if(!ray||!finite3(ray.origin)||!finite3(ray.direction)||!Number.isFinite(maximum)||maximum<=0)return null;
 const origin=sub(ray.origin,offset),hits=[];
 for(const p of displayedOriginals(value)){const d=sub(p.point,origin),distance=dot(d,ray.direction);if(distance<=0||distance>maximum)continue;const miss=Math.hypot(...sub(d,mul(ray.direction,distance))),radius=Math.max(.012,distance*.012);if(miss<radius)hits.push({id:p.row.id,distance,point:add(p.point,offset)});}
 // Nearest reachable original wins; identity breaks an exact geometric tie.
 return hits.sort((a,b)=>a.distance-b.distance||a.id.localeCompare(b.id))[0]??null;
}
export function translated(scene,offset){return {geometry:scene.geometry.map(g=>({...g,vertices:g.vertices.map((x,i)=>x+offset[i%3])})),markers:scene.markers.map(m=>({...m,point_m:add(m.point_m,offset)}))};}
export class Orbit {
 constructor(canvas,select){this.canvas=canvas;this.select=select;this.center=[0,0,0];this.distance=2;this.yaw=.35;this.pitch=.25;this.value=null;this.selected=null;this.projected=[];this.displayKey=null;let drag=null;
  canvas.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,moved:0};canvas.setPointerCapture?.(e.pointerId);});
  canvas.addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;drag.moved+=Math.abs(dx)+Math.abs(dy);this.yaw-=dx*.006;this.pitch=Math.max(-1.45,Math.min(1.45,this.pitch+dy*.006));drag.x=e.clientX;drag.y=e.clientY;this.draw();});
  canvas.addEventListener('pointerup',e=>{if(drag&&drag.moved<5){const box=canvas.getBoundingClientRect(),x=e.clientX-box.left,y=e.clientY-box.top;const found=this.projected.map(p=>({...p,d:Math.hypot(p.x-x,p.y-y)})).filter(p=>p.d<15).sort((a,b)=>a.d-b.d||a.depth-b.depth)[0];this.select(found?.id??null);}drag=null;});
  canvas.addEventListener('pointercancel',()=>drag=null);
  canvas.addEventListener('wheel',e=>{e.preventDefault();this.distance=Math.max(.05,Math.min(100,this.distance*Math.exp(e.deltaY*.001)));this.draw();},{passive:false});
 }
 fit(){if(!this.value)return;const b=bounds(this.value);this.center=b.center;this.distance=b.radius*3;this.draw();}
 update(value,selected){const key=displayContext(value)?.key,changed=value&&this.displayKey!==key;if(value)this.displayKey=key;this.value=value;this.selected=selected;if(changed)this.fit();else this.draw();}
 draw(){const c=this.canvas,ctx=c.getContext('2d'),w=c.clientWidth||900,h=c.clientHeight||500;c.width=w;c.height=h;ctx.fillStyle='#09151e';ctx.fillRect(0,0,w,h);this.projected=[];if(!this.value){ctx.fillStyle='#9caebd';ctx.font='16px system-ui';ctx.fillText('Waiting for current spatial evidence',24,32);return;}
  const right=[Math.cos(this.yaw),0,-Math.sin(this.yaw)],forward=[Math.sin(this.yaw)*Math.cos(this.pitch),Math.sin(this.pitch),Math.cos(this.yaw)*Math.cos(this.pitch)],up=[-Math.sin(this.yaw)*Math.sin(this.pitch),Math.cos(this.pitch),-Math.cos(this.yaw)*Math.sin(this.pitch)];
  const project=p=>{const d=sub(p,this.center),depth=this.distance-dot(d,forward);return depth>.01?{x:w/2+dot(d,right)*h/depth,y:h/2-dot(d,up)*h/depth,depth}:null;};
  const scene=geometry(this.value,this.selected);ctx.lineWidth=1.5;
  for(const g of scene.geometry){ctx.strokeStyle=`rgb(${g.color.slice(0,3).map(x=>Math.round(x*255)).join(',')})`;ctx.beginPath();for(let i=0;i<g.vertices.length;i+=6){const a=project(g.vertices.slice(i,i+3)),b=project(g.vertices.slice(i+3,i+6));if(a&&b){ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);}}ctx.stroke();}
  ctx.font='13px system-ui';ctx.fillStyle='#e3e9ed';for(const marker of scene.markers){const p=project(marker.point_m);if(p)ctx.fillText(marker.label,p.x+8,p.y-8);}
  for(const p of displayedOriginals(this.value)){const v=project(p.point);if(v){this.projected.push({...v,id:p.row.id});ctx.fillStyle=p.row.id===this.selected?'#ffff73':p.row.used?(p.projected?'#ff8c33':'#33ccff'):'#889099';ctx.beginPath();ctx.arc(v.x,v.y,p.row.id===this.selected?5:3,0,Math.PI*2);ctx.fill();}}
 }
}
