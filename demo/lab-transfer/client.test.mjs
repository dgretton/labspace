import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
const pause=()=>new Promise(r=>setTimeout(r,5));
async function fixture({arSupported=false,arFailure=false,lateAr=false,duration=180,lateStart=false,uploadFailure=false,eventFailure=false,referenceFailure=false,exitErrorOnce=false,bridgePlan=null,phase='preparing'}={}) {
 const nodes=Object.fromEntries(['mode','cal','planeFirst','start','capture','plane','redo','stop','exit','export','status','canvas','hand_fiducial','divots'].map(k=>[k,{disabled:false,value:'stylus',checked:false,textContent:''}]));nodes.start.disabled=true;
 const events={},resets={},uploads=[],diagnostics=[],downloads=[],timers=[],stops=[],painted=[];let callback,now=0,ended=0,finishStart,finishAr;const sessionRequests=[];
 const identity=Array.from({length:16},(_,i)=>i%5===0?1:0);
 const pose=()=>({transform:{position:{x:.1,y:1,z:-.4},orientation:{x:0,y:0,z:0,w:1},matrix:identity,inverse:{matrix:identity}},emulatedPosition:false});
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>{if(referenceFailure)throw Error('no reference');return {addEventListener:(k,f)=>resets[k]=f};},requestAnimationFrame:f=>callback=f,updateRenderState(){},end:async()=>{ended++;if(exitErrorOnce&&ended===1)throw Error('exit failed');events.end?.();}};
 let clear=0;const gl=new Proxy({clear:()=>clear++,getShaderParameter:()=>true,getProgramParameter:()=>true,makeXRCompatible:async()=>{},getAttribLocation:()=>0},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
 const env=vm.createContext({console,crypto:webcrypto,TextEncoder,Float32Array,AbortSignal,Date,Blob,JSON,Error,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});return timers.length;},clearTimeout(){},XRWebGLLayer:class{},URL:{createObjectURL:b=>{downloads.push(b);return 'blob:fixture';},revokeObjectURL(){}},document:{getElementById:k=>nodes[k],createElement:tag=>tag==='canvas'?{getContext:()=>({fillRect(){},fillText(text){painted.push(text);}})}:{click(){}}},navigator:{xr:{isSessionSupported:async mode=>mode==='immersive-ar'?arSupported:true,requestSession:async(mode,options)=>{sessionRequests.push(mode);if(mode==='immersive-ar'){if(lateAr)await new Promise(r=>finishAr=r);if(arFailure)throw Error('AR unavailable');}assert.deepEqual(Array.from(options.requiredFeatures),['local-floor','hand-tracking']);return xr;}}},fetch:async(path,opt)=>{
  let out;if(path==='/session')out={session:'s',phase,duration_s:duration,bridge_plan:bridgePlan,bridge_plan_sha256:bridgePlan?'fixture-plan-hash':null};
  else if(path==='/start'){if(lateStart)await new Promise(r=>finishStart=r);const b=JSON.parse(opt.body);out={...b,duration_s:duration};}
  else if(path==='/stop'){stops.push(JSON.parse(opt.body));out={phase:'closed'};}
  else if(path==='/events'){const b=JSON.parse(opt.body);diagnostics.push(b);if(eventFailure)throw Error('event link failure');out={session:b.session,owner:b.owner,seq:b.seq,sha256:createHash('sha256').update(opt.body).digest('hex')};}
  else if(path==='/ingest'){const b=JSON.parse(opt.body);uploads.push(b);if(uploadFailure)throw Error('network failure');out={session:b.session,owner:b.owner,seq:b.seq,sha256:createHash('sha256').update(opt.body).digest('hex')};}
  else throw Error('Unexpected request');return {ok:true,json:async()=>out};
 }});
 const modules=new Map();function load(n){if(!modules.has(n))modules.set(n,fs.readFile(new URL(n,import.meta.url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env})));return modules.get(n);}
 const entry=await load('./client.mjs');await entry.link(load);await entry.evaluate();
 function frame(t,{handPoseIndex=t,invalidHand=false,interaction=false,pinch=false,pinchDistance=null,leftOut=false,headQ=null}={}){now=t;const viewer=pose();if(headQ)viewer.transform.orientation={x:headQ[0],y:headQ[1],z:headQ[2],w:headQ[3]};viewer.views=[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}];callback(t,{session:xr,getViewerPose:()=>viewer,getPose:()=>pose(),getJointPose:space=>{let p={x:space.i*.01+handPoseIndex*.0001,y:1,z:-.4};if(interaction){p=space.side==='left'?{x:.1+space.i*.003,y:leftOut?-.5:.8,z:-.8}:{x:.3+space.i*.003+t*.0000001,y:.9,z:-.85};if(space.side==='right'&&space.name==='index-finger-tip')p={x:.4,y:.9,z:-.85};if(space.side==='left'&&space.name==='thumb-tip')p={x:.15,y:.8,z:-.8};if(space.side==='left'&&space.name==='index-finger-tip')p={x:.15+(pinchDistance??(pinch?.01:.06)),y:.8,z:-.8};}return {...pose(),transform:{...pose().transform,position:p},radius:invalidHand?0:.01};}});}
 const controller=()=>({handedness:'left',profiles:['fixture'],targetRayMode:'tracked-pointer',gripSpace:{},gamepad:{buttons:[]}});
 async function journal(){for(let i=0;i<12;i++)await pause();nodes.export.onclick();return JSON.parse(await downloads.at(-1).text());}
 const names=['wrist',...['metacarpal','phalanx-proximal','phalanx-distal','tip'].map(n=>`thumb-${n}`),...['index','middle','ring','pinky'].flatMap(n=>['metacarpal','phalanx-proximal','phalanx-intermediate','phalanx-distal','tip'].map(j=>`${n}-finger-${j}`))];
 const hand=(side='right')=>({handedness:side,profiles:['hand'],targetRayMode:'tracked-pointer',hand:new Map(names.map((n,i)=>[n,{i,name:n,side}]))});
 return {nodes,xr,events,resets,painted,uploads,diagnostics,timers,frame,hand,controller,journal,setNow:t=>now=t,finishStart:()=>finishStart?.(),stops,finishAr:()=>finishAr?.(),sessionRequests,get ended(){return ended;},get clears(){return clear;}};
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

const gated=await fixture();gated.nodes.mode.value='finger';await gated.nodes.start.onclick();gated.xr.inputSources=[gated.hand('right'),gated.hand('left')];
for(let t=3000;t<=3500;t+=50)gated.frame(t,{interaction:true,pinch:true});assert.equal(gated.uploads.length,0);
for(let t=3600;t<=4700;t+=50)gated.frame(t,{interaction:true});
gated.frame(4750,{interaction:true,pinch:true});gated.frame(4850,{interaction:true,pinch:true});await pause();assert.equal(gated.uploads.length,1);
for(let t=4900;t<=5500;t+=50)gated.frame(t,{interaction:true,pinch:true});assert.equal(gated.uploads.length,1);
gated.nodes.redo.onclick();await pause();let gj=await gated.journal();assert.equal(JSON.parse(gj.packets[1].raw).records[0].kind,'selection');assert.equal(JSON.parse(gj.packets[1].raw).records[0].target_id,JSON.parse(gj.packets[0].raw).records[0].id);
for(let t=5600;t<=6700;t+=50)gated.frame(t,{interaction:true});gated.frame(6750,{interaction:true,pinch:true});gated.frame(6850,{interaction:true,pinch:true});await pause();assert.equal(gated.uploads.at(-1).records[0].feature,'front-left');
const direction=[.366,-.35,-1.25],norm=Math.hypot(...direction),d=direction.map(x=>x/norm),s=Math.sqrt(2*(1-d[2])),q=[d[1]/s,-d[0]/s,0,s/2];
for(let t=7000;t<=8000;t+=50)gated.frame(t,{interaction:true,headQ:q});gated.frame(8050,{interaction:true,pinch:true,headQ:q});gated.frame(8150,{interaction:true,pinch:true,headQ:q});await pause();gj=await gated.journal();assert.equal(gj.stopReason,'Operator Done');assert.equal(gj.eventAck,gj.eventPackets.length);assert.equal(gj.eventFailure,null);assert.ok(gated.diagnostics.some(x=>x.event.type==='pinch-rejected'));assert.ok(gated.diagnostics.some(x=>x.event.type==='final-state'));assert.equal(gated.ended,1);
console.log('Actual client: held-pinch rejection, deliberate capture, immutable redo/replacement, gaze-and-pinch Done and streamed final events passed.');

const eventFail=await fixture({eventFailure:true});await eventFail.nodes.start.onclick();eventFail.events.inputsourceschange({added:[],removed:[]});const ej=await eventFail.journal();assert.match(ej.eventFailure,/event link failure/);assert.equal(ej.eventAck,0);assert.ok(ej.events.length>0);assert.equal(ej.stopReason,'Event stream failed; export fallback needed');assert.equal(eventFail.ended,1);
console.log('Event delivery failure stops capture and retains the fallback journal.');

// Persistent capture state reaches the actual renderer, including after a second point.
const feedback=await fixture();feedback.nodes.mode.value='finger';await feedback.nodes.start.onclick();feedback.xr.inputSources=[feedback.hand()];
feedback.frame(3000);feedback.nodes.capture.onclick();feedback.frame(3010);await pause();
feedback.nodes.capture.onclick();feedback.frame(3020);await pause();
assert.ok(feedback.painted.includes('FL ✓'));assert.ok(feedback.painted.includes('FR ✓'));
assert.ok(feedback.painted.includes('FL ✓     FR ✓     BR →     BL ○'));
assert.ok(feedback.painted.includes('NEXT: back-right'));
feedback.nodes.redo.onclick();feedback.painted.length=0;feedback.frame(3030);
assert.ok(feedback.painted.includes('FL ✓     FR →     BR ○     BL ○'));
assert.ok(!feedback.painted.includes('FR ✓'));
feedback.nodes.capture.onclick();feedback.frame(3040);await pause();
const fb=await feedback.journal();const fbRows=fb.packets.flatMap(p=>JSON.parse(p.raw).records);
assert.equal(fbRows[2].target_id,fbRows[1].id);assert.notEqual(fbRows[3].id,fbRows[1].id);
feedback.resets.reset({transform:null});await pause();const draws=feedback.painted.length;feedback.frame(3050);assert.equal(feedback.painted.length,draws);
await feedback.nodes.exit.onclick();await feedback.nodes.exit.onclick();assert.equal(feedback.ended,1);assert.equal(feedback.nodes.exit.disabled,true);
assert.ok(!(await feedback.journal()).events.some(e=>e.type==='exit-error'));
assert.match(feedback.nodes.status.textContent,/Reference reset after acquisition/);
const natural=await fixture();await natural.nodes.start.onclick();natural.events.end();await pause();await natural.nodes.exit.onclick();assert.equal(natural.ended,0);assert.equal((await natural.journal()).stopReason,'XR ended');
const exitFail=await fixture({exitErrorOnce:true});await exitFail.nodes.start.onclick();await exitFail.nodes.stop.onclick();assert.match((await exitFail.journal()).exitFailure,/exit failed/);assert.equal(exitFail.nodes.exit.disabled,false);await exitFail.nodes.exit.onclick();await exitFail.nodes.exit.onclick();assert.equal(exitFail.ended,2);assert.equal(exitFail.nodes.exit.disabled,true);
assert.equal((await exitFail.journal()).events.filter(e=>e.type==='exit-error').length,1);
assert.equal(late.ended,1);
console.log('Actual feedback: persistent labels/progress, next cue, redo/replacement and reset clearing pass. Exit is idempotent after manual/natural/late-Start completion; genuine failure remains retained with explicit retry.');
const exiting=await fixture();await exiting.nodes.start.onclick();await Promise.all([exiting.nodes.exit.onclick(),exiting.nodes.exit.onclick()]);assert.equal(exiting.ended,1);assert.equal((await exiting.journal()).stopReason,'Operator Exit VR');assert.equal(exiting.nodes.capture.disabled,true);
console.log('Exit VR during acquisition stops sampling before the single shared end request.');

// Real client sees gradual pinches, band jitter and a second deliberate release.
const gradual=await fixture();gradual.nodes.mode.value='finger';await gradual.nodes.start.onclick();gradual.xr.inputSources=[gradual.hand('right'),gradual.hand('left')];
for(let t=3000;t<=4500;t+=50)gradual.frame(t,{interaction:true});
for(const [i,distance] of [.045,.035,.028,.020,...Array(11).fill(.030)].entries())gradual.frame(4500+(i+1)*1000/90,{interaction:true,pinchDistance:distance});
let hj=await gradual.journal();assert.equal(hj.packets.length,1);assert.equal(hj.acknowledged,1);
assert.equal(JSON.parse(hj.packets[0].raw).records[0].feature,'front-left');
assert.equal(hj.startReceipt.configuration.input_policy.pinch_semantics,'hold-state-in-band-v1');
assert.ok(!hj.events.some(e=>e.type==='pinch-rejected'));
for(let t=4700;t<=5100;t+=50)gradual.frame(t,{interaction:true,pinchDistance:.039});
assert.equal(gradual.uploads.length,1);
for(let t=5150;t<=5700;t+=50)gradual.frame(t,{interaction:true,pinchDistance:.045});
for(const [i,distance] of [.035,.028,.020,...Array(11).fill(.030)].entries())gradual.frame(5700+(i+1)*1000/90,{interaction:true,pinchDistance:distance});
hj=await gradual.journal();assert.equal(hj.packets.length,2);assert.equal(hj.acknowledged,2);
assert.equal(JSON.parse(hj.packets[1].raw).records[0].feature,'front-right');
await gradual.nodes.stop.onclick();hj=await gradual.journal();assert.equal(hj.eventAck,hj.eventPackets.length);assert.equal(hj.eventFailure,null);assert.equal(hj.pending.length,0);
console.log('Actual client: gradual 90 Hz pinch captures once through the band, held band does not repeat, deliberate release rearms, next label advances and receipts/policy are retained.');

const bridgePlan={format:'labspace-bridge-plan-v1',placements:[
 {id:'seat-a',site_id:'front',label:'Front site',track:17,grid_index:null,occupancy:'fixture print/glove',orientation:'unverified'},
 {id:'seat-b',site_id:'back',label:'Back site',track:17,grid_index:null,occupancy:'same declared print/glove, reseated',orientation:'unverified'}
]};
function lookAt(x){const v=[x,-.35,-1.25],n=Math.hypot(...v),d=v.map(a=>a/n),s=Math.sqrt(2*(1-d[2]));return [d[1]/s,-d[0]/s,0,s/2];}
const bf=await fixture({bridgePlan});bf.nodes.mode.value='finger';await bf.nodes.start.onclick();bf.xr.inputSources=[bf.hand()];bf.frame(3000);
bf.nodes.hand_fiducial.onclick();bf.nodes.capture.onclick();bf.frame(3010);await pause();
for(let i=1;i<7;i++){bf.nodes.capture.onclick();bf.frame(3010+i*10);await pause();}
assert.equal(bf.uploads.length,7);bf.nodes.hand_fiducial.onclick();
const left=bf.hand('left'),right=bf.hand('right');bf.xr.inputSources=[left,right];
for(let t=3100;t<=3900;t+=100)bf.frame(t,{headQ:lookAt(-.366)});
bf.events.select({inputSource:left});bf.frame(4000,{headQ:lookAt(-.366)});assert.equal(bf.uploads.length,7);
bf.events.select({inputSource:right});
for(let t=4100;t<=14000;t+=100)bf.frame(t,{headQ:lookAt(-.366)});
let bj=await bf.journal();let br=bj.packets.flatMap(p=>JSON.parse(p.raw).records);
assert.equal(br.filter(r=>r.kind==='hand_fiducial').length,89); // First valid frame at 4100; settles until 5100.
assert.ok(br.filter(r=>r.kind==='hand_fiducial').every(r=>r.raw.joints.length===25&&r.site_id==='front'&&r.source.handedness==='left'));
assert.equal(bj.events.filter(e=>e.type==='hand_fiducial-clip-end')[0].clip.reason,'Clip complete');
assert.equal(bj.events.find(e=>e.type==='bridge-begin').datum_point_ids.length,7);
assert.ok(bf.painted.includes('10 s view'));assert.ok(bf.painted.includes('Next site'));
// Replaced/ambiguous left inputs terminate only this clip and preserve its partial rows.
bf.events.select({inputSource:right});for(let t=14100;t<=15400;t+=100)bf.frame(t,{headQ:lookAt(-.366)});
bf.xr.inputSources=[left,bf.hand('left'),right];bf.frame(15500,{headQ:lookAt(-.366)});
bj=await bf.journal();assert.match(bj.events.filter(e=>e.type==='hand_fiducial-clip-end').at(-1).clip.reason,/ambiguous/);
// Next site needs a deliberate right control action, never an automatic identity guess.
bf.xr.inputSources=[left,right];for(let t=15600;t<=16400;t+=100)bf.frame(t,{headQ:lookAt(0)});bf.events.select({inputSource:right});
bj=await bf.journal();assert.equal(bj.events.filter(e=>e.type==='hand_fiducial-placement').at(-1).placement.id,'seat-b');
bf.nodes.capture.onclick();for(let t=16500;t<=17800;t+=100)bf.frame(t,{headQ:lookAt(0)});
bf.resets.reset({transform:null});bj=await bf.journal();assert.equal(bj.stopReason,'Reference reset after acquisition');
assert.equal(bj.events.filter(e=>e.type==='hand_fiducial-clip-end').at(-1).clip.reason,'Reference reset after acquisition');
assert.equal(bj.pending.length,0);assert.equal(bj.acknowledged,bj.packets.length);assert.equal(bj.eventAck,bj.eventPackets.length);
assert.ok(bj.packets.flatMap(p=>JSON.parse(p.raw).records).some(r=>r.kind==='hand_fiducial'&&r.placement_id==='seat-b'));
console.log('Actual bridge: datum prerequisite, explicit phase/right controls, bounded clips, raw left joints, ambiguity interruption, placement declarations and terminal reference reset pass.');

// Plane before divots requires two deliberate actions; Back recovers labels.
// Panel pinches operate with the measuring right hand absent.
const recover=await fixture({bridgePlan});recover.nodes.mode.value='finger';await recover.nodes.start.onclick();
const lh=recover.hand('left');recover.xr.inputSources=[lh];
for(let t=3000;t<=4500;t+=50)recover.frame(t,{interaction:true,headQ:lookAt(0)});
recover.frame(4550,{interaction:true,pinch:true,headQ:lookAt(0)});recover.frame(4650,{interaction:true,pinch:true,headQ:lookAt(0)});
let rj=await recover.journal();assert.equal(rj.events.filter(e=>e.type==='plane-confirm-request').length,1);assert.ok(!rj.events.some(e=>e.type==='operator-plane-mode'));
assert.ok(recover.painted.includes('Confirm plane'));assert.equal(rj.packets.length,0);
for(let t=4700;t<=5800;t+=50)recover.frame(t,{interaction:true,headQ:lookAt(0)});
recover.frame(5850,{interaction:true,pinch:true,headQ:lookAt(0)});recover.frame(5950,{interaction:true,pinch:true,headQ:lookAt(0)});
rj=await recover.journal();assert.equal(rj.events.filter(e=>e.type==='operator-plane-mode').length,1);assert.ok(recover.painted.includes('Back to divots'));
const rh=recover.hand('right');recover.xr.inputSources=[rh,lh];
for(let i=0;i<3;i++){recover.nodes.capture.onclick();recover.frame(6000+i*10);await pause();}
assert.deepEqual(recover.uploads.flatMap(p=>p.records).map(r=>r.feature),['plane-1','plane-2','plane-3']);
// A current right controller selects panel UI in finger mode, but cannot capture a grip as a fingertip.
const rc={...recover.controller(),handedness:'right'};recover.xr.inputSources=[rh,lh,rc];
for(let t=6100;t<=7000;t+=50)recover.frame(t,{interaction:true,headQ:lookAt(0)});
recover.events.select({inputSource:{...rc}}); // A lookalike not in inputSources is refused.
assert.equal((await recover.journal()).events.filter(e=>e.type==='operator-divot-mode').length,0);
recover.events.select({inputSource:rc});
for(let i=0;i<4;i++){recover.nodes.capture.onclick();recover.frame(7010+i*10);await pause();}
rj=await recover.journal();assert.deepEqual(rj.packets.flatMap(p=>JSON.parse(p.raw).records).map(r=>r.feature),['plane-1','plane-2','plane-3','front-left','front-right','back-right','back-left']);
assert.equal(rj.events.filter(e=>e.type==='operator-divot-mode').length,1);
assert.ok(recover.painted.includes('Bridge'));assert.ok(recover.painted.includes('FL ✓     FR ✓     BR ✓     BL ✓'));
const before=recover.uploads.length;recover.frame(7100);recover.events.select({inputSource:rc});recover.frame(7150);assert.equal(recover.uploads.length,before);
// Four-button panel targets Bridge separately from Plane. Stale aim and ambiguous controller are refused.
for(let t=7200;t<=8000;t+=50)recover.frame(t,{headQ:lookAt(.1375)});
recover.xr.inputSources=[rh,lh,rc,{...rc}];recover.events.select({inputSource:rc});assert.ok(!(await recover.journal()).events.some(e=>e.type==='bridge-begin'));
recover.xr.inputSources=[rh,lh,rc];recover.events.select({inputSource:rc});
rj=await recover.journal();assert.equal(rj.events.find(e=>e.type==='bridge-begin').datum_point_ids.length,7);
assert.equal(rj.startReceipt.configuration.point_selection,'independent-divot-plane-v1');
assert.equal(rj.startReceipt.configuration.panel_policy.grace_ms,1500);
await recover.nodes.stop.onclick();rj=await recover.journal();assert.equal(rj.eventAck,rj.eventPackets.length);assert.equal(rj.acknowledged,rj.packets.length);
// An unconfirmed or expired early Plane request never changes the next point.
const confirm=await fixture();confirm.nodes.mode.value='finger';await confirm.nodes.start.onclick();confirm.xr.inputSources=[confirm.hand()];confirm.frame(3000);
confirm.nodes.plane.onclick();confirm.nodes.capture.onclick();confirm.frame(3010);await pause();assert.equal(confirm.uploads[0].records[0].feature,'front-left');
confirm.nodes.plane.onclick();confirm.frame(8100);confirm.nodes.plane.onclick();confirm.nodes.capture.onclick();confirm.frame(8110);await pause();assert.equal(confirm.uploads[1].records[0].feature,'front-right');
confirm.nodes.plane.onclick();confirm.nodes.divots.onclick();confirm.nodes.capture.onclick();confirm.frame(8120);await pause();assert.equal(confirm.uploads[2].records[0].feature,'back-right');await confirm.nodes.stop.onclick();
const planeFirst=await fixture();planeFirst.nodes.mode.value='finger';planeFirst.nodes.planeFirst.checked=true;await planeFirst.nodes.start.onclick();planeFirst.xr.inputSources=[planeFirst.hand()];planeFirst.frame(3000);planeFirst.nodes.capture.onclick();planeFirst.frame(3010);await pause();planeFirst.nodes.divots.onclick();planeFirst.nodes.capture.onclick();planeFirst.frame(3020);await pause();assert.deepEqual(planeFirst.uploads.flatMap(p=>p.records).map(r=>r.feature),['plane-1','front-left']);await planeFirst.nodes.stop.onclick();
console.log('Actual panel recovery: left-only UI, confirmed early Plane, retained plane points, Back to missing divots, distinct Bridge, controller UI without source fallback, invalid controller rejection, policy and receipts pass.');

// No controller command may use a gaze result after frames stop, or after reset.
const stale=await fixture();stale.nodes.mode.value='finger';await stale.nodes.start.onclick();const sc={...stale.controller(),handedness:'right'};stale.xr.inputSources=[sc];
for(let t=3000;t<=3800;t+=50)stale.frame(t,{headQ:lookAt(.366)});
stale.setNow(4100);stale.events.select({inputSource:sc});assert.equal(stale.ended,0);
stale.frame(4150,{headQ:lookAt(.366)});stale.events.select({inputSource:sc});assert.equal(stale.ended,0);
for(let t=4200;t<=4900;t+=50)stale.frame(t,{headQ:lookAt(.366)});
stale.resets.reset({transform:null});stale.events.select({inputSource:sc});assert.equal(stale.ended,0);
await stale.nodes.stop.onclick();
console.log('Controller UI refuses stale gaze, a fresh frame after a gap, and settling after reference reset.');

const ar=await fixture({arSupported:true});await ar.nodes.start.onclick();let aj=await ar.journal();assert.deepEqual(ar.sessionRequests,['immersive-ar']);assert.equal(aj.startReceipt.configuration.xr_mode,'immersive-ar');assert.equal(aj.startReceipt.configuration.xr_fallback,null);await ar.nodes.stop.onclick();
const fallback=await fixture({arSupported:true,arFailure:true});await fallback.nodes.start.onclick();aj=await fallback.journal();assert.deepEqual(fallback.sessionRequests,['immersive-ar','immersive-vr']);assert.match(aj.startReceipt.configuration.xr_fallback,/AR unavailable/);await fallback.nodes.stop.onclick();
const cancelAR=await fixture({arSupported:true,arFailure:true,lateAr:true});const arStart=cancelAR.nodes.start.onclick();await pause();await cancelAR.nodes.stop.onclick();cancelAR.finishAr();await arStart;assert.deepEqual(cancelAR.sessionRequests,['immersive-ar']);assert.equal((await cancelAR.journal()).startReceipt,null);

const interrupted=await fixture();await interrupted.nodes.start.onclick();interrupted.xr.inputSources=[interrupted.controller()];interrupted.frame(3000);interrupted.nodes.capture.onclick();
interrupted.setNow(3010);interrupted.xr.visibilityState='visible-blurred';interrupted.events.visibilitychange();interrupted.events.visibilitychange();interrupted.nodes.capture.onclick();interrupted.frame(3020);assert.equal(interrupted.uploads.length,0);assert.equal(interrupted.ended,0);
interrupted.xr.visibilityState='hidden';interrupted.events.visibilitychange();interrupted.setNow(3090);interrupted.xr.visibilityState='visible';interrupted.events.visibilitychange();interrupted.frame(3100);assert.equal(interrupted.uploads.length,0); // No stale armed capture after even a short interruption.
interrupted.nodes.capture.onclick();interrupted.frame(3110);let ij=await interrupted.journal();let ir=ij.packets.flatMap(p=>JSON.parse(p.raw).records);assert.equal(ir.length,1);assert.equal(ir[0].tracking_interruption_count,1);assert.equal(ir[0].point_m,null); // Display guide is not calibration.
assert.equal(ij.events.filter(e=>e.type==='tracking-interruption-begin').length,1);assert.equal(ij.events.find(e=>e.type==='tracking-interruption-end').duration_ms,80);
assert.ok(interrupted.painted.some(s=>s.startsWith('TRACKING INTERRUPTION x1')));assert.ok(interrupted.painted.includes('Done = abort and restart if thorough'));assert.ok(interrupted.painted.includes('Reported tip guide only; capture calibration missing'));
// Callback polling also observes visibility if an event was missed.
interrupted.xr.visibilityState='hidden';interrupted.frame(3200);interrupted.xr.visibilityState='visible';interrupted.frame(3250);ij=await interrupted.journal();assert.equal(ij.events.filter(e=>e.type==='tracking-interruption-begin').length,2);
interrupted.resets.reset({transform:null});ij=await interrupted.journal();assert.equal(ij.stopReason,'Reference reset after acquisition');

const hiddenDeadline=await fixture({duration:900});await hiddenDeadline.nodes.start.onclick();hiddenDeadline.xr.visibilityState='hidden';hiddenDeadline.events.visibilitychange();assert.equal(hiddenDeadline.ended,0);hiddenDeadline.timers.find(t=>t.ms===900000).f();assert.equal((await hiddenDeadline.journal()).stopReason,'Capture deadline');hiddenDeadline.xr.visibilityState='visible';hiddenDeadline.events.visibilitychange();hiddenDeadline.frame(900100);assert.equal(hiddenDeadline.uploads.length,0);
const ip=await fixture();ip.nodes.mode.value='pivot';await ip.nodes.start.onclick();ip.xr.inputSources=[ip.controller()];ip.frame(3000);ip.nodes.capture.onclick();ip.frame(3010);ip.frame(3110);ip.setNow(3120);ip.xr.visibilityState='hidden';ip.events.visibilitychange();assert.equal(ip.ended,0);ip.xr.visibilityState='visible';ip.setNow(3130);ip.events.visibilitychange();ip.nodes.capture.onclick();ip.frame(50000);let ipj=await ip.journal();assert.equal(ipj.events.filter(e=>e.type==='pivot-interrupted').length,1);assert.ok(!ipj.events.some(e=>e.type==='pivot-complete'));assert.equal(ipj.packets.flatMap(p=>JSON.parse(p.raw).records).length,2);await ip.nodes.stop.onclick();

const shortClip=await fixture({bridgePlan});await shortClip.nodes.start.onclick();shortClip.xr.inputSources=[shortClip.controller()];shortClip.frame(3000);for(let i=0;i<7;i++){shortClip.nodes.capture.onclick();shortClip.frame(3010+i*10);await pause();}shortClip.nodes.hand_fiducial.onclick();shortClip.xr.inputSources=[shortClip.hand('left'),shortClip.hand('right')];shortClip.nodes.capture.onclick();for(let t=3100;t<=4300;t+=100)shortClip.frame(t);shortClip.setNow(4310);shortClip.xr.visibilityState='visible-blurred';shortClip.events.visibilitychange();shortClip.setNow(4350);shortClip.xr.visibilityState='visible';shortClip.events.visibilitychange();shortClip.frame(4400);let cj=await shortClip.journal();assert.equal(cj.events.filter(e=>e.type==='hand_fiducial-clip-end').at(-1).clip.reason,'Tracking interruption');assert.equal(shortClip.ended,0);const clipRowsBefore=cj.packets.flatMap(p=>JSON.parse(p.raw).records).length;for(let t=4500;t<=15000;t+=100)shortClip.frame(t);cj=await shortClip.journal();assert.equal(cj.packets.flatMap(p=>JSON.parse(p.raw).records).length,clipRowsBefore);shortClip.nodes.capture.onclick();shortClip.frame(15100);assert.equal((await shortClip.journal()).events.filter(e=>e.type==='hand_fiducial-clip-begin').length,2);await shortClip.nodes.stop.onclick();
console.log('Actual client: AR preference/fallback/cancel, visibility interruption receipt events, persistent painted warnings, raw-only guide, short-clip/pivot interruption, no hidden acquisition or stale actions, reset and 900-second deadline pass.');
