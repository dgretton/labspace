import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import {webcrypto,createHash} from 'node:crypto';
import {SceneView} from './state.mjs';
const replies=JSON.parse(await fs.readFile(process.argv[2],'utf8'));
const appState=JSON.parse(await fs.readFile(process.argv[3],'utf8'));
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

async function fixture(){
 const html=await fs.readFile(new URL('./index.html',import.meta.url),'utf8');
 const ids=[...html.matchAll(/id="([^"]+)"/g)].map(m=>m[1]);
 const node=()=>({textContent:'',className:'',style:{},disabled:false,children:[],files:[],setAttribute(k,v){this[k]=v;},appendChild(n){this.children.push(n);},append(...n){this.children.push(...n);},replaceChildren(...n){this.children=n;}});
 const nodes=Object.fromEntries(ids.map(id=>[id,node()]));nodes.xrMode.value='immersive-ar';
 const timers=[],intervals=[],requests=[],painted=[],events={},resets={};let now=0,callback,ended=0,fail=false,current=replies.first,draws=0;
 const ctx={fillRect(){},fillText(t){painted.push(t);}};
 const gl=new Proxy({drawArrays(){draws++;},getShaderParameter:()=>true,getProgramParameter:()=>true,getAttribLocation:()=>0,makeXRCompatible:async()=>{}},{get:(o,k)=>o[k]??(()=>({}))});nodes.canvas.getContext=()=>gl;
 const xr={inputSources:[],visibilityState:'visible',renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}},addEventListener:(k,f)=>events[k]=f,requestReferenceSpace:async()=>({addEventListener:(k,f)=>resets[k]=f}),updateRenderState(){},requestAnimationFrame:f=>callback=f,end:async()=>{ended++;events.end?.();}};
 const env=vm.createContext({console,JSON,Error,Date,Float32Array,Uint8Array,TextDecoder,TextEncoder,crypto:webcrypto,btoa:s=>Buffer.from(s,'binary').toString('base64'),AbortSignal,structuredClone,performance:{now:()=>now},setTimeout:(f,ms)=>{timers.push({f,ms});},setInterval:f=>intervals.push(f),XRWebGLLayer:class{},document:{getElementById:id=>nodes[id],createElement:tag=>tag==='canvas'?{getContext:()=>ctx}:node()},navigator:{xr:{requestSession:async(mode,options)=>{assert.equal(mode,'immersive-ar');assert.deepEqual(Array.from(options.requiredFeatures),['local-floor']);return xr;}}},fetch:async(path,options={})=>{requests.push({path,options});if(fail)throw Error('offline');if(path==='/state')return new Response(JSON.stringify(current));if(path==='/session')return new Response(JSON.stringify({token:'explicit-test-token'}));if(path==='/observations'){assert.equal(options.method,'POST');assert.equal(options.headers['X-Labspace-Token'],'explicit-test-token');return new Response(JSON.stringify({added:true,sha256:'c'.repeat(64)}));}if(path==='/packets'){const value=JSON.parse(options.body),raw=Buffer.from(value.packet_base64,'base64');assert.equal(options.headers['Content-Type'],'application/json');return new Response(JSON.stringify({accepted:true,added:Object.keys(value.uncertainties).length,selected:Object.keys(value.uncertainties).length,sha256:createHash('sha256').update(raw).digest('hex')}));}if(path==='/resume')return new Response(JSON.stringify({resumed:true}));throw Error('Unexpected route');}});
 const modules=new Map();async function load(url){if(!modules.has(url))modules.set(url,fs.readFile(new URL(url),'utf8').then(code=>new vm.SourceTextModule(code,{context:env,identifier:url})));return modules.get(url);}
 const entry=await load(new URL('./app.mjs',import.meta.url).href);await entry.link((name,ref)=>load(name.startsWith('./shared/')?new URL('../demo/lab-transfer/'+name.slice(9),import.meta.url).href:new URL(name,ref.identifier).href));await entry.evaluate();await pause();
 const identity=Array.from({length:16},(_,i)=>+(i%5===0));
 function frame(t,q=[0,0,0,1]){now=t;const matrix=[...identity];matrix[13]=1.6;const head={transform:{position:{x:0,y:1.6,z:0},orientation:{x:q[0],y:q[1],z:q[2],w:q[3]},matrix},views:[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}]};callback(t,{session:xr,getViewerPose:()=>head,getJointPose(){throw Error('No capture');},getPose(){throw Error('No capture');}});}
 return {nodes,xr,events,resets,requests,painted,frame,timers,intervals,setFail:v=>fail=v,setReply:v=>current=v,get ended(){return ended;},get draws(){return draws;}};
}
const f=await fixture();assert.match(f.nodes.best.textContent,/a$/);assert.match(f.nodes.calculation.textContent,/Solver/);assert.equal(f.requests.length,1);
await f.nodes.enter.onclick();f.frame(0);assert.ok(f.painted.includes('Working interpretation: a'));assert.equal(f.requests.length,1);
f.xr.visibilityState='hidden';f.events.visibilitychange();const draws=f.draws;f.frame(100);assert.equal(f.draws,draws);
f.xr.visibilityState='visible';f.events.visibilitychange();f.resets.reset();f.frame(200);assert.match(f.nodes.xrStatus.textContent,/Scene evidence unchanged/);
f.setReply(replies.revised);await f.timers.at(-1).f();assert.match(f.nodes.best.textContent,/b$/);
f.setFail(true);await f.timers.at(-1).f();assert.equal(f.nodes.best.textContent,'No current interpretation');assert.match(f.nodes.calculation.textContent,/No current/);
f.setFail(false);f.setReply(replies.resumed);await f.timers.at(-1).f();assert.match(f.nodes.best.textContent,/b$/);
assert.ok(f.requests.every(r=>r.path==='/state'));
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
const direction=[0,-.35,-1.25],length=Math.hypot(...direction),unit=direction.map(v=>v/length),scale=Math.sqrt(2*(1-unit[2])),q=[unit[1]/scale,-unit[0]/scale,0,scale/2];
for(let t=300;t<=1300;t+=100)f.frame(t,q);f.events.select({inputSource:right});await pause();assert.equal(f.ended,1);
assert.deepEqual(model.panel(13000).controls,['exit']);
console.log('Actual HTTP states -> independent posterior UI/shared renderer: revision, outage/local-only, recovery, permissions, age/basis refusal, explicit ingress, XR lifecycle and no acquisition/effects pass.');
