import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {directionDiagram,directionRows,drawDirection} from './direction_view.mjs';
const input=JSON.parse(await fs.readFile(process.argv[2],'utf8')),view=input.partialDirection,row=view.directions[0],original=JSON.stringify(row);
assert.equal(view.pose_status.nullity,4);assert.equal(view.frame_pose,null);assert.equal(row.model_direction.state,'observable');
const d=directionDiagram(row);assert.equal(d.ring.length,65);assert.deepEqual(d.original,[0,1,0]);for(const p of d.ring)assert.ok(Math.abs(Math.hypot(...p)-1)<1e-12);
assert.deepEqual(directionRows(view)[0].row,row);assert.equal(directionRows({...view,overlay:view}).length,2);
const reverse=structuredClone(row);const q=reverse.model_direction,O=[[.6,.8],[.8,-.6]],B=q.tangent_basis,C=q.covariance_rad2;
q.tangent_basis=B.map(r=>[0,1].map(j=>r.reduce((s,x,i)=>s+x*O[i][j],0)));
q.covariance_rad2=[0,1].map(i=>[0,1].map(j=>O.reduce((s,r,k)=>s+r[i]*C[k].reduce((t,x,l)=>t+x*O[l][j],0),0)));
// Eigenvector sign/phase can differ; geometric contour stays the same.
const other=directionDiagram(reverse);for(const p of other.ring)assert.ok(d.ring.some(v=>Math.hypot(...v.map((x,i)=>x-p[i]))<1e-9));
const missing=structuredClone(row);missing.model_direction={state:'unavailable'};assert.deepEqual(directionDiagram(missing),{original:[0,1,0],mean:null,ring:[],state:'unavailable'});
const wide=structuredClone(row);wide.model_direction.covariance_rad2=[[Math.PI**2,0],[0,Math.PI**2]];assert.equal(directionDiagram(wide).ring.length,0);assert.deepEqual(directionDiagram(wide).mean,row.model_direction.mean);
const text=[],coords=[],ctx={fillRect(...x){coords.push(x);},fillText(x){text.push(x);},beginPath(){},moveTo(...x){coords.push(x);},lineTo(...x){coords.push(x);},arc(...x){coords.push(x);},fill(){},stroke(){}};const canvas={getContext:()=>ctx};
drawDirection(canvas,directionRows(view)[0]);assert.ok(coords.flat().every(Number.isFinite));assert.ok(text.some(t=>t.includes('unit sphere')));assert.ok(text.some(t=>t.includes('not calibrated confidence')));drawDirection(canvas,null);assert.equal(text.at(-1),'No current authorized direction selected');assert.equal(JSON.stringify(row),original);
console.log('Direction diagram: fresh actual HTTP partial pose, native-unit projections, joint contour/chart invariance, no original mutation, wide/unavailable withholding and clearing PASS');
