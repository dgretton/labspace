import {fitHand,norm,sub} from './geometry.mjs';
const quantile=(a,q)=>{const v=[...a].sort((x,y)=>x-y),k=(v.length-1)*q,i=Math.floor(k);return v[i]+(v[Math.ceil(k)]-v[i])*(k-i);};
export class HandFiducialGate {
  constructor(spec){this.spec=spec;this.counts={};this.reset();}
  reset(){this.armedAt=null;this.rows=[];this.context=null;this.accepted=false;this.state='Ready after move/seating required';}
  arm(now){this.reset();this.armedAt=now;}
  refuse(reason,details={}){this.counts[reason]=(this.counts[reason]??0)+1;this.state=reason;return {accepted:false,reason,...details};}
  missing(){this.rows=[];this.accepted=false;return this.refuse('Missing or unusable left hand fiducial');}
  step(row){
    const p=this.spec.policy,now=row.monotonic_ms,context=JSON.stringify([row.session,row.reference,row.role,row.source.runtime_id]);
    if(this.context!==null&&this.context!==context){this.reset();return this.refuse('Source or reference changed; Ready required');}
    this.context=context;
    if(this.armedAt===null)return this.refuse('Ready after move/seating required');
    const tracked=Object.fromEntries(row.joints.map(j=>[j.name,j.position_m]));
    if(Object.keys(tracked).length!==25||!Object.keys(this.spec.template).every(n=>tracked[n]?.length===3&&tracked[n].every(Number.isFinite)))return this.missing();
    let fit;try{fit=fitHand(this.spec.template,tracked);}catch{return this.missing();}
    const worst=Object.entries(fit.residual_m).sort((a,b)=>b[1]-a[1])[0],shape={rms_m:fit.rms_m,max_joint_m:worst[1],worst_joint:worst[0]};
    if(fit.rms_m>p.shape_rms_m||worst[1]>p.joint_residual_m){this.reset();return this.refuse('Rigid shape mismatch; repeat handoff and Ready',{shape});}
    const prev=this.rows.at(-1);
    if(prev&&(now-prev.monotonic_ms>p.maximum_gap_ms||now<=prev.monotonic_ms)){this.rows=[];this.accepted=false;this.armedAt=now;}
    this.rows.push(row);this.rows=this.rows.filter(r=>r.monotonic_ms>=now-p.window_ms);
    if(now-this.armedAt<p.timeout_ms)return this.refuse('Waiting after move/seating',{shape});
    if(this.rows.length<p.minimum_samples||now-this.rows[0].monotonic_ms<p.minimum_span_ms)return this.refuse('Collecting fresh stillness window',{shape});
    const maps=this.rows.map(r=>Object.fromEntries(r.joints.map(j=>[j.name,j.position_m]))),names=Object.keys(this.spec.template);
    const centres=Object.fromEntries(names.map(n=>[n,[0,1,2].map(k=>quantile(maps.map(m=>m[n][k]),.5))]));
    const spread=Math.max(...names.map(n=>quantile(maps.map(m=>norm(sub(m[n],centres[n]))),.9)));
    const latest=Math.max(...names.map(n=>norm(sub(tracked[n],centres[n]))));
    if(spread>p.spread90_m||latest>p.latest_displacement_m){this.reset();return this.refuse('Not settled; wait then Ready',{shape,spread90_m:spread,latest_displacement_m:latest});}
    this.accepted=true;this.state='Stationary shape plausible';return {accepted:true,reason:this.state,shape,spread90_m:spread,latest_displacement_m:latest,frames:this.rows.length,ready_at_ms:this.armedAt};
  }
}
