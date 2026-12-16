// Existing application modules exercised with fresh real HTTP replies; no browser/device.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
import {SceneView} from './state.mjs';
import {SpatialView,geometry,displayedOriginals} from './spatial.mjs';
import {HandCapture} from './capture.mjs';
const revisionReplies=JSON.parse(await fs.readFile(process.argv[2],'utf8'));
const axisReplies=process.argv[3]?JSON.parse(await fs.readFile(process.argv[3],'utf8')):null;
const knownSetupReplies=process.argv[4]?JSON.parse(await fs.readFile(process.argv[4],'utf8')):null;
const pointReplies=process.argv[5]?JSON.parse(await fs.readFile(process.argv[5],'utf8')):null;
const measurementReplies=process.argv[6]?JSON.parse(await fs.readFile(process.argv[6],'utf8')):null;
const replies={first:revisionReplies.state},setupReplies={},allSpatial=[...revisionReplies.allSpatial,...(axisReplies?.allSpatial??[]),...(axisReplies?.partialDirection?[axisReplies.partialDirection]:[]),...(knownSetupReplies?.allSpatial??[]),...(pointReplies?.allSpatial??[]),...(measurementReplies?.allSpatial??[])];
const pause=()=>new Promise(resolve=>setTimeout(resolve,10));
async function fixture(initial=replies.first,uuids=[],setupMode=false){
 const setupData=typeof setupMode==='object'?setupMode:setupReplies;
 const html=await fs.readFile(new URL('./index.html',import.meta.url),'utf8');
 const ids=[...html.matchAll(/id="([^"]+)"/g)].map(m=>m[1]);
 const node=()=>({textContent:'',className:'',style:{},dataset:{},listeners:{},addEventListener(k,f){this.listeners[k]=f;},getBoundingClientRect:()=>({left:0,top:0}),disabled:false,children:[],files:[],setAttribute(k,v){this[k]=v;},appendChild(n){this.children.push(n);},append(...n){this.children.push(...n);},replaceChildren(...n){this.children=n;}});
 const nodes=Object.fromEntries(ids.map(id=>[id,node()]));nodes.xrMode.value='immersive-ar';
 const timers=[],intervals=[],requests=[],painted=[],pointPainted=[],directionPainted=[],events={},resets={};let now=0,callback,ended=0,fail=false,current=initial,draws=0,revisionLoss=false,jointPose=null,rightJoints=null,holdCapture=false,finishCapture=null,spatialTransform=v=>v;
 const ctx={fillRect(){},fillText(t){painted.push(t);},beginPath(){},moveTo(){},lineTo(){},stroke(){},arc(){},fill(){}};nodes.sceneCanvas.getContext=()=>ctx;nodes.pointCanvas.getContext=()=>({...ctx,fillText:t=>pointPainted.push(t)});nodes.directionCanvas.getContext=()=>({...ctx,fillText:t=>{directionPainted.push(t);painted.push(t);}});
 const gl=new Proxy({drawArrays(){draws++;},getShaderParameter:()=>true,getProgramParameter:()=>true,getAttribLocation:()=>0,makeXRCompatible:async()=>{}},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),updateRenderState(){},requestAnimationFrame:f=>callback=f,end:async()=>{ended++;events.end?.();}};
 const env=vm.createContext({console,JSON,Error,Date,URLSearchParams,Float32Array,Uint8Array,TextDecoder,TextEncoder,crypto:{subtle:webcrypto.subtle,randomUUID:()=>uuids.shift()??'known191'},btoa:s=>Buffer.from(s,'binary').toString('base64'),AbortSignal,structuredClone,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});},setInterval:f=>intervals.push(f),XRWebGLLayer:class{},document:{getElementById:id=>nodes[id],createElement:tag=>tag==='canvas'?{getContext:()=>ctx}:node()},navigator:{xr:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-ar');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor']);return xr;}}},fetch:async(path,options={})=>{requests.push({path,options});if(fail)throw Error('offline');if(path==='/state')return new Response(JSON.stringify(current));if(path.startsWith('/spatial?')){const q=new URL('http://test'+path).searchParams;const value=allSpatial.find(v=>v.basis_sha256===q.get('basis')&&v.context.key===q.get('context')&&v.condition===q.get('condition')&&v.offset===Number(q.get('offset'))&&(v.projection?.target.key??null)===q.get('target')&&(v.overlay?.offset??null)===(q.has('target_offset')?Number(q.get('target_offset')):null)&&(v.original_measurement?.id??null)===q.get('inspect'));if(!value)throw Error('No actual spatial reply');return new Response(JSON.stringify(spatialTransform(value)));}if(path==='/session')return new Response(JSON.stringify({token:'explicit-test-token'}));if(path==='/observations'){assert.equal(options.method,'POST');assert.equal(options.headers['X-Labspace-Token'],'explicit-test-token');return new Response(JSON.stringify({added:true,sha256:'c'.repeat(64)}));}if(path==='/packets'){const value=JSON.parse(options.body),raw=Buffer.from(value.packet_base64,'base64');assert.equal(options.headers['Content-Type'],'application/json');return new Response(JSON.stringify({accepted:true,added:Object.keys(value.uncertainties).length,selected:Object.keys(value.uncertainties).length,sha256:createHash('sha256').update(raw).digest('hex')}));}if(path==='/capture-scene'){assert.ok(setupMode);assert.deepEqual(JSON.parse(options.body),setupData.proposal);return new Response(JSON.stringify(setupData.preview));}if(path==='/configuration'){assert.deepEqual(JSON.parse(options.body),setupMode?setupData.preview.request:revisionReplies.request);if(revisionLoss){revisionLoss=false;throw Error('Lost durable acknowledgement');}return new Response(JSON.stringify(setupMode?setupData.ack:revisionReplies.ack));}if(path==='/xr-observations'&&holdCapture)return await new Promise(resolve=>{finishCapture=()=>{const d=JSON.parse(options.body);resolve(new Response(JSON.stringify({accepted:true,added:true,sha256:createHash('sha256').update(options.body).digest('hex'),frame:d.profile.frame,group:d.profile.group,reference:d.sample.reference,generation:d.sample.generation,native_time_ns:String(Math.round(d.sample.callback_timestamp_ms*1e6)),id:'fixture-ack'})));};});if(path==='/resume')return new Response(JSON.stringify({resumed:true}));throw Error('Unexpected route');}});
 const modules=new Map();async function load(url){if(!modules.has(url))modules.set(url,fs.readFile(new URL(url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env,identifier:url})));return modules.get(url);}
 const entry=await load(new URL('./app.mjs',import.meta.url).href);await entry.link((name,ref)=>load(name.startsWith('./shared/')?new URL('../demo/lab-transfer/'+name.slice(9),import.meta.url).href:new URL(name,ref.identifier).href));await entry.evaluate();await pause();
 const identity=Array.from({length:16},(_,i)=>+(i%5===0));
 function frame(t,q=[0,0,0,1]){now=t;const matrix=[...identity];matrix[13]=1.6;const head={transform:{position:{x:0,y:1.6,z:0},orientation:{x:q[0],y:q[1],z:q[2],w:q[3]},matrix},views:[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}]};callback(t,{session:xr,getViewerPose:()=>head,getJointPose(name){if(name?.right){const p=rightJoints?.[name.name];return p?{emulatedPosition:false,transform:{position:{x:p[0],y:p[1],z:p[2]}}}:null;}if(!jointPose)throw Error('No capture');return jointPose(name);},getPose(){throw Error('No capture');}});}
 return {pointPainted,directionPainted,nodes,xr,events,resets,requests,painted,frame,timers,intervals,setSpatialTransform:f=>spatialTransform=f,setJoints:f=>jointPose=f,setRightJoints:v=>rightJoints=v,setHoldCapture:v=>holdCapture=v,finishCapture:()=>finishCapture?.(),setFail:v=>fail=v,setReply:v=>current=v,setRevisionLoss:v=>revisionLoss=v,get ended(){return ended;},get draws(){return draws;}};
}


const view=new SceneView(),sv=new SpatialView();view.accept(replies.first,0);sv.accept(revisionReplies.spatial,view,0,0);
assert.equal(view.posterior(1).interpretation.kind,'known-continuous');
assert.deepEqual(view.posterior(1).probabilities,{});
assert.equal(sv.value.probability,null);assert.equal(displayedOriginals(sv.value).length,54);
assert.ok(geometry(sv.value).geometry.some(g=>g.color[0]===1&&g.color[1]===.55));
const contour=geometry(sv.value).geometry.find(g=>g.color[0]===.6).vertices;for(let k=0;k<3;k++)assert.ok(Math.abs(contour.filter((_,i)=>i%3===k).reduce((s,x)=>s+x,0)/(contour.length/3)-sv.value.projection.translation_mean[k])<1e-10);
for(const mutate of [v=>v.posterior.probabilities={declared:1},v=>v.posterior.best='made-up',v=>v.posterior.tied=['declared']]){const bad=structuredClone(replies.first);mutate(bad);assert.throws(()=>new SceneView().accept(bad,0));}
for(const mutate of [v=>v.probability=1,v=>v.policy='finite',v=>v.projection.rotation[0][0]+=1,v=>v.projection.pose_covariance_left[0][0]=-1,v=>v.frame_pose.pose_covariance_left[0][0]=-1,v=>v.overlay.points[0].id=v.points[0].id]){const bad=structuredClone(revisionReplies.spatial);mutate(bad);assert.throws(()=>new SpatialView().accept(bad,view,0,0));}
assert.equal(sv.current(view,6000),null);
const app=await fixture();
assert.match(app.nodes.best.textContent,/Declared correspondences/);
assert.equal(app.nodes.conditions.children.length,0);
app.nodes.sceneFrame.value=revisionReplies.spatial.context.key;app.nodes.sceneFrame.onchange();await pause();
app.nodes.sceneTarget.value=revisionReplies.spatial.projection.target.key;app.nodes.sceneTarget.onchange();await pause();
app.nodes.overlayTarget.checked=true;app.nodes.overlayTarget.onchange();await pause();
assert.match(app.nodes.spatialStatus.textContent,/declared correspondences/);
assert.match(app.nodes.spatialStatus.textContent,/target originals/);
assert.ok(app.requests.every(r=>r.path==='/session'||r.path==='/state'||r.path.startsWith('/spatial?')));
const badSpatial=structuredClone(revisionReplies.spatial);delete badSpatial.overlay;
app.setSpatialTransform(()=>badSpatial);await app.nodes.sceneTarget.onchange();await pause();assert.match(app.nodes.spatialStatus.textContent,/differs|Malformed/);
const capture=new HandCapture({changed(){},send:async()=>{}});capture.descriptor=()=>({frame:'same',reference:'same-ref',generation:0});capture.recordedContext=()=>({origin:'owner'});capture.acquisition='new-session';const liveReference={};capture.referenceSpace=liveReference;capture.session={visibilityState:'visible'};const current={frame:'same',reference:'same-ref',generation:0,origin:'owner',acquisition:'new-session'};assert.ok(capture.matches(current,liveReference));assert.equal(capture.matches({...current,acquisition:'old-session'},liveReference),false);assert.equal(capture.matches({...current,origin:'other-owner'},liveReference),false);assert.equal(capture.matches(current,{}),false);
const denied=structuredClone(replies.first);denied.state='refused';denied.reason='read grant lost';denied.posterior=null;denied.calculation=null;denied.spatial=null;
app.setReply(denied);await app.timers.at(-1).f();assert.match(app.nodes.best.textContent,/No current interpretation/);
console.log('Known continuous actual HTTP state/shared renderer: no fake probability, source-qualified dual pages, original values, malformed/aged refusal, read-only desktop and permission clearing PASS');

if(axisReplies){
 const state=new SceneView();state.accept(axisReplies.state,0);const spatial=new SpatialView();for(const reply of axisReplies.allSpatial){spatial.accept(reply,state,0,0);assert.equal(reply.directions.length,1);assert.deepEqual(reply.directions[0].direction,[0,1,0]);assert.equal(reply.directions[0].sources.length,1);assert.equal(spatial.current(state,5001),null);}
 const reply=axisReplies.allSpatial[0];
 for(const mutate of [v=>delete v.directions,v=>v.directions[0].direction[0]=1,v=>v.directions[0].tangent_basis[1][0]=1,v=>v.directions[0].covariance_rad2[0][0]=-1,v=>v.directions[0].shared[0].loading.push([0,0]),v=>v.directions[0].reference='other',v=>v.directions.push(v.directions[0]),v=>v.directions[0].time_ns='999999999999999999999999']){const bad=structuredClone(reply);mutate(bad);assert.throws(()=>new SpatialView().accept(bad,state,0,0));}
 for(const mutate of [q=>q.feature='different',q=>q.frame='different',q=>q.basis='independent',q=>q.nullity=1,q=>q.mean=[1,1,0],q=>q.tangent_basis[0][0]+=1,q=>q.covariance_rad2=[[0,1e-5],[1e-5,0]],q=>q.covariance_rad2[0][1]+=.1,q=>q.state='unavailable']){const bad=structuredClone(reply);mutate(bad.directions[0].model_direction);assert.throws(()=>new SpatialView().accept(bad,state,0,0));}
 const early=await fixture(axisReplies.states.partial_direction);early.nodes.sceneFrame.value=axisReplies.partialDirection.context.key;early.nodes.sceneFrame.onchange();await pause();
 assert.equal(axisReplies.partialDirection.frame_pose,null);assert.match(early.nodes.directionDetails.textContent,/model_direction/);assert.match(early.nodes.directionDetails.textContent,/observable/);assert.ok(early.painted.some(t=>t.includes('gold joint estimate')));assert.equal(early.nodes.directionChoice.disabled,false);assert.ok(early.requests.every(r=>r.path==='/session'||r.path==='/state'||r.path.startsWith('/spatial?')));
 const beforeChoice=early.requests.length;early.nodes.directionChoice.onchange();assert.equal(early.requests.length,beforeChoice);
 early.setReply(axisReplies.states.denied);await early.timers.at(-1).f();assert.equal(early.nodes.directionChoice.disabled,true);assert.equal(early.directionPainted.at(-1),'No current authorized direction selected');
 const first=axisReplies.requests[0],sample=first.sample;
 const live=await fixture(axisReplies.state,[sample.session,sample.clock.slice('xr-display-'.length),sample.reference]);
 const bytes=new TextEncoder().encode(JSON.stringify(first.profile));live.nodes.axisProfile.files=[{size:bytes.length,arrayBuffer:async()=>bytes.buffer}];await live.nodes.axisLoad.onclick();assert.equal(live.requests.filter(r=>r.path==='/xr-observations').length,0);
 await live.nodes.enter.onclick();assert.match(live.nodes.axisContext.textContent,/reference-axis-derived/);assert.equal(live.nodes.axisRecord.disabled,false);
 live.frame(100);assert.ok(live.painted.includes('Record reference axis'));assert.equal(live.requests.filter(r=>r.path==='/xr-observations').length,0);
 live.nodes.axisRecord.onclick();live.frame(101);await pause();let posted=live.requests.filter(r=>r.path==='/xr-observations');assert.equal(posted.length,1);const original=posted[0].options.body,d=JSON.parse(original);assert.equal(d.format,'labspace-reference-axis-v1');assert.deepEqual(d.profile,first.profile);assert.equal(d.sample.session,sample.session);assert.equal(d.sample.reference,sample.reference);assert.match(live.nodes.captureStatus.textContent,/unknown/);
 assert.equal(live.nodes.axisLoad.disabled,true);live.resets.reset();assert.equal(live.nodes.captureRetry.disabled,false);live.nodes.captureRetry.onclick();await pause();posted=live.requests.filter(r=>r.path==='/xr-observations');assert.equal(posted.length,2);assert.equal(posted[1].options.body,original);assert.equal(live.nodes.captureStart.disabled,true);
 assert.ok(live.nodes.directionDetails.textContent.includes('covariance_rad2'));
 live.setReply(axisReplies.states.denied);await live.timers.at(-1).f();assert.equal(live.nodes.directionDetails.textContent,'No current authorized direction view');assert.equal(live.nodes.axisRecord.disabled,true);
 console.log('Actual app/shared renderer direction HTTP: original charts/uncertainty, malformed/aged/refused clearing, explicit desktop/XR control, no auto capture, exact unknown retry after reset PASS');
}

if(knownSetupReplies){
 const data=knownSetupReplies,sample=data.browser.requests[0].sample;
 async function opened(){
  const live=await fixture(data.before,[sample.session,sample.clock.slice('xr-display-'.length),sample.reference,...Array(8).fill(data.proposal.operation_id)],data);
  const file=(node,value)=>{const bytes=new TextEncoder().encode(JSON.stringify(value));node.files=[{size:bytes.length,arrayBuffer:async()=>bytes.buffer}];};
  file(live.nodes.captureProfile,data.browser.hand);await live.nodes.captureLoad.onclick();file(live.nodes.axisProfile,data.browser.axis);await live.nodes.axisLoad.onclick();
  await live.nodes.enter.onclick();assert.equal(live.nodes.captureStart.disabled,true);assert.equal(live.nodes.axisRecord.disabled,true);
  live.nodes.captureSceneKnown.checked=true;live.nodes.captureSceneKnown.onchange();live.nodes.captureSceneAxis.checked=true;live.nodes.captureSceneAxis.onchange();file(live.nodes.captureSceneFile,data.proposal.declaration);
  await live.nodes.prepareCaptureScene.onclick();assert.match(live.nodes.captureSceneStatus.textContent,/Prepared only/);assert.equal(live.nodes.applyCaptureScene.disabled,false);
  assert.equal(live.requests.filter(r=>['/configuration','/xr-observations'].includes(r.path)).length,0);
  assert.match(live.nodes.captureSceneReview.textContent,/registered_references_before/);assert.match(live.nodes.captureSceneReview.textContent,/numerical seeds/);
  return live;
 }
 const live=await opened();
 live.nodes.captureSceneAll.checked=true;live.nodes.captureSceneAll.onchange();assert.equal(live.nodes.applyCaptureScene.disabled,true);await live.nodes.prepareCaptureScene.onclick();assert.equal(live.nodes.applyCaptureScene.disabled,false);
 live.setRevisionLoss(true);await live.nodes.applyCaptureScene.onclick();let posts=live.requests.filter(r=>r.path==='/configuration');assert.equal(posts.length,1);assert.deepEqual(JSON.parse(posts[0].options.body),data.preview.request);assert.match(live.nodes.revisionAck.textContent,/unresolved/);assert.equal(live.nodes.axisLoad.disabled,true);
 live.resets.reset();await live.nodes.retryRevision.onclick();posts=live.requests.filter(r=>r.path==='/configuration');assert.equal(posts.length,2);assert.equal(posts[1].options.body,posts[0].options.body);assert.equal(live.requests.filter(r=>r.path==='/xr-observations').length,0);
 live.setReply(data.registered);await live.timers.at(-1).f();assert.equal(live.nodes.captureStart.disabled,true);assert.equal(live.nodes.axisRecord.disabled,true); // Reset after apply needs another explicit new frame.
 const accepted=await opened();await accepted.nodes.applyCaptureScene.onclick();accepted.setReply(data.registered);await accepted.timers.at(-1).f();assert.equal(accepted.nodes.captureStart.disabled,false);assert.equal(accepted.nodes.axisRecord.disabled,false);assert.equal(accepted.requests.filter(r=>r.path==='/xr-observations').length,0);accepted.frame(200);assert.ok(accepted.painted.includes('Record reference axis'));
 accepted.nodes.captureSceneKnown.onchange();assert.equal(accepted.nodes.applyCaptureScene.disabled,true);
 console.log('Actual known setup app HTTP: exact source-qualified descriptors/definition/declaration, hand+axis registration, review without writes, stopped Apply, no automatic sample, scope invalidation, lost-ack/reset/exact retry PASS');
}

if(pointReplies){
 const early=await fixture(pointReplies.partialState);early.nodes.sceneFrame.value=pointReplies.partialPoint.context.key;early.nodes.sceneFrame.onchange();await pause();
 const e={clientX:450,clientY:250,pointerId:1};early.nodes.sceneCanvas.listeners.pointerdown(e);early.nodes.sceneCanvas.listeners.pointerup(e);
 assert.equal(early.nodes.pointCanvas.hidden,false);assert.match(early.nodes.pointDetails.textContent,/model_point/);assert.match(early.nodes.pointDetails.textContent,/observable/);assert.ok(early.pointPainted.some(t=>t.includes('gold joint point')));
 assert.ok(early.requests.every(r=>r.path==='/session'||r.path==='/state'||r.path.startsWith('/spatial?')));
 early.setReply(pointReplies.denied);await early.timers.at(-1).f();assert.equal(early.nodes.pointCanvas.hidden,true);assert.match(early.pointPainted.at(-1),/Select a point/);assert.doesNotMatch(early.nodes.pointDetails.textContent,/model_point/);
 const bad=await fixture(pointReplies.partialState);bad.setSpatialTransform(v=>{const r=structuredClone(v);if(r.points.length)r.points[0].model_point.frame='different';return r;});bad.nodes.sceneFrame.value=pointReplies.partialPoint.context.key;bad.nodes.sceneFrame.onchange();await pause();assert.match(bad.nodes.spatialStatus.textContent,/Point query binding/);assert.equal(bad.nodes.pointCanvas.hidden,true);
 console.log('Actual app point inspector: single-point joint query despite free pose, existing click selection, native axes, no writes, exact canvas clearing on permission loss and malformed binding PASS');
}

if(measurementReplies){
 const data=measurementReplies,early=await fixture(data.early);early.nodes.sceneFrame.value=data.page.context.key;early.nodes.sceneFrame.onchange();await pause();
 const e={clientX:450,clientY:250,pointerId:1};early.nodes.sceneCanvas.listeners.pointerdown(e);early.nodes.sceneCanvas.listeners.pointerup(e);
 assert.equal(early.nodes.inspectUncertainty.disabled,false);assert.doesNotMatch(early.nodes.originalUncertainty.textContent,/observation_sha256/);
 early.nodes.inspectUncertainty.onclick();await pause();assert.match(early.nodes.originalUncertainty.textContent,/observation_sha256/);assert.match(early.nodes.originalUncertainty.textContent,/shared/);assert.match(early.nodes.originalUncertainty.textContent,/supplied assumptions/);assert.ok(early.requests.some(r=>new URL(r.path,'http://test').searchParams.get('inspect')===data.detail.original_measurement.id));
 const rendered=JSON.parse(early.nodes.originalUncertainty.textContent);delete rendered.meaning;assert.deepEqual(rendered,data.detail.original_measurement);
 assert.ok(early.requests.every(r=>r.path==='/session'||r.path==='/state'||r.path.startsWith('/spatial?')));
 early.nodes.sceneCanvas.listeners.pointerdown({...e,clientX:0,clientY:0});early.nodes.sceneCanvas.listeners.pointerup({...e,clientX:0,clientY:0});assert.equal(early.nodes.inspectUncertainty.disabled,true);assert.doesNotMatch(early.nodes.originalUncertainty.textContent,/observation_sha256/);
 early.nodes.sceneCanvas.listeners.pointerdown(e);early.nodes.sceneCanvas.listeners.pointerup(e);early.nodes.inspectUncertainty.onclick();await pause();assert.match(early.nodes.originalUncertainty.textContent,/observation_sha256/);
 early.setReply(data.denied);await early.timers.at(-1).f();assert.equal(early.nodes.inspectUncertainty.disabled,true);assert.doesNotMatch(early.nodes.originalUncertainty.textContent,/observation_sha256/);
 const bad=await fixture(data.early);bad.nodes.sceneFrame.value=data.page.context.key;bad.nodes.sceneFrame.onchange();await pause();bad.nodes.sceneCanvas.listeners.pointerdown(e);bad.nodes.sceneCanvas.listeners.pointerup(e);bad.setSpatialTransform(v=>{const x=structuredClone(v);if(x.original_measurement)x.original_measurement.context_key='bad';return x;});bad.nodes.inspectUncertainty.onclick();await pause();assert.match(bad.nodes.spatialStatus.textContent,/Original measurement binding/);assert.doesNotMatch(bad.nodes.originalUncertainty.textContent,/observation_sha256/);
 const missing=await fixture(data.early);missing.nodes.sceneFrame.value=data.page.context.key;missing.nodes.sceneFrame.onchange();await pause();missing.nodes.sceneCanvas.listeners.pointerdown(e);missing.nodes.sceneCanvas.listeners.pointerup(e);missing.setSpatialTransform(v=>{const x=structuredClone(v);delete x.original_measurement;return x;});missing.nodes.inspectUncertainty.onclick();await pause();assert.match(missing.nodes.spatialStatus.textContent,/differs from requested inspection/);assert.doesNotMatch(missing.nodes.originalUncertainty.textContent,/observation_sha256/);
 console.log('Actual original uncertainty inspector: explicit read-only action, exact canonical covariance/shared/provenance/native time, selection clearing, permission clearing and malformed binding refusal PASS');
}
