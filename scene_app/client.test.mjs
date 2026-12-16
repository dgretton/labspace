import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
import {SceneView} from './state.mjs';
import {hand as birdHand} from './interaction.test.mjs';
import {FIT_JOINTS} from '../demo/lab-view/bird.mjs';
import {SpatialView,geometry,pickRay,translated,bounds,displayPoint,pickReach,Orbit,displayedOriginals} from './spatial.mjs';
const replies=JSON.parse(await fs.readFile(process.argv[2],'utf8'));
const appState=JSON.parse(await fs.readFile(process.argv[3],'utf8'));
const spatialReplies=JSON.parse(await fs.readFile(process.argv[4],'utf8'));
const revisionReplies=JSON.parse(await fs.readFile(process.argv[5],'utf8'));
const siteReplies=JSON.parse(await fs.readFile(process.argv[6],'utf8'));
const captureReplies=JSON.parse(await fs.readFile(process.argv[7],'utf8'));
const pagedReplies=JSON.parse(await fs.readFile(process.argv[8],'utf8'));
const setupReplies=JSON.parse(await fs.readFile(process.argv[9],'utf8'));
const comparisonReplies=JSON.parse(await fs.readFile(process.argv[10],'utf8'));
const templateReplies=JSON.parse(await fs.readFile(process.argv[11],'utf8'));
const jointSetupReplies=JSON.parse(await fs.readFile(process.argv[12],'utf8'));
const overlayReplies=JSON.parse(await fs.readFile(process.argv[13],'utf8'));
const placementsSetupReplies=JSON.parse(await fs.readFile(process.argv[14],'utf8'));
const allSpatial=[...overlayReplies.spatial,...comparisonReplies.overlays,comparisonReplies.empty_overlay,...templateReplies.spatial,...comparisonReplies.spatial,comparisonReplies.prior,...pagedReplies.pages,...Object.values(spatialReplies).flat(),...revisionReplies.spatial,...siteReplies.spatial,...captureReplies.spatial];
const clone=structuredClone,pause=()=>new Promise(r=>setTimeout(r,5));
const appModel=new SceneView();appModel.accept(appState,0);assert.ok(appModel.calculation(0));
const model=new SceneView();model.accept(replies.first,0);
assert.equal(model.posterior(0).best,'a');
model.accept(replies.revised,1000);assert.equal(model.posterior(1000).best,'b');
model.accept(replies.offline,2000);assert.equal(model.posterior(2000).evidence_scope,'local-only');assert.equal(model.calculation(2000),null);
model.accept(replies.restored,3000);assert.equal(model.posterior(3000).best,'b');
assert.equal(model.posterior(9000),null);assert.equal(model.calculation(9000),null);
model.accept(replies.denied,10000);assert.equal(model.posterior(10000),null);assert.equal(model.calculation(10000),null);
model.accept(replies.resumed,11000);assert.equal(model.posterior(11000).best,'b');
for(const mutate of [v=>v.binding.scene_sha256='a'.repeat(64),v=>v.posterior.probabilities.a=-1,v=>v.posterior.input_sha256='a'.repeat(64),v=>v.calculation.snapshot.input_sha256='b'.repeat(64)]){const value=clone(replies.revised);mutate(value);assert.throws(()=>model.accept(value,12000));}
model.accept(replies.revised,13000,6000);assert.equal(model.posterior(13000),null);
model.fail('offline');assert.equal(model.value,null);

async function fixture(initial=replies.first,uuids=[],setupMode=false){
 const setupData=typeof setupMode==='object'?setupMode:setupReplies;
 const html=await fs.readFile(new URL('./index.html',import.meta.url),'utf8');
 const ids=[...html.matchAll(/id="([^"]+)"/g)].map(m=>m[1]);
 const node=()=>({textContent:'',className:'',style:{},dataset:{},addEventListener(){},getBoundingClientRect:()=>({left:0,top:0}),disabled:false,children:[],files:[],setAttribute(k,v){this[k]=v;},appendChild(n){this.children.push(n);},append(...n){this.children.push(...n);},replaceChildren(...n){this.children=n;}});
 const nodes=Object.fromEntries(ids.map(id=>[id,node()]));nodes.xrMode.value='immersive-ar';
 const timers=[],intervals=[],requests=[],painted=[],events={},resets={};let now=0,callback,ended=0,fail=false,current=initial,draws=0,revisionLoss=false,jointPose=null,rightJoints=null,holdCapture=false,finishCapture=null,spatialTransform=v=>v;
 const ctx={fillRect(){},fillText(t){painted.push(t);},beginPath(){},moveTo(){},lineTo(){},stroke(){},arc(){},fill(){}};nodes.sceneCanvas.getContext=()=>ctx;nodes.pointCanvas.getContext=()=>ctx;nodes.directionCanvas.getContext=()=>ctx;
 const gl=new Proxy({drawArrays(){draws++;},getShaderParameter:()=>true,getProgramParameter:()=>true,getAttribLocation:()=>0,makeXRCompatible:async()=>{}},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),updateRenderState(){},requestAnimationFrame:f=>callback=f,end:async()=>{ended++;events.end?.();}};
 const env=vm.createContext({console,JSON,Error,Date,URLSearchParams,Float32Array,Uint8Array,TextDecoder,TextEncoder,crypto:{subtle:webcrypto.subtle,randomUUID:()=>uuids.shift()??revisionReplies.request.operation_id},btoa:s=>Buffer.from(s,'binary').toString('base64'),AbortSignal,structuredClone,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});},setInterval:f=>intervals.push(f),XRWebGLLayer:class{},document:{getElementById:id=>nodes[id],createElement:tag=>tag==='canvas'?{getContext:()=>ctx}:node()},navigator:{xr:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-ar');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor']);return xr;}}},fetch:async(path,options={})=>{requests.push({path,options});if(fail)throw Error('offline');if(path==='/state')return new Response(JSON.stringify(current));if(path.startsWith('/spatial?')){const q=new URL('http://test'+path).searchParams;const value=allSpatial.find(v=>v.basis_sha256===q.get('basis')&&v.context.key===q.get('context')&&v.condition===q.get('condition')&&v.offset===Number(q.get('offset'))&&(v.projection?.target.key??null)===q.get('target')&&(v.overlay?.offset??null)===(q.has('target_offset')?Number(q.get('target_offset')):null));if(!value)throw Error('No actual spatial reply');return new Response(JSON.stringify(spatialTransform(value)));}if(path==='/session')return new Response(JSON.stringify({token:'explicit-test-token'}));if(path==='/observations'){assert.equal(options.method,'POST');assert.equal(options.headers['X-Labspace-Token'],'explicit-test-token');return new Response(JSON.stringify({added:true,sha256:'c'.repeat(64)}));}if(path==='/packets'){const value=JSON.parse(options.body),raw=Buffer.from(value.packet_base64,'base64');assert.equal(options.headers['Content-Type'],'application/json');return new Response(JSON.stringify({accepted:true,added:Object.keys(value.uncertainties).length,selected:Object.keys(value.uncertainties).length,sha256:createHash('sha256').update(raw).digest('hex')}));}if(path==='/capture-scene'){assert.ok(setupMode);assert.deepEqual(JSON.parse(options.body),setupData.proposal);return new Response(JSON.stringify(setupData.preview));}if(path==='/configuration'){assert.deepEqual(JSON.parse(options.body),setupMode?setupData.preview.request:revisionReplies.request);if(revisionLoss){revisionLoss=false;throw Error('Lost durable acknowledgement');}return new Response(JSON.stringify(setupMode?setupData.ack:revisionReplies.ack));}if(path==='/xr-observations'&&holdCapture)return await new Promise(resolve=>{finishCapture=()=>{const d=JSON.parse(options.body);resolve(new Response(JSON.stringify({accepted:true,added:true,sha256:createHash('sha256').update(options.body).digest('hex'),frame:d.profile.frame,group:d.profile.group,reference:d.sample.reference,generation:d.sample.generation,native_time_ns:String(Math.round(d.sample.callback_timestamp_ms*1e6)),id:'fixture-ack'})));};});if(path==='/resume')return new Response(JSON.stringify({resumed:true}));throw Error('Unexpected route');}});
 const modules=new Map();async function load(url){if(!modules.has(url))modules.set(url,fs.readFile(new URL(url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env,identifier:url})));return modules.get(url);}
 const entry=await load(new URL('./app.mjs',import.meta.url).href);await entry.link((name,ref)=>load(name.startsWith('./shared/')?new URL('../demo/lab-transfer/'+name.slice(9),import.meta.url).href:new URL(name,ref.identifier).href));await entry.evaluate();await pause();
 const identity=Array.from({length:16},(_,i)=>+(i%5===0));
 function frame(t,q=[0,0,0,1]){now=t;const matrix=[...identity];matrix[13]=1.6;const head={transform:{position:{x:0,y:1.6,z:0},orientation:{x:q[0],y:q[1],z:q[2],w:q[3]},matrix},views:[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}]};callback(t,{session:xr,getViewerPose:()=>head,getJointPose(name){if(name?.right){const p=rightJoints?.[name.name];return p?{emulatedPosition:false,transform:{position:{x:p[0],y:p[1],z:p[2]}}}:null;}if(!jointPose)throw Error('No capture');return jointPose(name);},getPose(){throw Error('No capture');}});}
 return {nodes,xr,events,resets,requests,painted,frame,timers,intervals,setSpatialTransform:f=>spatialTransform=f,setJoints:f=>jointPose=f,setRightJoints:v=>rightJoints=v,setHoldCapture:v=>holdCapture=v,finishCapture:()=>finishCapture?.(),setFail:v=>fail=v,setReply:v=>current=v,setRevisionLoss:v=>revisionLoss=v,get ended(){return ended;},get draws(){return draws;}};
}
const f=await fixture();assert.match(f.nodes.best.textContent,/a$/);assert.match(f.nodes.calculation.textContent,/Solver/);assert.equal(f.requests.filter(r=>r.path==='/state').length,1);
await f.nodes.enter.onclick();f.frame(0);assert.ok(f.painted.includes('Working interpretation: a'));assert.equal(f.requests.filter(r=>r.path==='/state').length,1);
f.xr.visibilityState='hidden';f.events.visibilitychange();const draws=f.draws;f.frame(100);assert.equal(f.draws,draws);
f.xr.visibilityState='visible';f.events.visibilitychange();f.resets.reset();f.frame(200);assert.match(f.nodes.xrStatus.textContent,/Scene evidence unchanged/);
f.setReply(replies.revised);await f.timers.at(-1).f();assert.match(f.nodes.best.textContent,/b$/);
f.setFail(true);await f.timers.at(-1).f();assert.equal(f.nodes.best.textContent,'No current interpretation');assert.match(f.nodes.calculation.textContent,/No current/);
f.setFail(false);f.setReply(replies.resumed);await f.timers.at(-1).f();assert.match(f.nodes.best.textContent,/b$/);
assert.ok(f.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
f.nodes.measurement.files=[{size:4,arrayBuffer:async()=>new Uint8Array([1,2,3,4]).buffer}];await f.nodes.submit.onclick();assert.match(f.nodes.ack.textContent,/Durably queued/);assert.equal(f.requests.filter(r=>r.path==='/observations').length,1);
await f.nodes.resume.onclick();assert.equal(f.requests.filter(r=>r.path==='/resume').length,1);
const files={packetFile:' original packet bytes ',receiptFile:' original receipt bytes ',uncertaintyFile:JSON.stringify({'row-1':{explicit:'declaration'}})};
for(const [id,text] of Object.entries(files)){const bytes=new TextEncoder().encode(text);f.nodes[id].files=[{size:bytes.length,arrayBuffer:async()=>bytes.buffer}];}
f.nodes.packetSession.value='acquisition';f.nodes.packetOwner.value='owner';await f.nodes.submitPacket.onclick();
assert.match(f.nodes.packetAck.textContent,/1 newly queued \/ 1 selected/);
const submission=f.requests.find(r=>r.path==='/packets'),envelope=JSON.parse(submission.options.body);
assert.equal(Buffer.from(envelope.packet_base64,'base64').toString(),files.packetFile);assert.equal(Buffer.from(envelope.receipt_base64,'base64').toString(),files.receiptFile);
const count=f.requests.length;f.nodes.packetOwner.value='';await f.nodes.submitPacket.onclick();assert.match(f.nodes.packetAck.textContent,/Supply expected/);assert.equal(f.requests.length,count);
f.nodes.packetOwner.value='owner';f.setFail(true);await f.nodes.submitPacket.onclick();assert.match(f.nodes.packetAck.textContent,/no automatic retry/);f.setFail(false);
assert.equal(f.requests.filter(r=>r.path==='/packets').length,1);
const right={handedness:'right',profiles:['test-controller']};f.xr.inputSources=[right];
const direction=[.37,-.35,-1.25],length=Math.hypot(...direction),unit=direction.map(v=>v/length),scale=Math.sqrt(2*(1-unit[2])),q=[unit[1]/scale,-unit[0]/scale,0,scale/2];
for(let t=300;t<=1300;t+=100)f.frame(t,q);f.events.select({inputSource:right});await pause();assert.equal(f.ended,1);
assert.deepEqual(model.panel(13000).controls,['exit']);
console.log('Actual HTTP states -> independent posterior UI/shared renderer: revision, outage/local-only, recovery, permissions, age/basis refusal, explicit ingress, XR lifecycle and no acquisition/effects pass.');

// Actual spatial replies retain originals, expose alternatives and clear on stale basis.
const viewState=new SceneView();viewState.accept(replies.first,0);const spatial=new SpatialView();
const first=spatialReplies.first.find(v=>v.condition==='a');spatial.accept(first,viewState,0,0);
assert.equal(spatial.current(viewState,0).points[0].time_ns,first.points[0].time_ns);
const drawing=geometry(first,first.points[0].id);assert.ok(drawing.geometry.some(g=>g.color[0]===1&&g.color[1]===1));
const offset=[1,2,3],moved=translated(drawing,offset);for(let i=0;i<drawing.geometry[0].vertices.length;i++)assert.equal(moved.geometry[0].vertices[i],drawing.geometry[0].vertices[i]+offset[i%3]);
const point=first.points[0].point;assert.equal(pickRay(first,[point[0],point[1],point[2]+1],[0,0,-1]),first.points[0].id);assert.ok(bounds(first).radius>0);
viewState.accept(replies.revised,10);assert.equal(spatial.current(viewState,10),null);
const revised=spatialReplies.revised.find(v=>v.condition==='b');spatial.accept(revised,viewState,10,0);assert.equal(spatial.current(viewState,10).best,'b');
for(const mutate of [v=>v.binding.scope='different-domain',v=>v.basis_sha256='f'.repeat(64),v=>v.context.generation++,v=>v.points[0].point=[null,0,0],v=>v.points[0].time_ns=123,v=>v.frame_pose.reference='wrong',v=>v.geometry_sha256='e'.repeat(64)]){const bad=clone(revised);mutate(bad);assert.throws(()=>spatial.accept(bad,viewState,10,0));}
assert.equal(spatial.current(viewState,6000),null);viewState.accept(replies.denied,20);assert.equal(spatial.current(viewState,20),null);
assert.match(f.nodes.spatialStatus.textContent,/sensor\/frame/);
f.nodes.sceneCondition.value='a';await f.nodes.sceneCondition.onchange();await pause();assert.ok(f.requests.at(-1).path.includes('condition=a'));assert.equal(f.requests.filter(r=>r.path==='/observations').length,1);
console.log('Spatial original coordinates, conditional alternatives, picking, desktop orbit/shared XR geometry, exact frame/basis, stale/permission clearing and read-only inspection pass.');

// Current application identity stays fixed while explicitly accepted models advance.
const revisions=new SceneView();revisions.accept(revisionReplies.states.before,0);
revisions.expectConfiguration(revisionReplies.ack);assert.equal(revisions.value,null);
assert.throws(()=>revisions.accept(revisionReplies.states.before,1),/history changed/);
revisions.accept(revisionReplies.states.after,2);assert.equal(revisions.posterior(2).used_count,8);
const badRevision=clone(revisionReplies.states.after);badRevision.configuration.revision_sha256='f'.repeat(64);assert.throws(()=>revisions.accept(badRevision,3));
revisions.accept(revisionReplies.states.denied,4);assert.equal(revisions.posterior(4),null);
revisions.accept(revisionReplies.states.resumed,5);assert.equal(revisions.configuration.revision,2);
const r=await fixture(revisionReplies.states.before),sceneText=JSON.stringify(revisionReplies.request.scene);
let finishRead;
r.nodes.sceneFile.files=[{size:sceneText.length,text:()=>new Promise(resolve=>{finishRead=resolve;})}];r.setRevisionLoss(true);
const applying=r.nodes.applyRevision.onclick();assert.equal(r.nodes.clearRevision.disabled,true);
r.nodes.clearRevision.onclick();await r.nodes.applyRevision.onclick();await r.nodes.retryRevision.onclick();assert.equal(r.requests.filter(x=>x.path==='/configuration').length,0);
finishRead(sceneText);await applying;assert.match(r.nodes.revisionAck.textContent,/unresolved/);assert.equal(r.requests.filter(x=>x.path==='/configuration').length,1);
await r.nodes.applyRevision.onclick();assert.equal(r.requests.filter(x=>x.path==='/configuration').length,1);
await r.nodes.retryRevision.onclick();assert.match(r.nodes.revisionAck.textContent,/durably accepted/);
const posts=r.requests.filter(x=>x.path==='/configuration');assert.equal(posts.length,2);assert.equal(posts[0].options.body,posts[1].options.body);
await r.timers.at(-1).f();assert.equal(r.nodes.best.textContent,'No current interpretation');
r.setReply(revisionReplies.states.after);await r.timers.at(-1).f();assert.match(r.nodes.best.textContent,/b$/);assert.match(r.nodes.revisionState.textContent,/revision 1/);
assert.ok(r.requests.every(x=>x.path==='/state'||x.path==='/session'||x.path==='/configuration'||x.path.startsWith('/spatial?')));
console.log('Actual revision HTTP replies -> scene update form, exact explicit retry, no automatic replay, immediate old-geometry clearing, rollback refusal and new-reference interpretation pass.');
const siteView=new SceneView();siteView.accept(siteReplies.states.revised,0);
assert.match(siteView.panel(0).feedback.title,/Position 1 → Rear/);
const malformed=clone(siteReplies.states.revised);Object.values(malformed.posterior.interpretation.positions)[0].probabilities.front=-1;
assert.throws(()=>siteView.accept(malformed,1),/position probabilities/);
const siteUI=await fixture(siteReplies.states.first);
assert.match(siteUI.nodes.positions.textContent,/Position 1 → Front/);
siteUI.setReply(siteReplies.states.revised);await siteUI.timers.at(-1).f();
assert.match(siteUI.nodes.positions.textContent,/Position 1 → Rear/);assert.match(siteUI.nodes.positions.textContent,/Position 2 → Front/);
assert.ok(siteUI.nodes.sceneCondition.children.some(x=>x.textContent.includes('Position 1 → Rear')));
siteUI.setReply(siteReplies.states.offline);await siteUI.timers.at(-1).f();assert.match(siteUI.nodes.evidence.textContent,/local-only/);
siteUI.setReply(siteReplies.states.denied);await siteUI.timers.at(-1).f();assert.equal(siteUI.nodes.positions.textContent,'');
siteUI.setReply(siteReplies.states.resumed);await siteUI.timers.at(-1).f();assert.match(siteUI.nodes.positions.textContent,/Position 1 → Rear/);
assert.ok(siteUI.requests.every(x=>x.path==='/state'||x.path.startsWith('/spatial?')));
console.log('Real site-profile states -> whole-placement revisions, readable marginal alternatives, shared renderer labels, local-only scope and permission clearing pass.');

// Real current-reference HTTP geometry is placed only into its actual live reference.
const captured=JSON.parse(captureReplies.requests[0].raw),sample=captured.sample;
const live=await fixture(captureReplies.states.revised,[sample.session,sample.clock.slice('xr-display-'.length),sample.reference]);
const profileRaw=new TextEncoder().encode(JSON.stringify(captured.profile));live.nodes.captureProfile.files=[{size:profileRaw.length,arrayBuffer:async()=>profileRaw.buffer}];
await live.nodes.captureLoad.onclick();assert.match(live.nodes.captureStatus.textContent,/Profile loaded/);
await live.nodes.enter.onclick();live.nodes.currentReference.checked=true;live.nodes.currentReference.onchange();live.frame(1);
assert.ok(live.painted.some(x=>x.includes('Current XR reference')),JSON.stringify({capture:live.nodes.captureContext.textContent,status:live.nodes.spatialStatus.textContent,xr:live.nodes.xrStatus.textContent,last:live.painted.slice(-18)}));
live.resets.reset();live.frame(2);assert.ok(live.painted.some(x=>x.includes('No matching current XR reference')));
assert.equal(live.requests.filter(r=>r.path==='/xr-observations').length,0);
// Explicit UI Start samples all original joints; a lost acknowledgement does not retry.
const left={handedness:'left',profiles:sample.source.profiles,hand:new Map(sample.joints.map(j=>[j.name,j.name]))};
live.xr.inputSources=[left];live.setJoints(name=>{const j=sample.joints.find(j=>j.name===name);return {transform:{position:{x:j.position_m[0],y:j.position_m[1],z:j.position_m[2]},orientation:{x:j.quaternion_xyzw[0],y:j.quaternion_xyzw[1],z:j.quaternion_xyzw[2],w:j.quaternion_xyzw[3]}},radius:j.radius_m,emulatedPosition:false};});
await live.nodes.captureStart.onclick();live.frame(3);await pause();await pause();
const posted=live.requests.filter(r=>r.path==='/xr-observations');assert.equal(posted.length,1);const sent=JSON.parse(posted[0].options.body);assert.deepEqual(sent.sample.joints,sample.joints);assert.equal(sent.sample.generation,1);assert.notEqual(sent.sample.reference,sample.reference);
assert.match(live.nodes.captureStatus.textContent,/outcome unknown/);live.frame(1003);assert.equal(live.requests.filter(r=>r.path==='/xr-observations').length,1);
await live.nodes.captureRetry.onclick();assert.equal(live.requests.filter(r=>r.path==='/xr-observations').at(-1).options.body,posted[0].options.body);
live.nodes.captureClear.onclick();assert.match(live.nodes.captureStatus.textContent,/accepted sample remains/);
const exported=new TextEncoder().encode(posted[0].options.body);live.nodes.capturePendingFile.files=[{size:exported.length,arrayBuffer:async()=>exported.buffer}];await live.nodes.captureImport.onclick();assert.match(live.nodes.captureStatus.textContent,/Original request loaded/);await live.nodes.captureRetry.onclick();assert.equal(live.requests.filter(r=>r.path==='/xr-observations').at(-1).options.body,posted[0].options.body);
await live.nodes.exit.onclick();assert.equal(live.ended,1);
console.log('Actual current-reference geometry, reset withholding, explicit UI capture of25 originals, unknown acknowledgement/exact manual retry/clear and XR cleanup pass.');

// Hands-only journey through actual app module and shared renderer. Bird reads UI
// joints only; originals and their conditional interpretation remain untouched.
const b=await fixture(captureReplies.states.revised,[sample.session,sample.clock.slice('xr-display-'.length),sample.reference]);
b.nodes.captureProfile.files=[{size:profileRaw.length,arrayBuffer:async()=>profileRaw.buffer}];await b.nodes.captureLoad.onclick();await b.nodes.enter.onclick();
b.nodes.currentReference.checked=true;b.nodes.currentReference.onchange();
const rightHand={handedness:'right',hand:new Map([...FIT_JOINTS,'thumb-metacarpal','index-finger-tip'].map(name=>[name,{right:true,name}]))};
b.xr.inputSources=[rightHand];
const originals=captureReplies.spatial.find(v=>v.condition===captureReplies.states.revised.posterior.best&&v.context.reference===sample.reference);
const selected=originals.points.toSorted((a,b)=>b.point[2]-a.point[2]||a.id.localeCompare(b.id))[0];
const pointOrigin=selected.point.map((v,i)=>v+(i===2?.3:0));
function birdFrame(t,closed,origin=pointOrigin){b.setRightJoints(birdHand(origin,closed));b.frame(t);}
birdFrame(0,false);birdFrame(40,false);birdFrame(60,true);birdFrame(100,true);
const inspected=JSON.parse(b.nodes.pointDetails.textContent);assert.equal(inspected.time_ns,originals.points.find(p=>p.id===inspected.id).time_ns);assert.equal(inspected.frame.reference,sample.reference);assert.ok(b.painted.includes('Selected original · read-only inspection'));
assert.ok(b.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
// Five controls now include Clear and Start. Start's centre is x=.44 for five.
const startOrigin=[.44,1.25,-.15];b.xr.inputSources=[left,rightHand];
b.setJoints(name=>{const j=sample.joints.find(j=>j.name===name);return {transform:{position:{x:j.position_m[0],y:j.position_m[1],z:j.position_m[2]},orientation:{x:j.quaternion_xyzw[0],y:j.quaternion_xyzw[1],z:j.quaternion_xyzw[2],w:j.quaternion_xyzw[3]}},radius:j.radius_m,emulatedPosition:false};});
b.setHoldCapture(true);birdFrame(120,false,startOrigin);birdFrame(160,false,startOrigin);birdFrame(180,true,startOrigin);birdFrame(220,true,startOrigin);assert.equal(b.nodes.captureStop.disabled,false);
birdFrame(240,true,startOrigin);await pause();await pause();assert.equal(b.requests.filter(r=>r.path==='/xr-observations').length,1);assert.equal(b.nodes.captureStop.disabled,false); // held Start did not Stop
// Release away from the panel, then any fresh Bird click stops even without left.
birdFrame(260,false,[2,1,0]);birdFrame(300,false,[2,1,0]);birdFrame(320,true,[2,1,0]);b.xr.inputSources=[rightHand];birdFrame(360,true,[2,1,0]);assert.equal(b.nodes.captureStop.disabled,true);assert.match(b.nodes.captureStatus.textContent,/Bird click/);
assert.equal(b.nodes.pointDetails.textContent,JSON.stringify(inspected,null,2));
b.finishCapture();await pause();await pause();assert.match(b.nodes.captureStatus.textContent,/stopped/);assert.equal(b.requests.filter(r=>r.path==='/xr-observations').length,1);
birdFrame(400,true,startOrigin);assert.equal(b.nodes.captureStop.disabled,true); // held Stop cannot Start
// No left sample is emitted by selecting or pointing; selection and Stop never edit models.
assert.ok(b.requests.filter(r=>r.options.method==='POST').every(r=>r.path==='/xr-observations'));
b.resets.reset();birdFrame(440,true);assert.ok(b.painted.some(t=>t.includes('No matching current XR reference')));assert.equal(b.nodes.captureStop.disabled,true);
await b.nodes.exit.onclick();assert.equal(b.ended,1);
console.log('Actual app/shared renderer hands-only journey: direct original inspection, aimed Bird Start, held edges, any-click Stop before sampling without left hand, late receipt and reset withholding pass.');

// Actual260-point HTTP snapshot: XR paging changes only inspected originals.
const pagesUI=await fixture(pagedReplies.state);await pagesUI.nodes.enter.onclick();pagesUI.xr.inputSources=[rightHand];
const pageRay=[.1375,1.25,-.15];
function pageFrame(t,closed){pagesUI.setRightJoints(birdHand(pageRay,closed));pagesUI.frame(t);}
pageFrame(0,false);pageFrame(40,false);pageFrame(60,true);pageFrame(100,true);await pause();
assert.match(pagesUI.nodes.spatialStatus.textContent,/257-260 of 260/);assert.ok(pagesUI.requests.at(-1).path.includes('offset=256'));
// A held click after a page/model change cannot perform another navigation.
pageFrame(120,true);pageFrame(180,true);await pause();assert.match(pagesUI.nodes.spatialStatus.textContent,/257-260 of 260/);
pageFrame(200,false);pageFrame(240,false);pageFrame(260,true);pageFrame(300,true);await pause();assert.match(pagesUI.nodes.spatialStatus.textContent,/1-256 of 260/);
assert.ok(pagesUI.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
await pagesUI.nodes.exit.onclick();assert.equal(pagesUI.ended,1);
console.log('Actual260-point HTTP evidence -> Bird page navigation/wrap, held-click suppression and read-only full-evidence inspection pass.');

const altUI=await fixture(siteReplies.states.revised),working=altUI.nodes.best.textContent;await altUI.nodes.enter.onclick();altUI.xr.inputSources=[rightHand];
for(const [t,closed] of [[0,false],[40,false],[60,true],[100,true]]){altUI.setRightJoints(birdHand([-.366667,1.25,-.15],closed));altUI.frame(t);}await pause();
// Follow-working -> first explicit condition can name the same working mode.
for(const [t,closed] of [[120,false],[160,false],[180,true],[220,true]]){altUI.setRightJoints(birdHand([-.366667,1.25,-.15],closed));altUI.frame(t);}await pause();
assert.equal(altUI.nodes.best.textContent,working);assert.ok(altUI.requests.at(-1).path.includes('condition='));assert.ok(altUI.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
const chosenCondition=new URL('http://test'+altUI.requests.at(-1).path).searchParams.get('condition');assert.notEqual(chosenCondition,siteReplies.states.revised.posterior.best);
await altUI.nodes.exit.onclick();assert.equal(altUI.ended,1);
console.log('Bird alternative inspection leaves the independently working interpretation and all remote evidence unchanged.');

// Current live descriptor + explicit priors -> reviewed ordinary revision.
const desc=setupReplies.proposal.descriptor,setupIds=()=>['test-acquisition177',desc.clock.replace('xr-display-',''),desc.reference,setupReplies.proposal.operation_id];
const su=await fixture(setupReplies.states.before,setupIds(),true);
const setFile=(node,value)=>{const raw=JSON.stringify(value),bytes=new TextEncoder().encode(raw);node.files=[{size:bytes.length,arrayBuffer:async()=>bytes.buffer}];};
setFile(su.nodes.captureProfile,{format:'labspace-capture-profiles-v1',profiles:[{id:'first',label:'First',profile:setupReplies.profile},{id:'second',label:'Second',profile:{...clone(setupReplies.profile),group:'second-placement'}}]});await su.nodes.captureLoad.onclick();await su.nodes.enter.onclick();
setFile(su.nodes.captureSceneFile,setupReplies.proposal.declaration);
const oldBest=su.nodes.best.textContent;
await su.nodes.prepareCaptureScene.onclick();assert.match(su.nodes.captureSceneStatus.textContent,/Prepared only/);
assert.match(su.nodes.captureSceneReview.textContent,/previous177/);assert.equal(su.nodes.best.textContent,oldBest);
assert.equal(su.requests.filter(r=>r.path==='/configuration').length,0);assert.equal(su.requests.filter(r=>r.path==='/xr-observations').length,0);
su.setRevisionLoss(true);await su.nodes.applyCaptureScene.onclick();assert.match(su.nodes.revisionAck.textContent,/unresolved/);assert.match(su.nodes.captureSceneStatus.textContent,/unresolved/);
assert.equal(su.nodes.prepareCaptureScene.disabled,true);assert.equal(su.nodes.captureNext.disabled,true);su.nodes.captureNext.onclick();assert.equal(su.nodes.captureChoice.value,'first');
su.resets.reset();await su.nodes.retryRevision.onclick();assert.match(su.nodes.revisionAck.textContent,/durably accepted/);assert.match(su.nodes.captureSceneStatus.textContent,/durably accepted/);
const setupPosts=su.requests.filter(r=>r.path==='/configuration');assert.equal(setupPosts.length,2);assert.equal(setupPosts[0].options.body,setupPosts[1].options.body);
assert.equal(su.requests.filter(r=>r.path==='/xr-observations').length,0); // Applying never starts capture.
su.setReply(setupReplies.states.after);await su.timers.at(-1).f();assert.match(su.nodes.best.textContent,/Rear/);
const staleSetup=await fixture(setupReplies.states.before,setupIds(),true);
setFile(staleSetup.nodes.captureProfile,setupReplies.profile);await staleSetup.nodes.captureLoad.onclick();await staleSetup.nodes.enter.onclick();
setFile(staleSetup.nodes.captureSceneFile,setupReplies.proposal.declaration);await staleSetup.nodes.prepareCaptureScene.onclick();
staleSetup.resets.reset();assert.equal(staleSetup.nodes.applyCaptureScene.disabled,true);await staleSetup.nodes.applyCaptureScene.onclick();
assert.equal(staleSetup.requests.filter(r=>r.path==='/configuration').length,0);
let releaseSetupFile;staleSetup.nodes.captureSceneFile.files=[{size:1,arrayBuffer:()=>new Promise(r=>{releaseSetupFile=r;})}];
const pendingSetup=staleSetup.nodes.prepareCaptureScene.onclick();await staleSetup.nodes.applyRevision.onclick();staleSetup.resets.reset();releaseSetupFile(new Uint8Array([123]).buffer);await pendingSetup;
assert.match(staleSetup.nodes.captureSceneStatus.textContent,/changed while loading/);
assert.equal(staleSetup.requests.filter(r=>r.path==='/capture-scene').length,1);
console.log('Actual capture-setup HTTP preview -> live descriptor, explicit priors, no preview writes/capture, review/apply/exact retry, reset invalidation and overlapping-action guards pass.');

// Fresh real HTTP pair conditioning -> actual shared desktop/XR drawing and picking.
const comparison=comparisonReplies.spatial.find(v=>v.condition==='b'&&v.projection),originalComparison=comparisonReplies.spatial.find(v=>v.condition==='b'&&!v.projection);
const comparisonState=new SceneView();comparisonState.accept(comparisonReplies.state,0);
const cv=new SpatialView();cv.accept(comparison,comparisonState,0,0);
assert.deepEqual(comparison.points,originalComparison.points);
const sourcePoint=comparison.points[0],projectedPoint=displayPoint(comparison,sourcePoint.point),copyBefore=JSON.stringify(comparison);
const cg=geometry(comparison,sourcePoint.id);
assert.deepEqual(cg.markers.find(m=>m.label===sourcePoint.entity+' / '+sourcePoint.slot).point_m,projectedPoint);
assert.equal(pickReach(comparison,{origin:projectedPoint.map((v,i)=>v+(i===2?.3:0)),direction:[0,0,-1],range:1}).id,sourcePoint.id);
assert.equal(JSON.stringify(comparison),copyBefore);
for(const change of [v=>v.projection.target.reference='wrong',v=>v.projection.rotation[0][0]=99,v=>v.projection.translation_mean[0]=NaN,v=>v.projection.translation_covariance[0][0]=-1,v=>v.projection.target_basis='certain',v=>v.frame_pose=null]){const bad=clone(comparison);change(bad);assert.throws(()=>cv.accept(bad,comparisonState,0,0));}
cv.accept(comparison,comparisonState,0,6000);assert.equal(cv.current(comparisonState,0),null);
const compareUI=await fixture(comparisonReplies.state,[sample.session,sample.clock.slice('xr-display-'.length),comparison.projection.target.reference]);
compareUI.nodes.sceneFrame.value=comparison.context.key;compareUI.nodes.sceneFrame.onchange();await pause();
compareUI.nodes.sceneTarget.value=comparison.projection.target.key;compareUI.nodes.sceneTarget.onchange();await pause();
assert.match(compareUI.nodes.spatialStatus.textContent,/model-derived comparison/);
const stableWorking=compareUI.nodes.best.textContent;
const targetProfile={...captured.profile,frame:comparison.projection.target.frame};
setFile(compareUI.nodes.captureProfile,targetProfile);await compareUI.nodes.captureLoad.onclick();await compareUI.nodes.enter.onclick();
compareUI.nodes.currentReference.checked=true;compareUI.nodes.currentReference.onchange();compareUI.frame(0);
assert.ok(compareUI.painted.some(t=>t.includes('Current XR reference')));
compareUI.xr.inputSources=[rightHand];const projectedOrigin=projectedPoint.map((v,i)=>v+(i===2?.3:0));
for(const [t,closed] of [[20,false],[60,false],[80,true],[120,true]]){compareUI.setRightJoints(birdHand(projectedOrigin,closed));compareUI.frame(t);}
const comparedOriginal=JSON.parse(compareUI.nodes.pointDetails.textContent);
assert.deepEqual(comparedOriginal.point,sourcePoint.point);assert.deepEqual(comparedOriginal.displayed_point,projectedPoint);
assert.equal(comparedOriginal.frame.reference,comparison.context.reference);assert.equal(comparedOriginal.displayed_frame.reference,comparison.projection.target.reference);
assert.equal(compareUI.nodes.best.textContent,stableWorking);
compareUI.resets.reset();compareUI.frame(140);assert.ok(compareUI.painted.some(t=>t.includes('No matching current XR reference')));
assert.ok(compareUI.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
compareUI.nodes.sceneTarget.value='';compareUI.nodes.sceneTarget.onchange();await pause();assert.doesNotMatch(compareUI.nodes.spatialStatus.textContent,/model-derived comparison/);
await compareUI.nodes.exit.onclick();assert.equal(compareUI.ended,1);
console.log('Actual pair HTTP -> conditional projection, original coordinates/details, Bird picking in target live reference, reset withholding, malformed/aged rejection and read-only alternatives pass.');

// Presentation stays fixed while a different original page is requested in the
// same display reference, including the temporary absence of an HTTP reply.
const canvasContext={fillRect(){},fillText(){},beginPath(){},moveTo(){},lineTo(){},stroke(){},arc(){},fill(){}};
const camera=new Orbit({addEventListener(){},getContext:()=>canvasContext},()=>{});
camera.update(comparison,null);camera.distance=9;const centerBefore=[...camera.center];camera.update(null,null);
camera.update({...comparison,context:comparison.projection.target},null);assert.equal(camera.distance,9);assert.deepEqual(camera.center,centerBefore);
const birdCompare=await fixture(comparisonReplies.state);await birdCompare.nodes.enter.onclick();birdCompare.xr.inputSources=[rightHand];
for(const [t,closed] of [[0,false],[40,false],[60,true],[100,true]]){birdCompare.setRightJoints(birdHand([.1375,1.25,-.15],closed));birdCompare.frame(t);}await pause();
assert.ok(birdCompare.requests.at(-1).path.includes('target='));
const comparisonRequests=birdCompare.requests.length;birdCompare.frame(120);birdCompare.frame(180);await pause();assert.equal(birdCompare.requests.length,comparisonRequests);
assert.ok(birdCompare.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));await birdCompare.nodes.exit.onclick();
console.log('Comparison navigation uses fresh Bird edges; camera holds across source changes/HTTP gaps in the same display reference.');

// Shared finite templates are joint alternatives, never a marginal override.
const templates=new SceneView();templates.accept(templateReplies.states.first,0);
assert.equal(templates.posterior(0).interpretation.template.choice,'compact');
templates.accept(templateReplies.states.revised,10);
assert.equal(templates.posterior(10).interpretation.template.choice,'extended');
assert.match(templates.panel(10).feedback.title,/Extended synthetic template/);
for(const mutate of [t=>t.probabilities.compact=-1,t=>delete t.labels.extended,t=>t.choice='missing',t=>t.probabilities.extended=0.2]){const bad=clone(templateReplies.states.revised);mutate(bad.posterior.interpretation.template);assert.throws(()=>templates.accept(bad,11),/template probabilities/);}
const nullTemplate=clone(templateReplies.states.revised);nullTemplate.posterior.interpretation.template=null;assert.throws(()=>templates.accept(nullTemplate,11),/template probabilities/);
templates.accept(templateReplies.states.offline,20);assert.equal(templates.posterior(20).evidence_scope,'local-only');
templates.accept(templateReplies.states.denied,30);assert.equal(templates.posterior(30),null);
templates.accept(templateReplies.states.resumed,40);assert.equal(templates.posterior(40).interpretation.template.choice,'extended');
for(const v of templateReplies.spatial){const selected=v.points[0].feature.split('/')[0];assert.equal(Object.keys(v.features).length,50);assert.ok(Object.keys(v.features).every(id=>id.startsWith(selected+'/')));}
const tf=await fixture(templateReplies.states.revised);
assert.match(tf.nodes.template.textContent,/Shared template → Extended synthetic template/);
const alternative=Object.keys(templateReplies.states.revised.posterior.probabilities).find(id=>templateReplies.states.revised.posterior.interpretation.condition_labels[id].startsWith('Compact'));
tf.nodes.sceneCondition.value=alternative;await tf.nodes.sceneCondition.onchange();await pause();
assert.match(tf.nodes.best.textContent,/Extended synthetic template/);
assert.match(tf.nodes.template.textContent,/Extended synthetic template/);
assert.ok(tf.requests.some(r=>r.path.includes(encodeURIComponent(alternative))));
await tf.nodes.enter.onclick();tf.frame(0);
assert.ok(tf.painted.some(t=>t.includes('Extended synthetic template')));
assert.ok(tf.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
await tf.xr.end();
console.log('Actual template HTTP -> desktop and shared XR: joint choice, marginal alternatives, read-only other-template geometry, permission clearing and no writes pass.');

// The same actual client submits a complete coupled-prior setup and retries it exactly.
assert.equal(templateReplies.states.revised.posterior.interpretation.prior_kind,'explicit-joint');
assert.match(tf.nodes.template.textContent,/explicit joint prior/);
assert.ok(tf.painted.some(t=>t.includes('joint prior')));
const invalidJoint=clone(templateReplies.states.revised);invalidJoint.posterior.interpretation.prior_kind='assumed-independent';
assert.throws(()=>new SceneView().accept(invalidJoint,0),/joint prior/);
const jd=jointSetupReplies.proposal.descriptor;
const ju=await fixture(jointSetupReplies.before,['new-acquisition180',jd.clock.slice('xr-display-'.length),jd.reference,jointSetupReplies.proposal.operation_id],jointSetupReplies);
setFile(ju.nodes.captureProfile,jointSetupReplies.profile);await ju.nodes.captureLoad.onclick();await ju.nodes.enter.onclick();
setFile(ju.nodes.captureSceneFile,jointSetupReplies.proposal.declaration);await ju.nodes.prepareCaptureScene.onclick();
const jointReview=JSON.parse(ju.nodes.captureSceneReview.textContent);
assert.deepEqual(jointReview.joint_prior,jointSetupReplies.proposal.declaration.joint_prior);
assert.deepEqual(jointReview.previous_joint_prior,jointSetupReplies.preview.review.previous_joint_prior);
assert.equal(ju.requests.filter(r=>r.path==='/configuration'||r.path==='/xr-observations').length,0);
ju.setRevisionLoss(true);await ju.nodes.applyCaptureScene.onclick();
assert.match(ju.nodes.revisionAck.textContent,/unresolved/);ju.resets.reset();await ju.nodes.retryRevision.onclick();
assert.match(ju.nodes.revisionAck.textContent,/durably accepted/);
const jointPosts=ju.requests.filter(r=>r.path==='/configuration');assert.equal(jointPosts.length,2);assert.equal(jointPosts[0].options.body,jointPosts[1].options.body);
assert.deepEqual(JSON.parse(jointPosts[1].options.body).scene.site_profile.joint_prior,jointReview.joint_prior);
assert.equal(ju.requests.filter(r=>r.path==='/xr-observations').length,0);await ju.xr.end();
console.log('Actual coupled-prior HTTP -> marginal/joint labeling, complete old/new table review, read-only preparation, explicit application and exact lost-ack retry after reset pass.');

// Both recordings share one exact read/condition, but keep independent source values.
const overlay=comparisonReplies.overlays.find(v=>v.condition==='b');
cv.accept(overlay,comparisonState,0,0);
const overlayOriginals=displayedOriginals(overlay),targetOriginal=overlayOriginals.find(p=>!p.projected);
assert.ok(targetOriginal);assert.deepEqual(targetOriginal.point,targetOriginal.row.point);
assert.equal(targetOriginal.context.key,overlay.projection.target.key);
const savedOverlay=JSON.stringify(overlay),targetDraw=geometry(overlay,targetOriginal.row.id);
assert.deepEqual(targetDraw.markers.find(m=>m.label===targetOriginal.row.entity+' / '+targetOriginal.row.slot).point_m,targetOriginal.row.point);
assert.ok(targetDraw.geometry.some(g=>g.color[0]===1&&g.color[1]===.55));
assert.ok(geometry(overlay).geometry.some(g=>g.color[0]===.2&&g.color[1]===.8));
assert.equal(pickReach(overlay,{origin:targetOriginal.point.map((x,i)=>x-(i===1?.001:0)),direction:[0,1,0],range:.002}).id,targetOriginal.row.id);
assert.equal(JSON.stringify(overlay),savedOverlay);
for(const mutate of [v=>v.overlay.context.reference='wrong',v=>v.overlay.points[0].id=v.points[0].id,v=>v.overlay.points[0].point[0]=null,v=>v.overlay.offset=1,v=>v.overlay.next_offset=1,v=>v.projection=null,v=>v.overlay.points.pop(),v=>v.overlay.context=v.context]){const bad=clone(overlay);mutate(bad);assert.throws(()=>cv.accept(bad,comparisonState,0,0));}
cv.accept(overlay,comparisonState,0,6000);assert.equal(cv.current(comparisonState,0),null);
const bothUI=await fixture(comparisonReplies.state,[sample.session,sample.clock.slice('xr-display-'.length),overlay.projection.target.reference]);
bothUI.nodes.sceneFrame.value=overlay.context.key;bothUI.nodes.sceneFrame.onchange();await pause();
bothUI.nodes.sceneTarget.value=overlay.projection.target.key;bothUI.nodes.sceneTarget.onchange();await pause();
bothUI.nodes.overlayTarget.checked=true;bothUI.nodes.overlayTarget.onchange();await pause();
assert.match(bothUI.nodes.spatialStatus.textContent,/target originals 1-4 of 4/);
const beforeWorking=bothUI.nodes.best.textContent;
setFile(bothUI.nodes.captureProfile,targetProfile);await bothUI.nodes.captureLoad.onclick();await bothUI.nodes.enter.onclick();
bothUI.nodes.currentReference.checked=true;bothUI.nodes.currentReference.onchange();
bothUI.xr.inputSources=[rightHand];
// Approach from below: the projected source lies just above the target here.
// Along Z they tie in depth, correctly selecting by stable ID instead.
const targetOrigin=targetOriginal.point.map((x,i)=>x-(i===1?.3:0));
const targetHand=closed=>Object.fromEntries(Object.entries(birdHand([0,0,0],closed)).map(([k,p])=>[k,[p[0]+targetOrigin[0],-p[2]+targetOrigin[1],p[1]+targetOrigin[2]]]));
for(const [t,closed] of [[0,false],[40,false],[60,true],[100,true]]){bothUI.setRightJoints(targetHand(closed));bothUI.frame(t);}
const targetDetails=JSON.parse(bothUI.nodes.pointDetails.textContent);
assert.equal(targetDetails.id,targetOriginal.row.id);assert.deepEqual(targetDetails.point,targetOriginal.row.point);
assert.deepEqual(targetDetails.displayed_point,targetOriginal.row.point);assert.equal(targetDetails.projected,false);
assert.equal(targetDetails.frame.key,overlay.projection.target.key);assert.equal(targetDetails.clock,targetOriginal.row.clock);assert.equal(targetDetails.time_ns,targetOriginal.row.time_ns);
assert.ok(bothUI.painted.some(t=>t.includes('target reference')));assert.equal(bothUI.nodes.best.textContent,beforeWorking);
bothUI.nodes.overlayTarget.checked=false;bothUI.nodes.overlayTarget.onchange();await pause();
assert.equal(bothUI.nodes.pointDetails.textContent,'Select an observation in the scene.');
assert.ok(bothUI.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
bothUI.resets.reset();bothUI.frame(160);assert.ok(bothUI.painted.some(t=>t.includes('No matching current XR reference')));await bothUI.nodes.exit.onclick();

const op=overlayReplies.spatial[1],overlayPages=await fixture(overlayReplies.state);
overlayPages.nodes.sceneFrame.value=op.context.key;overlayPages.nodes.sceneFrame.onchange();await pause();
overlayPages.nodes.sceneTarget.value=op.projection.target.key;overlayPages.nodes.sceneTarget.onchange();await pause();
overlayPages.nodes.overlayTarget.checked=true;overlayPages.nodes.overlayTarget.onchange();await pause();
assert.match(overlayPages.nodes.spatialStatus.textContent,/target originals 1-256 of 260/);
assert.equal(overlayPages.nodes.previousTargetPoints.disabled,true);assert.equal(overlayPages.nodes.nextTargetPoints.disabled,false);
overlayPages.nodes.nextTargetPoints.onclick();await pause();assert.match(overlayPages.nodes.spatialStatus.textContent,/target originals 257-260 of 260/);
assert.equal(overlayPages.nodes.nextTargetPoints.disabled,true);assert.equal(overlayPages.nodes.previousTargetPoints.disabled,false);
overlayPages.nodes.previousTargetPoints.onclick();await pause();assert.match(overlayPages.nodes.spatialStatus.textContent,/target originals 1-256 of 260/);
assert.ok(overlayPages.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
console.log('Two actual HTTP recording pages: exact source/target identities and clocks, distinct projection, both colors/picking, target Bird inspection, independent paging, clearing/reset/age/malformed refusal and no writes pass.');

overlayPages.nodes.overlayTarget.checked=false;overlayPages.nodes.overlayTarget.onchange();await pause();
await overlayPages.nodes.enter.onclick();overlayPages.xr.inputSources=[rightHand];
const overlayClick=async(start,x)=>{for(const [dt,closed] of [[0,false],[40,false],[60,true],[100,true]]){overlayPages.setRightJoints(birdHand([x,1.25,-.15],closed));overlayPages.frame(start+dt);}await pause();};
await overlayClick(0,.275);assert.match(overlayPages.nodes.spatialStatus.textContent,/target originals 1-256 of 260/);
const overlayRequestCount=overlayPages.requests.length;overlayPages.frame(120);overlayPages.frame(180);await pause();assert.equal(overlayPages.requests.length,overlayRequestCount);
await overlayClick(200,.3142857);assert.match(overlayPages.nodes.spatialStatus.textContent,/target originals 257-260 of 260/);
overlayPages.frame(320);overlayPages.frame(380);await pause();assert.match(overlayPages.nodes.spatialStatus.textContent,/target originals 257-260 of 260/);
await overlayClick(400,.3142857);assert.match(overlayPages.nodes.spatialStatus.textContent,/target originals 1-256 of 260/);
await overlayClick(600,.1571429);assert.doesNotMatch(overlayPages.nodes.spatialStatus.textContent,/target originals/);
assert.ok(overlayPages.requests.every(r=>r.path==='/state'||r.path.startsWith('/spatial?')));
await overlayPages.nodes.exit.onclick();
overlayPages.setSpatialTransform(v=>({...v,overlay:null}));
overlayPages.nodes.overlayTarget.checked=true;overlayPages.nodes.overlayTarget.onchange();await pause();
assert.match(overlayPages.nodes.spatialStatus.textContent,/differs from requested inspection/);
assert.equal(overlayPages.nodes.pointDetails.textContent,'Select an observation in the scene.');
console.log('Actual shared XR controls: explicit overlay toggle, independent target paging/wrap, held-edge suppression and missing requested overlay refusal pass.');

// Complete named profiles drive both desktop and hands-only placement changes.
const bank186={format:'labspace-capture-profiles-v1',profiles:[
 {id:'a',label:'Placement A',profile:clone(captured.profile)},
 {id:'b',label:'Placement B',profile:{...clone(captured.profile),group:'position-b'}}
]};
bank186.profiles[1].profile.uncertainty.conditions+=' Explicit placement B declaration';
const placements=await fixture(captureReplies.states.revised);
assert.equal(placements.nodes.captureLoad.disabled,false);
setFile(placements.nodes.captureProfile,bank186);await placements.nodes.captureLoad.onclick();
assert.equal(placements.nodes.captureChoice.value,'a');assert.equal(placements.nodes.captureNext.disabled,false);
await placements.nodes.enter.onclick();const descriptor186=JSON.parse(placements.nodes.captureContext.textContent);
placements.nodes.captureChoice.value='b';placements.nodes.captureChoice.onchange();
assert.deepEqual(JSON.parse(placements.nodes.captureContext.textContent),{...descriptor186,descriptor:{...descriptor186.descriptor,group:'position-b'}});
assert.equal(placements.nodes.captureStop.disabled,true);assert.equal(placements.requests.filter(r=>r.options.method==='POST').length,0);
placements.nodes.captureNext.onclick();assert.equal(placements.nodes.captureChoice.value,'a');
placements.xr.inputSources=[rightHand];
// Five controls: next placement is the last, at x=.44.
for(const [t,closed] of [[0,false],[40,false],[60,true],[100,true]]){placements.setRightJoints(birdHand([.44,1.25,-.15],closed));placements.frame(t);}
assert.equal(placements.nodes.captureChoice.value,'b');
for(const t of [120,180]){placements.frame(t);}assert.equal(placements.nodes.captureChoice.value,'b'); // held choice never cycles
assert.ok(placements.painted.some(t=>t.includes('Placement B')));
assert.equal(placements.requests.filter(r=>r.options.method==='POST').length,0);
// Loading is atomic: a bad later entry leaves the whole previous bank selected.
const malformed186=clone(bank186);malformed186.profiles[1].profile.uncertainty=null;
setFile(placements.nodes.captureProfile,malformed186);await placements.nodes.captureLoad.onclick();
assert.equal(placements.nodes.captureChoice.value,'b');assert.match(placements.nodes.captureStatus.textContent,/uncertainty/);
// Both asynchronous profile load and model actions prevent overlapping Start/choice.
const bankBytes=new TextEncoder().encode(JSON.stringify(bank186));let releaseBank;placements.nodes.captureProfile.files=[{size:bankBytes.length,arrayBuffer:()=>new Promise(r=>{releaseBank=r;})}];
const loadingBank=placements.nodes.captureLoad.onclick();assert.equal(placements.nodes.captureNext.disabled,true);assert.equal(placements.nodes.prepareCaptureScene.disabled,true);
await placements.nodes.captureStart.onclick();assert.equal(placements.nodes.captureStop.disabled,true);
placements.nodes.captureNext.onclick();assert.equal(placements.nodes.captureChoice.value,'b');releaseBank(bankBytes.buffer);await loadingBank;
assert.equal(placements.nodes.captureChoice.value,'a');
placements.xr.inputSources=[left];placements.setJoints(name=>{const j=sample.joints.find(j=>j.name===name);return {transform:{position:{x:j.position_m[0],y:j.position_m[1],z:j.position_m[2]},orientation:{x:0,y:0,z:0,w:1}},radius:j.radius_m,emulatedPosition:false};});
placements.setHoldCapture(true);await placements.nodes.captureStart.onclick();placements.frame(200);await pause();await pause();
assert.equal(placements.nodes.captureNext.disabled,true);placements.nodes.captureNext.onclick();assert.equal(placements.nodes.captureChoice.value,'a');
placements.nodes.captureStop.onclick();placements.nodes.captureNext.onclick();assert.equal(placements.nodes.captureChoice.value,'a'); // in-flight original still locks
placements.finishCapture();await pause();await pause();placements.nodes.captureNext.onclick();assert.equal(placements.nodes.captureChoice.value,'b');
await placements.nodes.captureStart.onclick();placements.frame(800);await pause();await pause();placements.nodes.captureStop.onclick();placements.finishCapture();await pause();await pause();
const original186=placements.requests.filter(r=>r.path==='/xr-observations').map(r=>JSON.parse(r.options.body));assert.equal(original186.length,2);
assert.deepEqual(original186.map(r=>r.profile),bank186.profiles.map(p=>p.profile));
assert.equal(original186[0].sample.reference,original186[1].sample.reference);assert.equal(original186[0].sample.clock,original186[1].sample.clock);assert.deepEqual(original186[0].sample.joints,original186[1].sample.joints);
assert.ok(placements.requests.filter(r=>r.options.method==='POST').every(r=>r.path==='/xr-observations'));
await placements.nodes.exit.onclick();assert.equal(placements.ended,1);
// Selecting another complete profile invalidates a prepared capture scene, even
// when its descriptor is identical and only the uncertainty declaration changes.
const profileReview=await fixture(setupReplies.states.before,setupIds(),true),reviewBank=clone(bank186);
reviewBank.profiles[0].profile=clone(setupReplies.profile);reviewBank.profiles[1].profile=clone(setupReplies.profile);reviewBank.profiles[1].profile.uncertainty.conditions+=' Alternative declared profile';
setFile(profileReview.nodes.captureProfile,reviewBank);await profileReview.nodes.captureLoad.onclick();await profileReview.nodes.enter.onclick();
setFile(profileReview.nodes.captureSceneFile,setupReplies.proposal.declaration);await profileReview.nodes.prepareCaptureScene.onclick();assert.equal(profileReview.nodes.applyCaptureScene.disabled,false);
profileReview.nodes.captureNext.onclick();assert.equal(profileReview.nodes.applyCaptureScene.disabled,true);assert.equal(profileReview.nodes.captureSceneReview.textContent,'');
assert.equal(profileReview.requests.filter(r=>r.path==='/configuration'||r.path==='/xr-observations').length,0);
await profileReview.nodes.exit.onclick();
console.log('Named placement profiles: desktop/Bird choice and held-edge suppression, reference continuity, atomic loading, in-flight/active locks, explicit separate Starts, exact original profile/sample preservation and setup-review invalidation pass.');


// One explicit setup covers the entire foreground placement bank, with one ordinary revision.
const pd=placementsSetupReplies.proposal.descriptors[0];
const placementSetupIds=()=>['test-acquisition187',pd.clock.replace('xr-display-',''),pd.reference,placementsSetupReplies.proposal.operation_id];
async function preparePlacements(data=placementsSetupReplies){
 const u=await fixture(data.states.before,placementSetupIds(),data);
 const profiles=clone(data.profiles);
 // Two settings for one frame/group do not invent another placement.
 profiles.profiles.push({id:'same-placement',label:'Same placement, explicit other profile',profile:clone(profiles.profiles[0].profile)});
 profiles.profiles.at(-1).profile.uncertainty.conditions+=' Another explicit declaration';
 setFile(u.nodes.captureProfile,profiles);await u.nodes.captureLoad.onclick();await u.nodes.enter.onclick();
 u.nodes.captureSceneAll.checked=true;u.nodes.captureSceneAll.onchange();
 setFile(u.nodes.captureSceneFile,data.proposal.declaration);await u.nodes.prepareCaptureScene.onclick();return u;
}
const ps=await preparePlacements();assert.match(ps.nodes.captureSceneStatus.textContent,/Prepared only/);
const pr=JSON.parse(ps.nodes.captureSceneReview.textContent);assert.deepEqual(pr.descriptors,placementsSetupReplies.proposal.descriptors);assert.deepEqual(pr.positions,placementsSetupReplies.proposal.declaration.positions);assert.equal(pr.previous_positions['position-b'],null);
assert.equal(ps.requests.filter(r=>r.path==='/capture-scene').length,1);assert.equal(ps.requests.filter(r=>r.path==='/configuration'||r.path==='/xr-observations').length,0);
ps.setRevisionLoss(true);await ps.nodes.applyCaptureScene.onclick();assert.match(ps.nodes.revisionAck.textContent,/unresolved/);assert.equal(ps.nodes.captureSceneAll.disabled,true);assert.equal(ps.nodes.captureNext.disabled,true);
ps.resets.reset();await ps.nodes.retryRevision.onclick();const pposts=ps.requests.filter(r=>r.path==='/configuration');assert.equal(pposts.length,2);assert.equal(pposts[0].options.body,pposts[1].options.body);assert.deepEqual(JSON.parse(pposts[0].options.body),placementsSetupReplies.preview.request);
assert.equal(ps.requests.filter(r=>r.path==='/xr-observations').length,0);ps.setReply(placementsSetupReplies.states.after);await ps.timers.at(-1).f();assert.match(ps.nodes.best.textContent,/Rear/);
for(const change of [u=>{u.nodes.captureSceneAll.checked=false;u.nodes.captureSceneAll.onchange();},u=>u.nodes.captureNext.onclick(),u=>u.resets.reset(),u=>u.nodes.captureSceneFile.onchange()]){
 const u=await preparePlacements();assert.equal(u.nodes.applyCaptureScene.disabled,false);change(u);assert.equal(u.nodes.applyCaptureScene.disabled,true);await u.nodes.applyCaptureScene.onclick();assert.equal(u.requests.filter(r=>r.path==='/configuration').length,0);
}
const malformedPlacementReply=clone(placementsSetupReplies);malformedPlacementReply.preview.review.descriptors.pop();const mp=await preparePlacements(malformedPlacementReply);assert.match(mp.nodes.captureSceneStatus.textContent,/differs/);assert.equal(mp.nodes.applyCaptureScene.disabled,true);assert.equal(mp.requests.filter(r=>r.path==='/configuration').length,0);
console.log('All loaded placements -> one complete real HTTP preparation/revision, exact deduped descriptors/prior review, no implicit capture, lost-ack reset retry, profile/scope/file/reset invalidation and malformed-list refusal pass.');
