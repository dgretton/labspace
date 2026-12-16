import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {HandCapture,JOINTS} from './capture.mjs';
const noise={model_id:'synthetic144',complete:true,conditions:'Explicitly artificial test noise, not a live model',joints:Object.fromEntries(JOINTS.map(n=>[n,{covariance_m2:[[.0001,0,0],[0,.0002,0],[0,0,.0003]],shared:[{id:'synthetic175-common',covariance:[[.0004]],loading:[[1],[0],[0]]}]}]))};
const profile={frame:'sensor/frame',group:'position-a',interval_ms:500,maximum_samples:2,maximum_seconds:30,uncertainty:noise};
const binding={scope:'replace-test-domain',origin:'replace-test-origin'};
let requests=[],loss=false,hold=null;
const ack=raw=>{const r=JSON.parse(raw);return {accepted:true,added:true,sha256:createHash('sha256').update(raw).digest('hex'),id:'test-ack',frame:r.profile.frame,group:r.profile.group,reference:r.sample.reference,generation:r.sample.generation,native_time_ns:'123'};};
const send=async(path,raw,mime)=>{assert.equal(path,'/xr-observations');assert.equal(mime,'application/json');requests.push(raw);if(hold)await hold;if(loss){loss=false;throw Error('Lost acknowledgement');}return ack(raw);};
const c=new HandCapture(send);assert.throws(()=>c.start(0));
const bank={format:'labspace-capture-profiles-v1',profiles:[{id:'a',label:'Placement A',profile:structuredClone(profile)},{id:'b',label:'Placement B',profile:{...structuredClone(profile),group:'position-b'}}]};
c.loadProfiles(bank,binding);bank.profiles[0].profile.group='changed-after-load';assert.equal(c.profile.group,'position-a');
const prior=JSON.stringify(c.choices());
for(const change of [b=>b.profiles=[],b=>b.profiles.push(b.profiles[0]),b=>b.profiles[1].profile.uncertainty=null,b=>b.profiles[1].profile.interval_ms=1,b=>b.profiles[1].label='',b=>b.profiles[1].extra=1,b=>b.format='unknown',b=>b.profiles[1].profile.uncertainty.conditions='x'.repeat(2*1024*1024)]){
 const bad=structuredClone(bank);change(bad);assert.throws(()=>c.loadProfiles(bad,binding));assert.equal(JSON.stringify(c.choices()),prior);assert.equal(c.profile.group,'position-a');
}
assert.throws(()=>c.selectProfile('missing'));const choices=c.choices();choices[0].group='mutated';assert.equal(c.profile.group,'position-a');
const eight={format:bank.format,profiles:Array.from({length:8},(_,i)=>({id:String(i),label:String(i),profile:structuredClone(profile)}))},boundary=new HandCapture(send);boundary.loadProfiles(eight,binding);assert.equal(boundary.choices().length,8);eight.profiles.push({...eight.profiles[0],id:'9'});assert.throws(()=>boundary.loadProfiles(eight,binding));
// Legacy one-profile input remains supported.
boundary.configure(profile,binding);assert.equal(boundary.choices().length,1);
const ref={},left={handedness:'left',hand:new Map(JOINTS.map(n=>[n,n])),profiles:['synthetic']},session={inputSources:[left],visibilityState:'visible'};
let shift=0,missing=false,emulated=false;
const frame={session,getJointPose(name,reference){assert.equal(reference,ref);if(missing)return null;const i=JOINTS.indexOf(name);return {transform:{position:{x:(i%5)*.01,y:Math.floor(i/5)*.013,z:(i%3)*.017+shift},orientation:{x:0,y:0,z:0,w:1}},radius:.01,emulatedPosition:emulated};}};
const settled=async()=>{for(let i=0;i<100&&c.busy;i++)await new Promise(r=>setTimeout(r,5));assert.equal(c.busy,false);};
c.open(session,ref);const firstContext=c.descriptor();assert.equal(c.active,false);assert(c.matches({...firstContext},ref));assert(!c.matches({...firstContext,generation:99},ref));assert(!c.matches(firstContext,{}));
const registration=c.recordedContext();assert.deepEqual(registration,{origin:binding.origin,native_frame:firstContext.frame,session:c.acquisition,reference:firstContext.reference,generation:firstContext.generation});registration.reference='mutated';assert.equal(c.recordedContext().reference,firstContext.reference);
const allDescriptors=c.descriptors();assert.deepEqual(allDescriptors,[firstContext,{...firstContext,group:'position-b'}]);allDescriptors[1].group='caller-change';assert.equal(c.descriptors()[1].group,'position-b');
const repeated=new HandCapture(send);repeated.loadProfiles({...bank,profiles:[{id:'first',label:'First',profile},{id:'same',label:'Same placement',profile},{id:'frame',label:'Another frame',profile:{...profile,frame:'other/frame'}}]},binding);
repeated.open(session,ref);assert.equal(repeated.descriptors().length,2);assert.equal(repeated.descriptors()[0].reference,repeated.descriptors()[1].reference);assert.equal(repeated.descriptors()[0].clock,repeated.descriptors()[1].clock);repeated.close();assert.equal(repeated.descriptors(),null);
c.sample(frame,ref,123,0);assert.equal(requests.length,0);c.start(0);assert.throws(()=>c.selectProfile('b'));c.sample(frame,ref,123.1234567,0);await settled();assert.equal(requests.length,1);assert.equal(c.saved,1);assert.equal(JSON.parse(requests[0]).sample.joints.length,25);
c.sample(frame,ref,200,100);assert.equal(requests.length,1);c.stop();c.sample(frame,ref,800,800);assert.equal(requests.length,1);
// New explicit placement, same actual reference; later position revises earlier site.
c.selectProfile('b');assert.equal(c.active,false);assert.equal(requests.length,1);assert.deepEqual(c.descriptor(),{...firstContext,group:'position-b'});assert.equal(c.referenceSpace,ref);shift=.384;c.start(1000);c.sample(frame,ref,1001.1234567,1000);await settled();const originals=requests.slice();assert.equal(originals.length,2);const pair=originals.map(JSON.parse);assert.equal(pair[0].sample.session,pair[1].sample.session);assert.equal(pair[0].sample.clock,pair[1].sample.clock);assert.equal(pair[0].sample.source.id,pair[1].sample.source.id);assert.deepEqual(pair[1].profile.uncertainty,noise);
loss=true;c.sample(frame,ref,1501,1500);await settled();assert(!c.active&&c.pending);const pending=c.pending.raw;assert.throws(()=>c.start(2000));assert.throws(()=>c.configure(c.profile,binding));assert.throws(()=>c.selectProfile('a'));assert.equal(c.pending.raw,pending);
c.sample(frame,ref,2501,2500);assert.equal(requests.length,3);await c.retry();assert.equal(requests[3],pending);assert(!c.pending&&!c.active);
// Reference reset while an accepted-but-delayed acknowledgement is in flight.
let release;hold=new Promise(r=>release=r);c.start(3000);c.sample(frame,ref,3001,3000);const oldPending=c.pending.raw;assert.throws(()=>c.selectProfile('a'));c.reset();assert(!c.matches(firstContext,ref));assert(!c.active);release();await settled();hold=null;assert.equal(c.context.generation,1);assert.notEqual(c.context.reference,JSON.parse(oldPending).sample.reference);
// Visibility/source/missing/emulated cases never manufacture measurement rows.
c.start(4000);session.visibilityState='hidden';c.sample(frame,ref,4001,4000);assert(!c.active);session.visibilityState='visible';
c.start(5000);missing=true;c.sample(frame,ref,5001,5000);assert(!c.active);missing=false;
c.start(6000);emulated=true;c.sample(frame,ref,6001,6000);assert(!c.active);emulated=false;
c.start(7000);session.inputSources=[left,{...left}];c.sample(frame,ref,7001,7000);assert(!c.active);session.inputSources=[left];
c.start(8000);c.sample(frame,ref,8001,8000);await settled();session.inputSources=[{...left}];c.sample(frame,ref,8501,8500);assert(!c.active);session.inputSources=[left];
c.start(9000);c.sample(frame,ref,39001,39000);assert(!c.active);const savedContext=c.descriptor();c.close();assert(!c.matches(savedContext,ref));assert(!c.referenceSpace);
const recovered=new HandCapture(send);recovered.loadPending(pending);assert.equal(recovered.pending.raw,pending);assert.equal(recovered.descriptor(),null);await recovered.retry();assert.equal(requests.at(-1),pending);assert.equal(recovered.saved,1);assert.equal(recovered.context,null);
if(process.argv[2])await fs.writeFile(process.argv[2],JSON.stringify({profile:JSON.parse(originals[0]).profile,requests:originals},null,2));
console.log('Named placement profiles and legacy single profile, atomic validation/bounds, reference continuity, all25 original joints/clocks, cadence/bounds, exact retry, immutable profiles, source/visibility/reset/end and actual-reference identity pass.');
