import assert from 'node:assert/strict';
import {ScenePointer} from './interaction.mjs';
import {pickReach} from './spatial.mjs';
import {Bird,FIT_JOINTS} from '../demo/lab-view/bird.mjs';
import {PanelAnchor} from '../demo/lab-transfer/interaction.mjs';
// Synthetic input geometry only; never a measurement/noise calibration.
export function hand(origin=[-.4,1.25,-.15],closed=false){
 const center=[0,0,-.06],radius=.04,joints={};
 for(const [i,name] of FIT_JOINTS.entries()){const z=1-2*(i+.5)/16,a=i*2.399963229728653,r=Math.sqrt(1-z*z);joints[name]=[radius*r*Math.cos(a),radius*r*Math.sin(a),center[2]+radius*z];}
 joints['index-finger-phalanx-proximal']=[0,0,-.02];joints['thumb-metacarpal']=[0,0,.03];joints['index-finger-tip']=[closed?.02:.06,0,-.06];
 return Object.fromEntries(Object.entries(joints).map(([name,p])=>[name,p.map((v,i)=>v+origin[i])]));
}
const head={position_m:[0,1.6,0],quaternion_xyzw:[0,0,0,1]},anchor=new PanelAnchor();anchor.update(head,0);
const draw={pointer:(_head,ray,_time,controls)=>anchor.hit(ray,controls),surface:(_head,ray)=>anchor.surface(ray)};
const source={handedness:'right',hand:new Map([...FIT_JOINTS,'thumb-metacarpal','index-finger-tip'].map(k=>[k,k]))};
let joints=hand(),emulated=false,missing=false,capturing=false,basis='first';
const reference={},frame={session:{inputSources:[source]},getJointPose(name,ref){assert.equal(ref,reference);const p=joints[name];return missing?null:{emulatedPosition:emulated,transform:{position:{x:p[0],y:p[1],z:p[2]}}};}};
const pointer=new ScenePointer(),controls=['condition','frame','capture','exit'];
const tick=(now,closed=false,origin)=>{joints=hand(origin,closed);return pointer.update({frame,reference,now,head,draw,controls,basis,value:null,offset:null,capturing});};
// No dwell; release then40ms curl selects exactly once. Acquisition-held cannot click.
assert.equal(tick(0,true).action,null);assert.equal(tick(50,true).action,null);
tick(60);assert.equal(tick(100).ready,true);tick(110,true);assert.equal(tick(150,true).action,'control:condition');assert.equal(tick(200,true).action,null);
// While collecting, ANY fresh down edge means Stop, even off-panel and with no left source.
capturing=true;tick(210,false,[2,1,0]);tick(250,false,[2,1,0]);tick(260,true,[2,1,0]);assert.equal(tick(300,true,[2,1,0]).action,'stop');capturing=false;
assert.equal(tick(340,true).action,null);
// Changed displayed basis, tracking loss, emulation and source replacement require release.
tick(350);tick(390);tick(400,true);basis='revised';assert.equal(tick(440,true).action,null);
missing=true;assert.equal(tick(450),null);missing=false;assert.equal(tick(500,true).action,null);
emulated=true;assert.equal(tick(510),null);emulated=false;assert.equal(tick(560,true).action,null);
frame.session.inputSources=[source,{...source}];assert.equal(tick(570),null);frame.session.inputSources=[{...source}];assert.equal(tick(620,true).action,null);
tick(630);tick(670);tick(680,true);assert.equal(tick(720,true).action,'control:condition');
assert.equal(tick(1100,true).action,null); // frame gap
pointer.reset();assert.equal(tick(1110,true).action,null);
// Nearest bounded point wins deterministically. Coordinates are untouched.
const ray={origin:[0,0,0],direction:[0,0,-1],range:1},points={points:[{id:'b',point:[0,0,-.5]},{id:'a',point:[0,0,-.5]},{id:'far',point:[0,0,-2]}]};
const original=JSON.stringify(points);assert.equal(pickReach(points,ray).id,'a');assert.equal(pickReach(points,ray,[0,0,0],.4),null);assert.equal(pickReach(points,ray,[0,2,0]),null);assert.equal(JSON.stringify(points),original);
// A point in front of the panel wins over its button; a point behind the panel cannot.
const cursor=new Bird().update(0,hand(),'fixture'),hit=anchor.hit(cursor,controls);assert.ok(hit);
const front=cursor.origin.map((v,i)=>v+cursor.direction[i]*(hit.distance-.1));
let value={points:[{id:'original',point:front}]};const p2=new ScenePointer();
const step=(t,closed)=>{joints=hand(undefined,closed);return p2.update({frame,reference,now:t,head,draw,controls,basis:'scene',value,offset:[0,0,0],capturing:false});};
step(0,false);step(40,false);step(60,true);assert.equal(step(100,true).action,'point:original');
value={points:[{id:'hidden',point:cursor.origin.map((v,i)=>v+cursor.direction[i]*(hit.distance+.1))}]};p2.reset();step(200,false);step(240,false);step(260,true);assert.equal(step(300,true).action,'control:condition');
// Main panel text blocks selection through the visible surface too.
const textRay={origin:[0,1.45,0],direction:[0,0,-1],range:2};assert.ok(anchor.surface(textRay));assert.equal(anchor.hit(textRay,controls),null);
console.log('Spatial Bird: exact shared pointer, fresh edges/Stop, loss/basis/reset guards, bounded deterministic original picking and panel occlusion pass.');
