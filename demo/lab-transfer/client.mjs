import {FEATURES,pose,transformPoint,calibration,selected,ReferenceGuard} from './point.mjs';
import {renderer,pointFeedback} from './view.mjs';
import {PinchIntent,INPUT_POLICY,PanelPinch,PANEL_POLICY} from './interaction.mjs';
import {BridgeCapture,BRIDGE_POLICY} from './bridge.mjs';
import {ControllerView} from './controllers.mjs';
const $=id=>document.getElementById(id);
const owner=crypto.randomUUID(),referenceId=crypto.randomUUID();
let info,xr,ref,draw,guard,mode,tip=null,tipHash=null,active=false,ended=false,starting=false,stopReason='',failure=null;
let timer,pollTimer,began=0,pivotAt=null,lastPivot=-Infinity,featureIndex=0,planeIndex=0,wantCapture=false,captureRequestedAt=null;
let pending=[],packets=[],acknowledged=0,upload=null,journalBytes=0,events=[],lastStatus='',lastFinger=null;
let captureNotice='No points captured yet';
let feedbackUntil=0,xrEnded=false,exitPromise=null;
let xrMode=null,xrFallback=null,interruption=null,interruptionCount=0,lastInterruptionEnd=null,pivotInterrupted=false;
const controllers=new ControllerView();
function visibility(){
  if(!active||ended)return xr?.visibilityState==='visible';
  const now=performance.now(),state=xr.visibilityState;
  if(state!=='visible'&&!interruption){
    interruption={index:++interruptionCount,began_ms:now,state};
    event('tracking-interruption-begin',{...interruption,reference:{id:referenceId,generation:guard.generation}});
    finishClip('Tracking interruption');
    if(pivotAt!==null){pivotInterrupted=true;pivotAt=null;event('pivot-interrupted',{reason:'Tracking interruption'});flush();}
    wantCapture=false;captureRequestedAt=null;planeConfirmUntil=0;lastFinger=null;
    intent.reset(now,'Tracking interruption');clearPanel();controllers.reset();
  }else if(state==='visible'&&interruption){
    event('tracking-interruption-end',{index:interruption.index,state,began_ms:interruption.began_ms,duration_ms:now-interruption.began_ms,reference:{id:referenceId,generation:guard.generation}});
    lastInterruptionEnd=now;interruption=null;intent.reset(now,'Tracking resumed');clearPanel();
  }
  return state==='visible'&&!ended;
}
function warnings(now,other=[]){
  return [...(interruptionCount?[`TRACKING INTERRUPTION x${interruptionCount} (${interruption?'ongoing':`last ${Math.round((now-lastInterruptionEnd)/1000)} s ago`})`,'Done = abort and restart if thorough']:[]),...other];
}
function canCapture(){return active&&!ended&&visibility()&&guard.ready(performance.now());}

let sourceIds=new WeakMap(),nextSourceId=0,pivotSource=null,exitFailure=null,startReceipt=null;
const intent=new PinchIntent(),panelPinch=new PanelPinch();let captured=[],aim={control:null,ready:false},aimAt=-Infinity,planeConfirmUntil=0;
function clearPanel(){panelPinch.reset();draw?.clearAim();aim={control:null,ready:false};aimAt=-Infinity;}
let eventPackets=[],eventAck=0,eventUpload=null,eventFailure=null,eventBytes=0,diagnosticsSuppressed=0;
let bridge=null,bridgeActive=false,bridgeDatumIds=[];
const sha=async raw=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw)))].map(x=>x.toString(16).padStart(2,'0')).join('');
async function request(path,body) {const r=await fetch(path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:typeof body==='string'?body:JSON.stringify(body),signal:AbortSignal.timeout(5000),cache:'no-store'});if(!r.ok)throw Error(`${r.status}: ${await r.text()}`);return r.json();}
function event(type,extra={}) {
  if(eventBytes>2*1024*1024){diagnosticsSuppressed++;return;}
  const entry={id:crypto.randomUUID(),type,monotonic_ms:performance.now(),wallclock_ms:Date.now(),...extra};events.push(entry);
  const raw=JSON.stringify({session:info?.session,owner,seq:eventPackets.length,event:entry}),bytes=new TextEncoder().encode(raw).byteLength;
  eventPackets.push({raw,bytes,ack:null});eventBytes+=bytes;
  if(eventBytes>2*1024*1024||bytes>256*1024){eventFailure='Diagnostic byte budget; export fallback needed';if(!ended)stop(eventFailure);return;}
  pumpEvents();
}
function pumpEvents(){
  if(!startReceipt||eventUpload||eventFailure||eventAck===eventPackets.length)return;
  const item=eventPackets[eventAck];
  eventUpload=(async()=>{const ack=await request('/events',item.raw);if(ack.session!==info.session||ack.owner!==owner||ack.seq!==eventAck||ack.sha256!==await sha(item.raw))throw Error('Event receipt mismatch');item.ack=ack;eventAck++;})().catch(e=>{eventFailure=String(e);if(!ended)stop('Event stream failed; export fallback needed');}).finally(()=>{eventUpload=null;pumpEvents();});
}
function status(s) {lastStatus=s;$('status').textContent=s;}
function target() {return featureIndex<4?FEATURES[featureIndex]:`plane-${planeIndex+1}`;}
function nextDivot(){const i=FEATURES.findIndex(f=>!captured.some(r=>r.feature===f));return i<0?4:i;}
function buttons(){
  if(bridgeActive)return {controls:['redo','plane','done'],buttonLabels:['10 s view','Next site','Done / Stop']};
  const missing=nextDivot()<4,back=featureIndex===4&&missing;
  const controls=['redo',back?'divots':'plane'],buttonLabels=['Redo last',back?'Back to divots':missing&&performance.now()<planeConfirmUntil?'Confirm plane':'Plane'];
  if(bridge&&!missing){controls.push('bridge');buttonLabels.push('Bridge');}
  controls.push('done');buttonLabels.push('Done / Stop');
  return {controls,buttonLabels};
}
function sourceMetadata(s) {if(!sourceIds.has(s))sourceIds.set(s,++nextSourceId);return {runtime_id:sourceIds.get(s),handedness:s.handedness,profiles:[...s.profiles],target_ray_mode:s.targetRayMode,has_hand:!!s.hand,buttons:s.gamepad?[...s.gamepad.buttons].map(b=>({pressed:b.pressed,touched:b.touched,value:b.value})):null};}
function queue(rows) {
  const raw=JSON.stringify({session:info.session,owner,seq:packets.length,records:rows}),bytes=new TextEncoder().encode(raw).byteLength;
  if(bytes>2*1024*1024||journalBytes+bytes>32*1024*1024) {failure='Journal byte budget; pending records retained';stop(failure);return false;}
  packets.push({raw,bytes,ack:null});journalBytes+=bytes;pump();return true;
}
function flush() {if(pending.length&&!failure){const rows=pending;if(queue(rows))pending=[];}}
function pump() {
  if(upload||failure||acknowledged===packets.length)return;
  const item=packets[acknowledged];
  upload=(async()=>{item.dispatch_ms=Date.now();const ack=await request('/ingest',item.raw);if(ack.session!==info.session||ack.owner!==owner||ack.seq!==acknowledged||ack.sha256!==await sha(item.raw))throw Error('Receipt mismatch');item.ack=ack;item.reply_ms=Date.now();acknowledged++;})().catch(e=>{failure=String(e);stop('Upload failed; journal retained');}).finally(()=>{upload=null;pump();});
}
async function exitXR() {
  if(!xr||xrEnded)return;if(exitPromise)return exitPromise;
  $('exit').disabled=true;
  exitPromise=Promise.resolve().then(async()=>{try{await xr.end();xrEnded=true;exitFailure=null;}catch(e){
    if(!xrEnded){exitFailure=String(e);event('exit-error',{reason:exitFailure});status(`Stopped: ${stopReason || 'XR exit failed'}. Export browser journal as fallback. ${exitFailure}`);}
  }finally{exitPromise=null;$('exit').disabled=xrEnded;}});
  return exitPromise;
}
async function stop(reason='Operator Stop') {
  if(ended)return;ended=true;finishClip(reason);active=false;stopReason=reason;clearTimeout(timer);clearTimeout(pollTimer);event('stop',{reason});
  $('start').disabled=true;$('capture').disabled=true;$('plane').disabled=true;$('redo').disabled=true;$('stop').disabled=true;$('hand_fiducial').disabled=true;$('divots').disabled=true;clearPanel();
  flush();status(`Stopped: ${reason}. Finishing data and event delivery… Uploads ${acknowledged}/${packets.length}.`);
  await exitXR();
  // Drain already queued records within the original server deadline; no new acquisitions.
  while(upload&&!failure)await upload;
  try{await request('/stop',{session:info.session,owner,reason});}catch(e){event('stop-delivery-error',{reason:String(e)});failure??=String(e);}
  event('final-state',{stopReason,failure,exitFailure,packets:packets.length,acknowledged,pending_records:pending.length,journalBytes});
  while(eventUpload&&!eventFailure)await eventUpload;
  const complete=!failure&&!eventFailure&&!exitFailure&&!pending.length&&acknowledged===packets.length&&eventAck===eventPackets.length;
  status(`Stopped: ${reason}. ${complete?'Data and events saved on server. Journal export is optional.':'Export browser journal as fallback.'} ${failure??''} ${eventFailure??''} ${exitFailure??''}`);
}
function capture() {if(!canCapture()||pivotInterrupted)return;if(bridgeActive){startClip();return;}wantCapture=true;captureRequestedAt=performance.now();}
function undoLast(){
  planeConfirmUntil=0;
  if(!active||mode==='pivot'||bridgeActive)return;clearPanel();const row=captured.pop();if(!row){captureNotice='No active point to redo';return;}
  const choice={format:'labspace-selection-v1',kind:'selection',id:crypto.randomUUID(),session:info.session,reference:{id:referenceId,type:'local-floor',generation:guard.generation},monotonic_ms:performance.now(),wallclock_ms:Date.now(),action:'discard-point',target_id:row.id,feature:row.feature};
  pending.push(choice);flush();event('redo-last',{selection_id:choice.id,target_id:row.id,feature:row.feature});
  featureIndex=FEATURES.indexOf(row.feature);if(featureIndex<0){featureIndex=4;planeIndex=Number(row.feature.slice(6))-1;}
  wantCapture=false;intent.reset(performance.now(),'Redo');captureNotice=`Redo ${row.feature}; original retained`;feedbackUntil=performance.now()+2500;
}
function planeMode(){
  if(!active||mode==='pivot'||bridgeActive)return;
  const now=performance.now();
  if(featureIndex<4&&nextDivot()<4&&now>=planeConfirmUntil){
    planeConfirmUntil=now+PANEL_POLICY.early_plane_confirm_ms;wantCapture=false;
    captureNotice='Divots unfinished: select Confirm plane again, or continue divots';
    event('plane-confirm-request',{remaining:FEATURES.filter(f=>!captured.some(r=>r.feature===f)),expires_ms:planeConfirmUntil});
    intent.reset(now,'Plane confirmation');clearPanel();return;
  }
  planeConfirmUntil=0;featureIndex=4;planeIndex=captured.filter(r=>r.feature.startsWith('plane-')).length;wantCapture=false;
  intent.reset(now,'Plane mode');clearPanel();captureNotice='Plane samples; unfinished divots remain available';event('operator-plane-mode');
}
function divotMode(){
  if(!active||mode==='pivot'||bridgeActive)return;
  planeConfirmUntil=0;featureIndex=nextDivot();wantCapture=false;intent.reset(performance.now(),'Back to divots');clearPanel();
  captureNotice=featureIndex<4?`Back to ${target()}; plane samples retained`:'Four divots complete; use Redo last to discard a point';
  event('operator-divot-mode',{next:featureIndex<4?target():null});
}
function bridgeEvent(type,extra={}){event(type,{reference:{id:referenceId,type:'local-floor',generation:guard.generation},bridge_plan_sha256:info.bridge_plan_sha256,...extra});}
function enterBridge(){
  if(!active||!bridge||bridgeActive||mode==='pivot')return;
  if(FEATURES.some(f=>captured.filter(r=>r.feature===f).length!==1)||captured.filter(r=>r.feature.startsWith('plane-')).length<3){captureNotice='Bridge needs four divots and at least three plane points';return;}
  bridgeActive=true;bridgeDatumIds=captured.map(r=>r.id);wantCapture=false;intent.reset(performance.now(),'Hand fiducial phase');
  $('redo').disabled=true;$('plane').disabled=true;$('hand_fiducial').disabled=true;$('divots').disabled=true;clearPanel();
  bridgeEvent('bridge-begin',{datum_point_ids:bridgeDatumIds,placement:bridge.placement,association:'Operator declares the selected left hand is the seated printed hand fiducial; runtime identity is not physical identity'});
  captureNotice='Real left behind print → snap → withdraw tilted';
}
function startClip(){
  if(!canCapture()||!bridgeActive)return;
  const clip=bridge.start(performance.now(),crypto.randomUUID());
  if(clip)bridgeEvent('hand_fiducial-clip-begin',{clip});
}
function clipEnded(clip){if(!clip)return;flush();bridgeEvent('hand_fiducial-clip-end',{clip});captureNotice=`View ${clip.view_index}: ${clip.count} rows · ${clip.reason}`;}
function finishClip(reason){if(bridgeActive)clipEnded(bridge.end(reason,performance.now()));}
function nextPlacement(){
  if(!active||!bridgeActive)return;
  if(bridge.clip){captureNotice='Finish this view before changing site';return;}
  if(bridge.next()){bridgeEvent('hand_fiducial-placement',{placement:bridge.placement});captureNotice='Reseat; repeat handoff before starting a view';}
  else captureNotice='Last planned site; take more views or Done';
}
function control(action){
  if(!canCapture())return;
  if(action!=='plane')planeConfirmUntil=0;
  event('panel-control',{action,phase:bridgeActive?'hand_fiducial':'points'});clearPanel();
  if(action==='done')stop('Operator Done');
  else if(bridgeActive){if(action==='redo')startClip();else if(action==='plane')nextPlacement();}
  else if(action==='redo')undoLast();
  else if(action==='plane')planeMode();
  else if(action==='divots')divotMode();
  else if(action==='bridge')enterBridge();
}
function controllerSelect(){
  if(!active||ended||xr.visibilityState!=='visible'||performance.now()-aimAt>INPUT_POLICY.max_frame_gap_ms)return;
  if(aim.control){if(aim.ready)control(aim.control);else captureNotice='Look at control briefly to arm';}
  else if(mode!=='finger')capture(); // Controller UI is not a measurement-source fallback.
}
function fingers(frame,s) {
  const joints=[];
  for(const [name,space] of s.hand) {const p=frame.getJointPose(space,ref),v=pose(p);if(!v||!Number.isFinite(p.radius)||p.radius<=0)return null;joints.push({name,...v,radius_m:p.radius});}
  if(joints.length!==25)return null;
  const wrist=joints.find(j=>j.name==='wrist');if(!wrist||joints.every(j=>j.position_m.every((v,i)=>v===wrist.position_m[i])))return null;
  return joints;
}
function rawRecord(frame,t,s,extra) {
  return {format:'labspace-acquisition-v1',session:info.session,reference:{id:referenceId,type:'local-floor',generation:guard.generation},clocks:{time_origin_ms:performance.timeOrigin,callback_timestamp_ms:t,performance_now_ms:performance.now(),wallclock_ms:Date.now()},visibility:frame.session.visibilityState,tracking_interruption_count:interruptionCount,source:sourceMetadata(s),viewer:pose(frame.getViewerPose(ref)),...extra};
}
function hand_fiducialTick(t,frame,now,head){
  const s=selected(xr.inputSources,'finger','left'),joints=head&&s&&fingers(frame,s);
  const result=bridge.step(now,joints,s?sourceMetadata(s).runtime_id:null);
  if(result.sample){pending.push(rawRecord(frame,t,s,{kind:'hand_fiducial',id:crypto.randomUUID(),mode:'hand_fiducial',...result.sample,raw:{joints},bridge_plan_sha256:info.bridge_plan_sha256,use:'empirical-bridge-observation',uncertainty:'unavailable',accepted_for_motion:false}));guard.record();if(pending.length>=10)flush();}
  clipEnded(result.end);if(ended)return;
  const clip=bridge.clip,placement=bridge.placement;
  const message=`HAND FIDUCIAL: ${placement.label}\n${clip?`View ${clip.view_index}: ${clip.count} rows · ${Math.ceil((10000-now+clip.began_ms)/1000)} s`:'Stay within reach; handoff, then 10 s view'}\n${captureNotice}\nLook at a button; right pinch or right trigger\nRows are operator-associated, not identity proof\nPackets ${acknowledged}/${packets.length}`;
  const visual=controllers.update(frame,ref,tip?.tip_in_grip_m),warning=warnings(now,visual.warnings);status([message,...warning].join('\n'));draw(frame,ref,message,joints?joints.map(j=>j.position_m):[],{geometry:visual.geometry,warnings:warning,control:aim.control,armed:aim.ready,buttonLabels:['10 s view','Next site','Done / Stop']});xr.requestAnimationFrame(tick);
}
function tick(t,frame) {
  if(ended||frame.session!==xr)return;
  try{
    if(!active){draw(frame,ref,'Preparing explicit Start…');xr.requestAnimationFrame(tick);return;}
    const now=performance.now();if(now-began>=info.duration_s*1000){stop('Capture deadline');return;}
    if(!visibility()){xr.requestAnimationFrame(tick);return;}
    if(!guard.ready(now)){draw(frame,ref,'Reference settling\nThree seconds without a reset');xr.requestAnimationFrame(tick);return;}
    const head=pose(frame.getViewerPose(ref));aim=head?draw.aim(head,now,buttons().controls):{control:null,ready:false};aimAt=now;if(!head)clearPanel();
    if(bridgeActive){hand_fiducialTick(t,frame,now,head);return;}
    const hand=mode==='finger'?'right':'left',s=selected(xr.inputSources,mode,hand);
    let sample=null,position=null,rightPosition=null,gesture=null,why='Selected source missing or ambiguous';
    if(s){
      if(mode==='finger'){
        const joints=fingers(frame,s);if(joints){rightPosition=joints.find(j=>j.name==='index-finger-tip')?.position_m;const xyz=joints.flatMap(j=>j.position_m),repeat=lastFinger&&xyz.every((v,i)=>v===lastFinger[i]);lastFinger=xyz;if(!repeat){sample={joints};position=joints.find(j=>j.name==='index-finger-tip').position_m;}}
        why='Right hand unavailable or exact repeated pose';
      }else{const grip=pose(frame.getPose(s.gripSpace,ref));if(grip){sample={grip};if(tip){const c=calibration(tip,'left',[...s.profiles]);position=transformPoint(grip,c.tip_in_grip_m);}}why='Left grip pose unavailable';}
    }
    if(mode==='finger'){
      const left=selected(xr.inputSources,'finger','left'),joints=left&&fingers(frame,left);
      const l=joints?Object.fromEntries(joints.filter(j=>['wrist','thumb-tip','index-finger-tip'].includes(j.name)).map(j=>[j.name,j.position_m])):null;
      const leftPose=l&&l.wrist&&l['thumb-tip']&&l['index-finger-tip']?{wrist:l.wrist,thumb:l['thumb-tip'],index:l['index-finger-tip']}:null;
      const panelGesture=panelPinch.update({now,left:leftPose,head,id:left?sourceMetadata(left).runtime_id:null,aim});
      if(aim.control){
        wantCapture=false;intent.reset(now,'Panel selection');gesture={progress:0,reason:panelGesture.reason};
        if(panelGesture.rejected)event('pinch-rejected',{reason:panelGesture.rejected,feature:target(),control:aim.control});
        if(panelGesture.action)control(panelGesture.action);
      }else{
        gesture=intent.update({now,right:rightPosition,left:leftPose,head,ids:left&&s?`${sourceMetadata(left).runtime_id}/${sourceMetadata(s).runtime_id}`:null,fresh:!!sample});
        if(gesture.rejected)event('pinch-rejected',{reason:gesture.rejected,feature:target(),control:null});
        if(gesture.action==='capture')capture();
      }
      if(ended)return;
    }
    if(wantCapture&&now-captureRequestedAt>500){wantCapture=false;captureNotice='Not captured: source unavailable; try again';event('capture-not-recorded',{reason:'Source unavailable within 500 ms',feature:target()});}
    if(wantCapture&&sample){
      wantCapture=false;
      if(mode==='pivot'){if(pivotAt===null){pivotAt=now;pivotSource=sourceMetadata(s).runtime_id;event('pivot-begin');}}
      else{
        const feature=target(),record=rawRecord(frame,t,s,{kind:'point',id:crypto.randomUUID(),feature,capture_requested_ms:captureRequestedAt,mode,raw:sample,point_m:position,calibration:tip?{sha256:tipHash,revision:tip.revision}:null,use:mode==='finger'?'coarse-visual-only':position?'provisional-stylus':'raw-grip-only',uncertainty:'unavailable',accepted_for_motion:false});
        pending.push(record);captured.push(record);captureNotice=`Captured ${feature}`;feedbackUntil=now+2500;guard.record();flush();planeConfirmUntil=0;if(featureIndex<4)featureIndex=nextDivot();else planeIndex++;
      }
    }
    if(mode==='pivot'&&pivotAt!==null){
      if(!sample||sourceMetadata(s).runtime_id!==pivotSource){stop('Pivot source missing or replaced');return;}
      if(now-pivotAt>=45000){event('pivot-complete',{duration_ms:now-pivotAt});stop('Pivot complete');return;}
      if(now-lastPivot>=100){lastPivot=now;pending.push(rawRecord(frame,t,s,{kind:'pivot',raw:sample}));guard.record();if(pending.length>=10)flush();}
    }
    const planeRows=captured.filter(r=>r.feature.startsWith('plane-')),planePoints=planeRows.filter(r=>r.point_m).map(r=>r.point_m);
    const extent=planePoints.length?[0,1,2].map(k=>Math.round(1000*(Math.max(...planePoints.map(p=>p[k]))-Math.min(...planePoints.map(p=>p[k]))))).join(' × '):'0 × 0 × 0';
    if(ended)return;
    const next=featureIndex<4?`NEXT: ${target()}`:`PLANE: ${planeRows.length}/12${planeRows.length>=12?' · Done or continue':''}`;
    const feedback=pointFeedback(captured,target(),captureNotice,now<feedbackUntil);
    feedback.title=next;feedback.instruction=mode==='finger'?gesture.reason:tip?'Left stylus · right trigger captures':'Raw grip only · no tip marker';
    feedback.detail=featureIndex<4?'Coarse / provisional points · uncertainty unavailable':`XYZ spread ${extent} mm · count is not accuracy`;
    feedback.controls=`Look at button; ${mode==='finger'?'left pinch or right trigger':'right trigger'}`;
    const message=mode==='pivot'?`Left controller pivot\n${pivotInterrupted?'Sweep interrupted; Done then start a fresh run':pivotAt===null?'Seat tip; right trigger starts 45 s':`${Math.ceil((45000-now+pivotAt)/1000)} seconds; keep tip seated`}\nLook at Done, wait, right trigger to stop`:`${next}\n${mode==='finger'?gesture.reason:tip?'Left stylus; right trigger captures':'Raw grip only; tip calibration missing'}\n${featureIndex<4?captureNotice:`${planePoints.length?`XYZ spread ${extent} mm`:'No point extent yet'} · count is not accuracy`}\nLook at a button; dwell then ${mode==='finger'?'left pinch or right trigger':'right trigger'}\nPackets ${acknowledged}/${packets.length} · events ${eventAck}/${eventPackets.length}\nUncertainty unavailable · no arm control`;
    $('plane').textContent=performance.now()<planeConfirmUntil?'Confirm switch to plane':'Switch to plane samples';
    const visual=controllers.update(frame,ref,tip?.tip_in_grip_m),warning=warnings(now,visual.warnings);
    status([message,...warning].join('\n'));draw(frame,ref,message,mode==='pivot'?[]:feedback.markers.map(m=>m.point_m),{geometry:visual.geometry,warnings:warning,feedback:mode==='pivot'?null:feedback,control:aim.control,armed:aim.ready,tip:mode==='finger'?rightPosition:null,progress:gesture?.progress??0,...buttons()});xr.requestAnimationFrame(tick);

  }catch(e){stop(String(e));}
}
async function poll(){if(ended)return;try{const state=await request('/session');if(state.session!==info.session||state.phase==='closed')throw Error(state.reason??'Session replaced');}catch(e){stop(String(e));return;}pollTimer=setTimeout(poll,1000);}
$('cal').onchange=async()=>{try{const file=$('cal').files[0];const raw=await file.text();tip=JSON.parse(raw);tipHash=await sha(raw);if(tip.format!=='labspace-webxr-tip-v1'||tip.pose_source!=='webxr-grip'||tip.status!=='repeatability_checked')throw Error('Use a matching WebXR calibration, not an OVR/Unity fit');status('Calibration loaded; source profiles checked on capture.');}catch(e){tip=null;tipHash=null;status(String(e));}};
$('start').onclick=async()=>{
 if(starting||ended||$('start').disabled)return;starting=true;$('start').disabled=true;$('stop').disabled=false;mode=$('mode').value;if(mode!=='stylus'){tip=null;tipHash=null;}featureIndex=$('planeFirst').checked?4:0;
 for(const id of ['mode','cal','planeFirst'])$(id).disabled=true;
 try{
  if(bridge&&mode==='pivot')throw Error('Bridge plan requires finger or stylus datum mode');
  const options={requiredFeatures:['local-floor','hand-tracking']};
  let ar=false;try{ar=await navigator.xr.isSessionSupported('immersive-ar');}catch(e){xrFallback=String(e);}
  if(ended)return;
  if(ar){try{xr=await navigator.xr.requestSession('immersive-ar',options);xrMode='immersive-ar';}catch(e){xrFallback=String(e);}}
  if(!xr){if(ended)return;xrMode='immersive-vr';xrFallback??='Passthrough unsupported';xr=await navigator.xr.requestSession(xrMode,options);}

  xr.addEventListener('end',()=>{xrEnded=true;$('exit').disabled=true;stop('XR ended');});xr.addEventListener('visibilitychange',()=>{intent.reset(performance.now(),'Visibility changed');clearPanel();event('visibilitychange',{state:xr.visibilityState});visibility();});
  xr.addEventListener('select',e=>{
    if(!active||ended||!guard.ready(performance.now())||xr.visibilityState!=='visible'||performance.now()-aimAt>INPUT_POLICY.max_frame_gap_ms)return;
    const right=[...xr.inputSources].filter(s=>s.handedness==='right'&&(bridgeActive||!s.hand));
    if(right.length!==1||right[0]!==e.inputSource)return;
    if(bridgeActive){if(aim.ready&&aim.control)control(aim.control);}
    else controllerSelect();
  });
  status(`Starting ${xrMode}${xrFallback?` (${xrFallback})`:''}`);
  ref=await xr.requestReferenceSpace('local-floor');guard=new ReferenceGuard(performance.now());
  ref.addEventListener('reset',e=>{event('reference-reset',{transform:e.transform?{matrix:Array.from(e.transform.matrix)}:null});wantCapture=false;lastFinger=null;controllers.reset();intent.reset(performance.now(),'Reference reset');clearPanel();draw?.reset();if(!guard.reset(performance.now()))stop('Reference reset after acquisition');});
  xr.addEventListener('inputsourceschange',e=>{finishClip('Input sources changed');controllers.reset();intent.reset(performance.now(),'Input sources changed');clearPanel();wantCapture=false;event('inputsourceschange',{added:[...e.added].map(sourceMetadata),removed:[...e.removed].map(sourceMetadata)});});
  const gl=$('canvas').getContext('webgl',{xrCompatible:true,alpha:true});if(!gl)throw Error('WebGL unavailable');await gl.makeXRCompatible();xr.updateRenderState({baseLayer:new XRWebGLLayer(xr,gl)});draw=renderer(gl);
  if(ended){await exitXR();return;}xr.requestAnimationFrame(tick);
  began=performance.now();timer=setTimeout(()=>stop('Capture deadline'),info.duration_s*1000);
  startReceipt=await request('/start',{session:info.session,owner,configuration:{mode,xr_mode:xrMode,xr_fallback:xrFallback,visibility_policy:'pause-measurements-keep-session-v1',controller_guide:'display-only-reported-offset-unless-calibrated',tip,tip_sha256:tipHash,reference_id:referenceId,axes:'WebXR right-handed Y-up metres; quaternion xyzw',features:FEATURES,plane_first:featureIndex===4,input_policy:INPUT_POLICY,panel_policy:PANEL_POLICY,point_selection:'independent-divot-plane-v1',plane_goal:12,panel:'lazy-world-anchor',capture_feedback:'labelled-divots-next-progress-v1',bridge_plan:bridge?.plan??null,bridge_plan_sha256:info.bridge_plan_sha256??null,bridge_policy:bridge?BRIDGE_POLICY:null}});
  if(startReceipt.session!==info.session||startReceipt.owner!==owner)throw Error('Start receipt mismatch');if(ended){await exitXR();return;}
  active=true;visibility();guard.settled=performance.now();intent.reset(performance.now(),'Start');pumpEvents();$('hand_fiducial').disabled=!bridge;$('redo').disabled=false;$('divots').disabled=false;$('capture').disabled=false;$('plane').disabled=false;$('stop').disabled=false;$('exit').disabled=false;poll();
 }catch(e){stop(String(e));}
};
$('capture').onclick=capture;$('plane').onclick=planeMode;$('redo').onclick=undoLast;$('stop').onclick=()=>stop();$('exit').onclick=()=>ended?exitXR():stop('Operator Exit VR');
$('hand_fiducial').onclick=enterBridge;$('divots').onclick=divotMode;
$('export').onclick=()=>{const blob=new Blob([JSON.stringify({format:'labspace-browser-journal-v1',session:info,owner,reference_id:referenceId,mode,tip,tipHash,startReceipt,events,eventPackets,eventAck,eventFailure,eventBytes,diagnosticsSuppressed,packets,pending,acknowledged,stopReason,failure,exitFailure,journalBytes},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`lab-points-${info?.session??'unstarted'}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
try{info=await request('/session');if(info.phase!=='preparing')throw Error('Use a fresh server/run; no rejoin');if(info.bridge_plan)bridge=new BridgeCapture(info.bridge_plan);if(info.tip_calibration){tip=info.tip_calibration;tipHash=info.tip_sha256;if(tip.pose_source!=='webxr-grip'||tip.status!=='repeatability_checked')throw Error('Incompatible server tip calibration');}if(!navigator.xr)throw Error('Open localhost in the Quest browser');$('start').disabled=false;status(`Ready ${info.session}. Choose mode/calibration, then Enter XR (passthrough preferred, VR fallback).${bridge?' Bridge plan loaded.':''}`);}catch(e){status(String(e));}
