import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {BeliefView,STATES} from './model.mjs';
import {InputsView} from './inputs.mjs';
const clone=x=>JSON.parse(JSON.stringify(x)),pause=()=>new Promise(r=>setTimeout(r,5));
function reply(){
  return {delivery:'available',reason:'Local journal read; observation recency is not inferred',source:'new-synthetic-test.jsonl',snapshot:{
    format:'labspace-belief-view-v1',journal_sha256:'a'.repeat(64),declaration_id:'b'.repeat(64),journal_events:7,detail_limit:16,context:{session:'source-label',reference:'source-frame',generation:0},
    entities:Object.fromEntries(STATES.map((status,i)=>['entity-'+i,{status,option:status==='confirmed'?'option-a':null,reason:'test interpretation',waiting_for:status==='hypothesised'?['consistency']:[],evidence:[],event_count:i,proposal_count:0,proposals:[],declared:{options:['option-a','option-b'],required_gates:['shape','consistency']}}])),
  }};
}
const state=new BeliefView(),r=reply();state.accept(r,0);r.snapshot.entities['entity-0'].status='confirmed';assert.equal(state.entity().status,'unknown');
assert.equal(state.status(5001),'unavailable');assert.match(state.reasonAt(5001),/stale/);assert.equal(state.snapshot.journal_events,7);
state.choose('entity-2');assert.ok(state.panel(100).warnings.includes('Confirmed = declared gates passed only'));state.fail('offline');assert.match(state.panel(6000).feedback.notice,/UNAVAILABLE/);assert.equal(state.entity().status,'confirmed');
for(const change of [
  v=>v.snapshot.journal_events--,
  v=>v.snapshot.journal_sha256='c'.repeat(64),
  v=>v.snapshot.declaration_id='d'.repeat(64),
  v=>v.snapshot.entities['entity-0'].status='invented',
]){const value=reply();change(value);assert.throws(()=>state.accept(value,7000));assert.equal(state.snapshot.journal_events,7);}
assert.throws(()=>state.accept({delivery:'available',reason:'bad',source:'x',snapshot:null},7000));
state.accept(reply(),7000);assert.equal(state.status(7000),'available');

async function fixture({noXR=false,late=false,initial=reply(),initialInputs={format:'labspace-input-view-v1',configured:false}}={}){
  const html=await fs.readFile(new URL('./index.html',import.meta.url),'utf8');
  const ids=[...html.matchAll(/id="([^"]+)"/g)].map(m=>m[1]);
  const node=()=>({textContent:'',className:'',disabled:false,children:[],setAttribute(k,v){this[k]=v;},appendChild(n){this.children.push(n);},replaceChildren(...c){this.children=c;}});
  const nodes=Object.fromEntries(ids.map(id=>[id,node()]));nodes.xrMode.value='immersive-ar';
  const timers=[],intervals=[],requests=[],painted=[],events={},resets={};let now=0,callback,ended=0,fail=false,body=initial,inputBody=initialInputs,inputFail=false,finish,draws=0;
  const ctx={fillRect(){},fillText(t){painted.push(t);}};
  const gl=new Proxy({drawArrays(){draws++;},getShaderParameter:()=>true,getProgramParameter:()=>true,getAttribLocation:()=>0,makeXRCompatible:async()=>{}},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
  const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),updateRenderState(){},requestAnimationFrame:f=>callback=f,end:async()=>{ended++;events.end?.();}};
  const env=vm.createContext({console,JSON,Error,Date,Float32Array,Uint8Array,TextDecoder,AbortSignal,performance:{now:()=>now},setTimeout:(f,ms)=>{timers.push({f,ms});return timers.length;},setInterval:(f,ms)=>intervals.push({f,ms}),XRWebGLLayer:class{},
    document:{getElementById:id=>nodes[id],createElement:tag=>tag==='canvas'?{getContext:()=>ctx}:node()},
    navigator:{xr:noXR?null:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-ar');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor']);if(late)await new Promise(r=>finish=r);return xr;}}},
    fetch:async(path,options)=>{requests.push({path,options});assert.ok(['/state','/inputs'].includes(path));assert.equal(options.method,undefined);if(path==='/state'?fail:inputFail)throw Error('offline');return new Response(JSON.stringify(path==='/state'?body:inputBody),{headers:{'Content-Type':'application/json'}});}
  });
  const modules=new Map();async function load(url){if(!modules.has(url))modules.set(url,fs.readFile(new URL(url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env,identifier:url})));return modules.get(url);}
  const entry=await load(new URL('./app.mjs',import.meta.url).href);await entry.link((name,ref)=>load(name.startsWith('./shared/')?new URL('../demo/lab-transfer/'+name.slice(9),import.meta.url).href:new URL(name,ref.identifier).href));await entry.evaluate();await pause();
  const identity=Array.from({length:16},(_,i)=>+(i%5===0));
  function frame(t,{q=[0,0,0,1],missing=false}={}){
    now=t;const matrix=[...identity];matrix[13]=1.6;
    const head={transform:{position:{x:0,y:1.6,z:0},orientation:{x:q[0],y:q[1],z:q[2],w:q[3]},matrix},views:[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}]};
    callback(t,{session:xr,getViewerPose:()=>missing?null:head,getJointPose(){throw Error('No hand acquisition allowed');},getPose(){throw Error('No controller observation capture allowed');}});
  }
  return {nodes,xr,events,resets,requests,painted,frame,timers,intervals,setNow:t=>now=t,setFail:v=>fail=v,setReply:v=>body=v,setInputs:v=>inputBody=v,setInputFail:v=>inputFail=v,finish:()=>finish?.(),get ended(){return ended;},get draws(){return draws;}};
}
const f=await fixture();
assert.equal(f.nodes.entities.children.length,6);assert.match(f.nodes.connection.textContent,/Connected/);
f.nodes.next.onclick();assert.equal(f.nodes.entityTitle.textContent,'entity-1');assert.equal(f.nodes.waiting.textContent,'consistency');
await f.nodes.enter.onclick();f.frame(0);assert.ok(f.painted.includes('HYPOTHESISED · 2/6'));assert.equal(f.ended,0);
const right={handedness:'right',profiles:['test-controller'],targetRayMode:'tracked-pointer'};f.xr.inputSources=[right];
const direction=[-.1375,-.35,-1.25],length=Math.hypot(...direction),unit=direction.map(v=>v/length),scale=Math.sqrt(2*(1-unit[2])),q=[unit[1]/scale,-unit[0]/scale,0,scale/2];
for(let t=100;t<=1000;t+=100)f.frame(t,{q});f.events.select({inputSource:right});assert.equal(f.nodes.entityTitle.textContent,'entity-2');
f.setNow(2000);f.events.select({inputSource:right});assert.equal(f.nodes.entityTitle.textContent,'entity-2');
f.setFail(true);await f.timers.filter(t=>t.f.name==='poll').at(-1).f();assert.match(f.nodes.connection.textContent,/unavailable/);assert.match(f.nodes.belief.textContent,/Retained state: confirmed/);assert.equal(f.timers.filter(t=>t.f.name==='poll').at(-1).ms,2000);
f.frame(2100);assert.ok(f.painted.includes('OBSERVER UNAVAILABLE · retained state'));assert.equal(f.ended,0);
f.xr.visibilityState='hidden';f.events.visibilitychange();const drawn=f.draws;f.frame(2200);f.events.select({inputSource:right});assert.equal(f.draws,drawn);assert.equal(f.ended,0);
f.xr.visibilityState='visible';f.events.visibilitychange();f.resets.reset();f.frame(2300);assert.equal(f.ended,0);assert.match(f.nodes.xrStatus.textContent,/Recorded beliefs unchanged/);
f.setFail(false);const hostile=reply();hostile.snapshot.journal_events++;hostile.snapshot.journal_sha256='e'.repeat(64);hostile.snapshot.entities['entity-2'].reason='<img src=x onerror=alert(1)>';f.setReply(hostile);await f.timers.filter(t=>t.f.name==='poll').at(-1).f();assert.match(f.nodes.connection.textContent,/Connected/);assert.equal(f.timers.filter(t=>t.f.name==='poll').at(-1).ms,1000);
assert.ok(f.nodes.entities.children[2].children.some(n=>n.textContent==='<img src=x onerror=alert(1)>'));
f.setNow(9000);f.intervals[0].f();assert.match(f.nodes.connection.textContent,/unavailable/);
await f.nodes.exit.onclick();assert.equal(f.ended,1);assert.equal(f.nodes.enter.disabled,false);
assert.ok(f.requests.every(r=>['/state','/inputs'].includes(r.path)&&r.options.method===undefined));
const late=await fixture({late:true});const opening=late.nodes.enter.onclick();await pause();await late.nodes.exit.onclick();late.finish();await opening;assert.equal(late.ended,1);assert.equal(late.nodes.enter.disabled,false);
const absent=await fixture({noXR:true});await absent.nodes.enter.onclick();assert.match(absent.nodes.xrStatus.textContent,/unavailable/);assert.equal(absent.nodes.enter.disabled,false);
if(process.argv[2]&&process.argv[2]!=='-'){
  const numeric=JSON.parse(await fs.readFile(process.argv[2],'utf8'));
  const actual=await fixture({initial:numeric});
  assert.match(actual.nodes.belief.textContent,/hypothesised/);assert.equal(actual.nodes.waiting.textContent,'consistency');
  assert.match(actual.nodes.evidence.textContent,/new-141-0/);assert.match(actual.nodes.evidenceNote.textContent,/16 source IDs/);
  await actual.nodes.enter.onclick();actual.frame(0);assert.ok(actual.painted.includes('HYPOTHESISED · 1/1'));
  assert.ok(actual.painted.includes('Waiting: consistency'));await actual.nodes.exit.onclick();
  console.log('New numerical gate -> Journal -> observer projection -> actual browser/renderer remains a hypothesis with original source IDs.');
}
console.log('Belief viewer: actual client and renderer, all six states, evidence/waiting, rollback refusal, outage/backoff/recovery, explicit XR, controller navigation, hidden/reset/exit and no acquisition/effects pass.');

if(process.argv[3]){
  const sequence=JSON.parse(await fs.readFile(process.argv[3],'utf8'));
  const f=await fixture({initialInputs:sequence.empty});
  assert.match(f.nodes.inputCounts.textContent,/0 observations/);
  const inputPoll=()=>f.timers.filter(t=>t.f.name==='pollInputs').at(-1).f();
  f.setInputs(sequence.live);await inputPoll();
  assert.match(f.nodes.inputCounts.textContent,/1 observations/);
  assert.match(f.nodes.inputSelection.textContent,/1 missing proposals/);
  assert.deepEqual(JSON.parse(f.nodes.inputDetails.textContent).reference_contexts,sequence.live.snapshot.reference_contexts);
  assert.match(f.nodes.belief.textContent,/unknown/);
  await f.nodes.enter.onclick();f.nodes.inputs.onclick();f.frame(0);
  assert.ok(f.painted.includes('Nestbox input reader · AVAILABLE'));
  assert.ok(f.painted.includes('Observation recency and estimate consistency UNKNOWN'));
  f.setInputs(sequence.outage);await inputPoll();f.frame(100);
  assert.match(f.nodes.inputCounts.textContent,/Retained: 1 observations/);
  assert.ok(f.painted.includes('Nestbox input reader · DISCONNECTED'));
  f.setInputs(sequence.caught);await inputPoll();
  assert.match(f.nodes.inputCounts.textContent,/2 observations/);
  f.setNow(5101);f.intervals[0].f();assert.match(f.nodes.inputConnection.textContent,/stale/);
  f.setInputs(sequence.denied);await inputPoll();f.frame(5200);
  assert.match(f.nodes.inputConnection.textContent,/not-permitted/);
  assert.equal(f.nodes.inputDetails.textContent,'No retained input details');
  assert.ok(f.painted.includes('Nestbox input reader · NOT-PERMITTED'));
  f.setInputs(sequence.restored);await inputPoll();
  assert.match(f.nodes.inputCounts.textContent,/2 observations/);
  f.setInputFail(true);await inputPoll();assert.match(f.nodes.inputCounts.textContent,/Retained/);
  assert.match(f.nodes.inputConnection.textContent,/disconnected/);
  f.setInputFail(false);const bad=clone(sequence.live);bad.snapshot_current=true;bad.snapshot=null;f.setInputs(bad);await inputPoll();
  assert.match(f.nodes.inputConnection.textContent,/refused/);assert.equal(f.nodes.inputDetails.textContent,'No retained input details');
  f.nodes.inputs.onclick(); // Return to beliefs, then select Inputs with the actual gaze/controller route.
  f.xr.inputSources=[right];
  const d=[.1375,-.35,-1.25],n=Math.hypot(...d),u=d.map(x=>x/n),k=Math.sqrt(2*(1-u[2])),inputQ=[u[1]/k,-u[0]/k,0,k/2];
  for(let t=10000;t<=11000;t+=100)f.frame(t,{q:inputQ});f.events.select({inputSource:right});
  assert.equal(f.nodes.inputs.textContent,'Show beliefs in XR');
  f.frame(11100);assert.ok(f.painted.includes('Nestbox input reader · REFUSED'));
  await f.nodes.exit.onclick();
  const model=new InputsView();model.accept(sequence.live,0);
  const ageing=clone(sequence.live);ageing.read_age_seconds=4.9;model.accept(ageing,0);assert.equal(model.status(101),'stale');
  const rebound=clone(sequence.live);rebound.scope='different-domain';assert.throws(()=>model.accept(rebound,200));model.fail('binding changed',true);assert.throws(()=>model.accept(rebound,300));
  for(const change of [v=>v.snapshot.detail_limit=33,v=>v.snapshot.reference_contexts[0].clock=null,v=>v.estimate_consistency='confirmed',v=>v.delivery='not-permitted',v=>v.snapshot.observations=-1]){
    const bad=clone(sequence.live);change(bad);assert.throws(()=>new InputsView().accept(bad,0));
  }
  console.log('Actual HTTP/reference input sequence -> browser and shared renderer: empty/live/missing proposals/outage/restart/new reference/permission/staleness; no belief confirmation or effects.');
}

if(process.argv[4]){
  const sequence=JSON.parse(await fs.readFile(process.argv[4],'utf8'));
  const f=await fixture({initialInputs:sequence.empty});
  const poll=async name=>{f.setInputs(sequence[name]);await f.timers.filter(t=>t.f.name==='pollInputs').at(-1).f();};
  assert.match(f.nodes.estimateState.textContent,/EMPTY/);
  await poll('estimated');assert.match(f.nodes.estimateState.textContent,/STATIONARY.*0 unconstrained/);
  const basis=JSON.parse(f.nodes.estimateDetails.textContent);
  assert.equal(basis.input_sha256,sequence.estimated.snapshot.content_sha256);
  assert.equal(basis.definition_sha256,sequence.estimated.estimate.definition_sha256);
  assert.match(f.nodes.belief.textContent,/unknown/);
  await f.nodes.enter.onclick();f.nodes.inputs.onclick();f.frame(0);
  assert.ok(f.painted.some(t=>t.includes('Solver STATIONARY')));
  await poll('partial');f.frame(100);
  assert.match(f.nodes.estimateState.textContent,/Solver STATIONARY.*partial selected coverage/);
  assert.ok(f.painted.some(t=>t.includes('partial selected coverage')));
  await poll('both');assert.match(f.nodes.estimateState.textContent,/0 unconstrained/);
  await poll('outage');assert.match(f.nodes.estimateState.textContent,/withheld/);
  assert.equal(f.nodes.estimateDetails.textContent,'No current calculation details');
  await poll('restored');assert.match(f.nodes.estimateState.textContent,/STATIONARY/);
  f.setNow(5101);f.intervals[0].f();assert.equal(f.nodes.estimateDetails.textContent,'No current calculation details');
  await poll('denied');assert.equal(f.nodes.estimateDetails.textContent,'No current calculation details');
  await poll('recovered');assert.match(f.nodes.estimateState.textContent,/STATIONARY/);
  f.setInputFail(true);await f.timers.filter(t=>t.f.name==='pollInputs').at(-1).f();
  assert.equal(f.nodes.estimateDetails.textContent,'No current calculation details');
  await f.nodes.exit.onclick();
  for(const change of [
    v=>v.estimate.snapshot.input_sha256='a'.repeat(64),
    v=>v.estimate.snapshot.solver=null,
    v=>v.estimate.snapshot.computed_age_seconds=-1,
    v=>v.estimate.snapshot.claim_states={unknown:1},
    v=>v.estimate.snapshot.waiting_for=new Array(33).fill('time'),
    v=>v.snapshot_current=false,
    v=>v.estimate.delivery='disconnected',
    v=>v.estimate.snapshot.state='confirmed',
    v=>v.estimate.snapshot.solver.nullity=-1,
    v=>v.estimate.snapshot.solver.status='CONFIRMED',
  ]){const bad=clone(sequence.both);change(bad);assert.throws(()=>new InputsView().accept(bad,0));}
  const model=new InputsView();model.accept(sequence.both,0);
  const rebound=clone(sequence.both);rebound.estimate.definition_sha256='f'.repeat(64);
  assert.throws(()=>model.accept(rebound,100));model.fail('definition changed',true);
  assert.throws(()=>model.accept(rebound,200));
  const slow=clone(sequence.both);slow.read_age_seconds=4.9;
  const ageing=new InputsView();ageing.accept(slow,0);assert.equal(ageing.estimate(101),null);
  const delayed=new InputsView();delayed.accept(slow,0,200);assert.equal(delayed.estimate(0),null);
  console.log('Actual HTTP estimate -> browser/shared renderer: exact basis, pending native time, solver/nullity, two references, outage/restart/permission, stale withholding and definition refusal; journal stays separate.');
}
