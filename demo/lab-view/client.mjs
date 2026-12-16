import {pose,selected,transformPoint} from './shared/point.mjs';
import {renderer} from './shared/view.mjs';
import {request,ReceiptStream} from './stream.mjs';
import {ControllerView} from './shared/controllers.mjs';
import {overview,wireGeometry,current,describeAssignment} from './resource-view.mjs';
import {ArmWindow} from './arm-window.mjs';
import {DeckCollection,DECK_POLICY} from './deck-collection.mjs';
import {Bird,BirdIntent,BIRD_POLICY} from './bird.mjs';
import {ConductorLink} from './conductor-link.mjs';
import {Drift,armGeometry,priorMarker,boundEstimate,finite3,point,uncertaintyAt,crosses,rigid,dockGeometry,displayPoint,estimateLabel,referencePoints} from './display.mjs';
const conductor=new ConductorLink(),deckDrift=new Drift(),armDrift=new Drift();
let models,armGate,deckGate,conductorTimer,armMissing=false,lastGateReason=null,commandRequest=null,dispatching=false,contextChanging=false,resetPending=false,contextRevision=0,audioContext=null,confirmation=null,measurementPose=null;
const bird=new Bird(),birdIntent=new BirdIntent();
let pointerState=null,controllerTarget=null,controllerPress=null;
// At most 128 current-reference positions. Packet receipts precede blue display.
let recordedPositions=[],positionCatalog=null,positionBasis=null,curatedIds=new Set(),editingDeck=false,editIndex=0,targetIndex=0;
const editTargets=()=>siteMode==='infer'?Object.keys(resource.sites).map((_,i)=>`placement-${i+1}`):Object.keys(resource.sites);
const editPosition=()=>positionCatalog?.[editIndex%Math.max(1,positionCatalog.length)];
function editStatus(){const p=editPosition();return p?`Position ${editIndex+1}/${positionCatalog.length} · ${p.id.slice(0,10)}\nReference: ${p.reference?.id??'current'} · Current: ${siteMode==='infer'?p.placement_id:p.site} · ${p.record_count} original rows\nTarget: ${editTargets()[targetIndex]}\nRelabel changes interpretation; Exclude keeps raw data`:'No complete positions in this reference';}
const controllers=new ControllerView();
const $=id=>document.getElementById(id),owner=crypto.randomUUID(),reference={id:crypto.randomUUID(),type:'local-floor',generation:0};
const controls=['view','site','mode','capture','feature','done'],resetControls=['restore','fresh'];
let referenceNotice=null,restoreAvailable=false,restoring=false,freshComparison=null,contextRequest=null,contextReadGeneration=0;
const panelControls=()=>referenceNotice?[...controls,...resetControls]:controls;
const labels=()=>[...(editingDeck?['Previous','Next','Target','Relabel','Exclude','Back']:mode==='arm'?[armGate?.armedAt!==null?'Stop':'Ready','Move','Deck','Skip','Status',doneArmedAt!==null?'Confirm Done':'Done']:[positionId?'Stop':'Start',siteMode==='infer'?'Placement':'Next site','Mode',mode==='hand'?'Positions':'Capture','Arm',doneArmedAt!==null?'Confirm Done':'Done']),...(referenceNotice?['Import deck','Acknowledge']:[])];
function buttons(){for(const [i,c] of controls.entries())$(c).textContent=labels()[i];}
let doneArmedAt=null,shutdownPromise=null;
function cancelDone(){doneArmedAt=null;$('done').textContent=editingDeck?'Back':'Done';}
let resource,info,stream,xr,ref,draw,active=false,ended=false,starting=false,xrEnded=false,exitPromise,exitFailure=null,startReceipt;
let mode='hand',siteIndex=0,featureIndex=0,positionId=null,positionCount=0,collectionStart=0,captureRequested=false,lastSource=null,lastPositions=null,lastSample=-Infinity;
let began=0,settled=0,lastFrame=null,aim={control:null,ready:false},aimAt=-Infinity,timer,pollTimer,result=null,rows=[],events=[],stopReason='',notice='Seat hand fiducial upright; handoff, then Start';
const sources=new WeakMap();let sourceCount=0;
let interruption=null,interruptionCount=0,lastInterruptionEnd=null;
let siteMode='declared',assignment=null,missingSince=null,positionRows=0;
let estimateBusy=false,estimateError=null;
function status(s){$('status').textContent=s;}
function waitingFor(now,ready,head,leftJoints){
 if(!ready)return 'Wait for three-second reference settling';
 if(!head)return 'Viewer pose unavailable; collection waits for tracking';
 if(estimateError)return `Estimate unavailable: ${estimateError}`;
 if(mode==='probe')return 'Show the left stylus; Capture three noncollinear named points';
 if(!positionId)return 'Real left behind upright print → snap → withdraw tilted; then Start';
 if(!leftJoints)return 'Joints missing: repeat handoff within reach; keep print seated';
 return deckGate.lines().join(' · ');
}
function source(s){if(!sources.has(s))sources.set(s,++sourceCount);return {runtime_id:sources.get(s),handedness:s.handedness,profiles:[...s.profiles],target_ray_mode:s.targetRayMode};}
function flush(){if(rows.length){const b=rows;rows=[];const count=stream.packets.length;stream.send(b);return stream.packets.length>count?stream.packets.at(-1):null;}return null;}
function event(type,extra={}){const r={kind:'event',type,monotonic_ms:performance.now(),wallclock_ms:Date.now(),reference:{...reference},...extra};events.push(r);if(active||(ended&&dispatching))stream.send([r]);}
function clearCollection(reason){cancelDone();armGate?.reset();deckGate?.reset();lastGateReason=null;armMissing=false;if(positionId)event('view-ended',{view_id:positionId,reason});positionId=null;lastSource=null;lastPositions=null;captureRequested=false;missingSince=null;positionRows=0;bird.reset();birdIntent.reset();pointerState=null;controllerTarget=null;controllerPress=null;confirmation=null;measurementPose=null;draw?.clearAim();aim={control:null,ready:false};aimAt=-Infinity;}
function pauseTracking(reason){
 cancelDone();
 if(mode==='hand'&&positionId){deckGate.pause(reason);lastGateReason=null;bird.reset();birdIntent.reset();pointerState=null;controllerTarget=null;controllerPress=null;draw?.clearAim();aim={control:null,ready:false};aimAt=-Infinity;}
 else clearCollection(reason);
}
function resetWarning(){if(referenceNotice?.source_run)return `Previous run ${referenceNotice.source_run.path}: verified deck measurements are available. Import keeps their original references. A fresh fiducial estimates the new relationship.`;return referenceNotice?`Tracking reset at ${new Date(referenceNotice.wallclock_ns/1e6).toLocaleTimeString()}. Earlier deck measurements remain in the joint alignment. Start a fresh fiducial to align this reference. Arm bindings remain historical.`:'';}
function resetButtons(){
 $('resetWarning').textContent=resetWarning();$('restore').disabled=!active||ended||restoring||contextChanging||!restoreAvailable||dispatching||conductor.busy||conductor.uncertain||!!conductor.state?.in_flight;$('fresh').disabled=!active||ended||restoring||contextChanging||!referenceNotice;
}
function warnings(now){
 const currentWarnings=[...(referenceNotice?[resetWarning()]:[]),...(result?.frame_continuity?[result.frame_continuity.label]:[]),...(freshComparison?[`Fresh vs restored: ${(freshComparison.rms_m*1000).toFixed(1)} mm joint RMS (no refit)`]:[])];
 return [...currentWarnings,...(interruptionCount?[`TRACKING INTERRUPTION x${interruptionCount} (${interruption?'ongoing':`last ${Math.round((now-lastInterruptionEnd)/1000)} s ago`})`,'Done = abort and restart if thorough']:[])];
}
function visibility(){
 if(!active||ended||contextChanging)return false;
 const now=performance.now(),state=xr.visibilityState;
 if(now-began>=info.duration_s*1000){stop('Capture deadline');return false;}
 if(state!=='visible'&&!interruption){
  interruption={index:++interruptionCount,began_ms:now,state};
  flush();event('tracking-interruption-begin',{...interruption});
  pauseTracking('Tracking interruption');controllers.reset();lastFrame=null;notice='Tracking paused; saved positions retained';
  if(!ended)status([notice,...warnings(now)].join('\n'));
 }else if(state==='visible'&&interruption){
  event('tracking-interruption-end',{index:interruption.index,state,began_ms:interruption.began_ms,duration_ms:now-interruption.began_ms});
  lastInterruptionEnd=now;interruption=null;pauseTracking('Tracking resumed; waiting for a fresh still pose');lastFrame=null;
  notice=mode==='hand'?'Tracking resumed; collection continues if started':'Tracking resumed; request the next touch';
  if(!ended)status([notice,...warnings(now)].join('\n'));
 }
 return state==='visible'&&!ended;
}
function action(name){
 if(!active)return;
 if(name!=='done'||editingDeck)cancelDone();
 if(!visibility()||restoring||performance.now()<settled+3000)return;
 birdIntent.reset();controllerTarget=null;controllerPress=null;draw.clearAim();
 if(resetControls.includes(name)){editingDeck=false;buttons();void contextAction(name);return;}
 if(editingDeck){
  if(name==='done'){editingDeck=false;buttons();return;}
  if(name==='view')editIndex=(editIndex+Math.max(1,positionCatalog?.length??0)-1)%Math.max(1,positionCatalog?.length??0);
  if(name==='site')editIndex=(editIndex+1)%Math.max(1,positionCatalog?.length??0);
  if(name==='mode')targetIndex=(targetIndex+1)%editTargets().length;
  if(name==='capture'||name==='feature')void editDeck(name==='capture'?'relabel':'exclude');
  notice=editStatus();buttons();return;
 }
 if(name==='done'){
  const t=performance.now();
  if(doneArmedAt!==null&&t-doneArmedAt<4000){cancelDone();return stop('Operator Done');}
  doneArmedAt=t;$('done').textContent='Confirm Done';notice='Done ends the run: select Confirm Done within 4 s';
  setTimeout(()=>{if(doneArmedAt===t)cancelDone();},4000);return;
 }
 if(mode==='arm'&&['view','site','capture','feature'].includes(name)){
  if(name==='view'){
   if(armGate.armedAt!==null){event('arm-view-stopped',{accepted:armGate.accepted});clearCollection('Explicit Stop');notice='Arm collection stopped; saved rows retained. Ready starts a fresh window';buttons();return;}
   if(dispatching||conductor.busy||conductor.state?.in_flight||conductor.state?.sequence_unknown||conductor.uncertain){notice='Move unresolved; inspect locally before Ready';return;}
   clearCollection('Explicit Ready');armGate.arm(performance.now());event('arm-ready',{meaning:'Operator confirms move/seating completion; not measured arrival',command_id:conductor.lastCommand?.id??null});notice='Ready: wait for fresh stationary hand pose';buttons();
  }else if(name==='site'||name==='capture'){
   if(dispatching||!conductor.canAct()){notice='Move/Skip ignored: poll first, or inspect stale/busy/unknown state';return;}
   clearCollection('Move/Skip pressed');flush();const kind=name==='site'?'move':'skip',request_id=crypto.randomUUID(),decisionReference=reference.id;dispatching=true;
   event('conductor-request',{request_id,action:kind,proposal_id:conductor.state.proposal.id});
   commandRequest=(async()=>{await stream.drain();
    // Archive the unresolved request before dispatch, so reload cannot erase it.
    if(stream.failure||!active||contextChanging||reference.id!==decisionReference){conductor.uncertain=true;return;}
    const reply=await conductor.act(kind);event('conductor-reply',{request_id,action:kind,reply});notice=reply.error?'Request outcome unknown; inspect locally':kind==='move'?(reply.sent===false?(reply.reason??'No command sent'):'After confirmed completion, press Ready'):'Proposal skipped; fresh Ready required';
   })().finally(()=>{dispatching=false;});
  }else notice=conductor.lines().join(' · ');
  return;
 }
 if(name==='mode'){clearCollection('Mode changed');mode=mode==='hand'?'probe':'hand';notice=`Mode: ${mode}`;event('mode-selected',{mode});buttons();}
 if(name==='site'){const collecting=!!positionId;clearCollection('Site/placement changed');siteIndex=(siteIndex+1)%Object.keys(resource.sites).length;if(collecting){positionId=crypto.randomUUID();deckGate.arm(performance.now());}notice=collecting?'Collecting at new site; partial window cleared':'Seat upright hand fiducial; handoff, then Start';event('site-selected',{site_id:site(),placement_id:placement(),site_mode:siteMode});buttons();}
 if(name==='view'){
  if(mode!=='hand'){notice='Choose Hand mode first';return;}
  if(positionId){flush();clearCollection('Explicit Stop');notice='Collection stopped; saved positions retained';buttons();return;}
  if(positionCount>=DECK_POLICY.maximum_windows){notice='128 positions recorded in this context; Done and use a fresh run';return;}
  clearCollection('Explicit Start');positionId=crypto.randomUUID();collectionStart=performance.now();deckGate.arm(collectionStart);buttons();notice='Collecting: keep fiducial upright and seated; move your head freely';event('view-begin',{view_id:positionId,site_id:site(),placement_id:placement(),site_mode:siteMode});
 }
 if(name==='feature'){clearCollection('Arm selected');mode='arm';notice='Arm: Move, then Ready after completion';event('mode-selected',{mode});buttons();}
 if(name==='capture'){
  if(mode==='hand'){clearCollection('Review saved positions');editingDeck=true;editIndex=0;targetIndex=siteIndex;notice=editStatus();buttons();return;}
  if(mode!=='probe'){notice='Choose Probe mode first';return;}
  captureRequested=true;notice=`Capture requested: ${feature()}`;
 }
}
$('nextPoint').onclick=()=>{if(active&&visibility()&&mode==='probe'){captureRequested=false;featureIndex=(featureIndex+1)%resource.guide.length;}};
const site=()=>Object.keys(resource.sites)[siteIndex],feature=()=>resource.guide[featureIndex];
const placement=()=>`placement-${siteIndex+1}`,siteLabel=()=>siteMode==='infer'?`Placement ${siteIndex+1}/${Object.keys(resource.sites).length} (infer site)`:site();
function raw(frame,t,s,extra){return {format:'labspace-vantage-acquisition-v1',id:crypto.randomUUID(),session:info.session,acquisition_id:owner,reference:{...reference},visibility:xr.visibilityState,tracking_interruption_count:interruptionCount,clocks:{time_origin_ms:performance.timeOrigin,callback_timestamp_ms:t,performance_now_ms:performance.now(),wallclock_ms:Date.now()},source:source(s),viewer:pose(frame.getViewerPose(ref)),...extra};}
function hand(frame,s){const out=[];for(const [name,space] of s.hand){const p=frame.getJointPose(space,ref),v=pose(p);if(!v||!Number.isFinite(p.radius)||p.radius<=0)return null;out.push({name,...v,radius_m:p.radius});}if(out.length!==25||new Set(out.map(j=>j.name)).size!==25||out.every(j=>j.position_m.every((x,i)=>x===out[0].position_m[i])))return null;return out;}
async function exitXR(){if(!xr||xrEnded)return;if(exitPromise)return exitPromise;exitPromise=(async()=>{try{await xr.end();xrEnded=true;exitFailure=null;}catch(e){exitFailure=String(e);status(`Exit failed: ${e}. Use Exit XR again.`);}finally{exitPromise=null;$('exit').disabled=xrEnded;}})();return exitPromise;}
function stop(reason,close=true){
 if(shutdownPromise)return shutdownPromise;
 ended=true;active=false;cancelDone();stopReason=reason;result=null;recordedPositions=[];
 clearTimeout(timer);clearTimeout(pollTimer);clearTimeout(conductorTimer);
 for(const c of [...controls,...resetControls])$(c).disabled=true;
 shutdownPromise=(async()=>{
  const exiting=exitXR();
  // An already dispatched request is never replayed. Preserve its eventual reply
  // event before the last drain, or retain the unresolved archived request.
  await commandRequest;await contextRequest;
  if(stream){flush();await stream.drain();}await exiting;
  if(stream?.failure)close=true;
  if(close)try{await request('/stop',{session:info.session,owner,reason});}catch(e){notice=String(e);}
  const final={type:'final-state',reason,run_left_active:!close,packets:stream?.packets.length??0,acknowledged:stream?.acknowledged??0,failure:stream?.failure??null,exitFailure,events};
  let delivered=true;
  try{await request('/events',{session:info.session,owner,seq:startReceipt?.next_event_sequence??0,event:final});}catch(e){delivered=false;notice=`Final delivery failed: ${e}; Export retains this tab's data`;}
  if(!close&&delivered)notice='XR ended; run left active. Reload, then Enter and Continue run.';
  $('alignment').textContent='XR ended; estimates remain historical until a new reference is explicitly continued.';
  status(`Stopped: ${reason}. Packets ${stream?.acknowledged??0}/${stream?.packets.length??0}. ${notice}`);
  // Never navigate away while raw/command delivery is pending or failed.
  if(!close&&delivered&&!stream?.failure&&!exitFailure)globalThis.location?.reload();
 })();return shutdownPromise;
}
async function poll(){
 if(ended)return;const readGeneration=contextReadGeneration;
 try{const e=await request('/estimate');if(e.session!==info.session)throw Error('Run replaced');if(e.phase==='closed'){if(active)throw Error('Run closed');$('alignment').textContent='Session closed; estimates are historical in its archive.';return;}
  if(!ended&&readGeneration===contextReadGeneration&&!restoring&&!contextChanging){if(e.reference?.id===reference.id&&!contextChanging&&!restoring){positionCatalog=e.positions??null;positionBasis=e.position_basis??null;curatedIds=new Set(e.curated_position_ids??[]);if(positionCatalog)editIndex=Math.min(editIndex,Math.max(0,positionCatalog.length-1));referenceNotice=e.reference_notice??null;restoreAvailable=!!e.restore_available;freshComparison=e.fresh_comparisons?.at(-1)??null;resetButtons();}estimateBusy=!!e.busy;estimateError=e.error??null;assignment=e.assignment??null;$('assignment').textContent=[...(resource?.site_warnings??[]),describeAssignment(assignment)].join('\n');result=current(e.result,info.session,reference)?e.result:null;$('alignment').textContent=(e.result?`${e.result.solver_status} · ${(e.result.rms_m*1000).toFixed(1)} mm RMS · conditional model; physical accuracy unavailable`:e.historical_alignment?'Earlier deck measurements retained; new reference needs a fresh fiducial':'No alignment yet. Aim Bird at Start to collect upright still positions automatically; any Bird click stops collection. Or Capture named points in Probe mode.')+`\n${e.busy?'Solving latest observations…':''} ${e.error??''}`;
  $('alignment').textContent += `\n${e.result?.references?.length??0} recorded references in joint solve. Orange points are projected originals; blue points belong to this reference.`;
  $('details').textContent=JSON.stringify({assignment,frame_continuity:e.result?.frame_continuity??null,fresh_comparisons:e.fresh_comparisons??[],comparison_status:e.comparison_status??null,...(e.result?{reference:e.result.reference,conditional_covariance:e.result.conditional_covariance,residuals:e.result.residuals,source_groups:e.result.source_groups,route_comparison:e.result.route_comparison,route_estimates:e.result.route_estimates}:{status:e.error??'Waiting for a still hand position or three noncollinear probe points'})},null,2);}
 }catch(e){result=null;estimateError=String(e);deckDrift.clear();if(!ended)status(`Deck estimate unreachable / stale: ${e}`);}
 if(!ended)pollTimer=setTimeout(poll,1000);
}
async function pollConductor(){
 if(!active||ended)return;await conductor.poll();if(!ended){resetButtons();$('conductor').textContent=conductor.lines().join('\n');conductorTimer=setTimeout(pollConductor,333);}
}
function overlays(now){
 const geometry=[],markers=[],key=JSON.stringify([info.session,reference]);
 if(result&&current(result,info.session,reference)&&result.nullity===0&&rigid(result.T_quest_vantage)){
  const T=deckDrift.update(result.T_quest_vantage,key,now);
  geometry.push(...wireGeometry(resource.wire,{...result,T_quest_vantage:T},info.session,reference));
  const prior=priorMarker(resource.wire,T);geometry.push(...prior.geometry);markers.push(...prior.markers);
  const dock=dockGeometry(models.dock,T);geometry.push(...dock.geometry);markers.push(...dock.markers);
 }else deckDrift.clear();
 const s=conductor.state,e=s?.estimate;
 let armStatus='Arm fit unavailable';
 if(conductor.fresh()&&!s.fit_error&&boundEstimate(e,info.session,reference)){
  const T=armDrift.update(e.T_target_source,key,now);
  // Ghost follows the same display interpolation as its arm frame. The exact
  // unsmoothed estimate, proposal and raw observations are never mutated.
  const ghost=s.proposal?.predicted_joints_quest_m;
  const mapped=ghost&&Object.values(ghost).length===25&&Object.values(ghost).every(finite3)&&Object.fromEntries(Object.entries(ghost).map(([n,q])=>[n,displayPoint(q,e.T_target_source,T)]));
  const cur=s.current?.estimate_revision===e.revision?s.current.predicted_joints_quest_m:null;
  const mappedNow=cur&&Object.values(cur).length===25&&Object.values(cur).every(finite3)&&Object.fromEntries(Object.entries(cur).map(([n,q])=>[n,displayPoint(q,e.T_target_source,T)]));
  const a=armGeometry(T,s.reach,mapped,s.proposal?.why?`next if Move: ${s.proposal.why}`:'',mappedNow||null);geometry.push(...a.geometry);markers.push(...a.markers);
  markers.push({point_m:point(T,[0,0,0]),label:`Arm: ${estimateLabel(e)}`});
  const grip=s.proposal?.grip_prediction?.estimate_revision===e.revision&&displayPoint(s.proposal?.predicted_grip_quest_m,e.T_target_source,T);
  if(grip){geometry.push(crosses([grip],[1,.45,.9,1],.012));markers.push({point_m:grip,label:'Predicted grip (nominal; not measured)'});}
  const sigmas=(a.poly?.vertices??[[0,0,0]]).map(p=>uncertaintyAt(e.conditional_covariance,point(e.T_target_source,p)));
  armStatus=estimateLabel(e)+' · '+(sigmas.every(x=>x!==null)?`Conditional ${a.poly?'reach-vertex':'arm-origin'} sd ${(Math.sqrt(sigmas.reduce((v,x)=>v+x*x,0)/sigmas.length)*1000).toFixed(1)} mm/axis; physical accuracy unknown`:'Conditional ROI uncertainty unavailable');
 }else{armDrift.clear();if(e)armStatus=s?.fit_error?'Arm fit stale':!conductor.fresh()?'Arm fit stale / conductor unreachable':e.nullity>0?`${e.status} · underdetermined (nullity ${e.nullity}); pose not drawn`:'Arm fit lacks current session/reference binding or finite rigid pose';}
 $('armUncertainty').textContent=armStatus;return {geometry,markers,armStatus};
}
function tick(t,frame){
 if(ended||frame.session!==xr)return;
 try{
  const now=performance.now();if(!active||contextChanging||restoring){draw(frame,ref,contextChanging?'Reference interrupted; opening fresh context…':restoring?'Recording explicit reset decision…':'Preparing explicit Start…');xr.requestAnimationFrame(tick);return;}
  if(now-began>=info.duration_s*1000){stop('Capture deadline');return;}
  if(!visibility()){
   if(ended)return;
   const message='Tracking paused · sampling and controls suspended',warning=warnings(now);
   status([message,...warning].join('\n'));draw(frame,ref,message,[],{controls:panelControls(),buttonLabels:labels(),warnings:warning});
   xr.requestAnimationFrame(tick);return;
  }
  if(lastFrame!==null&&now-lastFrame>250)pauseTracking('Frame gap; waiting for a fresh still pose');lastFrame=now;
  const head=pose(frame.getViewerPose(ref)),ready=now>=settled+3000;
  if(!head)pauseTracking('Viewer missing; waiting for a fresh still pose');
  const leftSource=([...xr.inputSources].filter(s=>s.handedness==='left').length===1?selected(xr.inputSources,'finger','left'):null),leftJoints=head&&leftSource&&hand(frame,leftSource);
  const rightSources=[...xr.inputSources].filter(s=>s.handedness==='right'),right=rightSources.length===1&&rightSources[0].hand?rightSources[0]:null;
  const rj=right&&head&&hand(frame,right),rm=rj&&Object.fromEntries(rj.map(j=>[j.name,j.position_m]));
  measurementPose=leftJoints?.find(j=>j.name==='wrist')?.position_m??null;
  pointerState=ready&&head?bird.update(now,rm,right?source(right).runtime_id:null):null;
  const rc=rightSources.length===1&&!rightSources[0].hand?rightSources[0]:null;
  const rp=head&&ready&&rc?.targetRaySpace?pose(frame.getPose(rc.targetRaySpace,ref)):null;
  const controllerRay=rp?{origin:rp.position_m,direction:transformPoint(rp,[0,0,-1]).map((v,i)=>v-rp.position_m[i]),range:8}:null;
  const hit=head&&ready?draw.pointer(head,pointerState??controllerRay,now,panelControls()):null;
  const intent=birdIntent.update(now,pointerState,hit?.control,right?`${source(right).runtime_id}:${panelControls().join('/')}`:null);
  if(controllerRay&&hit){
   if(controllerTarget?.source!==rc||controllerTarget?.control!==hit.control||controllerTarget?.layout!==panelControls().join('/')){controllerTarget={source:rc,control:hit.control,since:now,layout:panelControls().join('/')};controllerPress=null;}
  }else{controllerTarget=null;controllerPress=null;}
  aim={control:hit?.control??null,ready:pointerState?intent.ready:!!controllerTarget&&now-controllerTarget.since>=BIRD_POLICY.controller_dwell_ms};aimAt=now;
  // While collecting, the down edge belongs only to Stop, wherever it points.
  // The Start edge is consumed once; a held curl cannot immediately stop/restart.
  if(intent.clicked&&mode==='hand'&&positionId)pointerAction('view',right);
  else if(intent.action)pointerAction(intent.action,right);if(ended)return;
  if(head&&ready&&mode==='hand'&&positionId){
   if(!leftJoints){deckGate.pause('Hand tracking unavailable; repeat handoff');notice='Collection waiting for hand tracking';}
   else if(now-lastSample>=100){
    const row=raw(frame,t,leftSource,{kind:'hand',mode:'hand_fiducial',view_id:positionId,site_id:site(),placement_id:placement(),site_mode:siteMode,monotonic_ms:now,joints:leftJoints});
    lastSample=now;row.monotonic_ms=row.clocks.performance_now_ms;const admission=deckGate.step(row);positionRows=admission.frames??positionRows;
    if(lastGateReason!==admission.reason){lastGateReason=admission.reason;event('hand_fiducial-gate',{role:'deck',view_id:positionId,...admission,counts:{...deckGate.counts}});}
    const window=deckGate.takeWindow();
    if(window){
     for(const original of window)rows.push({...original,admission:{...admission,shape:original.shape_status,window_shape:admission.shape,policy_sha256:models.hand_fiducial_sha256,deck_policy:DECK_POLICY}});
     const packet=flush();
     if(packet)recordedPositions.push({id:positionId,site:site(),placement_id:placement(),packet,points_m:window[0].joints.map(joint=>[0,1,2].map(k=>window.reduce((sum,row)=>sum+row.joints.find(j=>j.name===joint.name).position_m[k],0)/window.length))});
     positionCount++;notice='Position recorded; collection continues';feedback('Position recorded');
     if(positionCount>=DECK_POLICY.maximum_windows){clearCollection('Position budget reached');notice='128 positions recorded; collection stopped, history retained';}else positionId=crypto.randomUUID();buttons();
    }
   }
  }
  if(head&&ready&&mode==='arm'){
   if(!leftJoints){armGate.missing();lastPositions=null;armMissing=true;}
   else if(now-lastSample>=100){
    const id=source(leftSource).runtime_id,positions=leftJoints.flatMap(j=>j.position_m);
    if(lastSource!==null&&lastSource!==id)clearCollection('Arm source replaced');
    lastSource=id;const repeat=lastPositions&&positions.every((v,i)=>v===lastPositions[i]);lastPositions=positions;
    if(!repeat){lastSample=now;armMissing=false;
     const row=raw(frame,t,leftSource,{format:'labspace-arm-joints-v1',kind:'hand',role:'arm',monotonic_ms:now,t_ms:performance.timeOrigin+t,joints:leftJoints});
     const admission=armGate.step(row);
     if(lastGateReason!==admission.reason){lastGateReason=admission.reason;event('hand_fiducial-gate',{role:'arm',...admission,counts:{...armGate.counts}});}
     const window=armGate.takeWindow();
     if(window){for(const original of window){rows.push({...original,admission:{...admission,shape:original.shape_status,window_shape:admission.shape,policy_sha256:models.hand_fiducial_sha256},conductor_command:conductor.lastCommand?{id:conductor.lastCommand.id,proposal_id:conductor.lastCommand.proposal,requested_ms:conductor.lastCommand.sent_ms}:null});}flush();feedback('Window saved');}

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
  let message=`${tracking}\n${mode.toUpperCase()} · ${mode==='hand'?`${positionStatus()}`:feature()}\n${positionId?`Deck collecting · ${positionRows} rows`:'Deck stopped · estimate is last observation'} · ${notice}\n${siteMode==='infer'?describeAssignment(assignment).split('\n')[0]:result?`${result.solver_status}: ${(result.rms_m*1000).toFixed(1)} mm residual RMS`:''}${guidance?`\n${guidance}`:''}\n${ready?'Bird: reach a button, open then curl index; or aimed right trigger':'Reference settling · three seconds'}\nPackets ${stream.acknowledged}/${stream.packets.length} · conditional model`;
  const extra=head&&ready?overlays(now):{geometry:[],markers:[],armStatus:'Tracking/reference settling'};
  buttons();if(mode==='hand'&&positionId)message=[`HAND · ${siteLabel()} · ${notice}`,...deckGate.lines(),positionStatus(),'Any Bird click stops collection'].join('\n');
  if(mode==='arm'){const lines=conductor.lines();message=[`${lines[0]} · ${lines[2]}`,lines[1],lines[3],notice,...armGate.lines()].join('\n');}
  if(editingDeck)message=`Saved deck positions\n${editStatus()}\n${notice}`;
  const visual=head?controllers.update(frame,ref,resource.tip?.tip_in_grip_m):{geometry:[],warnings:[]},warning=[...warnings(now),...visual.warnings];
  status([message,...warning].join('\n'));draw(frame,ref,message,leftJoints&&ready&&mode!=='arm'?leftJoints.map(j=>j.position_m):[],{warnings:warning,controls:panelControls(),buttonLabels:labels(),control:aim.control,armed:aim.ready,markers:[...extra.markers,...(confirmation&&now<confirmation.until?[confirmation.marker]:[])],geometry:[...extra.geometry,...visual.geometry,...activeSiteGeometry(),...(pointerState?[crosses([pointerState.position],aim.ready?[.3,1,.5,1]:[.7,.6,1,1],.008),{vertices:[...pointerState.origin,...pointerState.position],color:[.7,.6,1,1]}]:controllerRay?[{vertices:[...controllerRay.origin,...(hit?.point??controllerRay.origin.map((v,i)=>v+controllerRay.direction[i]*1.5))],color:[.7,.6,1,1]}]:[]),...(mode==='arm'&&leftJoints&&ready?[crosses(leftJoints.map(j=>j.position_m),armGate.accepted&&!armMissing?[.3,1,.5,1]:[1,.68,.13,1])]:[])]});xr.requestAnimationFrame(tick);
 }catch(e){stop(String(e));}
}
function feedback(label,inputSource=null){
 if(measurementPose)confirmation={until:performance.now()+1200,marker:{point_m:[...measurementPose],label}};
 try{const actuator=inputSource?.gamepad?.hapticActuators?.[0];if(actuator)void actuator.pulse(.5,100).catch(()=>{});}catch{}
 try{if(audioContext?.state==='running'){const tone=audioContext.createOscillator(),gain=audioContext.createGain();tone.frequency.value=880;gain.gain.value=.06;tone.connect(gain);gain.connect(audioContext.destination);tone.start();tone.stop(audioContext.currentTime+.09);}}catch{}
}
function pointerAction(name,inputSource){const position=measurementPose&&[...measurementPose],before=mode==='arm'?armGate.armedAt:positionId;action(name);if(name==='view'&&position&&before!==(mode==='arm'?armGate.armedAt:positionId)){measurementPose=position;feedback(mode==='arm'?(armGate.armedAt!==null?'Ready — waiting':'Collection stopped'):(positionId?'Collection started':'Collection stopped'),inputSource);}}
function activeSiteWindows(){const windows=positionCatalog??(result&&current(result,info.session,reference)?result.hand_windows??[]:[]);return windows.filter(w=>siteMode==='infer'?w.placement_id===placement():w.site===site());}
function activeSitePositions(){
 const positions=new Map(activeSiteWindows().map(w=>[w.id,w]));
 for(const p of recordedPositions)if(!curatedIds.has(p.id)&&p.packet.ack&&(siteMode==='infer'?p.placement_id===placement():p.site===site()))positions.set(p.id,p);
 return [...positions.values()];
}
function activeSiteGeometry(){
 const positions=editingDeck?(editPosition()?[editPosition()]:[]):activeSitePositions();
 if(mode==='arm')return [];
 return positions.flatMap(w=>{
  const displayed=referencePoints(w,result,info.session,reference);
  return displayed?[crosses(displayed.points,editingDeck?[1,1,.3,1]:displayed.projected?[1,.55,.3,1]:[.3,.85,1,1],.003)]:[];
 });
}
function positionStatus(){const pending=recordedPositions.filter(p=>!p.packet.ack).length;return `${activeSitePositions().length} saved positions at ${siteLabel()}${pending?` · ${pending} awaiting receipt`:''}`;}
function configuration(){return {format:'labspace-deck-arm-view-v1',acquisition_id:owner,hand_fiducial_policy_sha256:models.hand_fiducial_sha256,reference:{...reference},resource_sha256:resource.config_sha256,axes:'Native WebXR Y-up metres xyzw',input_policy:BIRD_POLICY,panel_policy:{revision:'world-panel-bird-v2',deck_stop:'any right Bird click while collecting; aimed action consumed',selection:'exact button rectangle, no gaze latch or grace',controller:'right-controller-ray-dwell-and-fresh-press'},measurement_accept:'aimed Bird Start; repeated automatic deck positions; any Bird click stops deck; otherwise aimed Bird or controller actions; no free pinch',deck_gate:DECK_POLICY,tracking_interruption_policy:'fresh-reference-continue-v2',site_mode:siteMode,tip_sha256:resource.tip_sha256,tip_needs_review_accepted:resource.tip_accepted};}
async function changeReference(){
 if(contextChanging||restoring||!active||ended)return;contextChanging=true;
 try{while(resetPending&&!ended){resetPending=false;const previous={...reference};contextReadGeneration++;freshComparison=null;restoreAvailable=false;
  flush();event('tracking-reference-interruption',{previous_reference:previous});clearCollection('Reference reset');recordedPositions=[];positionCatalog=null;positionBasis=null;curatedIds=new Set();editingDeck=false;controllers.reset();result=null;deckDrift.clear();armDrift.clear();await stream.drain();if(stream.failure||ended)return;
  reference.id=crypto.randomUUID();reference.generation=0;draw?.reset();interruptionCount++;lastInterruptionEnd=performance.now();
  const receipt=await request('/start',{session:info.session,owner,previous_owner:owner,previous_context_revision:contextRevision,configuration:configuration()});
  if(receipt.session!==info.session||receipt.owner!==owner||receipt.next_sequence!==stream.startSequence+stream.packets.length)throw Error('Reference continuation receipt mismatch');
  contextRevision=receipt.context_revision;referenceNotice=receipt.reference_notice??{wallclock_ns:Date.now()*1e6};resetButtons();positionCount=0;lastFrame=null;lastSample=-Infinity;settled=performance.now();
  event('reference-context-begin',{previous_reference:previous,context_revision:contextRevision});notice='Reference reset: Restore deck assumes the same frame; Keep fresh acknowledges the warning. Arm windows stay historical';
 }}catch(e){stop(`Context delivery failed: ${e}`);}finally{contextChanging=false;resetButtons();}
}
async function editDeck(edit){
 const position=editPosition();if(!position||!positionBasis||restoring||contextChanging||!active||ended)return;
 const selected=position.id,binding={...reference},revision=contextRevision,basis=positionBasis;
 restoring=true;contextReadGeneration++;clearCollection('Edit saved position');flush();resetButtons();
 contextRequest=(async()=>{
  try{
   await stream.drain();if(stream.failure||ended||contextRevision!==revision)return;
   const receipt=await request('/context-action',{session:info.session,owner,context_revision:revision,reference:binding,operation_id:crypto.randomUUID(),operator_label:$('operator').value.trim()||'unnamed local operator',context_action:'edit-deck',edit,target:edit==='relabel'?editTargets()[targetIndex]:null,position_ids:[selected],position_basis:basis});
   if(receipt.session!==info.session||receipt.context_revision!==revision||!receipt.selected_basis)throw Error('Edit receipt mismatch');
   event('context-action-acknowledged',{receipt});notice=edit==='relabel'?'Position relabeled; original measurements retained':'Position excluded from fit; original measurements retained';
  }catch(e){notice=`Position edit not acknowledged: ${e}. Refresh state before another edit`;}
  finally{
   // Unknown acknowledgement must not leave stale blue data/fit visible.
   result=null;positionCatalog=[];positionBasis=null;recordedPositions=[];
   restoring=false;resetButtons();buttons();if(resetPending)void changeReference();else {clearTimeout(pollTimer);void poll();}
  }
 })();await contextRequest;
}
async function contextAction(name){
 if(restoring||contextChanging||!active||ended)return;
 if(name==='restore'&&(dispatching||conductor.busy||conductor.uncertain||conductor.state?.sequence_unknown||conductor.state?.in_flight)){notice='Move unresolved or in flight; restore is withheld';return;}
 if(name==='restore'&&!restoreAvailable){notice='No previous deck selection available to restore';return;}
 restoring=true;contextReadGeneration++;resetButtons();clearCollection('Explicit reset decision');flush();
 const revision=contextRevision,binding={...reference};
 contextRequest=(async()=>{
  try{
   await stream.drain();if(stream.failure||ended||contextRevision!==revision)return;
   const receipt=await request('/context-action',{session:info.session,owner,context_revision:revision,reference:binding,operation_id:crypto.randomUUID(),operator_label:$('operator').value.trim()||'unnamed local operator',context_action:name==='restore'?'restore-deck':'acknowledge-reset'});
   if(receipt.session!==info.session||receipt.context_revision!==revision)throw Error('Context action receipt mismatch');
   if(contextRevision!==revision||ended)return;
   referenceNotice=null;if(name==='restore')restoreAvailable=false;event('context-action-acknowledged',{receipt});
   notice=name==='restore'?'Original deck references imported. Start fresh collection to align this reference; arm bindings remain historical':'Reset warning acknowledged; old references remain in the joint alignment';
  }catch(e){notice=`Context action not acknowledged: ${e}. Inspect archive/status before proceeding`;status(notice);}
  finally{restoring=false;resetButtons();if(resetPending)void changeReference();}
 })();await contextRequest;
}
$('start').onclick=async()=>{
 if(starting||ended||$('start').disabled)return;starting=true;$('start').disabled=true;
 try{
  const sessionMode=$('sessionMode').value;if(!['immersive-ar','immersive-vr'].includes(sessionMode))throw Error('Choose AR or VR');
  try{const Audio=globalThis.AudioContext??globalThis.webkitAudioContext;if(Audio){audioContext=new Audio();void audioContext.resume();}}catch{}
  xr=await navigator.xr.requestSession(sessionMode,{requiredFeatures:['local-floor','hand-tracking']});
  xr.addEventListener('end',()=>{xrEnded=true;if(!ended)void stop('XR ended',false);});xr.addEventListener('visibilitychange',()=>visibility());
  ref=await xr.requestReferenceSpace('local-floor');ref.addEventListener('reset',()=>{resetPending=true;if(active)void changeReference();});
  xr.addEventListener('inputsourceschange',()=>{controllers.reset();pauseTracking('Sources changed; waiting for a fresh still pose');event('sources-changed');});
  const validController=e=>{const right=[...xr.inputSources].filter(s=>s.handedness==='right');return active&&visibility()&&right.length===1&&!right[0].hand&&right[0]===e.inputSource&&performance.now()-aimAt<=250&&aim.ready;};
  xr.addEventListener('selectstart',e=>{controllerPress=validController(e)?{source:e.inputSource,control:aim.control}:null;});
  xr.addEventListener('select',e=>{const press=controllerPress;controllerPress=null;if(validController(e)&&press?.source===e.inputSource&&press.control===aim.control)pointerAction(aim.control,e.inputSource);});
  const gl=$('canvas').getContext('webgl',{xrCompatible:true,alpha:true});if(!gl)throw Error('WebGL unavailable');await gl.makeXRCompatible();xr.updateRenderState({baseLayer:new XRWebGLLayer(xr,gl,{depth:true})});draw=renderer(gl);
  if(ended){await exitXR();return;}xr.requestAnimationFrame(tick);began=performance.now();
  siteMode=$('siteMode').value;if(!['declared','infer'].includes(siteMode))throw Error('Choose declared or inferred sites');$('site').textContent=siteMode==='infer'?'Next placement':'Next site';
  startReceipt=await request('/start',{session:info.session,owner,previous_owner:info.owner,previous_context_revision:info.context_revision,configuration:configuration()});
  if(startReceipt.session!==info.session||startReceipt.owner!==owner)throw Error('Start receipt mismatch');
  if(ended){await request('/stop',{session:info.session,owner,reason:stopReason});await exitXR();return;}
  contextReadGeneration++;contextRevision=startReceipt.context_revision;referenceNotice=startReceipt.reference_notice??(info.phase==='active'?{wallclock_ns:Date.now()*1e6}:null);stream=new ReceiptStream(info.session,owner,r=>stop(r),startReceipt.next_sequence??0);conductor.uncertain=!!startReceipt.command_unresolved;
  info.duration_s=Math.max(0,(startReceipt.remaining_s??info.duration_s)-(performance.now()-began)/1000);began=performance.now();timer=setTimeout(()=>stop('Capture deadline'),info.duration_s*1000);
  active=true;resetButtons();if(resetPending)await changeReference();pollConductor();buttons();settled=performance.now();visibility();if(ended)return;for(const c of [...controls,'exit'])$(c).disabled=false;$('sessionMode').disabled=true;$('siteMode').disabled=true;
 }catch(e){stop(String(e));}
};
for(const name of [...controls,...resetControls])$(name).onclick=()=>action(name);
// When the server is restarted (new session id), reload as soon as no XR session is running, so the
// operator always comes back to an enabled Start. While in XR, the 'end' handler reloads instead.
(function watchServer(){setTimeout(async()=>{try{if(info&&!(xr&&!xrEnded)&&globalThis.location){const s=await request('/session');if(!ended&&s.session&&s.session!==info.session){location.reload();return;}}}catch{}watchServer();},3000);})();
$('exit').onclick=()=>ended?exitXR():stop('Operator Exit XR',false);
$('export').onclick=()=>{const data={format:'labspace-deck-arm-journal-v1',info,owner,reference,startReceipt,packets:stream?.packets??[],pending:[...(stream?.pending??[]),...rows],acknowledged:stream?.acknowledged??0,failure:stream?.failure??null,stopReason,exitFailure,events,resource_sha256:resource?.config_sha256};const u=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'})),a=document.createElement('a');a.href=u;a.download=`deck-arm-${info?.session??'unstarted'}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};
try{
 [info,resource,models]=await Promise.all([request('/session'),request('/resource'),request('/models')]);armGate=new ArmWindow(models.hand_fiducial);deckGate=new DeckCollection(models.hand_fiducial);referenceNotice=info.reference_notice??null;resetButtons();if(info.restore_site_mode){$('siteMode').value=info.restore_site_mode;$('siteMode').disabled=true;}overview($('overview'),resource.wire);
 $('provenance').textContent=`Geometry revision SHA256 ${resource.wire_sha256}. Source: ${resource.wire.run}. Configuration ${resource.config_sha256}.`;$('circularity').textContent=resource.circularity;
 for(const [name,value] of Object.entries(resource.wire.residual_mm)){const tr=document.createElement('tr');for(const s of [name,value.toFixed(1),name==='deck_BR'?'Excluded by supplied authoring decision':'Retained']){const td=document.createElement('td');td.textContent=s;tr.appendChild(td);}$('residuals').appendChild(tr);}
 poll();if(!['preparing','active'].includes(info.phase))throw Error('Run closed; archive remains readable');
 if(info.phase==='active')$('start').textContent='Enter and Continue run';
 if(!navigator.xr){status('2D resource inspection available. WebXR unavailable in this browser.');}else{$('start').disabled=false;status(info.phase==='active'?'Continue opens a new reference context; previous alignment stays in the archive, original deadline remains.':'Ready. Choose AR or VR, then explicit Start.');}
}catch(e){status(String(e));}
