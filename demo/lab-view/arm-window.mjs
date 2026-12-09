import {fitHand,norm,sub} from '../arm-view/geometry.mjs';
const quantile=(a,q)=>{const v=[...a].sort((x,y)=>x-y),k=(v.length-1)*q,i=Math.floor(k);return v[i]+(v[Math.ceil(k)]-v[i])*(k-i);};
// One complete, original still window per explicit Ready. Shape is conditional
// diagnostics, never identity; measured rows/scatter are not repaired or averaged.
export class ArmWindow {
 constructor(spec){this.spec=spec;this.counts={};this.reset();}
 reset(){this.armedAt=null;this.rows=[];this.context=null;this.accepted=false;this.window=null;this.state='Ready after move/seating required';this.last=null;}
 arm(now){this.reset();this.armedAt=now;}
 report(reason,details={}){this.state=reason;this.counts[reason]=(this.counts[reason]??0)+1;return this.last={accepted:false,reason,...details};}
 missing(){this.reset();return this.report('Tracking interruption; Ready required');}
 takeWindow(){const w=this.window;this.window=null;return w;}
 step(row){
  if(this.accepted)return this.last;
  const p=this.spec.arm_policy,now=row.monotonic_ms;
  if(this.armedAt===null)return this.report('Ready after move/seating required');
  const context=JSON.stringify([row.session,row.reference,row.source,row.clocks?.time_origin_ms,row.tracking_interruption_count]);
  if(this.context!==null&&context!==this.context)return this.missing();
  this.context=context;
  const names=Object.keys(this.spec.template),tracked=Object.fromEntries(row.joints.map(j=>[j.name,j.position_m]));
  if(!Number.isFinite(now)||row.source?.handedness!=='left'||row.joints.length!==25||Object.keys(tracked).length!==25||row.joints.some(j=>j.emulated_position!==false)||!names.every(n=>tracked[n]?.length===3&&tracked[n].every(Number.isFinite)))return this.missing();
  const prev=this.rows.at(-1);
  if(prev&&(now<=prev.monotonic_ms||now-prev.monotonic_ms>p.maximum_gap_ms))return this.missing();
  if(prev&&row.joints.every(j=>j.position_m.every((x,k)=>x===prev.joints.find(v=>v.name===j.name).position_m[k])))return this.report('Repeated positions; waiting for a still window');
  let fit;try{fit=fitHand(this.spec.template,tracked);}catch{return this.missing();}
  const worst=Object.entries(fit.residual_m).sort((a,b)=>b[1]-a[1])[0],shape={rms_m:fit.rms_m,max_joint_m:worst[1],worst_joint:worst[0],pass:fit.rms_m<=p.shape_report_rms_m,threshold_m:p.shape_report_rms_m};
  if(fit.rms_m>p.coarse_shape_rms_m){this.rows=[];return this.report('Coarse shape refusal; waiting for a still window',{shape});}
  this.rows.push({...row,shape_status:shape});this.rows=this.rows.filter(r=>r.monotonic_ms>=now-p.window_ms).slice(-p.maximum_rows);
  const maps=this.rows.map(r=>Object.fromEntries(r.joints.map(j=>[j.name,j.position_m])));
  const centres=Object.fromEntries(names.map(n=>[n,[0,1,2].map(k=>quantile(maps.map(m=>m[n][k]),.5))]));
  const spread=Math.max(...names.map(n=>quantile(maps.map(m=>norm(sub(m[n],centres[n]))),.9)));
  const latest=Math.max(...names.map(n=>norm(sub(tracked[n],centres[n]))));
  const details={shape,spread90_m:spread,latest_displacement_m:latest,frames:this.rows.length,span_ms:now-this.rows[0].monotonic_ms,ready_at_ms:this.armedAt};
  if(this.rows.length<p.minimum_samples||details.span_ms<p.minimum_span_ms||spread>p.spread90_m||latest>p.latest_displacement_m)return this.report('Waiting for a still window',details);
  const maxShape=this.rows.reduce((a,r)=>r.shape_status.rms_m>a.rms_m?r.shape_status:a,shape);
  this.accepted=true;this.state='One still window saved; Move or new Ready next';
  this.last={accepted:true,reason:this.state,...details,shape:maxShape};
  this.window=this.rows;this.rows=[];return this.last;
 }
 lines(){const r=this.last,mm=x=>Number.isFinite(x)?(x*1000).toFixed(1):'?';return [this.state,r?.shape?`Shape ${mm(r.shape.rms_m)} mm RMS · max ${mm(r.shape.max_joint_m)} mm ${r.shape.worst_joint} · ${r.shape.pass?'PASS':'WEAK'} vs 10 mm (report only)`:'Shape waiting',r?`Stillness p90 ${mm(r.spread90_m)} / latest ${mm(r.latest_displacement_m)} mm (limit 4); ${r.frames??0} rows`:''];}
}
