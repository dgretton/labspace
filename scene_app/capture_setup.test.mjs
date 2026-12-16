import assert from 'node:assert/strict';
import {CaptureSetup} from './capture_setup.mjs';
const d={frame:'sensor',reference:'original',generation:0,group:'position',clock:'native'},c={revision:1,scene_sha256:'a'.repeat(64),revision_sha256:'b'.repeat(64)},ref={},declaration={explicit:true};
const start=()=>{const x=new CaptureSetup();x.begin(d,c,ref,declaration,'operation');return x;};
const v={format:'labspace-capture-scene-preview-v1',configuration:c,request:{operation_id:'operation',expected_scene_sha256:c.scene_sha256,scene:{explicit:true},geometry:null},review:{descriptor:{clock:d.clock,group:d.group,generation:0,reference:d.reference,frame:d.frame}}};
const x=start();x.accept(v,d,c,ref,100);assert.deepEqual(JSON.parse(x.request(d,c,ref).raw),v.request);
for(const change of [v=>v.request.operation_id='other',v=>v.request.expected_scene_sha256='f'.repeat(64),v=>v.review.descriptor.generation++,v=>v.configuration.revision_sha256='f'.repeat(64)]){const b=structuredClone(v);change(b);assert.throws(()=>start().accept(b,d,c,ref,1));}
for(const args of [[{...d,reference:'new'},c,ref,1],[d,{...c,revision:2},ref,1],[d,c,{},1],[d,c,ref,5001]])assert.throws(()=>start().accept(v,...args));
assert.throws(()=>x.request({...d,generation:1},c,ref));x.clear();assert.throws(()=>x.request(d,c,ref));
console.log('Capture preparation rejects changed references, models, operation IDs, malformed/delayed replies and stale application requests.');
const descriptors=[d,{...d,group:'second'},{...d,frame:'other'}];
const batchStart=()=>{const c=new CaptureSetup();const raw=JSON.parse(c.begin(descriptors,globalThis.structuredClone(v.configuration),ref,declaration,'operation'));assert.equal(raw.format,'labspace-capture-placements-setup-v1');assert.deepEqual(raw.descriptors,descriptors);assert.equal(Object.hasOwn(raw,'descriptor'),false);return c;};
const batchValue={...structuredClone(v),review:{descriptors:descriptors.map(p=>({clock:p.clock,group:p.group,frame:p.frame,generation:p.generation,reference:p.reference}))}};
const batch=batchStart();batch.accept(batchValue,descriptors,c,ref,1);assert.deepEqual(JSON.parse(batch.request(descriptors,c,ref).raw),v.request);
for(const change of [p=>p.review.descriptors.pop(),p=>p.review.descriptors.reverse(),p=>p.review.descriptors.push(descriptors[0]),p=>p.review.descriptors[1].clock='wrong',p=>p.review.descriptors[2].extra=true,p=>p.review.descriptors={},p=>p.review.descriptors[1]=null,p=>p.review.descriptors[0].frame='wrong']){const bad=structuredClone(batchValue);change(bad);assert.throws(()=>batchStart().accept(bad,descriptors,c,ref,1));}
for(const ds of [descriptors.slice(1),[...descriptors].reverse(),d])assert.throws(()=>batch.request(ds,c,ref));
assert.throws(()=>batchStart().accept(batchValue,descriptors,c,ref,5001));assert.throws(()=>batch.request(descriptors,c,{}));
console.log('Complete placement-list response binding, exact field/key validation, scope/order/reference changes and whole-request age pass.');
