import {pose,selected} from './shared/point.mjs';
import {renderer} from './shared/view.mjs';
import {PanelPinch,INPUT_POLICY,PANEL_POLICY} from './shared/interaction.mjs';
import {models,fitHand,apply,StillWindow,makeDock,currentDock} from './geometry.mjs';
import {HandFiducialGate} from './hand_fiducial.mjs';
import {scene} from './scene.mjs';
import {request,ReceiptStream} from './stream.mjs';
const $=id=>document.getElementById(id),owner=crypto.randomUUID(),reference={id:crypto.randomUUID(),type:'local-floor',generation:0};
const controls=['mode','ready','measure','dock','target','done'],window=new StillWindow(),pinch=new PanelPinch();
let gate,gateStatus='',info,model,modelInfo,stream,xr,ref,draw,startReceipt,active=false,ended=false,starting=false,xrEnded=false,exitPromise,exitFailure=null;
let role='arm',names=['nest','dock-b'],dockIndex=0,targetIndex=0,docks={},live=null,moves=[],movesBound=false,lastFitAt=-Infinity;
let began=0,settled=0,lastSample=-Infinity,lastFrame=null,lastPositions=null,lastSource=null,aim={control:null,ready:false},aimAt=-Infinity;
let timer,pollTimer,rows=[],notice='Real left behind print → snap → withdraw tilted → Ready',stopReason='',events=[],sources=new WeakMap(),sourceCount=0;
const targets=['lower','upper','standoff'];
let interruption=null,interruptionCount=0,lastInterruptionEnd=null;
function status(s){$('status').textContent=s;}
function event(type,extra={}){const e={kind:'event',type,monotonic_ms:performance.now(),wallclock_ms:Date.now(),reference:{...reference},...extra};events.push(e);if(active)stream.send([e]);}
function source(s){if(!sources.has(s))sources.set(s,++sourceCount);return {runtime_id:sources.get(s),handedness:s.handedness,profiles:[...s.profiles],target_ray_mode:s.targetRayMode};}
function clear(){gate?.reset();window.clear();live=null;lastPositions=null;lastSource=null;lastFitAt=-Infinity;pinch.reset();draw?.clearAim();aim={control:null,ready:false};aimAt=-Infinity;}
function flush(){if(rows.length){const batch=rows;rows=[];stream.send(batch);}}
function warnings(now){
  return interruptionCount?[`TRACKING INTERRUPTION x${interruptionCount} (${interruption?'ongoing':`last ${Math.round((now-lastInterruptionEnd)/1000)} s ago`})`,'Done = abort and restart if thorough']:[];
}
function visibility(){
  if(!active||ended)return false;
  const now=performance.now(),state=xr.visibilityState;
  if(now-began>=info.duration_s*1000){stop('Capture deadline');return false;}
  if(state!=='visible'&&!interruption){
    interruption={index:++interruptionCount,began_ms:now,state};
    flush();event('tracking-interruption-begin',{...interruption});
    clear();lastFrame=null;notice='Tracking paused; dock sampling window cleared';
    if(!ended)status([notice,...warnings(now)].join('\n'));
  }else if(state==='visible'&&interruption){
    event('tracking-interruption-end',{index:interruption.index,state,began_ms:interruption.began_ms,duration_ms:now-interruption.began_ms});
    lastInterruptionEnd=now;interruption=null;clear();lastFrame=null;
    notice='Tracking resumed; collect a fresh window before Measure';
    if(!ended)status([notice,...warnings(now)].join('\n'));
  }
  return state==='visible'&&!ended;
}
function joints(frame,s){
  const result=[];
  for(const [name,space] of s.hand){const p=frame.getJointPose(space,ref),v=pose(p);if(!v||!Number.isFinite(p.radius)||p.radius<=0)return null;result.push({name,...v,radius_m:p.radius});}
  if(result.length!==25||new Set(result.map(j=>j.name)).size!==25||result.every(j=>j.position_m.every((v,i)=>v===result[0].position_m[i])))return null;
  return result;
}
function action(name){
  if(!active)return;
  if(name==='done'){stop('Operator Done');return;}
  if(!visibility()||performance.now()<settled+3000)return;
  draw.clearAim();pinch.reset();aim={control:null,ready:false};
  if(name==='ready'){clear();gate.arm(performance.now());notice='Wait for a fresh stationary window';event('hand_fiducial-ready',{role,meaning:'Operator asserts command/seating finished; not arrival evidence'});}
  if(name==='mode'){role=role==='arm'?'dock':'arm';clear();notice=`${role}: repeat handoff; check fit follows print`;event('role-selected',{role});}
  if(name==='dock'){dockIndex=(dockIndex+1)%names.length;clear();notice=`Selected dock ${names[dockIndex]}`;event('dock-selected',{dock:names[dockIndex]});}
  if(name==='target'){targetIndex=(targetIndex+1)%targets.length;event('target-selected',{target:targets[targetIndex]});}
  if(name==='measure'){
    if(role!=='dock'){notice='Choose Dock mode before measuring';return;}
    try{
      const w=window.measure(performance.now()),d=makeDock(names[dockIndex],w,model,{id:crypto.randomUUID(),session:info.session,reference:{...reference},model_sha256:modelInfo.solo_sha256,run:null});
      flush();stream.send([d]);docks[d.dock]=d;notice=`Measured ${d.dock}: ${(d.rms_m*1000).toFixed(1)} mm RMS; saving…`;
      event('dock-measured',{dock:d.dock,record_id:d.id});
    }catch(e){notice=String(e);}
  }
}
async function exitXR(){
  if(!xr||xrEnded)return;if(exitPromise)return exitPromise;
  exitPromise=(async()=>{try{await xr.end();xrEnded=true;exitFailure=null;}catch(e){exitFailure=String(e);status(`Exit failed: ${e}. Use Exit VR again.`);}finally{exitPromise=null;$('exit').disabled=xrEnded;}})();return exitPromise;
}
async function stop(reason){
  if(ended)return;ended=true;active=false;stopReason=reason;live=null;moves=[];clearTimeout(timer);clearTimeout(pollTimer);
  for(const id of ['mode','ready','measure','dock','target','stop'])$(id).disabled=true;
  const exiting=exitXR();
  if(stream){flush();await stream.drain();}
  await exiting;
  try{await request('/stop',{session:info.session,owner,reason});}catch(e){notice=String(e);}
  const final={type:'final-state',reason,packets:stream?.packets.length??0,acknowledged:stream?.acknowledged??0,failure:stream?.failure??null,exitFailure,events,hand_fiducial_gate_counts:gate?.counts};
  try{await request('/events',{session:info.session,owner,seq:0,event:final});}catch(e){notice=`Final event delivery failed: ${e}`;}
  status(`Stopped: ${reason}. Packets ${stream?.acknowledged??0}/${stream?.packets.length??0}. ${stream?.failure??''} ${notice}. Export journal if delivery or exit failed.`);
}
function updateMoves(text){
  const complete=text.slice(0,text.lastIndexOf('\n')+1);const parsed=[];
  for(const line of complete.split('\n').filter(Boolean)){
    const r=JSON.parse(line);if(!Array.isArray(r.grip)||r.grip.length!==3||!r.grip.every(Number.isFinite))continue;
    // New logs can bind each row; old armloop logs require the operator assertion.
    if(r.session||r.reference){if(!currentDock(r,info.session,reference))continue;}else if(!movesBound)continue;
    parsed.push(r);
  }moves=parsed.slice(-300);
}
async function poll(){
  if(ended)return;
  try{const s=await request('/session');if(s.session!==info.session||s.phase==='closed')throw Error(s.reason??'Session replaced');
    const r=await fetch('/moves',{signal:AbortSignal.timeout(5000),cache:'no-store'});if(!r.ok)throw Error(`Moves log ${r.status}`);const text=await r.text();if(!ended)updateMoves(text);
  }catch(e){if(!ended)stop(String(e));return;}
  if(!ended)pollTimer=setTimeout(poll,1000);
}
function gateEvent(result){if(result.reason!==gateStatus){gateStatus=result.reason;if(result.accepted)notice='Stationary rows recording · nominal fit, uncertainty unavailable';event('hand_fiducial-gate',{role,...result,counts:{...gate.counts}});}}
function tick(t,frame){
  if(ended||frame.session!==xr)return;
  try{
    const now=performance.now();
    if(!active){draw(frame,ref,'Preparing explicit Start…');xr.requestAnimationFrame(tick);return;}
    if(now-began>=info.duration_s*1000){stop('Capture deadline');return;}
    if(!visibility()){
      if(ended)return;
      const message='Tracking paused · sampling and controls suspended',warning=warnings(now);
      status([message,...warning].join('\n'));draw(frame,ref,message,[],{controls,buttonLabels:['Arm / Dock','Ready','Measure','Next dock','Target','Done'],warnings:warning});
      xr.requestAnimationFrame(tick);return;
    }
    if(lastFrame!==null&&now-lastFrame>250)clear();lastFrame=now;
    const head=pose(frame.getViewerPose(ref));
    if(!head)clear();
    const ready=now>=settled+3000;
    aim=head&&ready?draw.aim(head,now,controls):{control:null,ready:false};aimAt=now;
    const right=selected(xr.inputSources,'finger','right'),rj=right&&head&&joints(frame,right),rm=rj&&Object.fromEntries(rj.map(j=>[j.name,j.position_m]));
    const gesture=pinch.update({now,left:rm?{wrist:rm.wrist,thumb:rm['thumb-tip'],index:rm['index-finger-tip']}:null,head,id:right?source(right).runtime_id:null,aim}); // Reuse the gate for the RIGHT control hand; left is the hand fiducial.
    if(gesture.action)action(gesture.action);if(ended)return;
    const s=selected(xr.inputSources,'finger','left'),js=s&&head&&ready&&joints(frame,s);
    if(!js){window.clear();live=null;lastPositions=null;if(ready)gateEvent(gate.missing());}
    else if(now-lastSample>=100){
      const meta=source(s),positions=js.flatMap(j=>j.position_m);
      if(lastSource!==null&&lastSource!==meta.runtime_id){gate.reset();window.clear();lastPositions=null;live=null;}
      const repeat=lastPositions&&positions.every((v,i)=>v===lastPositions[i]);lastPositions=positions;lastSource=meta.runtime_id;
      if(!repeat){
        lastSample=now;
        const row={format:'labspace-arm-joints-v1',kind:'hand',id:crypto.randomUUID(),session:info.session,reference:{...reference},role,visibility:xr.visibilityState,tracking_interruption_count:interruptionCount,
          monotonic_ms:now,t_ms:performance.timeOrigin+t,clocks:{time_origin_ms:performance.timeOrigin,callback_timestamp_ms:t,performance_now_ms:now,wallclock_ms:Date.now()},source:meta,viewer:head,joints:js};
        const admission=gate.step(row);gateEvent(admission);
        if(admission.accepted){row.admission={...admission,policy_sha256:modelInfo.hand_fiducial_sha256};
        const tracked=Object.fromEntries(js.map(j=>[j.name,j.position_m]));
        try{const fit=fitHand(model[role],tracked);row.fit={...fit,uncertainty:'unavailable',accepted_for_motion:false,model_sha256:role==='arm'?modelInfo.arm_sha256:modelInfo.solo_sha256};live={role,fit,grip:role==='arm'?apply(fit,model.grip):null};lastFitAt=now;}catch(e){live=null;row.fit_error=String(e);}
        rows.push(row);window.push(row);if(rows.length>=5)flush();
        }else {window.clear();live=null;}
      }
    }
    if(now-lastFitAt>250)live=null;
    const dock=docks[names[dockIndex]],target=targets[targetIndex],view=scene({live,dock,target,session:info.session,reference,moves});
    // Current validated joints remain a display aid before admission; never queued by drawing.
    if(js){const vertices=[];for(const j of js)for(let k=0;k<3;k++){const a=[...j.position_m],b=[...a];a[k]-=.003;b[k]+=.003;vertices.push(...a,...b);}view.geometry.push({vertices,color:gate.accepted?[.2,1,.5,1]:[1,.65,.15,1]});}
    const stale=Object.values(docks).filter(d=>!currentDock(d,info.session,reference)).map(d=>d.dock);
    const staleText=stale.length?`STALE: ${stale.join(', ')} — measure again`:'';$('stale').textContent=staleText;
    const message=`LIVE: ${role.toUpperCase()} · ${live?`${(live.fit.rms_m*1000).toFixed(1)} mm fit RMS`:(js?'awaiting measurement admission':'left hand fiducial unavailable; repeat handoff')}\n${names[dockIndex]} / ${target}: ${view.error_mm===null?'no current error':`${view.error_mm.toFixed(1)} mm error`}\n${ready?gate.state:'Reference settling · three seconds'}\n${notice} · right pinch / trigger\nSaved packets ${stream.acknowledged}/${stream.packets.length} · ${moves.length} observed moves\nStay within reach · nominal fit · uncertainty unavailable`;
    const warning=warnings(now);status([message,...warning].join('\n'));draw(frame,ref,message,[],{warnings:warning,control:aim.control,armed:aim.ready,controls,buttonLabels:['Arm / Dock','Ready','Measure','Next dock','Target','Done'],geometry:view.geometry,markers:view.markers,staleText});xr.requestAnimationFrame(tick);
  }catch(e){stop(String(e));}
}
$('start').onclick=async()=>{
  if(starting||ended||$('start').disabled)return;starting=true;$('start').disabled=true;
  try{
    names=$('names').value.split(',').map(n=>n.trim());if(!names.length||names.length>8||new Set(names).size!==names.length||names.some(n=>!(/^[a-z0-9][a-z0-9_-]{0,31}$/).test(n)))throw Error('Use 1–8 distinct short dock names');
    const mode=$('sessionMode').value;if(!['immersive-vr','immersive-ar'].includes(mode))throw Error('Choose VR or AR');
    movesBound=$('bindMoves').checked;
    xr=await navigator.xr.requestSession(mode,{requiredFeatures:['local-floor','hand-tracking']});
    xr.addEventListener('end',()=>{xrEnded=true;$('exit').disabled=true;stop('XR ended');});
    xr.addEventListener('visibilitychange',()=>visibility());
    ref=await xr.requestReferenceSpace('local-floor');
    ref.addEventListener('reset',()=>{reference.generation++;settled=performance.now();clear();movesBound=false;moves=[];draw?.reset();notice='Reference reset: all old dock targets are stale';event('reference-reset');});
    xr.addEventListener('inputsourceschange',()=>{clear();event('sources-changed');});
    xr.addEventListener('select',e=>{const right=[...xr.inputSources].filter(s=>s.handedness==='right'&&!s.hand);if(active&&visibility()&&performance.now()>=settled+3000&&performance.now()-aimAt<=250&&right.length===1&&right[0]===e.inputSource&&aim.ready)action(aim.control);});
    const gl=$('canvas').getContext('webgl',{xrCompatible:true,alpha:true});if(!gl)throw Error('WebGL unavailable');await gl.makeXRCompatible();xr.updateRenderState({baseLayer:new XRWebGLLayer(xr,gl)});draw=renderer(gl);
    if(ended){await exitXR();return;}xr.requestAnimationFrame(tick);
    stream=new ReceiptStream(info.session,owner,reason=>stop(reason));began=performance.now();timer=setTimeout(()=>stop('Capture deadline'),info.duration_s*1000);
    startReceipt=await request('/start',{session:info.session,owner,configuration:{format:'labspace-arm-view-v1',reference:{...reference},names,axes:'Native WebXR right-handed Y-up, metres, xyzw',model_hashes:[modelInfo.arm_sha256,modelInfo.solo_sha256],mapping:'Supplied proposed CAD joint names, fixed scale; no outlier dropping',input_policy:INPUT_POLICY,panel_policy:PANEL_POLICY,hand_fiducial_policy_sha256:modelInfo.hand_fiducial_sha256,stationary_measurements:true,tracking_interruption_policy:'warn-and-continue-v1',control_hand:'right',moves_same_reference_asserted:movesBound}});
    if(startReceipt.session!==info.session||startReceipt.owner!==owner)throw Error('Start receipt mismatch');
    if(ended){await request('/stop',{session:info.session,owner,reason:stopReason});await exitXR();return;}
    active=true;settled=performance.now();visibility();if(ended)return;for(const id of ['mode','ready','measure','dock','target','stop','exit'])$(id).disabled=false;for(const id of ['names','sessionMode','bindMoves'])$(id).disabled=true;poll();
  }catch(e){stop(String(e));}
};
for(const name of ['mode','ready','measure','dock','target'])$(name).onclick=()=>action(name);
$('stop').onclick=()=>stop('Operator Done');$('exit').onclick=()=>ended?exitXR():stop('Operator Exit VR');
$('export').onclick=()=>{const data={format:'labspace-arm-view-journal-v1',info,owner,reference,startReceipt,packets:stream?.packets??[],pending:[...(stream?.pending??[]),...rows],acknowledged:stream?.acknowledged??0,failure:stream?.failure??null,stopReason,exitFailure,events,docks,hand_fiducial_gate_counts:gate?.counts};const u=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download=`arm-view-${info?.session??'unstarted'}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};
try{
  [info,modelInfo]=await Promise.all([request('/session'),request('/models')]);if(info.phase!=='preparing')throw Error('Use a fresh server/run; no rejoin');model=models(modelInfo.arm,modelInfo.solo);gate=new HandFiducialGate(modelInfo.hand_fiducial);
  for(const d of await request('/docks'))docks[d.dock]=d;
  $('stale').textContent=Object.keys(docks).length?`STALE: ${Object.keys(docks).join(', ')} — measure in this session`:'';
  if(!navigator.xr)throw Error('WebXR unavailable: open localhost in the Quest browser');
  $('start').disabled=false;status('Ready. Choose names and Start; handoff to the selected left print within reach.');
}catch(e){status(String(e));}
