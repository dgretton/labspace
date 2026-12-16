import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {referencePoints,point,crosses} from './display.mjs';
const reply=JSON.parse(await fs.readFile(process.argv[2],'utf8'));
const result=reply.state.result, original=JSON.stringify(reply);
assert.equal(result.reference_policy,'joint-originals-v1');
assert.equal(result.references.length,2);
let projected=0,native=0;
for(const window of result.hand_windows){
 const shown=referencePoints(window,result,result.session,result.reference);
 assert.ok(shown);
 if(shown.projected){
  projected++;
  const relation=result.references.find(r=>r.session===window.session&&r.reference.id===window.reference.id);
  assert.deepEqual(shown.points,window.points_m.map(p=>point(relation.T_target_reference,p)));
  assert.notDeepEqual(shown.points,window.points_m);
  assert.equal(referencePoints(window,null,result.session,result.reference),null);
  assert.equal(referencePoints(window,{...result,reference:{...result.reference,id:'stale'}},result.session,result.reference),null);
  assert.equal(referencePoints(window,{...result,references:[]},result.session,result.reference),null);
  assert.equal(referencePoints(window,{...result,references:[relation,relation]},result.session,result.reference),null);
  for(const change of [{relative_nullity:1},{T_target_reference:null},{T_target_reference:[[1,0,0,0],[0,-1,0,0],[0,0,1,0],[0,0,0,1]]}]){
   const bad={...result,references:result.references.map(r=>r===relation?{...r,...change}:r)};
   assert.equal(referencePoints(window,bad,result.session,result.reference),null);
  }
 }else {native++;assert.deepEqual(shown.points,window.points_m);}
 const geometry=crosses(shown.points,shown.projected?[1,.55,.3,1]:[.3,.85,1,1],.003);
 assert.ok(geometry.vertices.every(Number.isFinite));
}
assert.equal(projected,3);assert.equal(native,1);
assert.equal(JSON.stringify(reply),original);
console.log('Fresh real HTTP joint reply: three old projected windows, one exact native window, source preservation, original clocks/IDs, stale/missing/reflected/duplicate/nullspace refusal pass');
