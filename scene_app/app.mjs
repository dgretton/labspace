import {directionRows,drawDirection} from './direction_view.mjs';
import {drawPoint} from './point_view.mjs';
import {SceneView} from './state.mjs';
import {renderer} from './shared/view.mjs';
import {pose,transformPoint} from './shared/point.mjs';
import {SpatialView,Orbit,geometry,bounds,pickRay,translated,displayContext,displayedOriginals} from './spatial.mjs';
import {HandCapture} from './capture.mjs';
import {ScenePointer} from './interaction.mjs';
import {CaptureSetup} from './capture_setup.mjs';
const $=id=>document.getElementById(id),state=new SceneView(),controls=['condition','frame','exit'];
const spatial=new SpatialView();let spatialRequest=0,contextChoice='',targetChoice='',conditionChoice='',pointOffset=0,targetOffset=0,overlayChoice=false,virtualOffset=null,virtualContext=null,pointAim=null;
let inspectChoice=null;
function selectOriginal(id){if(spatial.selected!==id)inspectChoice=null;spatial.selected=id;renderSpatial();}
const orbit=new Orbit($('sceneCanvas'),selectOriginal);
$('inspectUncertainty').onclick=()=>{if(displayedOriginals(spatial.current(state,performance.now())).some(p=>p.row.id===spatial.selected)){inspectChoice=spatial.selected;void refreshSpatial();}};
let xr=null,ref=null,gl=null,draw=null,attempt=0,lastFrame=null,aim=null,delay=1000;
let pendingRevision=null,revisionBusy=false,setupBusy=false,captureLoadBusy=false;
const captureSetup=new CaptureSetup();
const capture=new HandCapture(send,renderCapture),pointer=new ScenePointer();
function renderCapture(){ renderCaptureSetup();$('axisLoad').disabled=!captureEditable();$('axisProfile').disabled=!captureEditable();$('axisRecord').disabled=!captureEditable()||!capture.axisContext()||!registeredAxis();$('axisContext').textContent=capture.axisContext()?JSON.stringify({recorded_context:capture.axisContext(),clock:capture.clock,source:'local-floor reference-axis-derived +Y'},null,2):'Load an axis profile and open XR to inspect its context before registration.';const choices=capture.choices();options($('captureChoice'),choices.map(p=>[p.id,`${p.label} · ${p.group} / ${p.frame}`]),capture.profileId??'');const locked=!captureEditable();$('captureChoice').disabled=locked||!choices.length;$('captureNext').disabled=locked||choices.length<2;$('captureLoad').disabled=locked;$('captureProfile').disabled=locked; $('captureStatus').textContent=capture.notice;$('captureContext').textContent=capture.descriptor()?JSON.stringify({descriptor:capture.descriptor(),recorded_context:capture.recordedContext()},null,2):'Open XR with a loaded profile to obtain a new reference descriptor.';$('captureStart').disabled=captureLoadBusy||setupBusy||revisionBusy||!!pendingRevision||!capture.profile||!capture.referenceSpace||!registeredCapture()||capture.session?.visibilityState!=='visible'||capture.active||capture.axisArmed||capture.busy||!!capture.pending;$('captureStop').disabled=!(capture.active||capture.axisArmed);$('captureRetry').disabled=!capture.pending||capture.busy;$('captureExport').disabled=!capture.pending;$('captureClear').disabled=capture.busy||!capture.pending; }

const conditionLabel=(p,id)=>p?.interpretation.condition_labels?.[id]??id;
let directionChoice=null;
$('directionChoice').onchange=()=>{directionChoice=$('directionChoice').value;renderSpatial();};
function renderSpatial(){
 const now=performance.now(),v=spatial.current(state,now),directions=directionRows(v);
 if(!directions.some(d=>d.row.id===directionChoice))directionChoice=directions[0]?.row.id??null;
 options($('directionChoice'),directions.map(d=>[d.row.id,`${d.recording}: ${d.row.entity} / ${d.row.slot} · ${d.context.frame}`]),directionChoice??'');$('directionChoice').disabled=!directions.length;
 const selectedDirection=directions.find(d=>d.row.id===directionChoice)??null;drawDirection($('directionCanvas'),selectedDirection);
 $('directionDetails').textContent=selectedDirection?JSON.stringify({...selectedDirection,solver:v.solver,note:'Original and model_direction are separate. The joint estimate uses all supported originals, including this observation and shared errors. Its angular marginal is correlated with other results; it is not independent evidence, predictive residual uncertainty, a normalized global posterior or calibrated gravity.'},null,2):'No current authorized direction view';orbit.update(v,spatial.selected);
 $('spatialStatus').textContent=v?`${v.context.frame} · reference ${v.context.reference} / ${v.context.generation} · ${v.policy==='known-continuous'?'declared correspondences · '+v.pose_status.state:v.condition+' '+(v.probability*100).toFixed(2)+'%'} · points ${v.points.length?v.offset+1:0}-${v.offset+v.points.length} of ${v.total}${v.frame_pose?' · '+v.frame_pose.basis+' geometry':' · no model frame; original points only'}`:spatial.error||'Waiting for current spatial evidence';
 if(v?.projection)$('spatialStatus').textContent+=` → ${v.projection.target.frame} / ${v.projection.target.reference} / ${v.projection.target.generation} · model-derived comparison (${v.projection.source_basis} → ${v.projection.target_basis})`;
 if(v?.overlay)$('spatialStatus').textContent+=` · target originals ${v.overlay.points.length?v.overlay.offset+1:0}-${v.overlay.offset+v.overlay.points.length} of ${v.overlay.total}`;
 $('overlayTarget').checked=overlayChoice;$('overlayTarget').disabled=!targetChoice||targetChoice===contextChoice;
 $('previousTargetPoints').disabled=!v?.overlay||v.overlay.offset===0;$('nextTargetPoints').disabled=!v?.overlay||v.overlay.next_offset===null;
 $('previousPoints').disabled=!v||v.offset===0;$('nextPoints').disabled=!v||v.next_offset===null;
 const selected=displayedOriginals(v).find(p=>p.row.id===spatial.selected),p=selected?.row,posterior=state.posterior(now);
 drawPoint($('pointCanvas'),selected);$('pointCanvas').hidden=!p?.model_point;
 $('inspectUncertainty').disabled=!p;const original=v?.original_measurement;
 $('originalUncertainty').textContent=p&&inspectChoice===p.id&&original?.id===p.id?JSON.stringify({...original,meaning:'Original declared uncertainty in this recording. Independent residual covariance and shared latent covariance/loadings stay separate; their units follow the declared model. Shared IDs retain dependence across originals. These are supplied assumptions, not calibration or predictive residual noise. Hashes identify canonical bytes, not sensor authentication. Mapped time is present only when supplied in the original.'},null,2):'Select a point and inspect its original declared uncertainty.';
 $('pointDetails').textContent=p?JSON.stringify({...p,frame:selected.context,...(v.projection?{displayed_point:selected.point,displayed_frame:v.projection.target,projected:selected.projected,conditional_relationship:selected.projected?v.projection:null}:{}),alternatives:posterior?.interpretation.marginals[p.entity]?.[p.slot]??{},...(p.model_point?{solver:v.solver,query_note:'model_point is a joint marginal in this original recording, without the comparison transform. It uses this observation and shared errors, is correlated with originals and other queries, and is not independent evidence, predictive residual noise or calibrated confidence.'}:{}),note:'Original point and time unchanged; this correspondence is conditional and revisable.'},null,2):'Select an observation in the scene.';
}
function options(element,items,chosen){const signature=JSON.stringify(items);if(element.dataset?.options===signature){element.value=chosen;return;}element.replaceChildren(...items.map(([value,label])=>{const o=document.createElement('option');o.value=value;o.textContent=label;return o;}));if(element.dataset)element.dataset.options=signature;element.value=chosen;}
async function refreshSpatial(){
 const token=++spatialRequest,now=performance.now(),p=state.posterior(now),s=state.value?.spatial;
 if(!p||s?.state!=='available'){spatial.clear(s?.reason||'No current spatial evidence');renderSpatial();return;}
 if(!s.contexts.some(c=>c.key===contextChoice)){contextChoice=(s.contexts.find(c=>c.count>0)??s.contexts[0])?.key??'';pointOffset=0;}
 const targetMissing=targetChoice&&!s.contexts.some(c=>c.key===targetChoice);
 options($('sceneTarget'),[['','Original coordinates'],...(targetMissing?[[targetChoice,'Unavailable reference — choose another']]:[]),...s.contexts.map(c=>[c.key,`${c.frame} · ${c.reference.slice(0,12)} / ${c.generation}`])],targetChoice);
 if(targetMissing){spatial.clear('Comparison target is no longer available; choose a reference');renderSpatial();return;}
 if(targetOffset>=(s.contexts.find(c=>c.key===targetChoice)?.count??0))targetOffset=0;
 if(pointOffset>=(s.contexts.find(c=>c.key===contextChoice)?.count??0))pointOffset=0;
 if(conditionChoice&&!Object.hasOwn(p.probabilities,conditionChoice))conditionChoice='';
 options($('sceneFrame'),s.contexts.map(c=>[c.key,`${c.frame} · ${c.reference.slice(0,12)} / ${c.generation} · ${c.count}`]),contextChoice);
 options($('sceneCondition'),[['','Follow working choice'],...Object.entries(p.probabilities).map(([k,v])=>[k,`${conditionLabel(p,k)} · ${(v*100).toFixed(2)}%`])],conditionChoice);
 const condition=conditionChoice||p.best;if(!contextChoice||!condition){spatial.clear('No supported conditional geometry');renderSpatial();return;}
 const prior=spatial.current(state,now),requestedInspection=inspectChoice===spatial.selected&&prior?.context.key===contextChoice&&prior.condition===(conditionChoice||p.best)&&prior.offset===pointOffset&&(prior.projection?.target.key??'')===targetChoice&&(prior.overlay?.offset??null)===(overlayChoice&&targetChoice&&targetChoice!==contextChoice?targetOffset:null)&&displayedOriginals(prior).some(r=>r.row.id===inspectChoice)?inspectChoice:null;
 const query=new URLSearchParams({basis:p.basis_sha256,context:contextChoice,condition,offset:String(pointOffset)}),requestedTarget=targetChoice,requestedOverlay=overlayChoice&&!!targetChoice&&targetChoice!==contextChoice?targetOffset:null,began=performance.now();if(requestedInspection)query.set('inspect',requestedInspection);if(requestedTarget)query.set('target',requestedTarget);if(requestedOverlay!==null)query.set('target_offset',String(requestedOverlay));
 try{const value=await body(await fetch('/spatial?'+query,{cache:'no-store',signal:AbortSignal.timeout(3000)}));if(token!==spatialRequest)return;if(value.context?.key!==contextChoice||value.condition!==condition||value.offset!==pointOffset||(value.projection?.target.key??'')!==requestedTarget||targetChoice!==requestedTarget||(value.overlay?.offset??null)!==requestedOverlay||(value.original_measurement?.id??null)!==requestedInspection)throw Error('Spatial reply differs from requested inspection');const end=performance.now();spatial.accept(value,state,end,end-began);}
 catch(e){if(token!==spatialRequest)return;spatial.clear(e.message);}
 renderSpatial();
 const current=spatial.current(state,performance.now());if(current&&inspectChoice===spatial.selected&&!requestedInspection){if(displayedOriginals(current).some(r=>r.row.id===inspectChoice))void refreshSpatial();else inspectChoice=null;}
}
$('sceneFrame').onchange=()=>{contextChoice=$('sceneFrame').value;pointOffset=0;spatial.clear();if(!targetChoice)virtualOffset=null;void refreshSpatial();};
$('sceneTarget').onchange=()=>{targetChoice=$('sceneTarget').value;targetOffset=0;spatial.clear();virtualOffset=null;clearAim();void refreshSpatial();};
$('sceneCondition').onchange=()=>{conditionChoice=$('sceneCondition').value;spatial.clear();void refreshSpatial();};
$('previousPoints').onclick=()=>{pointOffset=Math.max(0,pointOffset-256);spatial.clear();void refreshSpatial();};
$('nextPoints').onclick=()=>{pointOffset=spatial.value?.next_offset??0;spatial.clear();void refreshSpatial();};
$('overlayTarget').onchange=()=>{overlayChoice=$('overlayTarget').checked;targetOffset=0;spatial.clear();clearAim();void refreshSpatial();};
$('previousTargetPoints').onclick=()=>{targetOffset=Math.max(0,targetOffset-256);spatial.clear();clearAim();void refreshSpatial();};
$('nextTargetPoints').onclick=()=>{targetOffset=spatial.value?.overlay?.next_offset??0;spatial.clear();clearAim();void refreshSpatial();};
$('fitScene').onclick=()=>{orbit.fit();virtualOffset=null;};
function render(){
 renderCapture();
 const now=performance.now(),v=state.value,p=state.posterior(now);
 $('connection').textContent=state.current(now)?v.state+' · '+v.reason:state.error||'Waiting for a current reply';
 $('binding').textContent=v?`${v.binding.scope} · ${v.binding.origin} · scene r${v.configuration.revision} ${v.configuration.scene_sha256.slice(0,12)}`:'';
 $('best').textContent=p?`Working interpretation: ${conditionLabel(p,p.best)??'model mismatch'}`:'No current interpretation';
 $('evidence').textContent=p?`${p.used_count} used point records · ${p.waiting_count} waiting · ${p.evidence_scope}`:'';
 $('conditions').replaceChildren(...Object.entries(p?.probabilities??{}).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).map(([id,x])=>{const el=document.createElement('div');el.className='condition';const name=document.createElement('span');name.textContent=conditionLabel(p,id);const n=document.createElement('strong');n.textContent=(100*x).toFixed(2)+'%';const bar=document.createElement('div');bar.className='bar';const fill=document.createElement('span');fill.style.width=(100*x)+'%';bar.appendChild(fill);el.append(name,n,bar);return el;}));
 const t=p?.interpretation.template;
 $('template').textContent=t?`Shared template → ${t.labels[t.choice]??'unassigned'}${p.interpretation.prior_kind==='explicit-joint'?' · explicit joint prior':''}\n`+Object.entries(t.probabilities).map(([id,x])=>`  ${t.labels[id]}: ${(100*x).toFixed(2)}%`).join('\n'):'';
 $('positions').textContent=p?Object.values(p.interpretation.positions??{}).map(x=>`${x.label} → ${x.site_labels[x.site]??'unassigned'}\n`+Object.entries(x.probabilities).map(([s,v])=>`  ${x.site_labels[s]}: ${(v*100).toFixed(2)}%`).join('\n')).join('\n\n'):'';
 $('bindings').textContent=p?Object.entries(p.interpretation.bindings).map(([entity,slots])=>entity+'\n'+Object.entries(slots).map(([slot,feature])=>'  '+slot+' → '+feature).join('\n')).join('\n\n'):'—';
 $('marginals').textContent=p?JSON.stringify(p.interpretation.marginals,null,2):'—';
 $('waiting').textContent=p?`${p.unsupported_count} unsupported · `+p.waiting.map(x=>x.join(': ')).join('; '):'';
 $('delivery').textContent=v?`${v.observations.delivered}/${v.observations.queued} observations delivered`:'Waiting';
 $('selection').textContent=v?`Last responsibility operation: ${v.selection.state} · ${v.inputs.snapshot?.selection?.selected_count??0} retained selected claims`:'';
 $('calculation').textContent=state.line(now);$('details').textContent=v?JSON.stringify(v,null,2):'No current state';renderSpatial();
 $('revisionState').textContent=v?`Scene revision ${v.configuration.revision} · ${v.configuration.scene_sha256} · definition ${(v.configuration.definition_sha256??v.binding.definition_sha256).slice(0,12)}`:'Waiting for current scene configuration';
}
async function body(response,requireOK=true){if(requireOK&&!response.ok)throw Error('HTTP '+response.status);const reader=response.body.getReader(),chunks=[];let n=0;try{for(;;){const r=await reader.read();if(r.done)break;n+=r.value.byteLength;if(n>2*1024*1024){await reader.cancel();throw Error('Response exceeds budget');}chunks.push(r.value);}}finally{reader.releaseLock();}const raw=new Uint8Array(n);let i=0;for(const chunk of chunks){raw.set(chunk,i);i+=chunk.length;}return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));}
async function poll(){const began=performance.now();try{const value=await body(await fetch('/state',{cache:'no-store',signal:AbortSignal.timeout(3000)}));const now=performance.now();state.accept(value,now,now-began);delay=1000;}catch(e){state.fail(e.message);delay=Math.min(30000,2*delay);}render();await refreshSpatial();setTimeout(poll,delay);}
async function send(path,raw,mime='application/octet-stream'){
 const token=(await body(await fetch('/session',{cache:'no-store',signal:AbortSignal.timeout(3000)}))).token;
 const response=await fetch(path,{method:'POST',headers:{'Content-Type':mime,'X-Labspace-Token':token},body:raw,signal:AbortSignal.timeout(5000)});
 const result=await body(response,false);if(!response.ok)throw Error(result.error||'Request refused');return result;
}
async function fileBytes(id,limit){const file=$(id).files[0];if(!file||file.size<=0||file.size>limit)throw Error(`Choose ${id} within its byte limit`);const bytes=new Uint8Array(await file.arrayBuffer());if(bytes.byteLength!==file.size)throw Error('File changed while reading');return bytes;}
function base64(bytes){let value='';for(let i=0;i<bytes.length;i+=4096)value+=String.fromCharCode(...bytes.subarray(i,i+4096));return btoa(value);}
$('submitPacket').onclick=async()=>{
 try{
  $('submitPacket').disabled=true;
  const packet=await fileBytes('packetFile',2*1024*1024),receipt=await fileBytes('receiptFile',4096),uncertainty=await fileBytes('uncertaintyFile',2*1024*1024);
  const session=$('packetSession').value.trim(),owner=$('packetOwner').value.trim();if(!session||!owner)throw Error('Supply expected acquisition and owner IDs');
  const uncertainties=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(uncertainty));
  const raw=JSON.stringify({format:'labspace-receipted-packet-v1',session,owner,packet_base64:base64(packet),receipt_base64:base64(receipt),uncertainties});
  if(new TextEncoder().encode(raw).byteLength>6*1024*1024)throw Error('Packet envelope exceeds 6 MiB');
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',packet)),x=>x.toString(16).padStart(2,'0')).join('');
  const ack=await send('/packets',raw,'application/json'),selected=Object.keys(uncertainties).length;
  if(ack.accepted!==true||!Number.isInteger(ack.added)||ack.added<0||ack.added>selected||ack.selected!==selected||ack.sha256!==hash)throw Error('Acknowledgement does not match packet');
  $('packetAck').textContent=`${ack.added} newly queued / ${ack.selected} selected measurements · originals and quality audit retained · ${hash}`;
 }catch(e){$('packetAck').textContent=e.message+' · outcome may be unknown; no automatic retry';}
 finally{$('submitPacket').disabled=false;}
};
$('submit').onclick=async()=>{try{const file=$('measurement').files[0];if(!file||file.size>2*1024*1024)throw Error('Choose one observation file up to 2 MiB');$('submit').disabled=true;const ack=await send('/observations',await file.arrayBuffer());$('ack').textContent=(ack.added?'Durably queued':'Already queued')+' · '+ack.sha256;}catch(e){$('ack').textContent=e.message+' · no automatic retry';}finally{$('submit').disabled=false;}};
$('resume').onclick=async()=>{try{await send('/resume',new Uint8Array());$('ack').textContent='Resume requested; reconstructing from measurements';}catch(e){$('ack').textContent=e.message;}};
async function submitRevision(){
 if(!pendingRevision||revisionBusy)return;
 revisionActivity(true);
 try{const ack=await send('/configuration',pendingRevision.raw,'application/json');if(ack.accepted!==true||ack.operation_id!==pendingRevision.id)throw Error('Revision acknowledgement differs');state.expectConfiguration(ack);spatial.clear();render();$('revisionAck').textContent=`Revision ${ack.revision} durably accepted; originals and old claims retained.`;if(pendingRevision.source==='capture-setup')$('captureSceneStatus').textContent=$('revisionAck').textContent;pendingRevision=null;}
 catch(e){$('revisionAck').textContent=e.message+' · acknowledgement unresolved; retain files and explicitly retry the exact request or clear this retry. No automatic retry.';if(pendingRevision?.source==='capture-setup')$('captureSceneStatus').textContent=$('revisionAck').textContent;}
 finally{revisionActivity(false);}
}
function revisionActivity(busy){revisionBusy=busy;$('applyRevision').disabled=busy||!!pendingRevision;$('retryRevision').disabled=busy||!pendingRevision;$('clearRevision').disabled=busy;for(const id of ['sceneFile','geometryFile','definitionFile'])$(id).disabled=busy||!!pendingRevision;renderCapture();}
$('applyRevision').onclick=async()=>{
 if(revisionBusy||pendingRevision||setupBusy)return;revisionActivity(true);
 try{if(!state.current(performance.now()))throw Error('A current application state is required');
 const read=async(id,required)=>{const f=$(id).files[0];if(!f){if(required)throw Error('Choose an explicit scene file');return null;}if(f.size>2*1024*1024)throw Error('Configuration file exceeds 2 MiB');return JSON.parse(await f.text());};
 const basis=JSON.stringify(state.value.configuration);
 const scene=await read('sceneFile',true),geometry=await read('geometryFile',false),definition=await read('definitionFile',false),id=crypto.randomUUID();
 if(!state.current(performance.now())||JSON.stringify(state.value.configuration)!==basis)throw Error('Application state changed or aged while reading files');
 if(capture.busy||capture.pending||captureLoadBusy)throw Error('Resolve pending capture before revising the model');
 capture.stop('Model application requested; start capture explicitly afterwards');clearAim();captureSetup.clear();
 pendingRevision={id,raw:JSON.stringify({operation_id:id,expected_scene_sha256:state.value.configuration.scene_sha256,scene,geometry,...(definition===null?{}:{definition,expected_definition_sha256:state.value.configuration.definition_sha256??state.value.binding.definition_sha256})})};
 }catch(e){$('revisionAck').textContent=e.message;}
 finally{revisionActivity(false);}
 if(pendingRevision)await submitRevision();
};
$('retryRevision').onclick=()=>submitRevision();
$('clearRevision').onclick=()=>{if(revisionBusy)return;pendingRevision=null;revisionActivity(false);$('revisionAck').textContent='Retry cleared locally; any accepted revision remains. Check current scene revision before submitting another.';};
function setupDescriptor(){return $('captureSceneKnown').checked?capture.setupDescriptors($('captureSceneAll').checked,$('captureSceneAxis').checked):$('captureSceneAll').checked?capture.descriptors():capture.descriptor();}
function setupAvailable(){return state.current(performance.now())&&!captureLoadBusy&&!capture.active&&!capture.axisArmed&&!capture.busy&&!capture.pending&&!revisionBusy&&!pendingRevision;}
function renderCaptureSetup(){
 const valid=captureSetup.preview&&captureSetup.matches(setupDescriptor(),state.value?.configuration,ref);
 if(captureSetup.preview&&!valid){captureSetup.clear();$('captureSceneReview').textContent='';$('captureSceneStatus').textContent='Reference or model changed; prepare again.';}
 $('prepareCaptureScene').disabled=setupBusy||!setupAvailable()||!setupDescriptor();
 $('applyCaptureScene').disabled=setupBusy||!setupAvailable()||!valid;
 $('exportCaptureScene').disabled=!valid;
 for(const id of ['captureSceneAll','captureSceneKnown','captureSceneAxis'])$(id).disabled=setupBusy||!setupAvailable();
 $('captureSceneAxis').disabled||=!$('captureSceneKnown').checked;
 $('captureSceneFile').disabled=setupBusy||revisionBusy||!!pendingRevision;
}
$('captureSceneFile').onchange=()=>{if(setupBusy||revisionBusy||pendingRevision)return;captureSetup.clear();$('captureSceneReview').textContent='';$('captureSceneStatus').textContent='Declaration changed; prepare again.';renderCaptureSetup();};
for(const id of ['captureSceneAll','captureSceneKnown','captureSceneAxis'])$(id).onchange=()=>{captureSetup.clear();$('captureSceneReview').textContent='';$('captureSceneStatus').textContent='Setup scope changed; load its complete declaration and prepare again.';clearAim();renderCaptureSetup();};
$('prepareCaptureScene').onclick=async()=>{
 if(setupBusy||!setupAvailable())return;
 setupBusy=true;captureSetup.clear();$('captureSceneReview').textContent='';renderCapture();
 try{
  const descriptor=setupDescriptor(),configuration=state.value.configuration,reference=ref;
  const bytes=await fileBytes('captureSceneFile',2*1024*1024);
  if(!setupAvailable()||reference!==ref||JSON.stringify(descriptor)!==JSON.stringify(setupDescriptor())||JSON.stringify(configuration)!==JSON.stringify(state.value.configuration))throw Error('Reference or model changed while loading; prepare again');
  const raw=captureSetup.begin(descriptor,configuration,reference,JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)),crypto.randomUUID(),$('captureSceneKnown').checked?(configuration.definition_sha256??state.value.binding.definition_sha256):null,$('captureSceneKnown').checked?state.value.registered_references:null),began=performance.now();
  const value=await send('/capture-scene',raw,'application/json');
  if(!setupAvailable())throw Error('Application or capture changed while preparing');
  captureSetup.accept(value,setupDescriptor(),state.value.configuration,ref,performance.now()-began);
  $('captureSceneReview').textContent=JSON.stringify(value.review,null,2);
  $('captureSceneStatus').textContent='Prepared only. Review the explicit declarations, then apply or export the complete revision. Validation is repeated on application.';
 }catch(e){captureSetup.clear();$('captureSceneStatus').textContent=e.message;}
 finally{setupBusy=false;renderCapture();}
};
$('applyCaptureScene').onclick=async()=>{
 if(setupBusy||!setupAvailable())return;
 try{pendingRevision={...captureSetup.request(setupDescriptor(),state.value.configuration,ref),source:'capture-setup'};captureSetup.clear();capture.stop('Model application requested; start capture explicitly afterwards');clearAim();await submitRevision();}
 catch(e){$('captureSceneStatus').textContent=e.message;}
 renderCaptureSetup();
};
$('exportCaptureScene').onclick=()=>{
 try{const request=captureSetup.request(setupDescriptor(),state.value?.configuration,ref),url=URL.createObjectURL(new Blob([request.raw],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='labspace-prepared-scene-revision.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){$('captureSceneStatus').textContent=e.message;}
};
function blank(){if(gl&&xr?.renderState.baseLayer){gl.bindFramebuffer(gl.FRAMEBUFFER,xr.renderState.baseLayer.framebuffer);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);}}
function clearAim(){pointer.reset();aim=null;pointAim=null;lastFrame=null;draw?.clearAim();}
function ended(session){if(xr!==session)return;capture.close();xr=null;ref=null;draw=null;gl=null;clearAim();$('enter').disabled=false;$('exit').disabled=true;$('xrStatus').textContent='XR view closed; scene application continues.';}
async function exitXR(){attempt++;const session=xr;if(session){try{await session.end();}catch(error){$('xrStatus').textContent='Exit failed: '+error.message;}}else $('xrStatus').textContent='XR entry cancelled; scene application continues.';}
function captureEditable(){return state.current(performance.now())&&!capture.active&&!capture.axisArmed&&!capture.busy&&!capture.pending&&!captureLoadBusy&&!setupBusy&&!revisionBusy&&!pendingRevision;}
function captureProfileChanged(){captureSetup.clear();$('captureSceneReview').textContent='';$('captureSceneStatus').textContent='Capture profile changed; prepare again if its reference or placement needs a model declaration.';clearAim();renderCapture();}
function chooseCaptureProfile(id){try{if(!captureEditable())throw Error('Stop capture and resolve pending actions before selecting a placement');capture.selectProfile(id);captureProfileChanged();}catch(e){capture.notice=e.message;renderCapture();}}
function nextCaptureProfile(){const profiles=capture.choices(),i=profiles.findIndex(p=>p.id===capture.profileId);if(profiles.length>1)chooseCaptureProfile(profiles[(i+1)%profiles.length].id);}
function registeredCapture(){const table=state.value?.registered_references,context=capture.recordedContext();return table==null||!!context&&table.some(row=>row.frame===context.native_frame&&Object.keys(context).every(k=>row[k]===context[k]));}
function registeredAxis(){const c=capture.axisContext();return !!c&&state.value?.registered_references?.some(r=>r.frame===c.native_frame&&Object.keys(c).every(k=>r[k]===c[k]));}
function recordAxis(){if(!captureEditable()||state.value.state==='refused'||!registeredAxis())throw Error('Stopped capture and exact registered current context required');capture.requestAxis();captureSetup.clear();clearAim();}
function startCapture(){if(!registeredCapture())throw Error('Register this exact recorded context and numerical frame before starting capture');if(captureLoadBusy||setupBusy||revisionBusy||pendingRevision)throw Error('Resolve pending profile/model actions before capture');const now=performance.now();if(!state.current(now)||state.value.state==='refused')throw Error('Current available application state required');capture.start(now);}
function navigate(action){if(action==='axis'){try{recordAxis();}catch(e){capture.stop(e.message);}return;}if(action==='captureProfile'){nextCaptureProfile();return;}if(action==='overlay'){overlayChoice=!overlayChoice;targetOffset=0;spatial.clear();clearAim();void refreshSpatial();return;}if(action==='targetPoints'){targetOffset=spatial.value?.overlay?.next_offset??0;spatial.clear();clearAim();void refreshSpatial();return;}if(action==='comparison'){const keys=['',...(state.value?.spatial?.contexts.map(c=>c.key)??[])];targetChoice=keys[(keys.indexOf(targetChoice)+1)%keys.length];targetOffset=0;spatial.clear();clearAim();virtualOffset=null;void refreshSpatial();return;}if(action==='points'){pointOffset=spatial.value?.next_offset??0;spatial.clear();clearAim();void refreshSpatial();return;}if(action==='clear'){spatial.selected=null;clearAim();renderSpatial();return;}if(action==='capture'){try{if(capture.active)capture.stop();else startCapture();}catch(e){capture.stop(e.message);}return;}if(action==='exit')void exitXR();else if(action==='condition'){const p=state.posterior(performance.now()),keys=['',...Object.keys(p?.probabilities??{})];conditionChoice=keys[(keys.indexOf(conditionChoice)+1)%keys.length];spatial.clear();void refreshSpatial();}else if(action==='frame'){const keys=state.value?.spatial?.contexts.map(c=>c.key)??[];if(keys.length){contextChoice=keys[(keys.indexOf(contextChoice)+1)%keys.length];pointOffset=0;spatial.clear();if(!targetChoice)virtualOffset=null;void refreshSpatial();}}}
function frame(_t,f){
  if(f.session!==xr)return;
  try{
    if(xr.visibilityState!=='visible'||document.hidden){capture.stop('Capture stopped while hidden');clearAim();blank();return;}
    const head=pose(f.getViewerPose(ref));
    if(!head){capture.stop('Capture stopped: viewer pose unavailable');clearAim();blank();return;}
    const now=performance.now();if((capture.active||capture.axisArmed)&&(!state.current(now)||state.value.state==='refused'))capture.stop('Capture stopped: application state unavailable');lastFrame=now;
    const panel=state.panel(now),v=spatial.current(state,now),activeControls=[...controls];
    if((state.value?.spatial?.contexts.length??0)>1)activeControls.splice(2,0,'comparison');
    if(v?.projection&&v.projection.target.key!==v.context.key)activeControls.splice(activeControls.length-1,0,'overlay');
    if(v?.overlay?.total>256)activeControls.splice(activeControls.length-1,0,'targetPoints');
    if(v?.total>256)activeControls.splice(2,0,'points');if(spatial.selected)activeControls.splice(activeControls.length-1,0,'clear');if(capture.profile)activeControls.push('capture');if(capture.axisProfile&&captureEditable()&&registeredAxis())activeControls.push('axis');if(capture.choices().length>1&&captureEditable())activeControls.push('captureProfile');
    const live=$('currentReference').checked;let scene={geometry:[],markers:[]},offset=null;pointAim=null;
    if(v&&(!live||capture.matches(displayContext(v),ref))){
      if(!live&&(!virtualOffset||virtualContext!==displayContext(v).key)){const b=bounds(v),front=transformPoint(head,[0,-.1,-Math.max(1.5,b.radius*2.5)]);virtualOffset=front.map((x,i)=>x-b.center[i]);virtualContext=displayContext(v).key;}
      offset=live?[0,0,0]:virtualOffset;
    }
    const basis=JSON.stringify([activeControls,capture.active,capture.axisArmed,capture.axisContext(),capture.profileId,capture.descriptor(),state.value?.configuration,v?.basis_sha256,v?.context.key,v?.projection?.target.key,v?.condition,v?.offset,v?.overlay?.offset,offset]);
    const hand=pointer.update({frame:f,reference:ref,now,head,draw,controls:activeControls,basis,value:offset?v:null,offset,capturing:capture.active||capture.axisArmed});
    if(hand){aim={control:hand.control,ready:hand.ready};pointAim=hand.point;
      if(hand.action==='stop')capture.stop('Capture stopped by Bird click');
      else if(hand.action?.startsWith('control:')){navigate(hand.action.slice(8));return;}
      else if(hand.action?.startsWith('point:')){selectOriginal(hand.action.slice(6));}
    }else{aim=draw.aim(head,now,activeControls);if(offset){const origin=head.position_m.map((x,i)=>x-offset[i]),front=transformPoint(head,[0,0,-1]),direction=front.map((x,i)=>x-head.position_m[i]);pointAim=pickRay(v,origin,direction);}}
    // Stop intent is resolved before this frame can submit another left-hand sample.
    try{capture.sample(f,ref,_t,now);}catch(e){capture.stop('Capture stopped: '+e.message);}
    if(offset)scene=translated(geometry(v,spatial.selected??pointAim),offset);
    scene.geometry.push(...hand?.geometry??[]);
    const selected=offset&&displayedOriginals(v).find(p=>p.row.id===spatial.selected),chosen=selected?.row,posterior=state.posterior(now);
    const alternatives=chosen?Object.entries(posterior?.interpretation.marginals[chosen.entity]?.[chosen.slot]??{}).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).slice(0,3).map(([id,p])=>`${id}: ${(p*100).toFixed(1)}%`).join(' · '):'';
    const labels={axis:'Record reference axis',captureProfile:'Next capture placement',overlay:overlayChoice?'Hide target':'Show target',targetPoints:'Target points',comparison:'Compare reference',condition:'Interpretation',frame:'Frame',exit:'Exit',points:'Next points',clear:'Clear point',capture:capture.active?'Stop capture':'Start capture'};
    draw(f,ref,'',[],{...panel,...scene,controls:activeControls,buttonLabels:activeControls.map(k=>labels[k]),control:aim.control,armed:aim.ready,warnings:[...(capture.profile?[`Capture: ${capture.choices().find(p=>p.id===capture.profileId)?.label??capture.profile.group} · ${capture.profile.group} / ${capture.profile.frame}${capture.active?' · collecting':' · stopped'}`]:[]),live?(capture.matches(displayContext(v),ref)?'Current XR reference · conditional model, not calibrated physical confidence':'No matching current XR reference; geometry withheld'):'Virtual scene · life size · not registered to the physical lab',v?`${v.context.frame} / ${v.context.reference.slice(0,12)} / ${v.context.generation} · ${v.condition}${v.projection?' → '+v.projection.target.frame+'/'+v.projection.target.reference.slice(0,12)+'/'+v.projection.target.generation+' · conditional '+v.projection.source_basis+'/'+v.projection.target_basis+' comparison':''}`:'Spatial evidence unavailable'],feedback:{...panel.feedback,...(chosen?{notice:'Selected original · read-only inspection'+(v.overlay?(selected.projected?' · projected source':' · target reference'):''),title:chosen.entity+' / '+chosen.slot,progressRow:chosen.feature??'No correspondence under this condition',instruction:`Native ${chosen.clock} @ ${chosen.time_ns} ns`,detail:alternatives||'No model alternatives for this original'}:{}),controls:capture.active?'Any Bird click stops capture · a submitted sample may still complete':'Bird: reach, open then curl index · right controller: look and trigger',...(!chosen?{detail:capture.active?capture.notice:(v?`${v.points.length}/${v.total} source · ${v.directions?.length??0} original directions / ${v.directions?.filter(d=>d.model_direction?.state==='observable').length??0} joint directions${v.overlay?' + '+v.overlay.points.length+'/'+v.overlay.total+' target originals':''} · ${v.projection?'orange model-projected':'cyan original'} / gold model`:panel.feedback.detail)}:{})}});
  }finally{if(f.session===xr)xr.requestAnimationFrame(frame);}
}
async function enterXR(){
  if(xr)return;const token=++attempt;let session;
  $('enter').disabled=true;$('exit').disabled=false;$('xrStatus').textContent='Opening the selected XR mode…';
  try{
    if(!navigator.xr)throw Error('WebXR is unavailable in this browser');
    session=await navigator.xr.requestSession($('xrMode').value,{requiredFeatures:['local-floor'],optionalFeatures:['hand-tracking']});
    if(token!==attempt){await session.end();return;}
    xr=session;virtualOffset=null;session.addEventListener('end',()=>ended(session));
    ref=await session.requestReferenceSpace('local-floor');
    if(token!==attempt||xr!==session){await session.end();return;}
    capture.open(session,ref,'local-floor');
    ref.addEventListener('reset',()=>{capture.reset();clearAim();virtualOffset=null;draw?.reset();$('xrStatus').textContent='Display reference reset; panel re-anchored. Scene evidence unchanged.';});
    gl=$('canvas').getContext('webgl',{xrCompatible:true,alpha:true});if(!gl)throw Error('WebGL unavailable');await gl.makeXRCompatible();
    if(token!==attempt||xr!==session){await session.end();return;}
    session.updateRenderState({baseLayer:new XRWebGLLayer(session,gl)});draw=renderer(gl);
    session.addEventListener('visibilitychange',()=>{capture.stop('Visibility changed; start capture explicitly');clearAim();blank();$('xrStatus').textContent=session.visibilityState==='visible'?'XR view visible · no physical reference continuity inferred':'XR view paused while not visible';});
    session.addEventListener('inputsourceschange',()=>{capture.stop('Input source changed; start capture explicitly');clearAim();});
    session.addEventListener('select',event=>{
      const right=Array.from(session.inputSources).filter(s=>s.handedness==='right');
      if(xr!==session||session.visibilityState!=='visible'||right.length!==1||right[0].hand||event.inputSource!==right[0]||lastFrame===null||performance.now()-lastFrame>250||(!aim?.ready&&!pointAim))return;
      if(aim?.ready)navigate(aim.control);else{selectOriginal(pointAim);}
    });
    $('xrStatus').textContent='Bird: reach and click an original point · gaze/right trigger also available · virtual inspection';session.requestAnimationFrame(frame);
  }catch(error){if(session){try{await session.end();}catch{}}if(xr===session)ended(session);$('xrStatus').textContent=error.message;}
  finally{if(!xr){$('enter').disabled=false;$('exit').disabled=true;}}
}
$('axisLoad').onclick=async()=>{
 if(!captureEditable())return;captureLoadBusy=true;const binding=JSON.stringify(state.value.binding);renderCapture();
 try{const raw=await fileBytes('axisProfile',2*1024*1024);if(!state.current(performance.now())||binding!==JSON.stringify(state.value.binding)||setupBusy||revisionBusy||pendingRevision)throw Error('Application changed while loading axis profile');capture.configureAxis(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw)),state.value.binding);captureProfileChanged();}
 catch(e){capture.notice=e.message;}finally{captureLoadBusy=false;renderCapture();}
};
$('axisRecord').onclick=()=>{try{recordAxis();}catch(e){capture.stop(e.message);}};
$('captureLoad').onclick=async()=>{
 if(!captureEditable())return;captureLoadBusy=true;const binding=JSON.stringify(state.value.binding);renderCapture();
 try{const raw=await fileBytes('captureProfile',2*1024*1024);if(!state.current(performance.now())||binding!==JSON.stringify(state.value.binding)||setupBusy||revisionBusy||pendingRevision)throw Error('Application or pending action changed while loading profiles');const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));if(value?.format==='labspace-capture-profiles-v1')capture.loadProfiles(value,state.value.binding);else capture.configure(value,state.value.binding);captureProfileChanged();}
 catch(e){capture.notice=e.message;}
 finally{captureLoadBusy=false;renderCapture();}
};
$('captureChoice').onchange=()=>chooseCaptureProfile($('captureChoice').value);
$('captureNext').onclick=nextCaptureProfile;
$('captureImport').onclick=async()=>{try{const bytes=await fileBytes('capturePendingFile',2*1024*1024);capture.loadPending(new TextDecoder('utf-8',{fatal:true}).decode(bytes));}catch(e){capture.stop(e.message);}};
$('captureStart').onclick=()=>{try{startCapture();}catch(e){capture.stop(e.message);}};
$('captureClear').onclick=()=>capture.clear();$('captureStop').onclick=()=>capture.stop();$('captureRetry').onclick=()=>capture.retry();
$('captureExport').onclick=()=>{if(!capture.pending)return;const url=URL.createObjectURL(new Blob([capture.pending.raw],{type:'application/json'})),link=document.createElement('a');link.href=url;link.download='labspace-pending-xr-sample.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('currentReference').onchange=()=>{virtualOffset=null;clearAim();};
document.addEventListener?.('visibilitychange',()=>{if(document.hidden){capture.stop('Page hidden; start capture explicitly');clearAim();blank();}});
$('enter').onclick=enterXR;$('exit').onclick=exitXR;
renderCapture();render();void poll();setInterval(render,250);
