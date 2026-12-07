// Rigid CAD -> WebXR fit, equivalent to armloop.geometry.kabsch(scale=False).
// Horn's symmetric 4x4 eigensystem gives the proper rotation without an SVD dependency.
export const add=(a,b)=>a.map((v,i)=>v+b[i]);
export const sub=(a,b)=>a.map((v,i)=>v-b[i]);
export const norm=a=>Math.hypot(...a);
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
const mul=(R,p)=>R.map(r=>dot(r,p));
export const apply=(fit,p)=>add(mul(fit.R,p),fit.t);
const finite=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite);
function eigen(A){
  const a=A.map(r=>[...r]),V=A.map((r,i)=>r.map((_,j)=>+(i===j)));
  for(let step=0;step<80;step++){
    let p=0,q=1;
    for(let i=0;i<4;i++)for(let j=i+1;j<4;j++)if(Math.abs(a[i][j])>Math.abs(a[p][q]))[p,q]=[i,j];
    if(Math.abs(a[p][q])<1e-15)break;
    const theta=.5*Math.atan2(2*a[p][q],a[q][q]-a[p][p]),c=Math.cos(theta),s=Math.sin(theta);
    const app=a[p][p],aqq=a[q][q],apq=a[p][q];
    for(let k=0;k<4;k++)if(k!==p&&k!==q){const x=a[k][p],y=a[k][q];a[k][p]=a[p][k]=c*x-s*y;a[k][q]=a[q][k]=s*x+c*y;}
    a[p][p]=c*c*app-2*s*c*apq+s*s*aqq;a[q][q]=s*s*app+2*s*c*apq+c*c*aqq;a[p][q]=a[q][p]=0;
    for(let k=0;k<4;k++){const x=V[k][p],y=V[k][q];V[k][p]=c*x-s*y;V[k][q]=s*x+c*y;}
  }
  const order=[0,1,2,3].sort((i,j)=>a[j][j]-a[i][i]);
  if(a[order[0]][order[0]]-a[order[1]][order[1]]<1e-12)throw Error('Degenerate hand geometry');
  return V.map(r=>r[order[0]]);
}
export function fitHand(cad,tracked){
  const names=Object.keys(cad).filter(n=>finite(tracked[n]));
  if(names.length<3||!names.every(n=>finite(cad[n])))throw Error('Need three valid CAD correspondences');
  const X=names.map(n=>cad[n]),Y=names.map(n=>tracked[n]);
  const mean=pts=>[0,1,2].map(k=>pts.reduce((s,p)=>s+p[k],0)/pts.length),mx=mean(X),my=mean(Y);
  const H=Array.from({length:3},()=>[0,0,0]);
  for(let n=0;n<X.length;n++)for(let i=0;i<3;i++)for(let j=0;j<3;j++)H[i][j]+=(X[n][i]-mx[i])*(Y[n][j]-my[j]);
  const [[a,b,c],[d,e,f],[g,h,i]]=H;
  const [w,x,y,z]=eigen([[a+e+i,f-h,g-c,b-d],[f-h,a-e-i,b+d,c+g],[g-c,b+d,-a+e-i,f+h],[b-d,c+g,f+h,-a-e+i]]);
  const R=[[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]];
  const fit={s:1,R,t:sub(my,mul(R,mx)),names,used:names,excluded:Object.keys(cad).filter(n=>!names.includes(n)),residual_m:{},residual_vector_m:{}};
  for(const n of names){const r=sub(apply(fit,cad[n]),tracked[n]);fit.residual_vector_m[n]=r;fit.residual_m[n]=norm(r);}
  fit.rms_m=Math.sqrt(names.reduce((s,n)=>s+fit.residual_m[n]**2,0)/names.length);return fit;
}
export function models(arm,solo){
  return {arm:Object.fromEntries(arm.hand_features.map(f=>[f.proposed_webxr_joint,f.point_arm_mount_cad_m])),
    dock:Object.fromEntries(solo.features.map(f=>[f.proposed_webxr_joint,f.point_solo_cad_m])),grip:arm.grip_point_arm_mount_cad_m,
    pickups:{lower:[.001112,.066073,-.084045],upper:[.001112,.026005,.110821]},door:[0,1,0]};
}
const quantile=(a,q)=>{const v=[...a].sort((x,y)=>x-y),k=(v.length-1)*q,i=Math.floor(k);return v[i]+(v[Math.ceil(k)]-v[i])*(k-i);};
export class StillWindow {
  constructor(){this.clear();}
  clear(){this.rows=[];}
  push(row){
    const prev=this.rows.at(-1);
    if(prev&&(row.monotonic_ms-prev.monotonic_ms>250||row.source.runtime_id!==prev.source.runtime_id||row.role!==prev.role||JSON.stringify(row.reference)!==JSON.stringify(prev.reference)))this.clear();
    this.rows.push(row);this.rows=this.rows.filter(r=>r.monotonic_ms>=row.monotonic_ms-2100);
  }
  measure(now){
    const end=this.rows.at(-1);if(!end||now-end.monotonic_ms>250)throw Error('No fresh left hand');
    const rows=this.rows.filter(r=>r.monotonic_ms>=end.monotonic_ms-2000);
    if(rows.length<15||end.monotonic_ms-rows[0].monotonic_ms<1900)throw Error('Hold the dock still for two seconds');
    const names=end.joints.map(j=>j.name),maps=rows.map(r=>Object.fromEntries(r.joints.map(j=>[j.name,j.position_m])));
    const joints=Object.fromEntries(names.map(n=>[n,[0,1,2].map(k=>quantile(maps.map(m=>m[n][k]),.5))]));
    const spread=Math.max(...names.map(n=>quantile(maps.map(m=>norm(sub(m[n],joints[n]))),.9)));
    if(spread>.004)throw Error(`Dock moving: ${(spread*1000).toFixed(1)} mm spread (limit 4 mm)`);
    return {joints,frames:rows.length,spread90_m:spread,still:true,t_end_ms:end.t_ms,record_ids:rows.map(r=>r.id)};
  }
}
export function currentDock(d,session,reference){return !!d&&d.session===session&&JSON.stringify(d.reference)===JSON.stringify(reference);}
export function makeDock(name,window,model,context){
  const fit=fitHand(model.dock,window.joints),door_dir=mul(fit.R,model.door);
  const pickups=Object.fromEntries(Object.entries(model.pickups).map(([n,p])=>[n,apply(fit,p)]));
  pickups.standoff=add(pickups.lower,door_dir.map(v=>v*.05));
  return {...context,format:'labspace-arm-dock-v1',kind:'dock',dock:name,t_end_ms:window.t_end_ms,rms_m:fit.rms_m,scale:fit.s,pickups,door_dir,
    frames:window.frames,still:true,spread90_m:window.spread90_m,record_ids:window.record_ids,fit,uncertainty:'unavailable',accepted_for_motion:false};
}
