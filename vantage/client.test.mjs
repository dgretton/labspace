import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
import {wireGeometry,current} from './resource-view.mjs';
const pause=()=>new Promise(r=>setTimeout(r,5));
const jointNames=['wrist',...['metacarpal','phalanx-proximal','phalanx-distal','tip'].map(n=>`thumb-${n}`),...['index','middle','ring','pinky'].flatMap(n=>['metacarpal','phalanx-proximal','phalanx-intermediate','phalanx-distal','tip'].map(j=>`${n}-finger-${j}`))];
const wire={points_local_m:{a:[0,0,0],b:[1,1,-1],c:[0,1,0]},segments:[['a','b'],['b','c']],residual_mm:{a:3,deck_BR:95},run:'supplied-run'};
const T=[[1,0,0,.3],[0,1,0,.4],[0,0,1,-.5],[0,0,0,1]],reference={id:'r',generation:0,type:'local-floor'},estimate={session:'s',reference,T_quest_vantage:T,nullity:0,solver_status:'STATIONARY'};
assert.ok(current(estimate,'s',reference));assert.equal(wireGeometry(wire,estimate,'s',reference)[0].vertices[0],.3);
assert.deepEqual(wireGeometry(wire,estimate,'s',{...reference,generation:1}),[]);assert.deepEqual(wireGeometry(wire,{...estimate,nullity:1},'s',reference),[]);
async function fixture({badReceipt=false,networkFailure=false,phase='preparing',lateStart=false,noXR=false}={}){
 const nodes=Object.fromEntries(['start','view','site','mode','capture','feature','done','exit','export','sessionMode','overview','provenance','circularity','residuals','alignment','status','details','canvas'].map(k=>[k,{disabled:false,value:'immersive-ar',textContent:'',appendChild(){}}]));nodes.start.disabled=true;
 const events={},resets={},uploads=[],downloads=[],timers=[],painted=[],stops=[];let callback,now=0,ended=0,finishStart,config;
 const identity=Array.from({length:16},(_,i)=>+(i%5===0));
 const p=(v=[0,1.6,0])=>({transform:{position:{x:v[0],y:v[1],z:v[2]},orientation:{x:0,y:0,z:0,w:1},matrix:identity,inverse:{matrix:identity}},emulatedPosition:false});
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),requestAnimationFrame:f=>callback=f,updateRenderState(){},end:async()=>{ended++;events.end?.();}};
 const ctx={fillRect(){},fillText(t){painted.push(t);},beginPath(){},moveTo(){},lineTo(){},stroke(){}};
 const gl=new Proxy({getShaderParameter:()=>true,getProgramParameter:()=>true,makeXRCompatible:async()=>{},getAttribLocation:()=>0},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;nodes.overview.getContext=()=>ctx;nodes.overview.width=1050;nodes.overview.height=330;
 const env=vm.createContext({console,crypto:webcrypto,TextEncoder,Float32Array,AbortSignal,Date,Blob,JSON,Error,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});return timers.length;},clearTimeout(){},XRWebGLLayer:class{},URL:{createObjectURL:b=>{downloads.push(b);return 'blob:test';},revokeObjectURL(){}},document:{getElementById:k=>nodes[k],createElement:tag=>tag==='canvas'?{getContext:()=>ctx}:{click(){},appendChild(){}}},navigator:{xr:noXR?null:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-ar');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor','hand-tracking']);return xr;}}},fetch:async(path,opt)=>{
  let out;if(path==='/session')out={session:'s',phase,duration_s:300};
  else if(path==='/resource')out={wire,sites:{'site-a':[0,0,0],'site-b':[.1,0,0]},guide:['box_FTL','box_FTR'],config_sha256:'hash',wire_sha256:'wire-hash',source_runs:{},circularity:'Same-data reconstruction',tip:{handedness:'left',profiles:['test-controller']},tip_sha256:'tip-hash',tip_accepted:true};
  else if(path==='/estimate')out={session:'s',phase,result:config?{...estimate,reference:config.reference,rms_m:.01,iterations:2,revision:1,conditional_covariance:null}:null,busy:false};
  else if(path==='/start'){config=JSON.parse(opt.body).configuration;if(lateStart)await new Promise(r=>finishStart=r);phase='active';out={...JSON.parse(opt.body),duration_s:300};}
  else if(path==='/stop'){stops.push(JSON.parse(opt.body));out={phase:'closed'};}
  else if(path==='/events')out={};
  else if(path==='/ingest'){const b=JSON.parse(opt.body);uploads.push(b);if(networkFailure)throw Error('network failure');out={session:b.session,owner:b.owner,seq:b.seq,records:b.records.length,sha256:badReceipt?'bad':createHash('sha256').update(opt.body).digest('hex')};}
  else throw Error(`Unexpected ${path}`);return {ok:true,json:async()=>out};
 }});
 const modules=new Map();async function load(url){if(!modules.has(url))modules.set(url,fs.readFile(new URL(url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env,identifier:url})));return modules.get(url);}
 const entry=await load(new URL('./client.mjs',import.meta.url).href);await entry.link((name,ref)=>load(name.startsWith('./shared/')?new URL('../demo/lab-transfer/'+name.slice(9),import.meta.url).href:name==='./stream.mjs'?new URL('../demo/arm-view/stream.mjs',import.meta.url).href:new URL(name,ref.identifier).href));await entry.evaluate();await pause();
 const hand=(side='left')=>({handedness:side,profiles:['hand'],targetRayMode:'tracked-pointer',hand:new Map(jointNames.map((name,i)=>[name,{name,i,side}]))});
 function frame(t,{invalid=false,emulated=false}={}){now=t;const head=p();head.views=[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}];callback(t,{session:xr,getViewerPose:()=>head,getPose:()=>p([.1,.2,-.3]),getJointPose:s=>({...p([s.i*.003+Math.sin(t)*.0001,1+s.i*.001,-.5]),radius:invalid?0:.01,emulatedPosition:emulated})});}
 async function journal(){for(let i=0;i<12;i++)await pause();nodes.export.onclick();return JSON.parse(await downloads.at(-1).text());}
 return {nodes,xr,events,resets,uploads,timers,painted,frame,hand,journal,stops,finishStart:()=>finishStart?.(),get ended(){return ended;}};
}
const f=await fixture();assert.match(f.nodes.provenance.textContent,/wire-hash/);assert.ok(f.painted.includes('Front · x / y'));await f.nodes.start.onclick();f.xr.inputSources=[f.hand()];f.frame(3100);f.nodes.view.onclick();for(let t=3200;t<=6300;t+=100)f.frame(t);let j=await f.journal();let rows=j.packets.flatMap(p=>JSON.parse(p.raw).records);assert.ok(rows.filter(r=>r.kind==='hand').length>=20);assert.equal(rows.find(r=>r.kind==='hand').joints.length,25);assert.equal(rows.find(r=>r.kind==='hand').site_id,'site-a');
f.nodes.site.onclick();f.frame(6400);assert.match(f.nodes.status.textContent,/site-b/);const count=(await f.journal()).packets.flatMap(p=>JSON.parse(p.raw).records).filter(r=>r.kind==='hand').length;for(let t=6500;t<=7000;t+=100)f.frame(t);assert.equal((await f.journal()).packets.flatMap(p=>JSON.parse(p.raw).records).filter(r=>r.kind==='hand').length,count);
f.nodes.mode.onclick();f.xr.inputSources=[{handedness:'left',profiles:['test-controller'],targetRayMode:'tracked-pointer',gripSpace:{}}];f.nodes.capture.onclick();f.frame(7100);j=await f.journal();rows=j.packets.flatMap(p=>JSON.parse(p.raw).records);assert.equal(rows.find(r=>r.kind==='point').feature,'box_FTL');assert.equal(rows.find(r=>r.kind==='point').tip_sha256,'tip-hash');f.resets.reset();await pause();assert.equal(f.ended,1);assert.match((await f.journal()).stopReason,/Reference reset/);
for(const opt of [{badReceipt:true},{networkFailure:true}]){const b=await fixture(opt);await b.nodes.start.onclick();b.xr.inputSources=[b.hand()];b.frame(3100);b.nodes.view.onclick();for(let t=3200;t<=4700;t+=100)b.frame(t);j=await b.journal();assert.ok(j.failure);assert.equal(b.ended,1);assert.ok(j.packets.length);}
const late=await fixture({lateStart:true});const start=late.nodes.start.onclick();await pause();await late.nodes.exit.onclick();late.finishStart();await start;assert.equal(late.uploads.length,0);assert.ok(late.stops.length>=2);
const passive=await fixture({phase:'active',noXR:true});assert.equal(passive.nodes.start.disabled,true);assert.equal(passive.stops.length,0);assert.match(passive.nodes.status.textContent,/Read-only/);
const deadline=await fixture();await deadline.nodes.start.onclick();deadline.timers.find(t=>t.ms===300000).f();await pause();assert.equal(deadline.ended,1);
const missing=await fixture();await missing.nodes.start.onclick();missing.xr.inputSources=[missing.hand()];missing.frame(3100);missing.nodes.view.onclick();missing.frame(3200,{emulated:true});for(let t=3300;t<=4700;t+=100)missing.frame(t);assert.equal((await missing.journal()).packets.flatMap(p=>JSON.parse(p.raw).records).filter(r=>r.kind==='hand').length>0,true); // Claude 2026-12-07: a <1 s dropout no longer ends the view
await missing.nodes.done.onclick();
console.log('Labspace Vantage real-client/renderer: resource inspection, site/view gates, hand/probe raw receipts, reset, missing/emulated source, late Start, deadline, failure export and passive view pass');
