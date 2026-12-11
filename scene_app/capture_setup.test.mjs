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
