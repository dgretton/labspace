import assert from 'node:assert/strict';
import {Drift,rigid,point,polyhedron,armGeometry,priorMarker,uncertaintyAt,boundEstimate,estimateLabel,displayPoint} from './display.mjs';
const I=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],T=[[0,-1,0,3],[1,0,0,-2],[0,0,1,5],[0,0,0,1]];
const d=new Drift();d.update(I,'ref',0);assert.deepEqual(d.update(T,'ref',10),I);const half=d.at(2010);assert.ok(Math.abs(half[0][0]-Math.SQRT1_2)<1e-12);assert.equal(half[0][3],1.5);assert.ok(rigid(half));assert.ok(d.at(4010).flat().every((v,i)=>Math.abs(v-T.flat()[i])<1e-12));
assert.deepEqual(d.update(I,'new-reference',4011),I,'different frames never interpolate');
assert.equal(rigid([[1,0,0,0],[0,-1,0,0],[0,0,1,0],[0,0,0,1]]),false);
const box={A:[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]],b:[1,0,1,0,1,0]},p=polyhedron(box);assert.equal(p.vertices.length,8);assert.equal(p.edges.length,12);
assert.equal(polyhedron({A:box.A.slice(0,5),b:box.b.slice(0,5)}),null);assert.equal(polyhedron({...box,b:[-1,0,1,0,1,0]}),null);
const tetra=polyhedron({A:[[-1,0,0],[0,-1,0],[0,0,-1],[1,1,1]],b:[0,0,0,1]});assert.equal(tetra.vertices.length,4);assert.equal(tetra.edges.length,6);
const a=armGeometry(T,box,null);assert.deepEqual(a.geometry[0].vertices.slice(0,3),point(T,[-.25,-.25,-.05]));assert.equal(a.markers.length,3);assert.equal(a.geometry.length,4);assert.deepEqual(a.geometry[0].color,[1,.85,0,1]);assert.equal(a.poly.vertices.length,8); // yellow base square + 3 axes; reach computed, not drawn
const prior=priorMarker({points_local_m:{box_FBR:[1,2,3]}},T);assert.deepEqual(prior.markers[0].point_m,point(T,[1,2,3.4]));assert.match(prior.markers[0].label,/display only/);
// Same point covariance after shifting the tangent origin: include rotation/translation cross terms.
const C=Array.from({length:6},(_,i)=>Array.from({length:6},(_,j)=>i===j?.0001:0));
const shift=[20,-10,7],S=[[0,-7,-10],[7,0,-20],[10,20,0]],A=Array.from({length:6},(_,i)=>Array.from({length:6},(_,j)=>i===j?1:i>=3&&j<3?S[i-3][j]:0));
const shifted=A.map(r=>A.map(s=>r.reduce((v,x,i)=>v+x*s[i]*.0001,0))),q=[.5,.3,-.2];assert.ok(Math.abs(uncertaintyAt(C,q)-uncertaintyAt(shifted,q.map((v,i)=>v+shift[i])))<1e-11);
const ref={id:'a',generation:0,type:'local-floor'},e={T_target_source:T,session:'s',reference:ref,status:'STATIONARY',nullity:0};assert.ok(boundEstimate(e,'s',ref));assert.ok(!boundEstimate({...e,reference:undefined},'s',ref));assert.ok(!boundEstimate(e,'s',{...ref,generation:1}));
console.log('Display: rigid slerp/lerp, frame change, steep transforms, box/tetra reach, open region refusal, prior and covariance-origin invariance pass');
for(const status of ['INITIALIZED','ITERATING','STOPPED','FAILED']){
 const provisional={...e,status,constraint:'1 pose(s): poorly constrained; provisional'};
 assert.ok(boundEstimate(provisional,'s',ref));assert.match(estimateLabel(provisional),/provisional; optimization error unknown/);
 assert.ok(!boundEstimate({...provisional,nullity:1},'s',ref));
 assert.ok(!boundEstimate({...provisional,T_target_source:[[1,0,0,NaN],[0,1,0,0],[0,0,1,0],[0,0,0,1]]},'s',ref));
}
assert.ok(!boundEstimate({...e,status:'EMPTY'},'s',ref));
assert.ok(displayPoint(point(T,q),T,I).every((v,i)=>Math.abs(v-q[i])<1e-14));
assert.ok(displayPoint(point(T,q),T,half).every((v,i)=>Math.abs(v-point(half,q)[i])<1e-14));
assert.equal(displayPoint([NaN,0,0],T,I),null);
console.log('Finite provisional output stays visible with actual state; nullity/binding/rigid validity remain explicit; grip follows display-only drift');

const next=Object.fromEntries(Array.from({length:25},(_,i)=>[String(i),[i/100,1,-1]])),now=Object.fromEntries(Object.entries(next).map(([k,p])=>[k,p.map(x=>x+.2)]));
const both=armGeometry(T,box,next,'next if Move',now);assert.deepEqual(both.geometry.at(-1).color,[1,.3,.9,1]);assert.deepEqual(both.markers.at(-1).point_m,now['0']);assert.match(both.markers.at(-1).label,/last move/);assert.deepEqual(both.geometry.at(-2).color,[.4,.45,.55,1]);
