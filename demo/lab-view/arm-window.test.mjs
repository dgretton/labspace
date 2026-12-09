import assert from 'node:assert/strict';
import fs from 'node:fs';
import {ArmWindow} from './arm-window.mjs';
import {MeasurementAccept} from './measurement-accept.mjs';
const spec=JSON.parse(fs.readFileSync(new URL('../arm-view/hand_fiducial-policy.json',import.meta.url)));spec.arm_policy=JSON.parse(fs.readFileSync(new URL('./arm-policy.json',import.meta.url)));
const row=(t,{motion=0,curl=.08,ref='r',emulated=false}={})=>({session:'new-test',reference:{id:ref,generation:0,type:'local-floor'},role:'arm',source:{runtime_id:1,handedness:'left'},clocks:{time_origin_ms:1000000},monotonic_ms:t,joints:Object.entries(spec.template).map(([name,p])=>({name,position_m:p.map((v,k)=>v+(k===0?motion+Math.sin(t)*.00001+(name==='thumb-tip'?curl:0):0)),emulated_position:emulated}))});
const g=new ArmWindow(spec);g.arm(0);
for(let t=0;t<12000;t+=100){assert.equal(g.step(row(t,{motion:Math.sin(t/300)*.02})).accepted,false);assert.equal(g.armedAt,0);}
let accepted;
for(let t=12000;t<=14500;t+=100){const a=g.step(row(t));if(a.accepted&&!accepted){accepted=a;const w=g.takeWindow();assert.ok(w.length>=15);assert.ok(w.at(-1).monotonic_ms-w[0].monotonic_ms>=1900);assert.ok(w.every(r=>r.shape_status.pass===false));assert.ok(a.shape.rms_m>.010&&a.shape.rms_m<.030);assert.equal(g.takeWindow(),null);}}
assert.ok(accepted);assert.equal(g.step(row(14600,{motion:.3})).accepted,true);assert.equal(g.takeWindow(),null,'one window only');
g.arm(15000);assert.match(g.step(row(15000,{curl:.3})).reason,/Coarse/);assert.equal(g.armedAt,15000);
for(let t=15100;t<=17300;t+=100)g.step(row(t,{curl:0}));assert.ok(g.takeWindow());
g.arm(18000);g.step(row(18000));assert.match(g.step(row(18500)).reason,/Tracking/);assert.equal(g.armedAt,null);
g.arm(19000);g.step(row(19000));assert.equal(g.step(row(19100,{ref:'changed'})).accepted,false);assert.equal(g.armedAt,null);
g.arm(20000);assert.equal(g.step(row(20000,{emulated:true})).accepted,false);assert.equal(g.armedAt,null);
const h=new MeasurementAccept(),open={thumb:[0,0,0],index:[.05,0,0]},closed={thumb:[0,0,0],index:[.01,0,0]};
assert.equal(h.update(0,closed,1,true),false);assert.equal(h.update(100,closed,1,true),false);
for(let t=200;t<=400;t+=100)assert.equal(h.update(t,open,1,true),false);
assert.equal(h.update(500,closed,1,true),false);assert.equal(h.update(600,closed,1,true),true);assert.equal(h.update(700,closed,1,true),false);
h.update(800,open,1,true);h.update(1000,open,1,true);assert.equal(h.update(1100,closed,2,true),false);assert.equal(h.update(1200,closed,2,true),false);
h.update(1300,open,2,true);h.update(1500,open,2,true);h.update(1600,closed,2,false);assert.equal(h.update(1700,closed,2,true),false);
console.log('Rolling >12s wait, weak shape report, coarse refusal/recovery, whole-window single admission, interruptions and right gesture edge checks pass');
