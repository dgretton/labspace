import {pose,selected} from './shared/point.mjs';
import {renderer} from './shared/view.mjs';
import {PanelPinch,INPUT_POLICY,PANEL_POLICY} from './shared/interaction.mjs';
import {request,ReceiptStream} from './stream.mjs';
import {ControllerView} from './shared/controllers.mjs';
import {overview,wireGeometry,describe,current,describeAssignment} from './resource-view.mjs';
import {HandFiducialGate} from './hand_fiducial.mjs';
import {ConductorLink} from './conductor-link.mjs';
import {Drift,armGeometry,priorMarker,boundEstimate,finite3,point,uncertaintyAt,crosses,rigid} from './display.mjs';
const conductor=new ConductorLink(),deckDrift=new Drift(),armDrift=new Drift();
let models,armGate,conductorTimer,armMissing=false,lastGateReason=null,commandRequest=null;
const controllers=new ControllerView();
const $=id=>document.getElementById(id),owner=crypto.randomUUID(),reference={id:crypto.randomUUID(),type:'local-floor',generation:0};
const controls=['view','site','mode','capture','feature','done'],pinch=new PanelPinch();
const labels=()=>mode==='arm'?['Ready','Move','Deck','Skip','Status','Done']:['New view',siteMode==='infer'?'Placement':'Next site','Mode','Capture','Arm','Done'];
function buttons(){for(const [i,c] of controls.entries())$(c).textContent=labels()[i];}
let resource,info,stream,xr,ref,draw,active=false,ended=false,starting=false,xrEnded=false,exitPromise,exitFailure=null,startReceipt;
let mode='hand',siteIndex=0,featureIndex=0,viewId=null,viewCount=0,viewStart=0,captureRequested=false,lastSource=null,lastPositions=null,lastSample=-Infinity;
let began=0,settled=0,lastFrame=null,aim={control:null,ready:false},aimAt=-Infinity,timer,pollTimer,result=null,rows=[],events=[],stopReason='',notice='Seat hand fiducial; handoff, then New view';
const sources=new WeakMap();let sourceCount=0;
let interruption=null,interruptionCount=0,lastInterruptionEnd=null;
let siteMode='declared',assignment=null,missingSince=null,viewRows=0;
let estimateBusy=false,estimateError=null;
function status(s){$('status').textContent=s;}
function waitingFor(now,ready,head,leftJoints){
 if(!ready)return 'Wait for three-second reference settling';
 if(!head)return 'Viewer pose unavailable; restore tracking, then start New view';
 if(estimateError)return `Estimate unavailable: ${estimateError}`;
 if(mode==='probe')return 'Show the left stylus; Capture three noncollinear named points';
 if(!viewId)return 'Real left behind print → snap → withdraw tilted; then New view';
 if(!leftJoints)return 'Joints missing: repeat handoff within reach; keep print seated';
 if(now-viewStart<1000)return 'Keep the hand fiducial seated; one-second view settling';
 if(viewRows<15||now-viewStart<2900)return `Collecting a two-second hand window (${viewRows} rows); keep the hand fiducial seated`;
 if(siteMode==='infer'&&assignment?.status==='ambiguous')return 'Sites ambiguous; use Next placement, seat at a different allowed site, then New view';
 if(siteMode==='infer'&&['unmatched','unavailable'].includes(assignment?.status))return `Site assignment ${assignment.status}; check placement and details before a fresh view`;
 if(estimateBusy)return 'Nestbox is solving the received observations';
 return 'Waiting for a complete received hand window; keep the hand fiducial visible';
}
function source(s){if(!sources.has(s))sources.set(s,++sourceCount);return {runtime_id:sources.get(s),handedness:s.handedness,profiles:[...s.profiles],target_ray_mode:s.targetRayMode};}
function flush(){if(rows.length){const b=rows;rows=[];stream.send(b);}}
function event(type,extra={}){const r={kind:'event',type,monotonic_ms:performance.now(),wallclock_ms:Date.now(),reference:{...reference},...extra};events.push(r);if(active)stream.send([r]);}
function clearView(reason){armGate?.reset();armMissing=false;if(viewId)event('view-ended',{view_id:viewId,reason});viewId=null;lastSource=null;lastPositions=null;captureRequested=false;missingSince=null;viewRows=0;pinch.reset();draw?.clearAim();aim={control:null,ready:false};aimAt=-Infinity;}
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
  clearView('Tracking interruption');controllers.reset();lastFrame=null;notice='Tracking paused; partial view preserved';
  if(!ended)status([notice,...warnings(now)].join('\n'));
 }else if(state==='visible'&&interruption){
  event('tracking-interruption-end',{index:interruption.index,state,began_ms:interruption.began_ms,duration_ms:now-interruption.began_ms});
  lastInterruptionEnd=now;interruption=null;clearView('Tracking resumed');lastFrame=null;
  notice=mode==='hand'?'Tracking resumed; start New view':'Tracking resumed; request the next touch';
  if(!ended)status([notice,...warnings(now)].join('\n'));
 }
 return state==='visible'&&!ended;
}
function action(name){
 if(!active)return;
 if(name==='done'){stop('Operator Done');return;}
 if(!visibility()||performance.now()<settled+3000)return;
 pinch.reset();draw.clearAim();
 if(mode==='arm'&&['view','site','capture','feature'].includes(name)){
  if(name==='view'){
   if(conductor.busy||conductor.state?.in_flight||conductor.uncertain){notice='Move unresolved; inspect locally before Ready';return;}
   clearView('Explicit Ready');armGate.arm(performance.now());event('arm-ready',{meaning:'Operator confirms move/seating completion; not measured arrival',command_id:conductor.lastCommand?.id??null});notice='Ready: wait for fresh stationary hand window';
  }else if(name==='site'||name==='capture'){
   if(!conductor.canAct()){notice='Move/Skip ignored: poll first, or inspect stale/busy/unknown state';return;}
   clearView('Move/Skip pressed');flush();const kind=name==='site'?'move':'skip';event('conductor-request',{action:kind,proposal_id:conductor.state.proposal.id});
   commandRequest=conductor.act(kind).then(reply=>{event('conductor-reply',{action:kind,reply});notice=reply.error?'Request outcome unknown; inspect locally':kind==='move'?'After confirmed completion, press Ready':'Proposal skipped; fresh Ready required';});
  }else notice=conductor.lines().join(' · ');
  return;
 }
 if(name==='mode'){clearView('Mode changed');mode=mode==='hand'?'probe':'hand';notice=`Mode: ${mode}`;event('mode-selected',{mode});buttons();}
 if(name==='site'){clearView('Site/placement changed');siteIndex=(siteIndex+1)%Object.keys(resource.sites).length;notice='Seat hand fiducial; repeat handoff, then New view';event('site-selected',{site_id:site(),placement_id:placement(),site_mode:siteMode});}
 if(name==='view'){
  if(mode!=='hand'){notice='Choose Hand mode first';return;}
  if(viewCount>=12){notice='12 views recorded; Done and use a fresh run';return;}
  clearView('Explicit new view');viewId=crypto.randomUUID();viewCount++;viewStart=performance.now();notice='View active; stay within reach; keep hand fiducial seated';event('view-begin',{view_id:viewId,site_id:site(),placement_id:placement(),site_mode:siteMode});
 }
 if(name==='feature'){clearView('Arm selected');mode='arm';notice='Arm: Move, then Ready after completion';event('mode-selected',{mode});buttons();}
 if(name==='capture'){
  if(mode!=='probe'){notice='Choose Probe mode first';return;}
  captureRequested=true;notice=`Capture requested: ${feature()}`;
 }
}
$('nextPoint').onclick=()=>{if(active&&visibility()&&mode==='probe'){captureRequested=false;featureIndex=(featureIndex+1)%resource.guide.length;}};
const site=()=>Object.keys(resource.sites)[siteIndex],feature=()=>resource.guide[featureIndex];
const placement=()=>`placement-${siteIndex+1}`,siteLabel=()=>siteMode==='infer'?`Placement ${siteIndex+1}/${Object.keys(resource.sites).length} (infer site)`:site();
function raw(frame,t,s,extra){return {format:'labspace-vantage-acquisition-v1',id:crypto.randomUUID(),session:info.session,reference:{...reference},visibility:xr.visibilityState,tracking_interruption_count:interruptionCount,clocks:{time_origin_ms:performance.timeOrigin,callback_timestamp_ms:t,performance_now_ms:performance.now(),wallclock_ms:Date.now()},source:source(s),viewer:pose(frame.getViewerPose(ref)),...extra};}
function hand(frame,s){const out=[];for(const [name,space] of s.hand){const p=frame.getJointPose(space,ref),v=pose(p);if(!v||!Number.isFinite(p.radius)||p.radius<=0)return null;out.push({name,...v,radius_m:p.radius});}if(out.length!==25||new Set(out.map(j=>j.name)).size!==25||out.every(j=>j.position_m.every((x,i)=>x===out[0].position_m[i])))return null;return out;}
async function exitXR(){if(!xr||xrEnded)return;if(exitPromise)return exitPromise;exitPromise=(async()=>{try{await xr.end();xrEnded=true;exitFailure=null;}catch(e){exitFailure=String(e);status(`Exit failed: ${e}. Use Exit XR again.`);}finally{exitPromise=null;$('exit').disabled=xrEnded;}})();return exitPromise;}
async function stop(reason){
 if(ended)return;ended=true;active=false;stopReason=reason;result=null;clearTimeout(timer);clearTimeout(pollTimer);clearTimeout(conductorTimer);for(const c of controls)$(c).disabled=true;
 const exiting=exitXR();if(stream){flush();await stream.drain();}await exiting;await commandRequest;
 try{await request('/stop',{session:info.session,owner,reason});}catch(e){notice=String(e);}
 const final={type:'final-state',reason,packets:stream?.packets.length??0,acknowledged:stream?.acknowledged??0,failure:stream?.failure??null,exitFailure,events};
 try{await request('/events',{session:info.session,owner,seq:0,event:final});}catch(e){notice=`Final delivery failed: ${e}`;}
 $('alignment').textContent='Session ended; prior estimates are historical in the run archive.';status(`Stopped: ${reason}. Packets ${stream?.acknowledged??0}/${stream?.packets.length??0}. ${notice}`);
}
async function poll(){
 if(ended)return;
 try{const e=await request('/estimate');if(e.session!==info.session)throw Error('Run replaced');if(e.phase==='closed'){if(active)throw Error('Run closed');$('alignment').textContent='Session closed; estimates are historical in its archive.';return;}
  if(!ended){estimateBusy=!!e.busy;estimateError=e.error??null;assignment=e.assignment??null;$('assignment').textContent=[...(resource?.site_warnings??[]),describeAssignment(assignment)].join('\n');result=current(e.result,info.session,reference)?e.result:null;$('alignment').textContent=(e.result?`${e.result.solver_status} · ${(e.result.rms_m*1000).toFixed(1)} mm RMS · conditional model; physical accuracy unavailable`:describe(null))+`\n${e.busy?'Solving latest observations…':''} ${e.error??''}`;
  $('details').textContent=JSON.stringify({assignment,...(e.result?{reference:e.result.reference,conditional_covariance:e.result.conditional_covariance,residuals:e.result.residuals,source_groups:e.result.source_groups,route_comparison:e.result.route_comparison,route_estimates:e.result.route_estimates}:{status:e.error??'Waiting for a two-second hand window or three noncollinear probe points'})},null,2);}
 }catch(e){result=null;estimateError=String(e);deckDrift.clear();if(!ended)status(`Deck estimate unreachable / stale: ${e}`);}
 if(!ended)pollTimer=setTimeout(poll,1000);
}
async function pollConductor(){
 if(!active||ended)return;await conductor.poll();if(!ended){$('conductor').textContent=conductor.lines().join('\n');conductorTimer=setTimeout(pollConductor,333);}
}
function overlays(now){
 const geometry=[],markers=[],key=JSON.stringify([info.session,reference]);
 if(result&&current(result,info.session,reference)&&result.nullity===0&&rigid(result.T_quest_vantage)){
  const T=deckDrift.update(result.T_quest_vantage,key,now);
  geometry.push(...wireGeometry(resource.wire,{...result,T_quest_vantage:T},info.session,reference));
  const prior=priorMarker(resource.wire,T);geometry.push(...prior.geometry);markers.push(...prior.markers);
 }else deckDrift.clear();
 const s=conductor.state,e=s?.estimate;
 let armStatus='Arm fit unavailable';
 if(conductor.fresh()&&!s.fit_error&&boundEstimate(e,info.session,reference)){
  const T=armDrift.update(e.T_target_source,key,now);
  // Ghost follows the same display interpolation as its arm frame. The exact
  // unsmoothed estimate, proposal and raw observations are never mutated.
  const ghost=s.proposal?.predicted_joints_quest_m;
  const mapped=ghost&&Object.values(ghost).length===25&&Object.values(ghost).every(finite3)&&Object.fromEntries(Object.entries(ghost).map(([n,q])=>{
   const p=e.T_target_source.slice(0,3).map(r=>r[3]);
   const local=[0,1,2].map(i=>e.T_target_source.slice(0,3).reduce((v,r,k)=>v+r[i]*(q[k]-p[k]),0));return [n,point(T,local)];
  }));
  const a=armGeometry(T,s.reach,mapped,s.proposal?.why);geometry.push(...a.geometry);markers.push(...a.markers);
  const sigmas=(a.poly?.vertices??[[0,0,0]]).map(p=>uncertaintyAt(e.conditional_covariance,point(e.T_target_source,p)));
  armStatus=sigmas.every(x=>x!==null)?`Conditional ${a.poly?'reach-vertex':'arm-origin'} sd ${(Math.sqrt(sigmas.reduce((v,x)=>v+x*x,0)/sigmas.length)*1000).toFixed(1)} mm/axis; physical accuracy unknown`:'Conditional ROI uncertainty unavailable';
 }else{armDrift.clear();if(e)armStatus=s?.fit_error?'Arm fit stale':!conductor.fresh()?'Arm fit stale / conductor unreachable':'Arm fit lacks current session/reference binding';}
 $('armUncertainty').textContent=armStatus;return {geometry,markers,armStatus};
}
function tick(t,frame){
 if(ended||frame.session!==xr)return;
 try{
  const now=performance.now();if(!active){draw(frame,ref,'Preparing explicit Start…');xr.requestAnimationFrame(tick);return;}
  if(now-began>=info.duration_s*1000){stop('Capture deadline');return;}
  if(!visibility()){
   if(ended)return;
   const message='Tracking paused · sampling and controls suspended',warning=warnings(now);
   status([message,...warning].join('\n'));draw(frame,ref,message,[],{controls,buttonLabels:labels(),warnings:warning});
   xr.requestAnimationFrame(tick);return;
  }
  if(lastFrame!==null&&now-lastFrame>250)clearView('Frame gap');lastFrame=now;
  const head=pose(frame.getViewerPose(ref)),ready=now>=settled+3000;
  if(!head)clearView('Viewer missing');
  const leftSource=selected(xr.inputSources,'finger','left'),leftJoints=head&&leftSource&&hand(frame,leftSource);
  aim=head&&ready?draw.aim(head,now,controls):{control:null,ready:false};aimAt=now;
  const right=selected(xr.inputSources,'finger','right'),rj=right&&head&&hand(frame,right),rm=rj&&Object.fromEntries(rj.map(j=>[j.name,j.position_m]));
  const gate=pinch.update({now,left:rm?{wrist:rm.wrist,thumb:rm['thumb-tip'],index:rm['index-finger-tip']}:null,head,id:right?source(right).runtime_id:null,aim});
  if(gate.action)action(gate.action);if(ended)return;
  if(head&&ready&&mode==='hand'&&viewId){
   const s=leftSource,js=leftJoints;
   if(!js){
    if(missingSince===null)missingSince=now;
    if(now-missingSince>=1000){clearView('Hand fiducial unavailable for 1 s');notice='View ended; repeat handoff, then New view';}
   }
   else{
    missingSince=null;
    const id=source(s).runtime_id,positions=js.flatMap(j=>j.position_m);
    if(lastSource!==null&&lastSource!==id){clearView('Source replaced');notice='Check handoff to selected print; then New view';}
    else{lastSource=id;if(now-viewStart>=1000&&now-lastSample>=100){const repeat=lastPositions&&positions.every((v,i)=>v===lastPositions[i]);lastPositions=positions;
     if(!repeat){lastSample=now;viewRows++;rows.push(raw(frame,t,s,{kind:'hand',mode:'hand_fiducial',view_id:viewId,site_id:site(),placement_id:placement(),site_mode:siteMode,joints:js}));if(rows.length>=5)flush();}
    }}
   }
  }
  if(head&&ready&&mode==='arm'){
   if(!leftJoints){armGate.missing();lastPositions=null;armMissing=true;}
   else if(now-lastSample>=100){
    const id=source(leftSource).runtime_id,positions=leftJoints.flatMap(j=>j.position_m);
    if(lastSource!==null&&lastSource!==id)clearView('Arm source replaced');
    lastSource=id;const repeat=lastPositions&&positions.every((v,i)=>v===lastPositions[i]);lastPositions=positions;
    if(!repeat){lastSample=now;armMissing=false;
     const row=raw(frame,t,leftSource,{format:'labspace-arm-joints-v1',kind:'hand',role:'arm',monotonic_ms:now,t_ms:performance.timeOrigin+t,joints:leftJoints});
     const admission=armGate.step(row);
     if(lastGateReason!==admission.reason){lastGateReason=admission.reason;event('hand_fiducial-gate',{...admission,counts:{...armGate.counts}});}
     if(admission.accepted){row.admission={...admission,policy_sha256:models.hand_fiducial_sha256};row.conductor_command=conductor.lastCommand?{id:conductor.lastCommand.id,proposal_id:conductor.lastCommand.proposal,requested_ms:conductor.lastCommand.sent_ms}:null;rows.push(row);if(rows.length>=5)flush();}
    }
   }
  }
  if(head&&ready&&mode==='probe'&&captureRequested){
   captureRequested=false;const s=selected(xr.inputSources,'stylus','left'),p=s&&pose(frame.getPose(s.gripSpace,ref));
   if(!p)notice='Left grip unavailable; request capture again';
   else if(s.handedness!==resource.tip.handedness||JSON.stringify([...s.profiles])!==JSON.stringify(resource.tip.profiles))notice='Controller profiles differ from selected tip';
   else{rows.push(raw(frame,t,s,{kind:'point',mode:'stylus',feature:feature(),raw:{grip:p},tip_sha256:resource.tip_sha256}));flush();notice=`Saved touch ${feature()}`;featureIndex=(featureIndex+1)%resource.guide.length;}
  }
  const description=side=>{const a=[...xr.inputSources].filter(s=>s.handedness===side);return !a.length?'none':a.length>1?`${a.length} sources (ambiguous)`:a[0].hand?(side==='left'?leftJoints:rj)?'hand 25/25 usable joints':'hand unavailable':'controller';};
  const tracking=`Left: ${description('left')} · Right: ${description('right')}${missingSince!==null?' · HAND FIDUCIAL DROPOUT':''}`;
  const guidance=result?'':waitingFor(now,ready,head,leftJoints);
  let message=`${tracking}\n${mode.toUpperCase()} · ${mode==='hand'?siteLabel():feature()}\n${viewId?`Hand view active · ${viewRows} rows`:'Hand view stopped · estimate is last observation'} · ${notice}\n${siteMode==='infer'?describeAssignment(assignment).split('\n')[0]:result?`${result.solver_status}: ${(result.rms_m*1000).toFixed(1)} mm residual RMS`:''}${guidance?`\n${guidance}`:''}\n${ready?'Dwell then right pinch / right trigger':'Reference settling · three seconds'}\nPackets ${stream.acknowledged}/${stream.packets.length} · conditional model`;
  const extra=head&&ready?overlays(now):{geometry:[],markers:[],armStatus:'Tracking/reference settling'};
  if(mode==='arm')message=[conductor.lines()[0],conductor.lines()[1],conductor.lines()[2],conductor.lines()[3],`${armGate.state} · ${notice}`,extra.armStatus].join('\n');
  const visual=head?controllers.update(frame,ref,resource.tip?.tip_in_grip_m):{geometry:[],warnings:[]},warning=[...warnings(now),...visual.warnings];
  status([message,...warning].join('\n'));draw(frame,ref,message,leftJoints&&ready&&mode!=='arm'?leftJoints.map(j=>j.position_m):[],{warnings:warning,controls,buttonLabels:labels(),control:aim.control,armed:aim.ready,markers:extra.markers,geometry:[...extra.geometry,...visual.geometry,...(mode==='arm'&&leftJoints&&ready?[crosses(leftJoints.map(j=>j.position_m),armGate.accepted&&!armMissing?[.3,1,.5,1]:[1,.68,.13,1])]:[])]});xr.requestAnimationFrame(tick);
 }catch(e){stop(String(e));}
}
$('start').onclick=async()=>{
 if(starting||ended||$('start').disabled)return;starting=true;$('start').disabled=true;
 try{
  const sessionMode=$('sessionMode').value;if(!['immersive-ar','immersive-vr'].includes(sessionMode))throw Error('Choose AR or VR');
  xr=await navigator.xr.requestSession(sessionMode,{requiredFeatures:['local-floor','hand-tracking']});
  xr.addEventListener('end',()=>{xrEnded=true;stop('XR ended');});xr.addEventListener('visibilitychange',()=>visibility());
  ref=await xr.requestReferenceSpace('local-floor');ref.addEventListener('reset',()=>{result=null;controllers.reset();clearView('Reference reset');stop('Reference reset; use a fresh run');});
  xr.addEventListener('inputsourceschange',()=>{controllers.reset();clearView('Sources changed');event('sources-changed');});
  xr.addEventListener('select',e=>{const right=[...xr.inputSources].filter(s=>s.handedness==='right'&&!s.hand);if(active&&visibility()&&performance.now()-aimAt<=250&&right.length===1&&right[0]===e.inputSource&&aim.ready)action(aim.control);});
  const gl=$('canvas').getContext('webgl',{xrCompatible:true,alpha:true});if(!gl)throw Error('WebGL unavailable');await gl.makeXRCompatible();xr.updateRenderState({baseLayer:new XRWebGLLayer(xr,gl)});draw=renderer(gl);
  if(ended){await exitXR();return;}xr.requestAnimationFrame(tick);stream=new ReceiptStream(info.session,owner,r=>stop(r));began=performance.now();timer=setTimeout(()=>stop('Capture deadline'),info.duration_s*1000);
  siteMode=$('siteMode').value;if(!['declared','infer'].includes(siteMode))throw Error('Choose declared or inferred sites');$('site').textContent=siteMode==='infer'?'Next placement':'Next site';
  startReceipt=await request('/start',{session:info.session,owner,configuration:{format:'labspace-deck-arm-view-v1',hand_fiducial_policy_sha256:models.hand_fiducial_sha256,reference:{...reference},resource_sha256:resource.config_sha256,axes:'Native WebXR Y-up metres xyzw',input_policy:INPUT_POLICY,panel_policy:PANEL_POLICY,tracking_interruption_policy:'warn-and-continue-v1',hand_fiducial_dropout_ms:1000,site_mode:siteMode,tip_sha256:resource.tip_sha256,tip_needs_review_accepted:resource.tip_accepted}});
  if(startReceipt.session!==info.session||startReceipt.owner!==owner)throw Error('Start receipt mismatch');
  if(ended){await request('/stop',{session:info.session,owner,reason:stopReason});await exitXR();return;}
  active=true;pollConductor();buttons();settled=performance.now();visibility();if(ended)return;for(const c of [...controls,'exit'])$(c).disabled=false;$('sessionMode').disabled=true;$('siteMode').disabled=true;
 }catch(e){stop(String(e));}
};
for(const name of controls)$(name).onclick=()=>action(name);
$('exit').onclick=()=>ended?exitXR():stop('Operator Exit XR');
$('export').onclick=()=>{const data={format:'labspace-deck-arm-journal-v1',info,owner,reference,startReceipt,packets:stream?.packets??[],pending:[...(stream?.pending??[]),...rows],acknowledged:stream?.acknowledged??0,failure:stream?.failure??null,stopReason,exitFailure,events,resource_sha256:resource?.config_sha256};const u=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download=`deck-arm-${info?.session??'unstarted'}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};
try{
 [info,resource,models]=await Promise.all([request('/session'),request('/resource'),request('/models')]);armGate=new HandFiducialGate(models.hand_fiducial);overview($('overview'),resource.wire);
 $('provenance').textContent=`Geometry revision SHA256 ${resource.wire_sha256}. Source: ${resource.wire.run}. Configuration ${resource.config_sha256}.`;$('circularity').textContent=resource.circularity;
 for(const [name,value] of Object.entries(resource.wire.residual_mm)){const tr=document.createElement('tr');for(const s of [name,value.toFixed(1),name==='deck_BR'?'Excluded by supplied authoring decision':'Retained']){const td=document.createElement('td');td.textContent=s;tr.appendChild(td);}$('residuals').appendChild(tr);}
 poll();if(info.phase!=='preparing')throw Error('Read-only alignment view. Use a fresh server/run for acquisition; no rejoin');
 if(!navigator.xr){status('2D resource inspection available. WebXR unavailable in this browser.');}else{$('start').disabled=false;status('Ready. Choose AR or VR, then explicit Start.');}
}catch(e){status(String(e));}
