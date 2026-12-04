import assert from 'node:assert/strict';
import {BridgeCapture,bridgePlan} from './bridge.mjs';
const plan={format:'labspace-bridge-plan-v1',placements:[{id:'a',site_id:'front',label:'Front',track:17,grid_index:null,occupancy:'fixture',orientation:'unverified'}]};
const joints=x=>Array.from({length:25},(_,i)=>({position_m:[i*.01+x,1,-.4]}));
for(const bad of [null,{...plan,placements:[]},{...plan,placements:[...plan.placements,...plan.placements]},{...plan,placements:[{...plan.placements[0],grid_index:5}]}])assert.throws(()=>bridgePlan(bad));
let b=new BridgeCapture(plan);b.start(0,'clip');assert.equal(b.start(1,'other'),null);assert.equal(b.next(),false);
for(let t=0;t<1000;t+=100)assert.equal(b.step(t,joints(t*.0001),1).sample,undefined);
assert.equal(b.step(1000,joints(.1),1).sample.clip_id,'clip');
assert.equal(b.step(1100,joints(.1),1).sample,undefined); // Exact repeated pose is omitted.
assert.equal(b.step(1150,joints(.2),1).sample.clip_id,'clip');
assert.equal(b.step(1200,joints(.3),1).sample,undefined); // 10 Hz upper bound.
assert.equal(b.step(1250,joints(.4),2).end.reason,'Source replaced');
assert.equal(b.clip,null);
b.start(2000,'gap');b.step(2000,joints(0),1);assert.equal(b.step(2251,joints(1),1).end.reason,'Frame gap');
b.start(3000,'missing');assert.match(b.step(3000,null,null).end.reason,/missing/);
b.start(4000,'deadline');assert.equal(b.step(14000,joints(0),1).end.reason,'Clip complete');
assert.equal(b.step(14001,joints(1),1).sample,undefined);
b.start(15000,'late-gap');b.step(15000,joints(0),1);assert.equal(b.step(25000,joints(1),1).end.reason,'Frame gap');
assert.equal(b.next(),false);assert.deepEqual(plan.placements[0].orientation,'unverified');
console.log('Bridge plan, source continuity, settled rate bound, repeat omission, frame gaps, interruption and exact clip deadline pass.');
