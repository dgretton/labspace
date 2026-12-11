// Sphere Fit Bird, adapted from Dana Gretton / Aubrey Simonson's supplied Bird.cs.
// UI geometry/filter parameters only: these never change measured left-hand rows.
export const BIRD_POLICY=Object.freeze({revision:'sphere-fit-bird-select-behind-v2',process_variance:.001,measurement_variance_scale:270,maximum_range_m:8,maximum_gap_ms:250,controller_dwell_ms:250,debounce_ms:40,select_depth_m:.007,release_depth_m:.005});
const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,s)=>a.map(v=>v*s),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),norm=a=>Math.hypot(...a);
const finite=a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite);
export const FIT_JOINTS=['thumb-phalanx-proximal','thumb-phalanx-distal','thumb-tip','index-finger-phalanx-proximal',...['middle','ring','pinky'].flatMap(f=>['phalanx-proximal','phalanx-intermediate','phalanx-distal','tip'].map(j=>`${f}-finger-${j}`))];
export function sphereFit(points){
 if(points.length!==16||!points.every(finite))return null;
 const mean=mul(points.reduce(add,[0,0,0]),1/points.length),centred=points.map(p=>sub(p,mean));
 const a=Array.from({length:3},()=>[0,0,0,0]);let meanSquare=0;
 for(const p of centred){const square=dot(p,p);meanSquare+=square/points.length;for(let i=0;i<3;i++){for(let j=0;j<3;j++)a[i][j]+=4*p[i]*p[j];a[i][3]+=2*p[i]*square;}}
 const scale=Math.max(...a.flatMap(r=>r.slice(0,3).map(Math.abs)));
 if(!(scale>0))return null;
 for(let i=0;i<3;i++){
  let pivot=i;for(let j=i+1;j<3;j++)if(Math.abs(a[j][i])>Math.abs(a[pivot][i]))pivot=j;
  if(Math.abs(a[pivot][i])<scale*1e-8)return null;
  [a[i],a[pivot]]=[a[pivot],a[i]];const divisor=a[i][i];for(let k=i;k<4;k++)a[i][k]/=divisor;
  for(let j=0;j<3;j++)if(j!==i){const factor=a[j][i];for(let k=i;k<4;k++)a[j][k]-=factor*a[i][k];}
 }
 const offset=a.map(r=>r[3]),radius=Math.sqrt(meanSquare+dot(offset,offset)),center=add(mean,offset);
 return finite(center)&&Number.isFinite(radius)&&radius>0?{center,radius}:null;
}
export function birdRange(x){return (x/.02+(x/.02)**2+(x/.03)**6)*.02;}
export class Bird {
 constructor(){this.reset();}
 reset(){this.id=null;this.last=null;this.position=null;this.range=null;this.variance=1;}
 update(now,joints,id){
  if(!joints||id==null||!Number.isFinite(now)){this.reset();return null;}
  if(this.id!==id||this.last!==null&&(now<=this.last||now-this.last>BIRD_POLICY.maximum_gap_ms)){this.reset();this.id=id;}
  const names=[...FIT_JOINTS,'thumb-metacarpal','index-finger-tip'];
  if(!names.every(n=>finite(joints[n]))){this.reset();return null;}
  const fit=sphereFit(FIT_JOINTS.map(n=>joints[n]));
  if(!fit){this.reset();return null;}
  const root=add(mul(joints['index-finger-phalanx-proximal'],.6),mul(joints['thumb-metacarpal'],.4)),pointing=sub(fit.center,root),m=norm(pointing),range=birdRange(m);
  if(!(m>1e-5)||!Number.isFinite(range)||range>BIRD_POLICY.maximum_range_m){this.reset();return null;}
  // Filter reach only. Root and direction follow the current hand immediately;
  // a world-position filter otherwise lags when the hand turns or translates.
  const variance=m**3*BIRD_POLICY.measurement_variance_scale;
  if(this.range===null)this.range=range;
  else{this.variance+=BIRD_POLICY.process_variance;const gain=this.variance/(this.variance+variance);this.range+=(range-this.range)*gain;this.variance*=1-gain;}
  this.position=add(root,mul(pointing,this.range/m));this.last=now;
  const vector=sub(this.position,root),distance=this.range;
  const tip=joints['index-finger-tip'],depth=fit.radius-Math.min(norm(sub(tip,fit.center)),norm(sub(tip,this.position)));
  return {origin:root,direction:mul(vector,1/distance),range:distance,position:[...this.position],depth,sphere:fit};
 }
}
// Sphere penetration with debounce and hysteresis, independent of the aimed
// target. A down edge is consumed even off-panel; dragging a held click onto a
// button never activates it. Reacquisition requires a fresh release.
export class BirdIntent {
 constructor(){this.reset();}
 reset(){this.armed=false;this.openAt=null;this.closeAt=null;this.last=null;this.id=null;}
 update(now,cursor,target,id){
  if(!cursor||id==null||!Number.isFinite(cursor.depth)||!Number.isFinite(now)){this.reset();return {action:null,clicked:false,ready:false};}
  if(id!==this.id||this.last!==null&&(now<=this.last||now-this.last>BIRD_POLICY.maximum_gap_ms)){this.reset();this.id=id;}
  this.last=now;
  if(cursor.depth<BIRD_POLICY.release_depth_m){this.closeAt=null;this.openAt??=now;if(now-this.openAt>=BIRD_POLICY.debounce_ms)this.armed=true;}
  else if(cursor.depth>BIRD_POLICY.select_depth_m){this.openAt=null;if(this.armed){this.closeAt??=now;if(now-this.closeAt>=BIRD_POLICY.debounce_ms){this.armed=false;this.closeAt=null;return {action:target??null,clicked:true,ready:false};}}}
  // The band between release and select preserves state, as true hysteresis.
  return {action:null,clicked:false,ready:this.armed};
 }
}
