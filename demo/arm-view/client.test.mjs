import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
import {models,fitHand,apply} from './geometry.mjs';
const arm=JSON.parse(await fs.readFile(new URL('../lab-transfer/nominal-arm-hand-20261205.json',import.meta.url))),solo=JSON.parse(await fs.readFile(new URL('../lab-transfer/nominal-solo-rig-20261203.json',import.meta.url))),model=models(arm,solo);
const hand_fiducial=JSON.parse(await fs.readFile(new URL('./hand_fiducial-policy.json',import.meta.url)));
const appearance=Object.fromEntries(['arm','dock'].map(role=>{const f=fitHand(hand_fiducial.template,model[role]);return [role,Object.fromEntries(Object.entries(hand_fiducial.template).map(([n,p])=>[n,apply(f,p)]))];}));
const pause=()=>new Promise(r=>setTimeout(r,5));
const names=['wrist',...['metacarpal','phalanx-proximal','phalanx-distal','tip'].map(n=>`thumb-${n}`),...['index','middle','ring','pinky'].flatMap(n=>['metacarpal','phalanx-proximal','phalanx-intermediate','phalanx-distal','tip'].map(j=>`${n}-finger-${j}`))];
async function fixture({uploadFailure=false,lateStart=false,phase='preparing',oldDocks=[],movesText='',badReceipt=false}={}){
 const nodes=Object.fromEntries(['names','sessionMode','bindMoves','start','mode','ready','measure','dock','target','stop','exit','export','status','stale','canvas'].map(k=>[k,{disabled:false,value:'',checked:false,textContent:''}]));Object.assign(nodes.names,{value:'nest,dock-b'});nodes.sessionMode.value='immersive-vr';nodes.start.disabled=true;
 const events={},resets={},uploads=[],downloads=[],timers=[],painted=[],stops=[],worldDraws=[];let callback,now=0,ended=0,finishStart;
 const identity=Array.from({length:16},(_,i)=>+(i%5===0));
 const pose=(p=[0,1.6,0])=>({transform:{position:{x:p[0],y:p[1],z:p[2]},orientation:{x:0,y:0,z:0,w:1},matrix:identity,inverse:{matrix:identity}},emulatedPosition:false});
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),requestAnimationFrame:f=>callback=f,updateRenderState(){},end:async()=>{ended++;events.end?.();}};
 const gl=new Proxy({LINES:1,TRIANGLES:4,TRIANGLE_STRIP:5,drawArrays:(mode,start,count)=>{if(count>0&&(mode===1||mode===4))worldDraws.push({mode,count});},getShaderParameter:()=>true,getProgramParameter:()=>true,makeXRCompatible:async()=>{},getAttribLocation:()=>0},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
 const env=vm.createContext({console,crypto:webcrypto,TextEncoder,Float32Array,AbortSignal,Date,Blob,JSON,Error,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});return timers.length;},clearTimeout(){},XRWebGLLayer:class{},URL:{createObjectURL:b=>{downloads.push(b);return 'blob:fixture';},revokeObjectURL(){}},document:{getElementById:k=>nodes[k],createElement:tag=>tag==='canvas'?{getContext:()=>({fillRect(){},fillText(text){painted.push(text);}})}:{click(){}}},navigator:{xr:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-vr');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor','hand-tracking']);return xr;}}},fetch:async(path,opt)=>{
  let out;if(path==='/session')out={session:'s',phase,duration_s:300};
  else if(path==='/models')out={arm,solo,hand_fiducial,hand_fiducial_sha256:'gate-hash',arm_sha256:'arm-hash',solo_sha256:'solo-hash'};
  else if(path==='/docks')out=oldDocks;
  else if(path==='/moves')return {ok:true,text:async()=>movesText};
  else if(path==='/start'){if(lateStart)await new Promise(r=>finishStart=r);out={...JSON.parse(opt.body),duration_s:300};}
  else if(path==='/stop'){stops.push(JSON.parse(opt.body));out={phase:'closed'};}
  else if(path==='/events')out={};
  else if(path==='/ingest'){const b=JSON.parse(opt.body);uploads.push(b);if(uploadFailure)throw Error('network failure');out={session:b.session,owner:b.owner,seq:b.seq,records:b.records.length,sha256:badReceipt?'wrong':createHash('sha256').update(opt.body).digest('hex')};}
  else throw Error(`Unexpected ${path}`);return {ok:true,json:async()=>out};
 }});
 const modules=new Map();async function load(url){if(!modules.has(url))modules.set(url,fs.readFile(new URL(url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env,identifier:url})));return modules.get(url);}
 const entry=await load(new URL('./client.mjs',import.meta.url).href);await entry.link((name,ref)=>load(name.startsWith('./shared/')?new URL('../lab-transfer/'+name.slice(9),import.meta.url).href:new URL(name,ref.identifier).href));await entry.evaluate();
 const hand=(side='left')=>({handedness:side,profiles:['hand'],targetRayMode:'tracked-pointer',hand:new Map(names.map((name,i)=>[name,{name,i,side}]))});
 function frame(t,{role='arm',invalid=false,emulated=false,repeat=false,headQ=null,curl=0,offset=0}={}){now=t;const viewer=pose();if(headQ)viewer.transform.orientation={x:headQ[0],y:headQ[1],z:headQ[2],w:headQ[3]};viewer.views=[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}];callback(t,{session:xr,getViewerPose:()=>viewer,getJointPose:space=>{const p=appearance[role][space.name];return {...pose(p.map((v,k)=>v+[.3,1,-.7][k]+(repeat?0:.0001*Math.sin(t))+(k===0?offset:0)+(space.name==='thumb-tip'&&k===1?curl:0))),radius:invalid?0:.01,emulatedPosition:emulated};}});}
 async function journal(){for(let i=0;i<16;i++)await pause();nodes.export.onclick();return JSON.parse(await downloads.at(-1).text());}
 return {nodes,xr,events,resets,uploads,worldDraws,painted,timers,frame,hand,journal,setNow:t=>now=t,finishStart:()=>finishStart?.(),stops,get ended(){return ended;}};
}
const allRows=j=>[...j.packets.flatMap(p=>JSON.parse(p.raw).records),...j.pending];
function ready(f,t,role='arm'){f.frame(t,{role});f.setNow(t);f.nodes.ready.onclick();for(let n=t;n<=t+2100;n+=100)f.frame(n,{role});}
const f=await fixture();assert.equal(f.nodes.start.disabled,false);await f.nodes.start.onclick();f.xr.inputSources=[f.hand()];f.frame(2900);assert.equal(f.uploads.length,0);
f.frame(3000);let j=await f.journal();assert.equal(allRows(j).filter(r=>r.kind==='hand').length,0);ready(f,3100);for(let t=5300;t<=5800;t+=100)f.frame(t);j=await f.journal();const rows=allRows(j).filter(r=>r.kind==='hand');assert.equal(rows[0].joints.length,25);assert.equal(rows[0].role,'arm');assert.equal(rows[0].fit.used.length,20);assert.ok(rows[0].fit.rms_m<.02);assert.ok(rows.every(r=>r.admission.accepted&&r.admission.policy_sha256==='gate-hash'));assert.ok(f.painted.some(t=>String(t).startsWith('LIVE: ARM')));
f.nodes.mode.onclick();ready(f,5900,'dock');for(let t=8100;t<=10200;t+=100)f.frame(t,{role:'dock'});f.nodes.measure.onclick();j=await f.journal();const dock=Object.values(j.docks)[0];assert.equal(dock.dock,'nest');assert.equal(dock.still,true);assert.equal(dock.scale,1);assert.equal(Object.keys(dock.fit.residual_m).length,20);assert.ok(allRows(j).some(r=>r.kind==='dock'));
f.resets.reset();f.frame(10300);assert.match(f.nodes.stale.textContent,/STALE: nest/);assert.equal((await f.journal()).reference.generation,1);ready(f,13400,'dock');for(let t=15600;t<=16100;t+=100)f.frame(t,{role:'dock'});j=await f.journal();assert.ok(allRows(j).some(r=>r.kind==='hand'&&r.reference.generation===1));await f.nodes.stop.onclick();assert.equal(f.ended,1);assert.equal((await f.journal()).acknowledged,(await f.journal()).packets.length);
const bad=await fixture({uploadFailure:true});await bad.nodes.start.onclick();bad.xr.inputSources=[bad.hand()];for(let t=3000;t<=3500;t+=100)bad.frame(t);j=await bad.journal();assert.match(j.failure,/network failure/);assert.equal(bad.ended,1);assert.ok(j.packets.length>0);
const corrupt=await fixture({badReceipt:true});await corrupt.nodes.start.onclick();corrupt.xr.inputSources=[corrupt.hand()];for(let t=3000;t<=3500;t+=100)corrupt.frame(t);assert.match((await corrupt.journal()).failure,/receipt mismatch/);
const invalid=await fixture();await invalid.nodes.start.onclick();invalid.xr.inputSources=[invalid.hand()];for(let t=3000;t<=3600;t+=100)invalid.frame(t,{invalid:true});for(let t=3700;t<=4200;t+=100)invalid.frame(t,{emulated:true});invalid.xr.inputSources.push(invalid.hand());for(let t=4300;t<=4800;t+=100)invalid.frame(t);assert.equal(allRows(await invalid.journal()).filter(r=>r.kind==='hand').length,0);await invalid.nodes.stop.onclick();
const late=await fixture({lateStart:true});const start=late.nodes.start.onclick();await pause();await late.nodes.stop.onclick();late.finishStart();await start;assert.equal(late.uploads.length,0);assert.ok(late.stops.length>=2);
const reload=await fixture({phase:'active'});assert.equal(reload.nodes.start.disabled,true);
const deadline=await fixture();await deadline.nodes.start.onclick();deadline.timers.find(t=>t.ms===300000).f();await pause();assert.equal(deadline.ended,1);
console.log('Actual client + renderer headless harness: streaming, fits, dock, reset/stale, receipts, failures, late Start, deadline and source omission pass');
const trail=await fixture({movesText:'{"command":[1,2,3],"reply":{},"grip":[0,1,-1],"rms_m":0.001,"frames":20,"still":true,"wall":1}\n{"unfinished"'});trail.nodes.bindMoves.checked=true;await trail.nodes.start.onclick();await pause();trail.frame(3100);assert.match(trail.nodes.status.textContent,/1 observed moves/);trail.resets.reset();trail.frame(3200);assert.match(trail.nodes.status.textContent,/0 observed moves/);await trail.nodes.stop.onclick();
const unbound=await fixture({movesText:'{"grip":[0,1,-1]}\n'});await unbound.nodes.start.onclick();await pause();unbound.frame(3100);assert.match(unbound.nodes.status.textContent,/0 observed moves/);await unbound.nodes.stop.onclick();
// Controller UI: gaze must arm; a stale select cannot switch role.
const control=await fixture();await control.nodes.start.onclick();const rc={handedness:'right',profiles:['controller'],targetRayMode:'tracked-pointer',gripSpace:{}};control.xr.inputSources=[rc];
control.frame(3100);const v=[-.4583333333,-.35,-1.25],len=Math.hypot(...v),d=v.map(x=>x/len),scale=Math.sqrt(2*(1-d[2])),q=[d[1]/scale,-d[0]/scale,0,scale/2];
for(let t=3200;t<=4100;t+=100)control.frame(t,{headQ:q});control.events.select({inputSource:rc});control.frame(4200);assert.match(control.nodes.status.textContent,/LIVE: DOCK/);await control.nodes.stop.onclick();
console.log('Move-log binding, truncated tail, reset invalidation and gaze/controller action pass');

// Hidden/blurred pauses must preserve the run, but never a dock window or armed UI.
const interrupted=await fixture();await interrupted.nodes.start.onclick();interrupted.xr.inputSources=[interrupted.hand()];interrupted.frame(3000);interrupted.nodes.mode.onclick();
ready(interrupted,3100,'dock');
interrupted.setNow(5210);interrupted.xr.visibilityState='visible-blurred';interrupted.events.visibilitychange();interrupted.events.visibilitychange();
assert.equal(interrupted.ended,0);assert.match(interrupted.nodes.status.textContent,/TRACKING INTERRUPTION x1/);
interrupted.nodes.mode.onclick();interrupted.nodes.measure.onclick();interrupted.xr.visibilityState='hidden';interrupted.events.visibilitychange();interrupted.frame(5230,{role:'dock'});
let ij=await interrupted.journal();const handCount=()=>[...ij.packets.flatMap(p=>JSON.parse(p.raw).records),...ij.pending].filter(r=>r.kind==='hand').length;
const before=handCount(),drawsBefore=interrupted.worldDraws.length;interrupted.frame(5240,{role:'dock'});assert.equal(interrupted.worldDraws.length,drawsBefore);assert.deepEqual(ij.docks,{});assert.equal(ij.events.filter(e=>e.type==='tracking-interruption-begin').length,1);
interrupted.setNow(5290);interrupted.xr.visibilityState='visible';interrupted.events.visibilitychange();interrupted.nodes.measure.onclick();assert.deepEqual((await interrupted.journal()).docks,{});
interrupted.frame(5300,{role:'dock'});assert.match(interrupted.nodes.status.textContent,/LIVE: DOCK/);assert.ok(interrupted.painted.some(t=>String(t).includes('TRACKING INTERRUPTION x1')));
assert.ok(interrupted.painted.includes('Done = abort and restart if thorough'));
ready(interrupted,5400,'dock');for(let t=7600;t<=9700;t+=100)interrupted.frame(t,{role:'dock'});interrupted.nodes.measure.onclick();ij=await interrupted.journal();
assert.ok(handCount()>before);assert.ok(Object.keys(ij.docks).length===1);
const ie=ij.events.find(e=>e.type==='tracking-interruption-end');assert.equal(ie.duration_ms,80);assert.equal(ie.state,'visible');assert.ok(Number.isFinite(ie.wallclock_ms));
const resumed=[...ij.packets.flatMap(p=>JSON.parse(p.raw).records),...ij.pending].filter(r=>r.kind==='hand'&&r.monotonic_ms>=7400);
assert.ok(resumed.length>=15);assert.ok(resumed.every(r=>r.tracking_interruption_count===1&&r.visibility==='visible'));assert.ok(ij.packets.every(p=>p.ack));
// Frame path detects a missed event. A short interruption also clears fresh gaze.
interrupted.xr.visibilityState='hidden';interrupted.frame(9710);interrupted.xr.visibilityState='visible';interrupted.frame(9790,{role:'dock'});ij=await interrupted.journal();assert.equal(ij.events.filter(e=>e.type==='tracking-interruption-begin').length,2);
interrupted.xr.visibilityState='hidden';interrupted.events.visibilitychange();await interrupted.nodes.stop.onclick();assert.equal((await interrupted.journal()).stopReason,'Operator Done');
const pausedControl=await fixture();await pausedControl.nodes.start.onclick();pausedControl.xr.inputSources=[rc];pausedControl.frame(3100);for(let t=3200;t<=4100;t+=100)pausedControl.frame(t,{headQ:q});
pausedControl.setNow(4110);pausedControl.xr.visibilityState='hidden';pausedControl.events.visibilitychange();pausedControl.setNow(4120);pausedControl.xr.visibilityState='visible';pausedControl.events.visibilitychange();pausedControl.events.select({inputSource:rc});pausedControl.frame(4130,{headQ:q});assert.match(pausedControl.nodes.status.textContent,/LIVE: ARM/);await pausedControl.nodes.stop.onclick();
const hiddenDeadline=await fixture();await hiddenDeadline.nodes.start.onclick();hiddenDeadline.xr.visibilityState='hidden';hiddenDeadline.events.visibilitychange();hiddenDeadline.timers.find(t=>t.ms===300000).f();assert.equal((await hiddenDeadline.journal()).stopReason,'Capture deadline');hiddenDeadline.xr.visibilityState='visible';hiddenDeadline.events.visibilitychange();hiddenDeadline.frame(300100);assert.equal(hiddenDeadline.ended,1);
console.log('Arm interruption regression: continuation, indexed events, warning paint, fresh dock window, receipts, cleared gaze, hidden Done and original deadline pass');

// Visibility may already be hidden when Start settles; recovery cannot renew its deadline.
const startsHidden=await fixture({lateStart:true});const hiddenStart=startsHidden.nodes.start.onclick();await pause();startsHidden.xr.visibilityState='hidden';startsHidden.finishStart();await hiddenStart;
assert.equal(startsHidden.ended,0);assert.equal((await startsHidden.journal()).events.filter(e=>e.type==='tracking-interruption-begin').length,1);
startsHidden.setNow(300001);startsHidden.xr.visibilityState='visible';startsHidden.events.visibilitychange();assert.equal((await startsHidden.journal()).stopReason,'Capture deadline');
const resetPaused=await fixture();await resetPaused.nodes.start.onclick();resetPaused.xr.visibilityState='hidden';resetPaused.events.visibilitychange();resetPaused.resets.reset();assert.equal(resetPaused.ended,0);assert.equal((await resetPaused.journal()).reference.generation,1);await resetPaused.nodes.stop.onclick();
console.log('Initial hidden Start, resumed-expired deadline and real reset while paused pass');

const rejected=await fixture();await rejected.nodes.start.onclick();rejected.xr.inputSources=[rejected.hand()];ready(rejected,3000);let jr=await rejected.journal();const count=allRows(jr).filter(r=>r.kind==='hand').length;
rejected.frame(5200,{curl:.10});rejected.frame(5300);jr=await rejected.journal();assert.equal(allRows(jr).filter(r=>r.kind==='hand').length,count);assert.ok(jr.events.some(e=>e.type==='hand_fiducial-gate'&&e.reason.includes('shape mismatch')));assert.ok(jr.events.filter(e=>e.type==='hand_fiducial-gate').every(e=>!e.joints));
ready(rejected,5400);jr=await rejected.journal();const beforeMove=allRows(jr).filter(r=>r.kind==='hand').length;rejected.frame(7600,{offset:.02});rejected.frame(7700,{offset:.02});jr=await rejected.journal();assert.equal(allRows(jr).filter(r=>r.kind==='hand').length,beforeMove);assert.ok(jr.events.some(e=>e.reason?.includes('Not settled')));await rejected.nodes.stop.onclick();
console.log('Stationary admission: explicit Ready, timeout + window, full rigid shape, curled thumb, immediate motion and diagnostic-only refusals pass');
