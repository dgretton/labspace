import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
const pause=()=>new Promise(r=>setTimeout(r,5));
async function fixture({lateStart=false,uploadFailure=false,referenceFailure=false,phase='preparing'}={}) {
 const nodes=Object.fromEntries(['mode','cal','planeFirst','start','capture','plane','stop','exit','export','status','canvas'].map(k=>[k,{disabled:false,value:'stylus',checked:false,textContent:''}]));nodes.start.disabled=true;
 const events={},resets={},uploads=[],downloads=[],timers=[],stops=[];let callback,now=0,ended=0,finishStart;
 const identity=Array.from({length:16},(_,i)=>i%5===0?1:0);
 const pose=()=>({transform:{position:{x:.1,y:1,z:-.4},orientation:{x:0,y:0,z:0,w:1},matrix:identity,inverse:{matrix:identity}},emulatedPosition:false});
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>{if(referenceFailure)throw Error('no reference');return {addEventListener:(k,f)=>resets[k]=f};},requestAnimationFrame:f=>callback=f,updateRenderState(){},end:async()=>{ended++;events.end?.();}};
 let clear=0;const gl=new Proxy({clear:()=>clear++,getShaderParameter:()=>true,getProgramParameter:()=>true,makeXRCompatible:async()=>{},getAttribLocation:()=>0},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
 const env=vm.createContext({console,crypto:webcrypto,TextEncoder,Float32Array,AbortSignal,Date,Blob,JSON,Error,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});return timers.length;},clearTimeout(){},XRWebGLLayer:class{},URL:{createObjectURL:b=>{downloads.push(b);return 'blob:fixture';},revokeObjectURL(){}},document:{getElementById:k=>nodes[k],createElement:tag=>tag==='canvas'?{getContext:()=>({fillRect(){},fillText(){}})}:{click(){}}},navigator:{xr:{isSessionSupported:async()=>true,requestSession:async(mode,options)=>{assert.equal(mode,'immersive-vr');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor','hand-tracking']);return xr;}}},fetch:async(path,opt)=>{
  let out;if(path==='/session')out={session:'s',phase,duration_s:180};
  else if(path==='/start'){if(lateStart)await new Promise(r=>finishStart=r);const b=JSON.parse(opt.body);out={...b,duration_s:180};}
  else if(path==='/stop'){stops.push(JSON.parse(opt.body));out={phase:'closed'};}
  else if(path==='/ingest'){const b=JSON.parse(opt.body);uploads.push(b);if(uploadFailure)throw Error('network failure');out={session:b.session,owner:b.owner,seq:b.seq,sha256:createHash('sha256').update(opt.body).digest('hex')};}
  else throw Error('Unexpected request');return {ok:true,json:async()=>out};
 }});
 const modules=new Map();async function load(n){if(modules.has(n))return modules.get(n);const m=new vm.SourceTextModule(await fs.readFile(new URL(n,import.meta.url),'utf8'),{context:env});modules.set(n,m);await m.link(load);return m;}
 await (await load('./client.mjs')).evaluate();
 function frame(t,{handPoseIndex=t,invalidHand=false}={}){now=t;const viewer=pose();viewer.views=[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}];callback(t,{session:xr,getViewerPose:()=>viewer,getPose:()=>pose(),getJointPose:space=>({...pose(),transform:{...pose().transform,position:{x:space.i*.01+handPoseIndex*.0001,y:1,z:-.4}},radius:invalidHand?0:.01})});}
 const controller=()=>({handedness:'left',profiles:['fixture'],targetRayMode:'tracked-pointer',gripSpace:{},gamepad:{buttons:[]}});
 async function journal(){for(let i=0;i<12;i++)await pause();nodes.export.onclick();return JSON.parse(await downloads.at(-1).text());}
 const names=['wrist',...['metacarpal','phalanx-proximal','phalanx-distal','tip'].map(n=>`thumb-${n}`),...['index','middle','ring','pinky'].flatMap(n=>['metacarpal','phalanx-proximal','phalanx-intermediate','phalanx-distal','tip'].map(j=>`${n}-finger-${j}`))];
 const hand=()=>({handedness:'right',profiles:['hand'],targetRayMode:'tracked-pointer',hand:new Map(names.map((n,i)=>[n,{i}]))});
 return {nodes,xr,events,resets,uploads,timers,frame,hand,controller,journal,finishStart:()=>finishStart?.(),stops,get ended(){return ended;},get clears(){return clear;}};
}
const f=await fixture();assert.equal(f.nodes.start.disabled,false);assert.equal(f.uploads.length,0);await f.nodes.start.onclick();f.xr.inputSources=[f.controller()];f.frame(2999);f.nodes.capture.onclick();f.frame(3000);assert.equal(f.uploads.length,0);f.nodes.capture.onclick();f.frame(3010);await pause();let j=await f.journal();assert.equal(j.packets.length,1);let row=JSON.parse(j.packets[0].raw).records[0];assert.equal(row.feature,'front-left');assert.equal(row.point_m,null);assert.equal(row.raw.grip.position_m[1],1);assert.equal(row.reference.generation,0);
f.resets.reset({transform:null});await pause();j=await f.journal();assert.equal(j.stopReason,'Reference reset after acquisition');assert.equal(f.ended,1);f.frame(4000);assert.equal(f.uploads.length,1);
const early=await fixture();await early.nodes.start.onclick();early.xr.inputSources=[early.controller()];early.frame(2000);early.resets.reset({transform:null});early.frame(4999);early.nodes.capture.onclick();early.frame(5000);assert.equal(early.uploads.length,0);early.nodes.capture.onclick();early.frame(5010);await pause();assert.equal(early.uploads[0].records[0].reference.generation,1);await early.nodes.stop.onclick();
const late=await fixture({lateStart:true});const starting=late.nodes.start.onclick();for(let i=0;i<8;i++)await pause();late.xr.inputSources=[late.controller()];late.frame(200000);assert.ok(late.clears>0);assert.equal(late.uploads.length,0);await late.nodes.stop.onclick();late.finishStart();await starting;late.frame(200100);assert.equal(late.uploads.length,0);assert.ok(late.stops.length>0);
const fail=await fixture({uploadFailure:true});await fail.nodes.start.onclick();fail.xr.inputSources=[fail.controller()];fail.frame(3000);fail.nodes.capture.onclick();fail.frame(3010);const failed=await fail.journal();assert.equal(failed.acknowledged,0);assert.equal(failed.packets.length,1);assert.match(failed.failure,/network failure/);assert.equal(fail.ended,1);
const ambiguous=await fixture();await ambiguous.nodes.start.onclick();ambiguous.xr.inputSources=[ambiguous.controller(),ambiguous.controller()];ambiguous.frame(3000);ambiguous.nodes.capture.onclick();ambiguous.frame(3600);ambiguous.xr.inputSources=[ambiguous.controller()];ambiguous.frame(3700);assert.equal(ambiguous.uploads.length,0);await ambiguous.nodes.stop.onclick();assert.ok((await ambiguous.journal()).events.some(e=>e.type==='capture-not-recorded'));
const deadline=await fixture();await deadline.nodes.start.onclick();deadline.timers.find(t=>t.ms===180000).f();await pause();assert.equal((await deadline.journal()).stopReason,'Capture deadline');
const noRef=await fixture({referenceFailure:true});await noRef.nodes.start.onclick();assert.equal(noRef.ended,1);assert.equal(noRef.uploads.length,0);
const reload=await fixture({phase:'active'});assert.equal(reload.nodes.start.disabled,true);
const pivot=await fixture();pivot.nodes.mode.value='pivot';await pivot.nodes.start.onclick();pivot.xr.inputSources=[pivot.controller()];pivot.frame(3000);pivot.nodes.capture.onclick();pivot.frame(3010);for(let t=3110;t<=48010;t+=100)pivot.frame(t);let pj=await pivot.journal();assert.equal(pj.stopReason,'Pivot complete');assert.equal(pj.packets.flatMap(p=>JSON.parse(p.raw).records).length+pj.pending.length,450);assert.ok(pj.events.some(e=>e.type==='pivot-complete'));
console.log('Actual client: point/settle/reset, delayed Start cancellation, upload retention, ambiguous source, deadline, setup failure, no rejoin and pivot completion passed.');
const sourceModule=await import('./point.mjs');
assert.deepEqual(sourceModule.transformPoint({position_m:[1,2,3],quaternion_xyzw:[0,0,Math.SQRT1_2,Math.SQRT1_2]},[1,0,0]).map(x=>Math.round(x)),[1,3,3]);
assert.throws(()=>sourceModule.calibration({pose_source:'OVRPlugin',status:'needs_review'},'left',['fixture']));
assert.equal(sourceModule.pose({emulatedPosition:true}),null);
console.log('Quaternion boundary, incompatible calibration and emulated pose guards passed.');

const finger=await fixture();finger.nodes.mode.value='finger';await finger.nodes.start.onclick();finger.xr.inputSources=[finger.hand()];finger.frame(3000);finger.nodes.capture.onclick();finger.frame(3010,{invalidHand:true});finger.frame(3600,{handPoseIndex:3000});assert.equal(finger.uploads.length,0);finger.nodes.capture.onclick();finger.frame(3610);await pause();let fj=await finger.journal();let fr=JSON.parse(fj.packets[0].raw).records[0];assert.equal(fr.raw.joints.length,25);assert.equal(fr.use,'coarse-visual-only');assert.equal(fr.calibration,null);await finger.nodes.stop.onclick();
console.log('Actual coarse-hand path retains 25 joints and omits malformed/held samples.');

assert.deepEqual(sourceModule.transformPoint({position_m:[1,2,3],quaternion_xyzw:[0,0,Math.SQRT1_2*.999,Math.SQRT1_2*.999]},[1,0,0]).map(x=>Math.round(x)),[1,3,3]);
