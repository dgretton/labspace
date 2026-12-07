import assert from 'node:assert/strict';
import {ControllerView,REPORTED_GUIDE_M} from './controllers.mjs';
const view=new ControllerView(),ref={},source={handedness:'left',gripSpace:{}};
let raw={transform:{position:{x:1,y:2,z:3},orientation:{x:0,y:0,z:0,w:1}},emulatedPosition:false};
const frame={session:{inputSources:[source]},getPose:()=>raw};
let r=view.update(frame,ref);assert.deepEqual(r.geometry[0].color,[.2,1,.35,1]);assert.deepEqual(r.geometry[0].vertices.slice(-3),REPORTED_GUIDE_M.map((v,i)=>v+i+1));assert.match(r.warnings[0],/capture calibration missing/);
raw=null;r=view.update(frame,ref);assert.deepEqual(r.geometry[0].color,[1,.15,.15,1]);assert.match(r.warnings[0],/TRACKING LOST: left controller.*last pose/);
// Neither a new runtime source nor a reset inherits an old world pose.
frame.session.inputSources=[{...source}];r=view.update(frame,ref);assert.equal(r.geometry.length,0);assert.match(r.warnings[0],/TRACKING LOST/);
raw={transform:{position:{x:1,y:2,z:3},orientation:{x:0,y:0,z:0,w:1}},emulatedPosition:false};r=view.update(frame,ref,[0,-.1,0]);assert.deepEqual(r.geometry[0].vertices.slice(-3),[1,1.9,3]);assert.equal(r.warnings.length,0);
raw.emulatedPosition=true;r=view.update(frame,ref);assert.deepEqual(r.geometry[0].color,[1,.15,.15,1]);r=view.update(frame,{});assert.equal(r.geometry.length,0);
raw.emulatedPosition=false;raw.transform.position.x=NaN;r=view.update(frame,ref);assert.equal(r.geometry.length,0);
frame.session.inputSources=[source,{...source}];r=view.update(frame,ref);assert.equal(r.geometry.length,0);assert.match(r.warnings[0],/AMBIGUOUS/);
view.reset();frame.session.inputSources=[];assert.deepEqual(view.update(frame,ref),{geometry:[],warnings:[]});
console.log('Display-only controllers: validated current pose, labelled red last pose, calibrated/reported guide, reset/source/ambiguity boundaries pass.');
