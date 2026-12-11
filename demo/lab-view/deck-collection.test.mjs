import assert from 'node:assert/strict';
import fs from 'node:fs';
import {DeckCollection,upright} from './deck-collection.mjs';
import {ArmWindow} from './arm-window.mjs';
const spec=JSON.parse(fs.readFileSync(new URL('../arm-view/hand_fiducial-policy.json',import.meta.url)));spec.arm_policy=JSON.parse(fs.readFileSync(new URL('./arm-policy.json',import.meta.url)));
const row=(t,turn='up',ref='r')=>({id:`row-${t}`,session:'synthetic-164',reference:{id:ref},source:{runtime_id:1,handedness:'left'},clocks:{time_origin_ms:0},monotonic_ms:t,joints:Object.entries(spec.template).map(([name,p])=>({name,emulated_position:false,position_m:(turn==='down'?[p[0],-p[1],-p[2]]:turn==='side'?[-p[1],p[0],p[2]]:p).map((v,k)=>v+(k===0?Math.sin(t)*.00001:0))}))});
assert.equal(upright(row(0).joints).pass,true);
for(const turn of ['side','down'])assert.equal(upright(row(0,turn).joints).pass,false);
const gate=new DeckCollection(spec);gate.arm(0);const windows=[];
for(let t=0;t<=6100;t+=100){gate.step(row(t));const w=gate.takeWindow();if(w)windows.push(w);}
assert.equal(windows.length,3);assert.equal(gate.running,true);
assert.equal(new Set(windows.flat().map(r=>r.id)).size,windows.flat().length);
assert.ok(windows.every(w=>w.at(-1).monotonic_ms-w[0].monotonic_ms>=1900&&w.every(r=>r.deck_orientation.pass)));
for(let t=6200;t<=9000;t+=100){assert.equal(gate.step(row(t,'down')).accepted,false);assert.equal(gate.takeWindow(),null);}
for(let t=9100;t<=9600;t+=100)gate.step(row(t));gate.pause();
for(let t=9700;t<11600;t+=100){gate.step(row(t));assert.equal(gate.takeWindow(),null);}
gate.step(row(11600));assert.equal(gate.takeWindow().length,20);
gate.reset();assert.equal(gate.step(row(11700)).accepted,false);assert.equal(gate.running,false);
// The arm profile still accepts an identically shaped wrist-up hand: no deck restriction.
const arm=new ArmWindow(spec);arm.arm(0);for(let t=0;t<=2000;t+=100)arm.step(row(t,'down'));assert.ok(arm.takeWindow());
console.log('Rolling distinct upright deck windows, orientation refusal/recovery, partial-window pause, Stop and unchanged arm orientation pass');
