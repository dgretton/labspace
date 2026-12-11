import {ArmWindow} from './arm-window.mjs';
// Native local-floor +Y is up. This is a coarse pose requirement, not identity
// classification or a change to the arm/template/measurement uncertainty model.
export const DECK_POLICY=Object.freeze({revision:'rolling-upright-deck-v1',maximum_tilt_degrees:45,minimum_axis_m:.03,maximum_windows:128});
export function upright(joints){
 const points=Object.fromEntries(joints.map(j=>[j.name,j.position_m])),w=points.wrist;
 const tips=['index','middle','ring','pinky'].map(f=>points[`${f}-finger-tip`]);
 if(![w,...tips].every(p=>p?.length===3&&p.every(Number.isFinite)))return {pass:false,angle_degrees:null,threshold_degrees:DECK_POLICY.maximum_tilt_degrees};
 const axis=[0,1,2].map(k=>tips.reduce((s,p)=>s+p[k]-w[k],0)/4),length=Math.hypot(...axis);
 const angle=length>0?Math.acos(Math.max(-1,Math.min(1,axis[1]/length)))*180/Math.PI:null;
 return {pass:length>=DECK_POLICY.minimum_axis_m&&angle<=DECK_POLICY.maximum_tilt_degrees&&tips.every(p=>p[1]>w[1]),angle_degrees:angle,threshold_degrees:DECK_POLICY.maximum_tilt_degrees};
}
export class DeckCollection {
 constructor(spec){this.gate=new ArmWindow(spec);this.reset();}
 get counts(){return this.gate.counts;}
 reset(){this.running=false;this.gate.reset();this.last=null;this.saved=0;}
 arm(now){this.reset();this.running=true;this.gate.arm(now);}
 pause(reason='Tracking interrupted; waiting for fresh upright pose'){
  this.gate.reset();this.last={accepted:false,reason};
 }
 step(row){
  if(!this.running)return {accepted:false,reason:'Collection stopped'};
  const orientation=upright(row.joints);
  if(!orientation.pass){this.pause('Keep wrist down and fingers up (within 45° of vertical)');return this.last={...this.last,orientation};}
  if(this.gate.armedAt===null)this.gate.arm(row.monotonic_ms);
  const result=this.gate.step({...row,deck_orientation:orientation});
  return this.last={...result,reason:result.accepted?'Position recorded; collection continues':this.gate.armedAt===null?'Tracking interrupted; waiting for a fresh still pose':result.reason.replaceAll('window','pose'),orientation};
 }
 takeWindow(){
  const window=this.gate.takeWindow();
  if(window){this.saved++;this.gate.reset();} // No row belongs to two accepted windows.
  return window;
 }
 lines(){
  const r=this.last,angle=r?.orientation?.angle_degrees;
  return [`Collecting · ${this.saved} positions recorded this start`,
   r?.accepted?'Position recorded; waiting for the next still pose':r?.reason??'Waiting for an upright still pose',
   `Upright ${Number.isFinite(angle)?angle.toFixed(0)+'°':'waiting'} (≤45°) · ${r?.frames??0} rows · p90 ${Number.isFinite(r?.spread90_m)?(r.spread90_m*1000).toFixed(1):'?'} mm (≤4)`];
 }
}
