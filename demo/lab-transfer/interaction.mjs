// UI intent heuristics, not measurement-noise or tracking-quality estimates.
import {transformPoint} from './point.mjs';
export const INPUT_POLICY=Object.freeze({pinch_semantics:'hold-state-in-band-v1',refractory_ms:1000,max_frame_gap_ms:250,volume_ms:500,dwell_ms:450,dwell_radius_m:.006,open_ms:200,closed_ms:100,open_m:.04,closed_m:.025,gaze_ms:700,volume:{x:[-.5,.5],y:[-.65,.35],z:[-.8,-.1]}});
export const PANEL_POLICY=Object.freeze({revision:'independent-panel-latch-v1',gaze_ms:700,grace_ms:1500,near_margin_m:.04,early_plane_confirm_ms:5000,controller:'right-controller-panel-only-in-finger-mode'});
const length=a=>Math.hypot(...a), sub=(a,b)=>a.map((v,i)=>v-b[i]);
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
export function headLocal(point,head){const [x,y,z,w]=head.quaternion_xyzw;return transformPoint({position_m:[0,0,0],quaternion_xyzw:[-x,-y,-z,w]},sub(point,head.position_m));}
export class PinchIntent {
  constructor(now=0){this.reset(now,'Start');}
  reset(now,reason='Transition'){this.since=now;this.lastUpdate=null;this.ids=null;this.volumeAt=null;this.dwellAt=null;this.anchor=null;this.openAt=null;this.closedAt=null;this.phase='unknown';this.intent=null;this.reason=reason;this.latch=false;}
  update({now,right,left,head,ids,intent='capture',fresh=true}){
    if(this.lastUpdate!==null&&now-this.lastUpdate>INPUT_POLICY.max_frame_gap_ms)this.reset(now,'Frame gap');
    if(!right||!left||!head){this.reset(now,'Both hands and viewer must be available');return {progress:0,reason:this.reason};}
    if(this.ids!==ids){this.reset(now,'Source transition');this.ids=ids;}
    this.lastUpdate=now;
    if(this.intent!==intent){this.intent=intent;this.dwellAt=now;this.anchor=[...right];this.openAt=null;this.phase='unknown';}
    const local=headLocal(left.wrist,head),v=INPUT_POLICY.volume;
    const inside=local.every((n,i)=>n>=[v.x,v.y,v.z][i][0]&&n<=[v.x,v.y,v.z][i][1]);
    if(inside)this.volumeAt??=now;else this.volumeAt=null;
    if(intent==='capture'&&(!this.anchor||length(sub(right,this.anchor))>INPUT_POLICY.dwell_radius_m)){this.anchor=[...right];this.dwellAt=now;}
    const dwellMs=intent==='capture'?INPUT_POLICY.dwell_ms:INPUT_POLICY.gaze_ms;
    const dwell=(now-this.dwellAt)/dwellMs,volume=this.volumeAt===null?0:(now-this.volumeAt)/INPUT_POLICY.volume_ms;
    const settled=(now-this.since)/INPUT_POLICY.refractory_ms;
    const ready=dwell>=1&&volume>=1&&settled>=1;
    const distance=length(sub(left.thumb,left.index));
    let action=null,rejected=null;
    if(distance>=INPUT_POLICY.open_m){
      if(this.phase==='closing')rejected='Pinch did not stay closed';
      if(this.phase!=='open')this.openAt=now;
      this.phase='open';this.closedAt=null;this.latch=false;
    }else if(distance<=INPUT_POLICY.closed_m){
      if(this.phase==='open'){
        this.latch=ready&&this.openAt!==null&&now-this.openAt>=INPUT_POLICY.open_ms;
        this.closedAt=now;this.phase='closing';
      }else if(this.phase==='unknown'){
        this.phase='held';rejected='Open left pinch before closing';
      }
    }
    // In the hysteresis band, retain the observed state and its timers. Once the
    // close edge is crossed, closure persists until the open edge is observed.
    if(this.phase==='closing'&&now-this.closedAt>=INPUT_POLICY.closed_ms){
      if(this.latch&&ready&&(intent!=='capture'||fresh))action=intent;
      else rejected=!(this.latch&&ready)?'Pinch before dwell/volume/open/refractory arming':'No fresh right-hand measurement';
      this.phase='held';this.openAt=null;this.anchor=null;this.dwellAt=now;
    }
    const openReady=this.openAt!==null&&now-this.openAt>=INPUT_POLICY.open_ms;
    this.reason=!inside?'Hold left hand in front':settled<1?'Wait after transition':volume<1?'Hold left hand in front briefly':dwell<1?(intent==='capture'?'Hold right fingertip still':'Look at control to arm'):!openReady?'Open left pinch':'Armed · pinch once';
    return {action,rejected,progress:Math.max(0,Math.min(1,dwell,volume,settled,openReady?1:0)),reason:this.reason,inside};
  }
}

// Panel gestures use only the left control hand and the shared gaze latch. They
// never require the measuring fingertip to dwell or produce a fresh measurement.
export class PanelPinch {
  constructor(){this.reset();}
  reset(){this.last=null;this.source=null;this.since=null;this.volumeAt=null;this.openAt=null;this.closedAt=null;this.phase='unknown';this.target=null;}
  update({now,left,head,id,aim}){
    if(this.last!==null&&now-this.last>INPUT_POLICY.max_frame_gap_ms)this.reset();
    if(!left||!head||id==null){this.reset();return {action:null,reason:'Left control hand and viewer required'};}
    if(this.source!==id){this.reset();this.source=id;this.since=now;}
    this.last=now;
    const local=headLocal(left.wrist,head),v=INPUT_POLICY.volume;
    const inside=local.every((n,i)=>n>=[v.x,v.y,v.z][i][0]&&n<=[v.x,v.y,v.z][i][1]);
    if(inside)this.volumeAt??=now;else this.volumeAt=null;
    const ready=aim.ready&&!!aim.control&&now-this.since>=INPUT_POLICY.refractory_ms&&this.volumeAt!==null&&now-this.volumeAt>=INPUT_POLICY.volume_ms;
    const distance=length(sub(left.thumb,left.index));let action=null,rejected=null;
    if(distance>=INPUT_POLICY.open_m){
      if(this.phase==='closing')rejected='Panel pinch did not stay closed';
      if(this.phase!=='open')this.openAt=now;
      this.phase='open';this.closedAt=null;this.target=null;
    }else if(distance<=INPUT_POLICY.closed_m){
      if(this.phase==='open'){this.target=ready&&now-this.openAt>=INPUT_POLICY.open_ms?aim.control:null;this.closedAt=now;this.phase='closing';}
      else if(this.phase==='unknown')this.phase='held';
    }
    if(this.phase==='closing'&&now-this.closedAt>=INPUT_POLICY.closed_ms){
      if(ready&&this.target===aim.control)action=this.target;
      else if(aim.control)rejected='Panel pinch before gaze/left-hand/open arming';
      this.phase='held';this.openAt=null;
    }
    const open=this.openAt!==null&&now-this.openAt>=INPUT_POLICY.open_ms;
    return {action,rejected,reason:!aim.ready?'Look at a button to arm':!ready?'Hold left hand open in front':!open?'Open left pinch':'Button armed · left pinch or right trigger'};
  }
}

// Panel is fixed in world space until the wearer moves away or turns far away.
// Only then does it smoothly approach a new world anchor. Pitch/roll are not copied.
export class PanelAnchor {
  constructor(){this.reset();}
  reset(){this.position=null;this.goal=null;this.yaw=0;this.goalYaw=0;this.time=null;this.clearAim();}
  clearAim(){this.control=null;this.controlAt=0;this.armed=false;this.strictAt=null;this.aimAt=null;this.layout=null;}
  update(head,now){
    const forward=sub(transformPoint(head,[0,0,-1]),head.position_m);
    const n=Math.hypot(forward[0],forward[2]);
    if(n<.001)return this.matrix();
    const flat=[forward[0]/n,0,forward[2]/n],desired=head.position_m.map((x,i)=>x+flat[i]*1.25+(i===1?-.15:0));
    const desiredYaw=Math.atan2(-flat[0],-flat[2]);
    if(!this.position){this.position=desired;this.goal=[...desired];this.yaw=this.goalYaw=desiredYaw;}
    const toPanel=sub(this.position,head.position_m),distance=length(toPanel);
    if(distance>.0&&(dot(toPanel,flat)/distance<Math.cos(Math.PI/3)||distance>1.9||distance<.65||Math.abs(toPanel[1])>.7)){this.goal=desired;this.goalYaw=desiredYaw;}
    const dt=this.time===null?0:Math.max(0,Math.min(100,now-this.time))/1000,alpha=1-Math.exp(-dt/.5);
    this.position=this.position.map((x,i)=>x+alpha*(this.goal[i]-x));
    const delta=Math.atan2(Math.sin(this.goalYaw-this.yaw),Math.cos(this.goalYaw-this.yaw));this.yaw+=alpha*delta;this.time=now;
    return this.matrix();
  }
  matrix(){if(!this.position)return null;const c=Math.cos(this.yaw),s=Math.sin(this.yaw),[x,y,z]=this.position;return [c,0,-s,0,0,1,0,0,s,0,c,0,x,y,z,1];}
  surface(ray){
    const m=this.matrix();if(!m||!ray)return null;
    const normal=[m[8],m[9],m[10]],denom=dot(ray.direction,normal);
    if(!Number.isFinite(denom)||Math.abs(denom)<1e-8)return null;
    const distance=dot(sub(this.position,ray.origin),normal)/denom;
    if(!(distance>0)||distance>ray.range)return null;
    const point=ray.origin.map((v,i)=>v+distance*ray.direction[i]),delta=sub(point,this.position);
    if(Math.abs(dot(delta,[m[0],m[1],m[2]]))>.55||Math.abs(delta[1])>.25)return null;
    return {point,distance};
  }
  hit(ray,controls=['redo','plane','done']){
    const m=this.matrix();if(!m||!ray)return null;
    const normal=[m[8],m[9],m[10]],right=[m[0],m[1],m[2]],denom=dot(ray.direction,normal);
    if(!Number.isFinite(denom)||Math.abs(denom)<1e-8)return null;
    const t=dot(sub(this.position,ray.origin),normal)/denom;
    if(!(t>0)||t>ray.range)return null;
    const delta=sub(ray.origin.map((v,i)=>v+t*ray.direction[i]),this.position),x=dot(delta,right),y=delta[1];
    // Exact painted rectangles, including gaps; no gaze latch or grace here.
    const u=(x+.55)/1.1*1024,v=(.25-y)/.5*384,width=1024/controls.length,index=Math.floor(u/width);
    if(index<0||index>=controls.length||u<index*width+8||u>(index+1)*width-8||v<300||v>376)return null;
    return {control:controls[index],point:ray.origin.map((value,i)=>value+t*ray.direction[i]),distance:t};
  }
  aim(head,now,controls=['redo','plane','done']){
    const layout=controls.join('/');
    if(this.layout!==layout||(this.aimAt!==null&&now-this.aimAt>INPUT_POLICY.max_frame_gap_ms))this.clearAim();
    this.layout=layout;this.aimAt=now;
    const m=this.update(head,now);if(!m)return {control:null,ready:false};
    const normal=[m[8],m[9],m[10]],right=[m[0],m[1],m[2]],ray=sub(transformPoint(head,[0,0,-1]),head.position_m),denom=dot(ray,normal);
    let control=null,near=false;
    if(Math.abs(denom)>1e-8){const t=dot(sub(this.position,head.position_m),normal)/denom;
      if(t>0){const delta=sub(head.position_m.map((v,i)=>v+t*ray[i]),this.position),x=dot(delta,right),y=delta[1];
        const width=1.1/controls.length,index=controls.indexOf(this.control),margin=PANEL_POLICY.near_margin_m;
        if(Math.abs(x)<=.55&&y>=-.25&&y<=-.14)control=controls[Math.min(controls.length-1,Math.floor((x+.55)/width))];
        near=index>=0&&x>=-.55+index*width-margin&&x<=-.55+(index+1)*width+margin&&y>=-.25-margin&&y<=-.14+margin;}}
    // Moving onto another button is an explicit target change, never grace.
    if(!control&&this.armed&&near&&now-this.strictAt<=PANEL_POLICY.grace_ms)return {control:this.control,ready:true};
    if(control!==this.control){this.control=control;this.controlAt=now;this.armed=false;}
    if(control){this.strictAt=now;if(now-this.controlAt>=PANEL_POLICY.gaze_ms)this.armed=true;}else this.armed=false;
    return {control,ready:!!control&&this.armed};
  }
}
