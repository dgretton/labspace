export const FEATURES=['front-left','front-right','back-right','back-left'];
export function finite(v,n) {return Array.isArray(v)&&v.length===n&&v.every(x=>typeof x==='number'&&Number.isFinite(x));}
export function pose(p) {
  if(!p||p.emulatedPosition) return null;
  const a=p.transform.position,q=p.transform.orientation;
  const r={position_m:[a.x,a.y,a.z],quaternion_xyzw:[q.x,q.y,q.z,q.w],emulated_position:p.emulatedPosition??false};
  return finite(r.position_m,3)&&finite(r.quaternion_xyzw,4)&&Math.abs(Math.hypot(...r.quaternion_xyzw)-1)<.01?r:null;
}
export function transformPoint(p,offset) {
  const norm=Math.hypot(...p.quaternion_xyzw);
  const [x,y,z,w]=p.quaternion_xyzw.map(v=>v/norm),[a,b,c]=offset;
  const u=[2*(y*c-z*b),2*(z*a-x*c),2*(x*b-y*a)];
  return [a+w*u[0]+y*u[2]-z*u[1],b+w*u[1]+z*u[0]-x*u[2],c+w*u[2]+x*u[1]-y*u[0]].map((v,i)=>v+p.position_m[i]);
}
export function calibration(value,hand,profiles) {
  if(!value) return null;
  if(value.format!=='labspace-webxr-tip-v1'||value.status!=='repeatability_checked'||value.pose_source!=='webxr-grip'||value.handedness!==hand||!finite(value.tip_in_grip_m,3)||!Array.isArray(value.profiles)||JSON.stringify(value.profiles)!==JSON.stringify(profiles)||!value.revision) throw Error('Calibration must match WebXR grip, selected hand and profiles; OVR/Unity offsets are incompatible');
  return value;
}
export function selected(inputs,mode,hand) {
  const matches=[...inputs].filter(s=>s.handedness===hand&&(mode==='finger'?!!s.hand:!s.hand&&!!s.gripSpace));
  return matches.length===1?matches[0]:null;
}
export class ReferenceGuard {
  constructor(now=0) {this.generation=0;this.settled=now;this.hasRecords=false;this.ended=false;}
  reset(now) {if(this.hasRecords) this.ended=true;else {this.generation++;this.settled=now;}return !this.ended;}
  ready(now) {return !this.ended&&now-this.settled>=3000;}
  record() {this.hasRecords=true;}
}
