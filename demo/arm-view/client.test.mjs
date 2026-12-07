import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
import {models} from './geometry.mjs';
const arm=JSON.parse(await fs.readFile(new URL('../lab-transfer/nominal-arm-hand-20261205.json',import.meta.url))),solo=JSON.parse(await fs.readFile(new URL('../lab-transfer/nominal-solo-rig-20261203.json',import.meta.url))),model=models(arm,solo);
const pause=()=>new Promise(r=>setTimeout(r,5));
const names=['wrist',...['metacarpal','phalanx-proximal','phalanx-distal','tip'].map(n=>`thumb-${n}`),...['index','middle','ring','pinky'].flatMap(n=>['metacarpal','phalanx-proximal','phalanx-intermediate','phalanx-distal','tip'].map(j=>`${n}-finger-${j}`))];
async function fixture({uploadFailure=false,lateStart=false,phase='preparing',oldDocks=[],movesText='',badReceipt=false}={}){
 const nodes=Object.fromEntries(['names','sessionMode','bindMoves','start','mode','measure','dock','target','stop','exit','export','status','stale','canvas'].map(k=>[k,{disabled:false,value:'',checked:false,textContent:''}]));Object.assign(nodes.names,{value:'nest,dock-b'});nodes.sessionMode.value='immersive-vr';nodes.start.disabled=true;
 const events={},resets={},uploads=[],downloads=[],timers=[],painted=[],stops=[];let callback,now=0,ended=0,finishStart;
 const identity=Array.from({length:16},(_,i)=>+(i%5===0));
 const pose=(p=[0,1.6,0])=>({transform:{position:{x:p[0],y:p[1],z:p[2]},orientation:{x:0,y:0,z:0,w:1},matrix:identity,inverse:{matrix:identity}},emulatedPosition:false});
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),requestAnimationFrame:f=>callback=f,updateRenderState(){},end:async()=>{ended++;events.end?.();}};
 const gl=new Proxy({getShaderParameter:()=>true,getProgramParameter:()=>true,makeXRCompatible:async()=>{},getAttribLocation:()=>0},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
 const env=vm.createContext({console,crypto:webcrypto,TextEncoder,Float32Array,AbortSignal,Date,Blob,JSON,Error,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});return timers.length;},clearTimeout(){},XRWebGLLayer:class{},URL:{createObjectURL:b=>{downloads.push(b);return 'blob:fixture';},revokeObjectURL(){}},document:{getElementById:k=>nodes[k],createElement:tag=>tag==='canvas'?{getContext:()=>({fillRect(){},fillText(text){painted.push(text);}})}:{click(){}}},navigator:{xr:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-vr');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor','hand-tracking']);return xr;}}},fetch:async(path,opt)=>{
  let out;if(path==='/session')out={session:'s',phase,duration_s:300};
  else if(path==='/models')out={arm,solo,arm_sha256:'arm-hash',solo_sha256:'solo-hash'};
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
 function frame(t,{role='arm',invalid=false,emulated=false,repeat=false,headQ=null}={}){now=t;const viewer=pose();if(headQ)viewer.transform.orientation={x:headQ[0],y:headQ[1],z:headQ[2],w:headQ[3]};viewer.views=[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}];callback(t,{session:xr,getViewerPose:()=>viewer,getJointPose:space=>{const p=model[role][space.name]??[space.i*.002,0,0];return {...pose(p.map((v,k)=>v+[.3,1,-.7][k]+(repeat?0:.0001*Math.sin(t)))),radius:invalid?0:.01,emulatedPosition:emulated};}});}
 async function journal(){for(let i=0;i<16;i++)await pause();nodes.export.onclick();return JSON.parse(await downloads.at(-1).text());}
 return {nodes,xr,events,resets,uploads,painted,timers,frame,hand,journal,finishStart:()=>finishStart?.(),stops,get ended(){return ended;}};
}
const f=await fixture();assert.equal(f.nodes.start.disabled,false);await f.nodes.start.onclick();const hand=f.hand();f.xr.inputSources=[hand];f.frame(2900);assert.equal(f.uploads.length,0);
for(let t=3000;t<=3500;t+=100)f.frame(t);let j=await f.journal();assert.equal(j.packets.length,1);const rows=JSON.parse(j.packets[0].raw).records;assert.equal(rows[0].joints.length,25);assert.equal(rows[0].role,'arm');assert.equal(rows[0].fit.used.length,20);assert.ok(rows[0].fit.rms_m<1e-9);assert.ok(f.painted.some(t=>String(t).startsWith('LIVE: ARM')));
f.nodes.mode.onclick();for(let t=3600;t<=5800;t+=100)f.frame(t,{role:'dock'});f.nodes.measure.onclick();j=await f.journal();const dock=Object.values(j.docks)[0];assert.equal(dock.dock,'nest');assert.equal(dock.still,true);assert.equal(dock.scale,1);assert.equal(Object.keys(dock.fit.residual_m).length,20);assert.ok(j.packets.some(p=>JSON.parse(p.raw).records.some(r=>r.kind==='dock')));
f.resets.reset();f.frame(5900);assert.match(f.nodes.stale.textContent,/STALE: nest/);assert.equal((await f.journal()).reference.generation,1);for(let t=8900;t<=9400;t+=100)f.frame(t);j=await f.journal();assert.ok(j.packets.flatMap(p=>JSON.parse(p.raw).records).some(r=>r.kind==='hand'&&r.reference.generation===1));await f.nodes.stop.onclick();assert.equal(f.ended,1);assert.equal((await f.journal()).acknowledged,(await f.journal()).packets.length);
const bad=await fixture({uploadFailure:true});await bad.nodes.start.onclick();bad.xr.inputSources=[bad.hand()];for(let t=3000;t<=3500;t+=100)bad.frame(t);j=await bad.journal();assert.match(j.failure,/network failure/);assert.equal(bad.ended,1);assert.ok(j.packets.length>0);
const corrupt=await fixture({badReceipt:true});await corrupt.nodes.start.onclick();corrupt.xr.inputSources=[corrupt.hand()];for(let t=3000;t<=3500;t+=100)corrupt.frame(t);assert.match((await corrupt.journal()).failure,/receipt mismatch/);
const invalid=await fixture();await invalid.nodes.start.onclick();invalid.xr.inputSources=[invalid.hand()];for(let t=3000;t<=3600;t+=100)invalid.frame(t,{invalid:true});for(let t=3700;t<=4200;t+=100)invalid.frame(t,{emulated:true});invalid.xr.inputSources.push(invalid.hand());for(let t=4300;t<=4800;t+=100)invalid.frame(t);assert.equal(invalid.uploads.length,0);await invalid.nodes.stop.onclick();
const late=await fixture({lateStart:true});const start=late.nodes.start.onclick();await pause();await late.nodes.stop.onclick();late.finishStart();await start;assert.equal(late.uploads.length,0);assert.ok(late.stops.length>=2);
const reload=await fixture({phase:'active'});assert.equal(reload.nodes.start.disabled,true);
const deadline=await fixture();await deadline.nodes.start.onclick();deadline.timers.find(t=>t.ms===300000).f();await pause();assert.equal(deadline.ended,1);
console.log('Actual client + renderer headless harness: streaming, fits, dock, reset/stale, receipts, failures, late Start, deadline and source omission pass');
const trail=await fixture({movesText:'{"command":[1,2,3],"reply":{},"grip":[0,1,-1],"rms_m":0.001,"frames":20,"still":true,"wall":1}\n{"unfinished"'});trail.nodes.bindMoves.checked=true;await trail.nodes.start.onclick();await pause();trail.frame(3100);assert.match(trail.nodes.status.textContent,/1 observed moves/);trail.resets.reset();trail.frame(3200);assert.match(trail.nodes.status.textContent,/0 observed moves/);await trail.nodes.stop.onclick();
const unbound=await fixture({movesText:'{"grip":[0,1,-1]}\n'});await unbound.nodes.start.onclick();await pause();unbound.frame(3100);assert.match(unbound.nodes.status.textContent,/0 observed moves/);await unbound.nodes.stop.onclick();
// Controller UI: gaze must arm; a stale select cannot switch role.
const control=await fixture();await control.nodes.start.onclick();const rc={handedness:'right',profiles:['controller'],targetRayMode:'tracked-pointer',gripSpace:{}};control.xr.inputSources=[rc];
control.frame(3100);const v=[-.44,-.35,-1.25],len=Math.hypot(...v),d=v.map(x=>x/len),scale=Math.sqrt(2*(1-d[2])),q=[d[1]/scale,-d[0]/scale,0,scale/2];
for(let t=3200;t<=4100;t+=100)control.frame(t,{headQ:q});control.events.select({inputSource:rc});control.frame(4200);assert.match(control.nodes.status.textContent,/LIVE: DOCK/);await control.nodes.stop.onclick();
console.log('Move-log binding, truncated tail, reset invalidation and gaze/controller action pass');
