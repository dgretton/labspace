// Existing application modules exercised with fresh real HTTP replies; no browser/device.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
import {SceneView} from './state.mjs';
import {SpatialView,geometry,displayedOriginals} from './spatial.mjs';
import {HandCapture} from './capture.mjs';
const revisionReplies=JSON.parse(await fs.readFile(process.argv[2],'utf8'));
const replies={first:revisionReplies.state},setupReplies={},allSpatial=revisionReplies.allSpatial;
const pause=()=>new Promise(resolve=>setTimeout(resolve,10));
async function fixture(initial=replies.first,uuids=[],setupMode=false){
 const setupData=typeof setupMode==='object'?setupMode:setupReplies;
 const html=await fs.readFile(new URL('./index.html',import.meta.url),'utf8');
 const ids=[...html.matchAll(/id="([^"]+)"/g)].map(m=>m[1]);
 const node=()=>({textContent:'',className:'',style:{},dataset:{},addEventListener(){},getBoundingClientRect:()=>({left:0,top:0}),disabled:false,children:[],files:[],setAttribute(k,v){this[k]=v;},appendChild(n){this.children.push(n);},append(...n){this.children.push(...n);},replaceChildren(...n){this.children=n;}});
 const nodes=Object.fromEntries(ids.map(id=>[id,node()]));nodes.xrMode.value='immersive-ar';
 const timers=[],intervals=[],requests=[],painted=[],events={},resets={};let now=0,callback,ended=0,fail=false,current=initial,draws=0,revisionLoss=false,jointPose=null,rightJoints=null,holdCapture=false,finishCapture=null,spatialTransform=v=>v;
 const ctx={fillRect(){},fillText(t){painted.push(t);},beginPath(){},moveTo(){},lineTo(){},stroke(){},arc(){},fill(){}};nodes.sceneCanvas.getContext=()=>ctx;
 const gl=new Proxy({drawArrays(){draws++;},getShaderParameter:()=>true,getProgramParameter:()=>true,getAttribLocation:()=>0,makeXRCompatible:async()=>{}},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),updateRenderState(){},requestAnimationFrame:f=>callback=f,end:async()=>{ended++;events.end?.();}};
 const env=vm.createContext({console,JSON,Error,Date,URLSearchParams,Float32Array,Uint8Array,TextDecoder,TextEncoder,crypto:{subtle:webcrypto.subtle,randomUUID:()=>uuids.shift()??'known191'},btoa:s=>Buffer.from(s,'binary').toString('base64'),AbortSignal,structuredClone,performance:{now:()=>now,timeOrigin:1000000},setTimeout:(f,ms)=>{timers.push({f,ms});},setInterval:f=>intervals.push(f),XRWebGLLayer:class{},document:{getElementById:id=>nodes[id],createElement:tag=>tag==='canvas'?{getContext:()=>ctx}:node()},navigator:{xr:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-ar');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor']);return xr;}}},fetch:async(path,options={})=>{requests.push({path,options});if(fail)throw Error('offline');if(path==='/state')return new Response(JSON.stringify(current));if(path.startsWith('/spatial?')){const q=new URL('http://test'+path).searchParams;const value=allSpatial.find(v=>v.basis_sha256===q.get('basis')&&v.context.key===q.get('context')&&v.condition===q.get('condition')&&v.offset===Number(q.get('offset'))&&(v.projection?.target.key??null)===q.get('target')&&(v.overlay?.offset??null)===(q.has('target_offset')?Number(q.get('target_offset')):null));if(!value)throw Error('No actual spatial reply');return new Response(JSON.stringify(spatialTransform(value)));}if(path==='/session')return new Response(JSON.stringify({token:'explicit-test-token'}));if(path==='/observations'){assert.equal(options.method,'POST');assert.equal(options.headers['X-Labspace-Token'],'explicit-test-token');return new Response(JSON.stringify({added:true,sha256:'c'.repeat(64)}));}if(path==='/packets'){const value=JSON.parse(options.body),raw=Buffer.from(value.packet_base64,'base64');assert.equal(options.headers['Content-Type'],'application/json');return new Response(JSON.stringify({accepted:true,added:Object.keys(value.uncertainties).length,selected:Object.keys(value.uncertainties).length,sha256:createHash('sha256').update(raw).digest('hex')}));}if(path==='/capture-scene'){assert.ok(setupMode);assert.deepEqual(JSON.parse(options.body),setupData.proposal);return new Response(JSON.stringify(setupData.preview));}if(path==='/configuration'){assert.deepEqual(JSON.parse(options.body),setupMode?setupData.preview.request:revisionReplies.request);if(revisionLoss){revisionLoss=false;throw Error('Lost durable acknowledgement');}return new Response(JSON.stringify(setupMode?setupData.ack:revisionReplies.ack));}if(path==='/xr-observations'&&holdCapture)return await new Promise(resolve=>{finishCapture=()=>{const d=JSON.parse(options.body);resolve(new Response(JSON.stringify({accepted:true,added:true,sha256:createHash('sha256').update(options.body).digest('hex'),frame:d.profile.frame,group:d.profile.group,reference:d.sample.reference,generation:d.sample.generation,native_time_ns:String(Math.round(d.sample.callback_timestamp_ms*1e6)),id:'fixture-ack'})));};});if(path==='/resume')return new Response(JSON.stringify({resumed:true}));throw Error('Unexpected route');}});
 const modules=new Map();async function load(url){if(!modules.has(url))modules.set(url,fs.readFile(new URL(url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env,identifier:url})));return modules.get(url);}
 const entry=await load(new URL('./app.mjs',import.meta.url).href);await entry.link((name,ref)=>load(name.startsWith('./shared/')?new URL('../demo/lab-transfer/'+name.slice(9),import.meta.url).href:new URL(name,ref.identifier).href));await entry.evaluate();await pause();
 const identity=Array.from({length:16},(_,i)=>+(i%5===0));
 function frame(t,q=[0,0,0,1]){now=t;const matrix=[...identity];matrix[13]=1.6;const head={transform:{position:{x:0,y:1.6,z:0},orientation:{x:q[0],y:q[1],z:q[2],w:q[3]},matrix},views:[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}]};callback(t,{session:xr,getViewerPose:()=>head,getJointPose(name){if(name?.right){const p=rightJoints?.[name.name];return p?{emulatedPosition:false,transform:{position:{x:p[0],y:p[1],z:p[2]}}}:null;}if(!jointPose)throw Error('No capture');return jointPose(name);},getPose(){throw Error('No capture');}});}
 return {nodes,xr,events,resets,requests,painted,frame,timers,intervals,setSpatialTransform:f=>spatialTransform=f,setJoints:f=>jointPose=f,setRightJoints:v=>rightJoints=v,setHoldCapture:v=>holdCapture=v,finishCapture:()=>finishCapture?.(),setFail:v=>fail=v,setReply:v=>current=v,setRevisionLoss:v=>revisionLoss=v,get ended(){return ended;},get draws(){return draws;}};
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
