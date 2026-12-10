import {BeliefView,STATES} from './model.mjs';
import {InputsView} from './inputs.mjs';
import {renderer} from './shared/view.mjs';
import {pose} from './shared/point.mjs';
const $=id=>document.getElementById(id),state=new BeliefView(),inputs=new InputsView();
const MAX_RESPONSE=2*1024*1024,controls=['previous','next','inputs','exit'];
let xr=null,ref=null,gl=null,draw=null,attempt=0,lastFrame=null,aim=null,renderKey='',inputKey='',delay=1000,inputDelay=1000;
function element(tag,text,className){const el=document.createElement(tag);el.textContent=text;if(className)el.className=className;return el;}
function render(){
  const now=performance.now(),available=state.status(now)==='available';
  const key=JSON.stringify([state.snapshot?.journal_sha256,state.selected,available,state.reasonAt(now)]);
  if(key!==renderKey){
    renderKey=key;
    $('connection').textContent=available?'Connected to journal':'Observer unavailable · last readable state';
    $('connection').className=available?'connection available':'connection unavailable';
    $('reason').textContent=state.reasonAt(now);
    $('source').textContent=state.source;
    $('revision').textContent=state.snapshot?state.snapshot.journal_events+' journal events · '+state.snapshot.journal_sha256.slice(0,12):'No journal snapshot yet';
    $('context').textContent=state.snapshot?.context?JSON.stringify(state.snapshot.context,null,2):'No recorded reference';
    const entities=Object.entries(state.snapshot?.entities??{});
    $('counts').replaceChildren(...STATES.map(s=>element('span',entities.filter(([,e])=>e.status===s).length+' '+s,'count '+s)));
    $('entities').replaceChildren(...entities.map(([id,e])=>{
      const card=element('button','','entity '+e.status+(id===state.selected?' selected':''));card.type='button';card.setAttribute('aria-pressed',String(id===state.selected));card.onclick=()=>{state.choose(id);render();};
      card.appendChild(element('span',id,'entity-name'));
      card.appendChild(element('span',(available?'':'Retained · ')+e.status,'badge'));
      card.appendChild(element('span',e.waiting_for.length?'Waiting for '+e.waiting_for.join(', '):e.reason,'entity-reason'));
      return card;
    }));
    const e=state.entity();
    $('entityTitle').textContent=state.selected??'No entity selected';
    $('belief').textContent=e?(available?'Recorded':'Retained')+' state: '+e.status+(e.status==='confirmed'?' (declared gates only)':''):'Waiting for the journal declaration';
    $('option').textContent=e?.option?(e.status==='confirmed'&&available?'Recorded option':'Historical option')+': '+e.option:'No selected option recorded';
    $('waiting').textContent=e?(e.waiting_for.join(', ')||'No unresolved gate recorded'):'No observation or absence has been inferred';
    $('gates').textContent=e?JSON.stringify(e.declared,null,2):'—';
    $('evidence').textContent=e?JSON.stringify(e.evidence,null,2):'—';
    $('proposals').textContent=e?JSON.stringify(e.proposals,null,2):'—';
    $('evidenceNote').textContent=e?'Showing '+e.evidence.length+' of '+e.event_count+' event references; at most 16 source IDs per event. Counts do not establish independent evidence.':'Original evidence stays in the journal.';
    $('proposalNote').textContent=e?'Showing '+e.proposals.length+' of '+e.proposal_count+' decision proposals. These are historical proposals; this viewer executes none.':'No proposal execution.';
  }
  $('age').textContent=state.received===null?'No observer reply':'Observer checked '+Math.max(0,Math.floor((now-state.received)/1000))+'s ago · observation recency unknown';
  const inputStatus=inputs.status(now),v=inputs.value,s=v?.snapshot;
  const nextInputKey=JSON.stringify([v,inputStatus,inputs.reason(now),inputs.panelOpen]);
  if(nextInputKey!==inputKey){
    inputKey=nextInputKey;
    $('inputConnection').textContent='Nestbox inputs · '+inputStatus;
    $('inputConnection').className='connection '+(inputStatus==='available'?'available':'unavailable');
    $('inputReason').textContent=inputs.reason(now);
    $('inputBinding').textContent=v?.scope?'Domain: '+v.scope+' · reader: '+v.reader_origin:v?.configured?'Waiting for authorized reader binding':'No Nestbox setup selected';
    $('inputCounts').textContent=s?(inputStatus==='available'?'Read':'Retained')+': '+s.observations+' observations · '+s.claims+' proposals · '+s.reference_context_count+' reference contexts':'No readable input summary';
    $('inputSelection').textContent=s?.selection?'Retained selection revision '+s.selection.revision+' by '+s.selection.origin+' · '+s.selection.selected_count+' selected · '+s.selection.missing_claim_count+' missing proposals':'No retained selection read';
    $('inputDetails').textContent=s?JSON.stringify(s,null,2):'No retained input details';
    $('estimateState').textContent=inputs.estimateLine(now);
    const calculation=inputs.estimate(now);
    $('estimateDetails').textContent=calculation?JSON.stringify({definition_sha256:v.estimate.definition_sha256,...calculation},null,2):'No current calculation details';
    $('inputs').textContent=inputs.panelOpen?'Show beliefs in XR':'Show inputs in XR';
  }
  const calculation=inputs.estimate(now);
  $('estimateAge').textContent=calculation?'Calculated '+Math.floor(calculation.computed_age_seconds+inputs.transit+Math.max(0,(now-inputs.received)/1000))+'s ago · current basis requires age-limited authorized reads':'No current calculation';
}
async function responseBody(response){
  if(!response.ok)throw Error('Observer HTTP '+response.status);
  const declared=Number(response.headers.get('Content-Length'));
  if(declared>MAX_RESPONSE)throw Error('Observer reply exceeds byte budget');
  const reader=response.body.getReader(),chunks=[];let bytes=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;bytes+=value.byteLength;if(bytes>MAX_RESPONSE){await reader.cancel();throw Error('Observer reply exceeds byte budget');}chunks.push(value);}}
  finally{reader.releaseLock();}
  const all=new Uint8Array(bytes);let offset=0;for(const c of chunks){all.set(c,offset);offset+=c.length;}
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(all));
}
async function poll(){
  try{const value=await responseBody(await fetch('/state',{cache:'no-store',signal:AbortSignal.timeout(3000)}));state.accept(value,performance.now());delay=value.delivery==='available'?1000:Math.min(delay*2,10000);}
  catch(error){state.fail(error.message);delay=Math.min(delay*2,10000);}
  render();setTimeout(poll,delay);
}
async function pollInputs(){
  let responded=false;const began=performance.now();
  try{
    const response=await fetch('/inputs',{cache:'no-store',signal:AbortSignal.timeout(3000)});responded=response.ok;
    const value=await responseBody(response);
    const received=performance.now();inputs.accept(value,received,Math.max(0,received-began));
    inputDelay=!value.configured?10000:value.delivery==='available'?1000:Math.min(30000,Math.max(inputDelay*2,value.retry_after_seconds*1000,1000));
  }catch(error){inputs.fail(error.message,responded);inputDelay=Math.min(inputDelay*2,30000);}
  render();setTimeout(pollInputs,inputDelay);
}
function blank(){if(gl&&xr?.renderState.baseLayer){gl.bindFramebuffer(gl.FRAMEBUFFER,xr.renderState.baseLayer.framebuffer);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);}}
function clearAim(){aim=null;lastFrame=null;draw?.clearAim();}
function ended(session){if(xr!==session)return;xr=null;ref=null;draw=null;gl=null;clearAim();$('enter').disabled=false;$('exit').disabled=true;$('xrStatus').textContent='XR view closed; journal observation continues.';}
async function exitXR(){attempt++;const session=xr;if(session){try{await session.end();}catch(error){$('xrStatus').textContent='Exit failed: '+error.message;}}else $('xrStatus').textContent='XR entry cancelled; journal observation continues.';}
function navigate(action){if(action==='exit')void exitXR();else if(action==='inputs'){inputs.panelOpen=!inputs.panelOpen;clearAim();render();}else if(action==='previous'||action==='next'){state.step(action==='next'?1:-1);clearAim();render();}}
function frame(_t,f){
  if(f.session!==xr)return;
  try{
    if(xr.visibilityState!=='visible'){clearAim();blank();return;}
    const head=pose(f.getViewerPose(ref));
    if(!head){clearAim();blank();return;}
    const now=performance.now();lastFrame=now;aim=draw.aim(head,now,controls);
    const panel=inputs.panelOpen?inputs.panel(now):state.panel(now);
    if(!inputs.panelOpen){panel.controls=controls;panel.buttonLabels=['Previous','Next','Inputs','Exit view'];panel.warnings.push('Nestbox inputs: '+inputs.status(now)+' · consistency UNKNOWN');}
    draw(f,ref,'',[],{...panel,control:aim.control,armed:aim.ready});
  }finally{if(f.session===xr)xr.requestAnimationFrame(frame);}
}
async function enterXR(){
  if(xr)return;const token=++attempt;let session;
  $('enter').disabled=true;$('exit').disabled=false;$('xrStatus').textContent='Opening the selected XR mode…';
  try{
    if(!navigator.xr)throw Error('WebXR is unavailable in this browser');
    session=await navigator.xr.requestSession($('xrMode').value,{requiredFeatures:['local-floor']});
    if(token!==attempt){await session.end();return;}
    xr=session;session.addEventListener('end',()=>ended(session));
    ref=await session.requestReferenceSpace('local-floor');
    if(token!==attempt||xr!==session){await session.end();return;}
    ref.addEventListener('reset',()=>{clearAim();draw?.reset();$('xrStatus').textContent='Display reference reset; panel re-anchored. Recorded beliefs unchanged.';});
    gl=$('canvas').getContext('webgl',{xrCompatible:true,alpha:true});if(!gl)throw Error('WebGL unavailable');await gl.makeXRCompatible();
    if(token!==attempt||xr!==session){await session.end();return;}
    session.updateRenderState({baseLayer:new XRWebGLLayer(session,gl)});draw=renderer(gl);
    session.addEventListener('visibilitychange',()=>{clearAim();blank();$('xrStatus').textContent=session.visibilityState==='visible'?'XR view visible · no physical reference continuity inferred':'XR view paused while not visible';});
    session.addEventListener('inputsourceschange',clearAim);
    session.addEventListener('select',event=>{
      const right=Array.from(session.inputSources).filter(s=>s.handedness==='right'&&!s.hand);
      if(xr!==session||session.visibilityState!=='visible'||right.length!==1||event.inputSource!==right[0]||lastFrame===null||performance.now()-lastFrame>250||!aim?.ready)return;
      navigate(aim.control);
    });
    $('xrStatus').textContent='Read-only world panel · gaze at a button, then right controller trigger';session.requestAnimationFrame(frame);
  }catch(error){if(session){try{await session.end();}catch{}}if(xr===session)ended(session);$('xrStatus').textContent=error.message;}
  finally{if(!xr){$('enter').disabled=false;$('exit').disabled=true;}}
}
$('previous').onclick=()=>navigate('previous');$('next').onclick=()=>navigate('next');$('enter').onclick=enterXR;$('exit').onclick=exitXR;
$('inputs').onclick=()=>navigate('inputs');
render();void pollInputs();void poll();setInterval(render,250);
