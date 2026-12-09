import {BeliefView,STATES} from './model.mjs';
import {renderer} from './shared/view.mjs';
import {pose} from './shared/point.mjs';
const $=id=>document.getElementById(id),state=new BeliefView();
const MAX_RESPONSE=2*1024*1024,controls=['previous','next','exit'];
let xr=null,ref=null,gl=null,draw=null,attempt=0,lastFrame=null,aim=null,renderKey='',delay=1000;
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
function blank(){if(gl&&xr?.renderState.baseLayer){gl.bindFramebuffer(gl.FRAMEBUFFER,xr.renderState.baseLayer.framebuffer);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);}}
function clearAim(){aim=null;lastFrame=null;draw?.clearAim();}
function ended(session){if(xr!==session)return;xr=null;ref=null;draw=null;gl=null;clearAim();$('enter').disabled=false;$('exit').disabled=true;$('xrStatus').textContent='XR view closed; journal observation continues.';}
async function exitXR(){attempt++;const session=xr;if(session){try{await session.end();}catch(error){$('xrStatus').textContent='Exit failed: '+error.message;}}else $('xrStatus').textContent='XR entry cancelled; journal observation continues.';}
function navigate(action){if(action==='exit')void exitXR();else if(action==='previous'||action==='next'){state.step(action==='next'?1:-1);clearAim();render();}}
function frame(_t,f){
  if(f.session!==xr)return;
  try{
    if(xr.visibilityState!=='visible'){clearAim();blank();return;}
    const head=pose(f.getViewerPose(ref));
    if(!head){clearAim();blank();return;}
    const now=performance.now();lastFrame=now;aim=draw.aim(head,now,controls);
    draw(f,ref,'',[],{...state.panel(now),control:aim.control,armed:aim.ready});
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
render();void poll();setInterval(render,250);
