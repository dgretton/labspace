import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {pointDiagram,drawPoint} from './point_view.mjs';
import {SpatialView,displayedOriginals} from './spatial.mjs';
import {SceneView} from './state.mjs';
const input=JSON.parse(await fs.readFile(process.argv[2],'utf8')),view=input.partialPoint,row=view.points[0],original=JSON.stringify(row);
assert.equal(view.frame_pose,null);assert.equal(row.predicted,null);assert.equal(row.model_point.state,'observable');
const d=pointDiagram(row);assert.deepEqual(d.original,row.point);assert.deepEqual(d.mean,row.model_point.mean);
for(const p of d.planes){assert.equal(p.ring.length,65);for(const a of p.ring)assert.ok(a.every(Number.isFinite));}
// A projected ellipse's empirical second moment is C/2 (64 equal angles).
const changed=structuredClone(row);changed.model_point.covariance_m2=[[4,1,-.5],[1,3,.4],[-.5,.4,2]];
for(const p of pointDiagram(changed).planes)for(let i=0;i<2;i++)for(let j=0;j<2;j++)assert.ok(Math.abs(p.ring.slice(0,64).reduce((s,x)=>s+x[i]*x[j],0)/32-changed.model_point.covariance_m2[p.axes[i]][p.axes[j]])<1e-12);
const text=[],coords=[],ctx={fillRect(...x){coords.push(x);},fillText(x){text.push(x);},beginPath(){},moveTo(...x){coords.push(x);},lineTo(...x){coords.push(x);},arc(...x){coords.push(x);},fill(){},stroke(){}};const canvas={getContext:()=>ctx};
drawPoint(canvas,displayedOriginals(view)[0]);assert.ok(coords.flat().every(Number.isFinite));assert.ok(text.some(t=>t.includes('Original native axes')));assert.ok(text.some(t=>t.includes('not residual noise')));
const huge=structuredClone(row);huge.model_point.covariance_m2=[[1e308,0,0],[0,1e308,0],[0,0,1e308]];drawPoint(canvas,{row:huge,context:view.context});assert.ok(coords.flat().every(Number.isFinite));
huge.point=[-1e308,0,0];huge.model_point.mean=[1e308,0,0];drawPoint(canvas,{row:huge,context:view.context});assert.match(text.at(-1),/unavailable at this numerical scale/);
drawPoint(canvas,null);assert.match(text.at(-1),/Select a point/);assert.equal(JSON.stringify(row),original);
const state=new SceneView();state.accept(input.partialState,0);new SpatialView().accept(view,state,0,0);
for(const mutate of [q=>q.frame='wrong',q=>q.feature='wrong',q=>q.basis='independent',q=>q.mean[0]=NaN,q=>q.nullity=1,q=>q.covariance_m2[0][0]=-1,q=>q.covariance_m2[0][1]+=.1,q=>q.axes_m[0][0]+=1,q=>q.state='unavailable']){const bad=structuredClone(view);mutate(bad.points[0].model_point);assert.throws(()=>new SpatialView().accept(bad,state,0,0));}
const no=structuredClone(view);delete no.points[0].model_point;assert.throws(()=>new SpatialView().accept(no,state,0,0));
state.accept(input.state,0);new SpatialView().accept(input.spatial,state,0,0);const items=displayedOriginals(input.spatial);assert.ok(items.some(p=>p.projected));assert.ok(items.some(p=>!p.projected&&p.context.key===input.spatial.overlay.context.key));
for(const item of items){assert.deepEqual(pointDiagram(item.row).original,item.row.point);assert.equal(item.row.model_point.frame,item.context.numerical_frame);}
console.log('Point diagram and shared validation: actual HTTP underconstrained pose, original/native joint marginal, full projected covariance, huge-scale withholding, dual recording bindings, malformed refusal and no mutation PASS');
