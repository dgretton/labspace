import assert from 'node:assert/strict';
import fs from 'node:fs';
import {models,fitHand,apply,sub,norm,StillWindow,makeDock,currentDock} from './geometry.mjs';
import {scene} from './scene.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(`../lab-transfer/${n}`,import.meta.url)));
const model=models(read('nominal-arm-hand-20261205.json'),read('nominal-solo-rig-20261203.json'));
const rotations=[[[1,0,0],[0,1,0],[0,0,1]],[[0,-1,0],[1,0,0],[0,0,1]],[[-1,0,0],[0,-1,0],[0,0,1]],[[.36,-.48,.8],[.8,.6,0],[-.48,.64,.6]]];
let worst=0;
for(const role of ['arm','dock'])for(const R of rotations){
  const truth={R,t:[.35,1.2,-.7]};let index=0;
  const tracked=Object.fromEntries(Object.entries(model[role]).map(([n,p])=>[n,apply(truth,p).map((v,k)=>v+.00015*Math.sin(++index*1.234+k))]));
  const fit=fitHand(model[role],tracked);
  const p=role==='arm'?model.grip:model.pickups.lower,err=norm(sub(apply(fit,p),apply(truth,p)));worst=Math.max(worst,err);assert.ok(err<.001,`${role}: ${err}`);assert.equal(fit.used.length,20);assert.equal(fit.s,1);assert.equal(Object.keys(fit.residual_m).length,20);
}
assert.throws(()=>fitHand({a:[0,0,0],b:[1,0,0],c:[2,0,0]},{a:[0,0,0],b:[0,1,0],c:[0,2,0]}),/Degenerate/);
const win=new StillWindow(),ref={id:'r',type:'local-floor',generation:0};
for(let i=0;i<=20;i++)win.push({id:`j${i}`,monotonic_ms:100*i,t_ms:1e6+100*i,role:'dock',reference:ref,source:{runtime_id:1},joints:Object.entries(model.dock).map(([name,p])=>({name,position_m:p.map(v=>v+.0001*Math.sin(i))}))});
const w=win.measure(2000),dock=makeDock('nest',w,model,{session:'s',reference:ref});assert.equal(w.frames,21);assert.ok(Math.abs(norm(sub(dock.pickups.standoff,dock.pickups.lower))-.05)<1e-9);assert.ok(currentDock(dock,'s',ref));assert.ok(!currentDock(dock,'s',{...ref,generation:1}));assert.ok(!currentDock(dock,'new',ref));
const live={role:'arm',grip:dock.pickups.lower};assert.equal(scene({live,dock,target:'lower',session:'s',reference:ref}).error_mm,0);assert.equal(scene({live,dock,target:'lower',session:'s',reference:{...ref,generation:1}}).error_mm,null);
assert.throws(()=>win.measure(2300),/fresh/);
win.push({...win.rows.at(-1),id:'changed',monotonic_ms:2100,source:{runtime_id:2}});assert.throws(()=>win.measure(2100),/two seconds/);
const moving=new StillWindow();for(let i=0;i<=20;i++)moving.push({id:`j${i}`,monotonic_ms:i*100,t_ms:i*100,role:'dock',reference:ref,source:{runtime_id:1},joints:Object.entries(model.dock).map(([name,p])=>({name,position_m:p.map((v,k)=>v+(k===0?i*.002:0))}))});assert.throws(()=>moving.measure(2000),/moving/);
console.log(`Geometry, stillness, source/reference and scene tests pass; worst noisy target error ${(worst*1000).toFixed(4)} mm`);
