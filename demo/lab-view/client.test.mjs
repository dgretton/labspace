import {birdHand} from './bird.test.mjs';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {execFileSync} from 'node:child_process';
import {webcrypto,createHash} from 'node:crypto';
import {wireGeometry,current} from '../../vantage/resource-view.mjs';
const policy=JSON.parse(await fs.readFile(new URL('../arm-view/hand_fiducial-policy.json',import.meta.url)));
policy.arm_policy=JSON.parse(await fs.readFile(new URL('./arm-policy.json',import.meta.url)));
const pause=()=>new Promise(r=>setTimeout(r,5));
const jointNames=['wrist',...['metacarpal','phalanx-proximal','phalanx-distal','tip'].map(n=>`thumb-${n}`),...['index','middle','ring','pinky'].flatMap(n=>['metacarpal','phalanx-proximal','phalanx-intermediate','phalanx-distal','tip'].map(j=>`${n}-finger-${j}`))];
const wire={points_local_m:{a:[0,0,0],b:[1,1,-1],c:[0,1,0],box_FBR:[.5,0,0]},segments:[['a','b'],['b','c']],residual_mm:{a:3,deck_BR:95},run:'supplied-run'};
const T=[[1,0,0,.3],[0,1,0,.4],[0,0,1,-.5],[0,0,0,1]],reference={id:'r',generation:0,type:'local-floor'},estimate={session:'s',reference,T_quest_vantage:T,nullity:0,solver_status:'STATIONARY'};
assert.ok(current(estimate,'s',reference));assert.equal(wireGeometry(wire,estimate,'s',reference)[0].vertices[0],.3);
assert.deepEqual(wireGeometry(wire,estimate,'s',{...reference,generation:1}),[]);assert.deepEqual(wireGeometry(wire,{...estimate,nullity:1},'s',reference),[]);
async function fixture({badReceipt=false,networkFailure=false,phase='preparing',lateStart=false,noXR=false,unresolved=false,restoreFailure=false,previousRun=false,estimateStatus="STATIONARY",estimateNullity=0,dock=null,estimateAbsent=false,holdReceipts=false,editPositions=false,sequenceUnknown=false,moveReply=null}={}){
 const sequenceOffset=phase==='active'?10:0;
 const nodes=Object.fromEntries(['start','view','site','mode','capture','feature','done','exit','export','sessionMode','siteMode','assignment','overview','provenance','circularity','residuals','alignment','status','details','canvas','conductor','armUncertainty','nextPoint','restore','fresh','resetWarning','operator'].map(k=>[k,{disabled:false,value:'immersive-ar',textContent:'',appendChild(){}}]));nodes.start.disabled=true;nodes.siteMode.value='declared';nodes.operator.value='Test operator';
 let reloads=0;const finals=[];const sounds=[],events={},resets={},uploads=[],downloads=[],timers=[],painted=[],stops=[],worldDraws=[];let callback,now=0,ended=0,finishStart,config,activeWindows=[],releaseReceipt;let editedIds=[];let conductorFail=false,movePending=false,completeMove;const conductorCalls=[];let proposal=1,estimateContext=true,revision=phase==='active'?1:0,referenceNotice=previousRun?{source_run:{path:'/previous/deck-run'},wallclock_ns:Date.now()*1e6}:null,restored=false;const contextActions=[];
 const cs=()=>({format:'labspace-arm-conductor-state-v1',live:false,sequence_unknown:sequenceUnknown,commands:proposal>1?[{id:'command-1'}]:[],proposal:{id:`proposal-${proposal}`,xyz_m:[.3,.1,.2],why:'initial spread',predicted_grip_quest_m:[.4,.5,-.6],grip_prediction:{estimate_revision:1,uncertainty_status:'unavailable'}},estimate:config?{session:'s',reference:estimateContext?config.reference:{...config.reference,id:'old'},T_target_source:T,nullity:estimateNullity,status:estimateStatus,constraint:'1 pose(s): poorly constrained; provisional',rms_m:.01,views:3,revision:1}:null,reach:{A:[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]],b:[1,0,1,0,1,0]}});
 const identity=Array.from({length:16},(_,i)=>+(i%5===0));
 const p=(v=[0,1.6,0])=>({transform:{position:{x:v[0],y:v[1],z:v[2]},orientation:{x:0,y:0,z:0,w:1},matrix:identity,inverse:{matrix:identity}},emulatedPosition:false});
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),requestAnimationFrame:f=>callback=f,updateRenderState(){},end:async()=>{ended++;events.end?.();}};
 const ctx={fillRect(){},fillText(t){painted.push(t);},beginPath(){},moveTo(){},lineTo(){},stroke(){}};
 let vertices=[],ink=[];const gl=new Proxy({bufferData:(target,data)=>{vertices=Array.from(data);},uniform4fv:(loc,value)=>{ink=Array.from(value);},LINES:1,TRIANGLES:4,TRIANGLE_STRIP:5,drawArrays:(mode,start,count)=>{if(count>0&&(mode===1||mode===4))worldDraws.push({mode,count,vertices:[...vertices],ink:[...ink]});},getShaderParameter:()=>true,getProgramParameter:()=>true,makeXRCompatible:async()=>{},getAttribLocation:()=>0},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;nodes.overview.getContext=()=>ctx;nodes.overview.width=1050;nodes.overview.height=330;
 const env=vm.createContext({location:{reload(){reloads++;}},console,AudioContext:class{state='running';currentTime=0;destination={};resume(){return Promise.resolve();}createOscillator(){return {frequency:{value:0},connect(){},start(){sounds.push('tone');},stop(){}};}createGain(){return {gain:{value:0},connect(){}};}},crypto:webcrypto,TextEncoder,Float32Array,AbortSignal,Date,Blob,JSON,Error,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});return timers.length;},clearTimeout(){},XRWebGLLayer:class{},URL:{createObjectURL:b=>{downloads.push(b);return 'blob:test';},revokeObjectURL(){}},document:{getElementById:k=>nodes[k],createElement:tag=>tag==='canvas'?{getContext:()=>ctx}:{click(){},appendChild(){}}},navigator:{xr:noXR?null:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-ar');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor','hand-tracking']);return xr;}}},fetch:async(path,opt)=>{
  let out;if(path==='/session')out={session:'s',phase,duration_s:300,owner:phase==='active'?'previous':null,context_revision:phase==='active'?1:0,reference_notice:referenceNotice,restore_site_mode:previousRun?'infer':null};
  else if(path==='/models')out={hand_fiducial:policy,hand_fiducial_sha256:'policy-hash',dock};
  else if(String(path).startsWith('http://localhost:18777')){conductorCalls.push({path,opt});if(conductorFail)throw Error('conductor unavailable');if(path.includes('/state?'))out=cs();else if(path.endsWith('/move')){if(movePending)await new Promise(r=>completeMove=r);proposal++;out=moveReply??{sent:true,command:{id:'command-1',send_ok:true,proposal:'proposal-1',sent_ms:1234}};}else {proposal++;out={proposal:cs().proposal};}}
  else if(path==='/resource')out={wire,sites:{'site-a':[0,0,0],'site-b':[.1,0,0]},guide:['box_FTL','box_FTR'],config_sha256:'hash',wire_sha256:'wire-hash',source_runs:{},circularity:'Same-data reconstruction',tip:{handedness:'left',profiles:['test-controller']},tip_sha256:'tip-hash',tip_accepted:true};
  else if(path==='/estimate')out={session:'s',phase,reference:config?.reference,...(editPositions?{positions:activeWindows,position_basis:'fixture-basis-'+contextActions.length,curated_position_ids:editedIds}:{}),reference_notice:referenceNotice,restore_available:(revision>1||previousRun)&&!restored,fresh_comparisons:restored?[{rms_m:.04,max_joint_m:.05}]:[],result:config&&!estimateAbsent?{...estimate,hand_windows:activeWindows,reference:config.reference,rms_m:.01,iterations:2,revision:1,conditional_covariance:null,...(restored?{frame_continuity:{label:previousRun?'restored from previous run / pre-reset frame (assumed same)':'restored from pre-reset frame (assumed same)'}}:{})}:null,busy:false};
  else if(path==='/context-action'){const value=JSON.parse(opt.body);contextActions.push(value);if(restoreFailure)throw Error('lost context reply');referenceNotice=null;restored=value.context_action==='restore-deck';if(value.context_action==='edit-deck'){assert.ok(value.position_basis.startsWith('fixture-basis-'));editedIds.push(...value.position_ids);activeWindows=value.edit==='exclude'?activeWindows.filter(w=>!value.position_ids.includes(w.id)):activeWindows.map(w=>value.position_ids.includes(w.id)?{...w,site:value.target}:w);}out={...value,selected_basis:'edited-basis',scope:'deck only'};}
  else if(path==='/start'){restored=false;referenceNotice=previousRun?{source_run:{path:'/previous/deck-run'},wallclock_ns:Date.now()*1e6}:revision>0?{wallclock_ns:Date.now()*1e6}:null;config=JSON.parse(opt.body).configuration;if(lateStart)await new Promise(r=>finishStart=r);phase='active';out={...JSON.parse(opt.body),duration_s:300,remaining_s:300,context_revision:++revision,reference_notice:referenceNotice,next_sequence:uploads.length+sequenceOffset,command_unresolved:unresolved?'unknown':null};}
  else if(path==='/stop'){stops.push(JSON.parse(opt.body));out={phase:'closed'};}
  else if(path==='/events'){finals.push(JSON.parse(opt.body));out={};}
  else if(path==='/ingest'){const b=JSON.parse(opt.body);uploads.push(b);if(holdReceipts)await new Promise(r=>releaseReceipt=r);if(networkFailure)throw Error('network failure');out={session:b.session,owner:b.owner,seq:b.seq,records:b.records.length,sha256:badReceipt?'bad':createHash('sha256').update(opt.body).digest('hex')};}
  else throw Error(`Unexpected ${path}`);return {ok:true,json:async()=>out};
 }});
 const modules=new Map();async function load(url){if(!modules.has(url))modules.set(url,fs.readFile(new URL(url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env,identifier:url})));return modules.get(url);}
 const entry=await load(new URL('./client.mjs',import.meta.url).href);await entry.link((name,ref)=>load(name.startsWith('./shared/')?new URL('../lab-transfer/'+name.slice(9),import.meta.url).href:name==='./stream.mjs'?new URL('../arm-view/stream.mjs',import.meta.url).href:new URL(['./geometry.mjs'].includes(name)?'../arm-view/'+name.slice(2):name==='./resource-view.mjs'?'../../vantage/resource-view.mjs':name,ref.identifier).href));await entry.evaluate();await pause();
 const hand=(side='left')=>({handedness:side,profiles:['hand'],targetRayMode:'tracked-pointer',hand:new Map(jointNames.map((name,i)=>[name,{name,i,side}]))});
 function frame(t,{invalid=false,emulated=false,headQ=[0,0,0,1],rightDistance=null,missingHead=false,birdClosed=null,birdOrigin=undefined,rayX=-.458333,distort=false,shake=false}={}){now=t;const head=p();head.transform.orientation={x:headQ[0],y:headQ[1],z:headQ[2],w:headQ[3]};head.views=[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}];callback(t,{session:xr,getViewerPose:()=>missingHead?null:head,getPose:()=>p([rayX,1.25,0]),getJointPose:s=>({...p(s.side==='right'&&birdClosed!==null?(birdHand(birdOrigin,birdClosed)[s.name]??[0,1,-.4]):s.side==='right'&&rightDistance!==null&&['thumb-tip','index-finger-tip'].includes(s.name)?[s.name==='thumb-tip'?0:rightDistance,1,-.4]:policy.template[s.name].map((v,i)=>v+[0,1,-.5][i]+Math.sin(t)*.00001+(distort&&s.name==='thumb-tip'&&i===0?.5:0)+(shake&&i===0?Math.sin(t)*.02:0))),radius:invalid?0:.01,emulatedPosition:emulated})});}
 async function journal(){for(let i=0;i<12;i++)await pause();nodes.export.onclick();return JSON.parse(await downloads.at(-1).text());}
 return {finals,get reloads(){return reloads;},setEstimateAbsent:v=>estimateAbsent=v,releaseReceipts:()=>{holdReceipts=false;releaseReceipt?.();},setWindows:w=>activeWindows=w,sounds,conductorCalls,contextActions,setConductorFail:v=>conductorFail=v,setContext:v=>estimateContext=v,setMovePending:v=>movePending=v,completeMove:()=>completeMove?.(),nodes,xr,events,resets,uploads,worldDraws,timers,painted,frame,hand,journal,stops,setNow:t=>now=t,finishStart:()=>finishStart?.(),get ended(){return ended;}};
}
const f=await fixture();assert.equal(f.conductorCalls.length,0);await f.nodes.start.onclick();await pause();assert.equal(f.conductorCalls.length,1);assert.match(f.conductorCalls[0].path,/client_ms=/);
f.xr.inputSources=[f.hand()];f.frame(3100);f.nodes.view.onclick();for(let t=3200;t<=6300;t+=100)f.frame(t);let j=await f.journal();assert.ok(j.packets.flatMap(p=>JSON.parse(p.raw).records).some(r=>r.mode==='hand_fiducial'));
const ref=j.reference;f.nodes.feature.onclick();assert.equal(f.nodes.view.textContent,'Ready');assert.equal(f.nodes.site.textContent,'Move');assert.equal(f.ended,0);f.nodes.view.onclick();for(let t=6400;t<=8800;t+=100)f.frame(t);j=await f.journal();let arm=[...j.packets.flatMap(p=>JSON.parse(p.raw).records),...j.pending].filter(r=>r.role==='arm'&&r.kind==='hand');assert.ok(arm.length>0);assert.deepEqual(arm[0].reference,ref);assert.equal(arm[0].format,'labspace-arm-joints-v1');assert.ok(arm.every(r=>r.admission.accepted));assert.equal(arm[0].joints.length,25);
// Refresh poll explicitly: virtual timers do not run by themselves.
await f.timers.find(t=>t.ms===333).f();f.setMovePending(true);f.nodes.site.onclick();await pause();assert.equal(f.conductorCalls.filter(c=>c.path.endsWith('/move')).length,1);f.nodes.site.onclick();f.nodes.view.onclick();for(let t=8900;t<=9200;t+=100)f.frame(t);j=await f.journal();const rows=x=>[...x.packets.flatMap(p=>JSON.parse(p.raw).records),...x.pending];assert.equal(rows(j).filter(r=>r.role==='arm'&&r.kind==='hand').length,arm.length);f.completeMove();await pause();f.nodes.view.onclick();for(let t=9300;t<=11600;t+=100)f.frame(t);j=await f.journal();arm=rows(j).filter(r=>r.role==='arm'&&r.kind==='hand');assert.ok(arm.some(r=>r.conductor_command?.id==='command-1'));
// Outage is nonterminal, never posts a queued move on recovery; controls pause while hidden.
f.setConductorFail(true);await f.timers.filter(t=>t.ms===333).at(-1).f();f.frame(11700);assert.equal(f.ended,0);assert.match(f.nodes.status.textContent,/unreachable \/ stale/);f.nodes.site.onclick();assert.equal(f.conductorCalls.filter(c=>c.path.endsWith('/move')).length,1);
f.xr.visibilityState='hidden';f.events.visibilitychange();const before=f.worldDraws.length;f.nodes.site.onclick();f.frame(11800);assert.equal(f.worldDraws.length,before);assert.equal(f.ended,0);
f.setConductorFail(false);f.xr.visibilityState='visible';f.events.visibilitychange();await f.timers.filter(t=>t.ms===333).at(-1).f();for(let t=11900;t<=12200;t+=100)f.frame(t);assert.equal(f.conductorCalls.filter(c=>c.path.endsWith('/move')).length,1);assert.match(f.nodes.status.textContent,/Ready after move\/seating required/);
f.setContext(false);await f.timers.filter(t=>t.ms===333).at(-1).f();f.frame(12300);assert.match(f.nodes.armUncertainty.textContent,/session\/reference binding/);assert.equal(f.ended,0);
f.nodes.mode.onclick();f.frame(12400);assert.equal(f.nodes.feature.textContent,'Arm');assert.equal((await f.journal()).reference.id,ref.id);f.resets.reset();await pause();await pause();assert.equal(f.ended,0);assert.notEqual((await f.journal()).reference.id,ref.id);assert.equal((await f.journal()).stopReason,'');
for(const opt of [{badReceipt:true},{networkFailure:true}]){const b=await fixture(opt);await b.nodes.start.onclick();b.xr.inputSources=[b.hand()];b.frame(3100);b.nodes.view.onclick();for(let t=3200;t<=4700;t+=100)b.frame(t);assert.ok((await b.journal()).failure);assert.equal(b.ended,1);}
const late=await fixture({lateStart:true});const start=late.nodes.start.onclick();await pause();await late.nodes.exit.onclick();late.finishStart();await start;assert.equal(late.conductorCalls.length,0);
const deadline=await fixture();await deadline.nodes.start.onclick();deadline.xr.visibilityState='hidden';deadline.events.visibilitychange();deadline.timers.find(t=>t.ms===300000).f();await pause();assert.equal(deadline.ended,1);
console.log('Shared real client/renderer: same-XR deck/arm, fresh Ready, command IDs, Move no queue/replay, outage/hidden pause, context refusal, receipts, deadline/reset and late Start pass');

// Controller selection is based on its own ray, with dwell and a press edge.
const c=await fixture();await c.nodes.start.onclick();await pause();const rc={handedness:'right',profiles:['controller'],targetRayMode:'tracked-pointer',gripSpace:{},targetRaySpace:{}};c.xr.inputSources=[rc];c.frame(3100);c.nodes.feature.onclick();
for(let t=3200;t<=3600;t+=100)c.frame(t,{rayX:-.275});await c.timers.find(t=>t.ms===333).f();c.events.select({inputSource:rc});assert.equal(c.conductorCalls.filter(x=>x.path.endsWith('/move')).length,0);
c.events.selectstart({inputSource:rc});c.events.select({inputSource:rc});await pause();assert.equal(c.conductorCalls.filter(x=>x.path.endsWith('/move')).length,1);
c.setNow(5000);c.events.selectstart({inputSource:rc});c.events.select({inputSource:rc});assert.equal(c.conductorCalls.filter(x=>x.path.endsWith('/move')).length,1);await c.nodes.done.onclick();
console.log('Right controller ray Move, press edge and stale-select refusal pass');

// Explicit active-run continuation is enabled; an unknown request remains latched.
const resumed=await fixture({phase:'active',unresolved:true});assert.equal(resumed.nodes.start.disabled,false);assert.match(resumed.nodes.start.textContent,/Continue/);await resumed.nodes.start.onclick();await pause();resumed.frame(3100);resumed.nodes.feature.onclick();await resumed.timers.find(t=>t.ms===333).f();resumed.nodes.site.onclick();assert.equal(resumed.conductorCalls.filter(x=>x.path.endsWith('/move')).length,0);await resumed.nodes.done.onclick();
// Free gestures cannot trigger anything. Bird pointing plus released-index/curl
// selects Start without moving the head; repeating it stops, never deletes.
const ph=await fixture();await ph.nodes.start.onclick();ph.xr.inputSources=[ph.hand(),ph.hand('right')];
for(let t=3100;t<=3400;t+=100)ph.frame(t,{rightDistance:.05});for(let t=3500;t<=3900;t+=100)ph.frame(t,{rightDistance:.01});assert.equal(rows(await ph.journal()).filter(r=>r.type==='view-begin').length,0);
for(let t=4000;t<=4400;t+=100)ph.frame(t,{birdClosed:false});for(let t=4500;t<=4700;t+=100)ph.frame(t,{birdClosed:true});assert.equal(rows(await ph.journal()).filter(r=>r.type==='view-begin').length,1);assert.equal(ph.nodes.view.textContent,'Stop');
for(let t=4800;t<=5000;t+=100)ph.frame(t,{birdClosed:true});assert.equal(rows(await ph.journal()).filter(r=>r.type==='view-ended').length,0);
for(let t=5100;t<=5500;t+=100)ph.frame(t,{birdClosed:false});for(let t=5600;t<=5800;t+=100)ph.frame(t,{birdClosed:true});assert.equal(rows(await ph.journal()).filter(r=>r.type==='view-ended').length,1);assert.equal(ph.nodes.view.textContent,'Start');assert.equal(ph.conductorCalls.filter(x=>x.path.endsWith('/move')).length,0);await ph.nodes.done.onclick();
// The same actual ArmWindow gates both routes: no unstable/coarse/duplicate view,
// consecutive non-overlapping windows while running, and Stop cancels immediately.
const deck=await fixture();await deck.nodes.start.onclick();deck.xr.inputSources=[deck.hand()];deck.frame(3100);deck.nodes.view.onclick();
for(let t=3200;t<=6000;t+=100)deck.frame(t,{distort:true});assert.equal(rows(await deck.journal()).filter(r=>r.mode==='hand_fiducial').length,0);
for(let t=6100;t<=9000;t+=100)deck.frame(t,{shake:true});assert.equal(rows(await deck.journal()).filter(r=>r.mode==='hand_fiducial').length,0);
for(let t=9100;t<=12100;t+=100)deck.frame(t);let saved=rows(await deck.journal()).filter(r=>r.mode==='hand_fiducial');assert.ok(saved.length>=15);assert.ok(saved.every(r=>r.admission.accepted&&r.admission.shape));assert.ok(saved.at(-1).monotonic_ms-saved[0].monotonic_ms>=1900);
for(let t=12200;t<=15100;t+=100)deck.frame(t);const rolling=rows(await deck.journal()).filter(r=>r.mode==='hand_fiducial');assert.ok(rolling.length>saved.length);assert.ok(new Set(rolling.map(r=>r.view_id)).size>=3);assert.equal(new Set(rolling.map(r=>r.id)).size,rolling.length);assert.ok(rolling.every(r=>r.deck_orientation.pass));saved=rolling;
deck.nodes.view.onclick();assert.equal(deck.nodes.view.textContent,'Start');deck.nodes.view.onclick();deck.frame(15200);deck.nodes.view.onclick();for(let t=15300;t<=17500;t+=100)deck.frame(t);assert.equal(rows(await deck.journal()).filter(r=>r.mode==='hand_fiducial').length,saved.length);
deck.nodes.feature.onclick();deck.nodes.view.onclick();deck.frame(17600);deck.nodes.view.onclick();for(let t=17700;t<=20100;t+=100)deck.frame(t);assert.equal(rows(await deck.journal()).filter(r=>r.role==='arm'&&r.kind==='hand').length,0);await deck.nodes.done.onclick();
console.log('Actual Bird target/curl start-stop, no free pinch, deck coarse/still gate, rolling saved windows and arm stop pass');

const continuing=await fixture();await continuing.nodes.start.onclick();continuing.xr.inputSources=[continuing.hand()];continuing.frame(3100);continuing.nodes.view.onclick();
for(let t=3200;t<=5300;t+=100)continuing.frame(t);
const initial=rows(await continuing.journal()).filter(r=>r.mode==='hand_fiducial').length;assert.ok(initial>=15);
continuing.xr.visibilityState='hidden';continuing.events.visibilitychange();continuing.frame(5400);continuing.xr.visibilityState='visible';continuing.events.visibilitychange();
for(let t=5500;t<=7600;t+=100)continuing.frame(t);assert.ok(rows(await continuing.journal()).filter(r=>r.mode==='hand_fiducial').length>initial);assert.equal(continuing.nodes.view.textContent,'Stop');
continuing.xr.inputSources=[];continuing.frame(7700);continuing.xr.inputSources=[continuing.hand()];for(let t=7800;t<=9900;t+=100)continuing.frame(t);assert.equal(continuing.nodes.view.textContent,'Stop');
continuing.nodes.site.onclick();for(let t=10000;t<=12100;t+=100)continuing.frame(t);assert.ok(rows(await continuing.journal()).some(r=>r.mode==='hand_fiducial'&&r.site_id==='site-b'));
continuing.resets.reset();await pause();await pause();continuing.frame(12200);assert.equal(continuing.nodes.view.textContent,'Start');await continuing.nodes.done.onclick();
console.log('Actual client: collection resumes after visibility/source loss, site change clears partial window, reference reset requires Start');

const resetAtStart=await fixture({lateStart:true});const startingReset=resetAtStart.nodes.start.onclick();await pause();resetAtStart.resets.reset();resetAtStart.finishStart();await pause();resetAtStart.finishStart();await startingReset;assert.equal(resetAtStart.ended,0);assert.match(resetAtStart.nodes.resetWarning.textContent,/Tracking reset/);assert.notEqual((await resetAtStart.journal()).reference.id,undefined);await resetAtStart.nodes.done.onclick();
const reload=await fixture({phase:'active'});await reload.nodes.start.onclick();reload.xr.inputSources=[reload.hand()];reload.frame(3100);reload.nodes.view.onclick();const reloadJournal=await reload.journal();assert.equal(JSON.parse(reloadJournal.packets[0].raw).seq,10);assert.equal(reloadJournal.failure,null);await reload.nodes.done.onclick();
console.log('Reset during Start and resumed packet sequence offset pass');

const ambiguousPinch=await fixture();await ambiguousPinch.nodes.start.onclick();ambiguousPinch.xr.inputSources=[ambiguousPinch.hand(),ambiguousPinch.hand('right'),{handedness:'right',profiles:['controller'],targetRayMode:'tracked-pointer',gripSpace:{}}];for(let t=3100;t<=3400;t+=100)ambiguousPinch.frame(t,{rightDistance:.05});for(let t=3500;t<=3900;t+=100)ambiguousPinch.frame(t,{rightDistance:.01});assert.equal(rows(await ambiguousPinch.journal()).filter(r=>r.type==='view-begin').length,0);assert.equal(ambiguousPinch.sounds.length,0);await ambiguousPinch.nodes.done.onclick();
console.log('Ambiguous right source refusal pass');

// Reset warning persists across polls; restoration is only an explicit aimed/desktop action.
const restore=await fixture({phase:'active'});await restore.nodes.start.onclick();restore.xr.inputSources=[restore.hand()];restore.frame(3100);await restore.timers.filter(t=>t.ms===1000).at(-1).f();
assert.match(restore.nodes.resetWarning.textContent,/Tracking reset at/);assert.equal(restore.contextActions.length,0);assert.equal(restore.nodes.restore.disabled,false);
restore.nodes.restore.onclick();await pause();await pause();assert.equal(restore.contextActions.length,1);assert.equal(restore.contextActions[0].context_action,'restore-deck');assert.equal(restore.contextActions[0].operator_label,'Test operator');assert.equal(restore.nodes.resetWarning.textContent,'');
await restore.timers.filter(t=>t.ms===1000).at(-1).f();restore.frame(3200);assert.match(restore.nodes.alignment.textContent,/restored from pre-reset frame/);assert.match(restore.nodes.alignment.textContent,/40.0 mm joint RMS/);assert.ok(restore.painted.some(t=>t.includes('restored from pre-reset frame')));assert.equal(restore.conductorCalls.filter(x=>x.path.endsWith('/move')).length,0);await restore.nodes.done.onclick();
const blockedRestore=await fixture({phase:'active',unresolved:true});await blockedRestore.nodes.start.onclick();blockedRestore.frame(3100);await blockedRestore.timers.filter(t=>t.ms===1000).at(-1).f();blockedRestore.nodes.restore.onclick();await pause();assert.equal(blockedRestore.contextActions.length,0);assert.match(blockedRestore.nodes.resetWarning.textContent,/Tracking reset/);blockedRestore.nodes.fresh.onclick();await pause();await pause();assert.equal(blockedRestore.contextActions[0].context_action,'acknowledge-reset');assert.equal(blockedRestore.nodes.resetWarning.textContent,'');await blockedRestore.nodes.done.onclick();
const failedRestore=await fixture({phase:'active',restoreFailure:true});await failedRestore.nodes.start.onclick();failedRestore.frame(3100);await failedRestore.timers.filter(t=>t.ms===1000).at(-1).f();failedRestore.nodes.restore.onclick();await pause();await pause();assert.match(failedRestore.nodes.resetWarning.textContent,/Tracking reset/);assert.equal(failedRestore.contextActions.length,1);assert.equal(failedRestore.ended,0);await failedRestore.nodes.done.onclick();
console.log('Explicit deck restore, persistent reset/reload warning, labels/residual, unresolved-command refusal and lost-reply warning pass');

// An offered previous run is visible before Start; it is never auto-restored.
const previous=await fixture({previousRun:true});assert.match(previous.nodes.resetWarning.textContent,/Previous run .*deck-run/);assert.equal(previous.nodes.siteMode.value,'infer');assert.equal(previous.contextActions.length,0);await previous.nodes.start.onclick();previous.frame(3100);await previous.timers.filter(t=>t.ms===1000).at(-1).f();assert.equal(previous.nodes.restore.disabled,false);assert.equal(previous.contextActions.length,0);previous.nodes.restore.onclick();await pause();await pause();await previous.timers.filter(t=>t.ms===1000).at(-1).f();assert.match(previous.nodes.alignment.textContent,/restored from previous run/);assert.equal(previous.conductorCalls.filter(x=>x.path.endsWith('/move')).length,0);await previous.nodes.done.onclick();
console.log('Previous-run warning, source site mode, explicit restore and previous-run label pass');

// Declared dock and nominal grip are display-only, under the current estimate frame.
const dockModel=process.env.LABSPACE_DOCK_RESPONSE?JSON.parse(await fs.readFile(process.env.LABSPACE_DOCK_RESPONSE)):JSON.parse(execFileSync(process.env.LABSPACE_PYTHON??'python3',['-c','import json; from lab_geometry.dock import declared_dock; print(json.dumps(declared_dock()))'],{cwd:new URL('../../',import.meta.url),encoding:'utf8'}));

const shown=await fixture({estimateStatus:'INITIALIZED',dock:dockModel});await shown.nodes.start.onclick();await pause();shown.frame(3100);await shown.timers.filter(t=>t.ms===333).at(-1).f();await shown.timers.filter(t=>t.ms===1000).at(-1).f();shown.frame(3200);
assert.ok(shown.painted.some(t=>t.includes('dock (declared, approximate; carrier')));
assert.ok(shown.painted.some(t=>t.includes('wings / door')));
assert.ok(shown.painted.some(t=>t.includes('coupling slope')));
assert.ok(shown.painted.some(t=>t.includes('Excursion TBD')));
assert.ok(shown.painted.some(t=>t.includes('dwell 20 s')));
assert.ok(shown.painted.some(t=>t.includes('hold ball; no release')));
assert.ok(shown.painted.some(t=>t.includes('Predicted grip (nominal; not measured)')));
assert.match(shown.nodes.armUncertainty.textContent,/INITIALIZED.*provisional/);
assert.equal(shown.conductorCalls.filter(x=>x.path.endsWith('/move')).length,0);
shown.setContext(false);await shown.timers.filter(t=>t.ms===333).at(-1).f();shown.painted.length=0;shown.frame(3300);assert.ok(!shown.painted.some(t=>t.includes('Predicted grip')));
shown.xr.visibilityState='hidden';shown.events.visibilitychange();const n=shown.worldDraws.length;shown.frame(3400);assert.equal(shown.worldDraws.length,n);await shown.nodes.done.onclick();
const under=await fixture({estimateStatus:'STOPPED',estimateNullity:1,dock:dockModel});await under.nodes.start.onclick();await pause();under.frame(3100);await under.timers.filter(t=>t.ms===333).at(-1).f();under.frame(3200);assert.match(under.nodes.armUncertainty.textContent,/underdetermined/);assert.ok(!under.painted.some(t=>t.includes('Predicted grip')));await under.nodes.done.onclick();
console.log('Actual declared dock response + real client/shared renderer: provisional arm, grip binding, dock cues, hidden pause and no Move pass');

// Every window from the displayed result stays in original observed coordinates;
// selecting a site/placement changes the displayed subset, never the solve input.
const measured=await fixture();await measured.nodes.start.onclick();measured.frame(3100);
const points=Array.from({length:25},(_,i)=>[.2+i*.001,1.1,-.8]);
measured.setWindows([{id:'a',site:'site-a',placement_id:'placement-1',restored:false,points_m:points},{id:'b',site:'site-a',placement_id:'placement-1',restored:true,points_m:points.map(p=>[p[0]+.4,p[1]-.5,p[2]])},{id:'c',site:'site-b',placement_id:'placement-2',restored:false,points_m:points}]);
await measured.timers.filter(t=>t.ms===1000).at(-1).f();measured.worldDraws.length=0;measured.frame(3200);
const selectedDraws=measured.worldDraws.filter(d=>d.count===150&&(Math.abs(d.ink?.[0]-.3)<1e-6||d.ink?.[0]===1));assert.equal(selectedDraws.length,2);
assert.ok(selectedDraws.some(d=>Math.abs(d.vertices[0]-(.2-.003))<1e-6));assert.ok(selectedDraws.some(d=>Math.abs(d.vertices[0]-(.6-.003))<1e-6));
measured.nodes.site.onclick();measured.worldDraws.length=0;measured.frame(3300);assert.equal(measured.worldDraws.filter(d=>d.count===150).length,1);measured.resets.reset();await pause();await pause();measured.worldDraws.length=0;measured.frame(3400);assert.equal(measured.worldDraws.filter(d=>d.count===150).length,0);await measured.nodes.done.onclick();
console.log('All active selected-site windows, off-deck measured coordinates, restored color and reference reset clearing pass');

// Start must be aimed. Once collecting, any Bird down edge stops and consumes
// the aimed action. Positions and their blue points need no intervening UI/solve.
const positions=await fixture({estimateAbsent:true});assert.doesNotMatch(positions.nodes.alignment.textContent,/\bviews?\b/i);assert.match(positions.nodes.alignment.textContent,/Start/);await positions.nodes.start.onclick();
const left=positions.hand(),right=positions.hand('right');positions.xr.inputSources=[left,right];
const off=[3,1.25,-.15],blue=f=>f.worldDraws.filter(d=>d.count===150&&Math.abs(d.ink[0]-.3)<1e-6&&Math.abs(d.ink[1]-.85)<1e-6);
for(let t=3100;t<=3300;t+=100)positions.frame(t,{birdClosed:false,birdOrigin:off});
for(let t=3400;t<=3600;t+=100)positions.frame(t,{birdClosed:true,birdOrigin:off});
assert.equal(positions.nodes.view.textContent,'Start');
for(let t=3700;t<=3900;t+=100)positions.frame(t,{birdClosed:false});
for(let t=4000;t<=10700;t+=100)positions.frame(t,{birdClosed:true});
assert.equal(positions.nodes.view.textContent,'Stop'); // held Start is one edge
const captured=rows(await positions.journal()).filter(r=>r.mode==='hand_fiducial'),ids=[...new Set(captured.map(r=>r.view_id))];
assert.ok(ids.length>=3);assert.equal(new Set(captured.map(r=>r.id)).size,captured.length);
assert.ok(captured.every(r=>r.admission.accepted&&r.deck_orientation.pass));
positions.worldDraws.length=0;positions.frame(10800,{birdClosed:true});assert.equal(blue(positions).length,ids.length);
const first=captured.filter(r=>r.view_id===ids[0]),meanX=first.reduce((n,r)=>n+r.joints[0].position_m[0],0)/first.length;
assert.ok(Math.abs(blue(positions)[0].vertices[0]-(meanX-.003))<1e-6);
assert.match(positions.nodes.status.textContent,/positions/);assert.doesNotMatch(positions.nodes.status.textContent,/\bviews?\b/i);
// A solver reply that catches up cannot double-draw the same recorded position.
positions.setWindows([{id:ids[0],site:'site-a',placement_id:'placement-1',points_m:first[0].joints.map(j=>[0,1,2].map(k=>first.reduce((sum,r)=>sum+r.joints.find(v=>v.name===j.name).position_m[k],0)/first.length))}]);
positions.setEstimateAbsent(false);await positions.timers.filter(t=>t.ms===1000).at(-1).f();positions.worldDraws.length=0;positions.frame(10850,{birdClosed:true});assert.equal(blue(positions).length,ids.length);
// Stop works off panel even when the measured left hand has disappeared.
positions.xr.inputSources=[right];
for(let t=10900;t<=11100;t+=100)positions.frame(t,{birdClosed:false,birdOrigin:off});
for(let t=11200;t<=11400;t+=100)positions.frame(t,{birdClosed:true,birdOrigin:off});
assert.equal(positions.nodes.view.textContent,'Start');
const stopped=rows(await positions.journal()).filter(r=>r.mode==='hand_fiducial').length;
positions.xr.inputSources=[left,right];positions.worldDraws.length=0;
positions.frame(11500,{birdClosed:true});assert.equal(blue(positions).length,ids.length);
for(let t=11600;t<=13800;t+=100)positions.frame(t,{birdClosed:true});
assert.equal(positions.nodes.view.textContent,'Start');assert.equal(rows(await positions.journal()).filter(r=>r.mode==='hand_fiducial').length,stopped);
// Release then aim Start is required to resume. Clicking Next site while running
// only stops; it does not relabel, switch to arm, dispatch or end the XR session.
for(let t=13900;t<=14100;t+=100)positions.frame(t,{birdClosed:false});
for(let t=14200;t<=14400;t+=100)positions.frame(t,{birdClosed:true});assert.equal(positions.nodes.view.textContent,'Stop');
for(let t=14500;t<=14700;t+=100)positions.frame(t,{birdClosed:false,birdOrigin:[-.275,1.25,-.15]});
for(let t=14800;t<=15000;t+=100)positions.frame(t,{birdClosed:true,birdOrigin:[-.275,1.25,-.15]});
assert.equal(positions.nodes.view.textContent,'Start');assert.equal(rows(await positions.journal()).filter(r=>r.type==='site-selected').length,0);
assert.equal(positions.ended,0);assert.equal(positions.conductorCalls.filter(x=>x.path.endsWith('/move')).length,0);
positions.resets.reset();await pause();await pause();positions.worldDraws.length=0;positions.frame(15100);assert.equal(blue(positions).length,0);await positions.nodes.done.onclick();
console.log('Aimed Bird Start, repeated automatic positions/blue points without solve, off-panel Stop with missing left hand, held edge/no secondary action and reference clearing pass');

// Before an exact receipt, local admitted points are pending, never shown as saved.
const pending=await fixture({holdReceipts:true,estimateAbsent:true});await pending.nodes.start.onclick();pending.xr.inputSources=[pending.hand()];pending.frame(3100);pending.nodes.view.onclick();
for(let t=3200;t<=5300;t+=100)pending.frame(t);await pause();pending.worldDraws.length=0;pending.frame(5400);assert.equal(blue(pending).length,0);assert.match(pending.nodes.status.textContent,/awaiting receipt/);
pending.nodes.view.onclick();pending.releaseReceipts();await pending.journal();pending.worldDraws.length=0;pending.frame(5500);assert.equal(blue(pending).length,1);assert.doesNotMatch(pending.nodes.status.textContent,/awaiting receipt/);await pending.nodes.done.onclick();
console.log('Pending archive acknowledgement hides blue points; receipt completion after Stop displays the recorded position pass');

// Two deliberate selections, expiry/cancellation/visibility, and actual end callback.
const done=await fixture();await done.nodes.start.onclick();done.frame(3100);
await done.nodes.done.onclick();assert.equal(done.stops.length,0);assert.equal(done.nodes.done.textContent,'Confirm Done');
done.nodes.site.onclick();assert.equal(done.nodes.done.textContent,'Done');await done.nodes.done.onclick();assert.equal(done.stops.length,0);
done.setNow(7200);await done.nodes.done.onclick();assert.equal(done.stops.length,0); // expired confirmation arms anew
await done.nodes.done.onclick();assert.equal(done.stops.length,1);assert.equal(done.finals.length,1);assert.equal(done.reloads,0);
const hiddenDone=await fixture();await hiddenDone.nodes.start.onclick();hiddenDone.frame(3100);await hiddenDone.nodes.done.onclick();hiddenDone.xr.visibilityState='hidden';hiddenDone.events.visibilitychange();await hiddenDone.nodes.done.onclick();assert.equal(hiddenDone.stops.length,0);hiddenDone.xr.visibilityState='visible';hiddenDone.events.visibilitychange();await hiddenDone.nodes.done.onclick();assert.equal(hiddenDone.stops.length,0);
const leave=await fixture({holdReceipts:true});await leave.nodes.start.onclick();leave.xr.inputSources=[leave.hand()];leave.frame(3100);leave.nodes.view.onclick();leave.events.end();await pause();assert.equal(leave.reloads,0);assert.equal(leave.stops.length,0);leave.releaseReceipts();await leave.journal();assert.equal(leave.reloads,1);assert.equal(leave.stops.length,0);assert.equal(leave.finals[0].event.run_left_active,true);
const inflight=await fixture();await inflight.nodes.start.onclick();await pause();inflight.frame(3100);inflight.nodes.feature.onclick();await inflight.timers.find(t=>t.ms===333).f();inflight.setMovePending(true);inflight.nodes.site.onclick();await pause();inflight.events.end();await pause();assert.equal(inflight.reloads,0);inflight.completeMove();await inflight.journal();assert.equal(inflight.reloads,1);assert.equal(inflight.stops.length,0);assert.ok(rows(await inflight.journal()).some(r=>r.type==='conductor-reply'));assert.equal(inflight.conductorCalls.filter(x=>x.path.endsWith('/move')).length,1);
console.log('Done confirmation/expiry/cancel/hidden, XR end delayed receipt and in-flight reply drain, no automatic replay/close or premature reload pass');

const editor=await fixture({editPositions:true});await editor.nodes.start.onclick();editor.frame(3100);
editor.setWindows([{id:'first',site:'site-a',placement_id:'placement-1',record_count:20,points_m:Array.from({length:25},()=>[.2,1,-.4])},{id:'second',site:'site-a',placement_id:'placement-1',record_count:20,points_m:Array.from({length:25},()=>[.3,1,-.7])}]);await editor.timers.find(t=>t.ms===1000).f();
editor.nodes.capture.onclick();assert.equal(editor.nodes.capture.textContent,'Relabel');assert.equal(editor.nodes.done.textContent,'Back');editor.nodes.site.onclick();editor.nodes.mode.onclick();editor.nodes.capture.onclick();await editor.journal();assert.equal(editor.contextActions.at(-1).target,'site-b');assert.deepEqual(editor.contextActions.at(-1).position_ids,['second']);assert.equal(editor.stops.length,0);editor.frame(3300);assert.ok(editor.painted.some(t=>t.includes('site-b')));editor.nodes.feature.onclick();await editor.journal();assert.equal(editor.contextActions.at(-1).edit,'exclude');editor.nodes.done.onclick();assert.equal(editor.nodes.done.textContent,'Done');assert.equal(editor.stops.length,0);
console.log('Actual saved-position editor: next/target/relabel/exclude/back, exact basis, refresh and no run stop pass');

// Sequence outcome uncertainty survives a newly opened page through server state.
const sequenceBlocked=await fixture({sequenceUnknown:true});await sequenceBlocked.nodes.start.onclick();await pause();sequenceBlocked.frame(3100);sequenceBlocked.nodes.feature.onclick();await sequenceBlocked.timers.find(t=>t.ms===333).f();
sequenceBlocked.nodes.view.onclick();sequenceBlocked.nodes.site.onclick();for(let t=3200;t<=5600;t+=100)sequenceBlocked.frame(t);
assert.equal(sequenceBlocked.conductorCalls.filter(c=>c.path.endsWith('/move')).length,0);
assert.equal(rows(await sequenceBlocked.journal()).filter(r=>r.type==='arm-ready').length,0);
const sequenceDwell=await fixture({moveReply:{sent:false,sequence_action:{step:9},reason:'Dwell elapsed; no command sent'}});await sequenceDwell.nodes.start.onclick();await pause();sequenceDwell.xr.inputSources=[sequenceDwell.hand()];sequenceDwell.frame(3100);sequenceDwell.nodes.feature.onclick();await sequenceDwell.timers.find(t=>t.ms===333).f();sequenceDwell.nodes.site.onclick();await pause();sequenceDwell.frame(3200);
assert.match(sequenceDwell.nodes.status.textContent,/Dwell elapsed; no command sent/);
assert.equal(rows(await sequenceDwell.journal()).filter(r=>r.type==='conductor-reply').at(-1).reply.sent,false);
console.log('Actual client: server unknown latch blocks Ready/Move after page open; elapsed dwell reports no command pass');
