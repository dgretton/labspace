import {SceneView} from './state.mjs';
import {renderer} from './shared/view.mjs';
import {pose} from './shared/point.mjs';
const $=id=>document.getElementById(id),state=new SceneView(),controls=['exit'];
let xr=null,ref=null,gl=null,draw=null,attempt=0,lastFrame=null,aim=null,delay=1000;
function render(){
 const now=performance.now(),v=state.value,p=state.posterior(now);
 $('connection').textContent=state.current(now)?v.state+' · '+v.reason:state.error||'Waiting for a current reply';
 $('binding').textContent=v?`${v.binding.scope} · ${v.binding.origin} · scene ${v.binding.scene_sha256.slice(0,12)}`:'';
 $('best').textContent=p?`Working interpretation: ${p.best??'model mismatch'}`:'No current interpretation';
 $('evidence').textContent=p?`${p.used_count} used point records · ${p.waiting_count} waiting · ${p.evidence_scope}`:'';
 $('conditions').replaceChildren(...Object.entries(p?.probabilities??{}).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).map(([id,x])=>{const el=document.createElement('div');el.className='condition';const name=document.createElement('span');name.textContent=id;const n=document.createElement('strong');n.textContent=(100*x).toFixed(2)+'%';const bar=document.createElement('div');bar.className='bar';const fill=document.createElement('span');fill.style.width=(100*x)+'%';bar.appendChild(fill);el.append(name,n,bar);return el;}));
 $('bindings').textContent=p?Object.entries(p.interpretation.bindings).map(([entity,slots])=>entity+'\n'+Object.entries(slots).map(([slot,feature])=>'  '+slot+' → '+feature).join('\n')).join('\n\n'):'—';
 $('marginals').textContent=p?JSON.stringify(p.interpretation.marginals,null,2):'—';
 $('waiting').textContent=p?`${p.unsupported_count} unsupported · `+p.waiting.map(x=>x.join(': ')).join('; '):'';
 $('delivery').textContent=v?`${v.observations.delivered}/${v.observations.queued} observations delivered`:'Waiting';
 $('selection').textContent=v?`Last responsibility operation: ${v.selection.state} · ${v.inputs.snapshot?.selection?.selected_count??0} retained selected claims`:'';
 $('calculation').textContent=state.line(now);$('details').textContent=v?JSON.stringify(v,null,2):'No current state';
}
async function body(response,requireOK=true){if(requireOK&&!response.ok)throw Error('HTTP '+response.status);const reader=response.body.getReader(),chunks=[];let n=0;try{for(;;){const r=await reader.read();if(r.done)break;n+=r.value.byteLength;if(n>2*1024*1024){await reader.cancel();throw Error('Response exceeds budget');}chunks.push(r.value);}}finally{reader.releaseLock();}const raw=new Uint8Array(n);let i=0;for(const chunk of chunks){raw.set(chunk,i);i+=chunk.length;}return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));}
async function poll(){const began=performance.now();try{const value=await body(await fetch('/state',{cache:'no-store',signal:AbortSignal.timeout(3000)}));const now=performance.now();state.accept(value,now,now-began);delay=1000;}catch(e){state.fail(e.message);delay=Math.min(30000,2*delay);}render();setTimeout(poll,delay);}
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
function blank(){if(gl&&xr?.renderState.baseLayer){gl.bindFramebuffer(gl.FRAMEBUFFER,xr.renderState.baseLayer.framebuffer);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);}}
function clearAim(){aim=null;lastFrame=null;draw?.clearAim();}
function ended(session){if(xr!==session)return;xr=null;ref=null;draw=null;gl=null;clearAim();$('enter').disabled=false;$('exit').disabled=true;$('xrStatus').textContent='XR view closed; scene application continues.';}
async function exitXR(){attempt++;const session=xr;if(session){try{await session.end();}catch(error){$('xrStatus').textContent='Exit failed: '+error.message;}}else $('xrStatus').textContent='XR entry cancelled; scene application continues.';}
function navigate(action){if(action==='exit')void exitXR();}
function frame(_t,f){
  if(f.session!==xr)return;
  try{
    if(xr.visibilityState!=='visible'){clearAim();blank();return;}
    const head=pose(f.getViewerPose(ref));
    if(!head){clearAim();blank();return;}
    const now=performance.now();lastFrame=now;aim=draw.aim(head,now,controls);
    const panel=state.panel(now);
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
    ref.addEventListener('reset',()=>{clearAim();draw?.reset();$('xrStatus').textContent='Display reference reset; panel re-anchored. Scene evidence unchanged.';});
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
$('enter').onclick=enterXR;$('exit').onclick=exitXR;
render();void poll();setInterval(render,250);
