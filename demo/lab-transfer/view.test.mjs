import assert from 'node:assert/strict';
import {pointFeedback,paintPanel,renderer} from './view.mjs';
const features=['front-left','front-right','back-right','back-left'];
const divots=features.map((feature,i)=>({id:`d${i}`,feature,point_m:[i*.03,1,-.5]}));
const planes=Array.from({length:125},(_,i)=>({id:`p${i}`,feature:`plane-${i+1}`,point_m:[i*.001,1.1,-.5]}));
const all=[...divots,...planes],snapshot=JSON.stringify(all);
let f=pointFeedback(all,'plane-126','Captured plane-125',true);
assert.equal(f.markers.length,104);assert.deepEqual(f.markers.slice(0,4).map(m=>m.id),['d0','d1','d2','d3']);
assert.equal(f.markers.filter(m=>m.label).length,5);assert.equal(f.markers.at(-1).label,'P125 ✓');
assert.equal(f.progressRow,'FL ✓     FR ✓     BR ✓     BL ✓');assert.equal(JSON.stringify(all),snapshot);
assert.equal(pointFeedback([{id:'raw',feature:'front-left',point_m:null}],'front-right','Raw grip').markers.length,0);
let text=[];const ctx={fillRect(){},fillText(s){text.push(s);}};
paintPanel(ctx,'',{feedback:{...f,title:'PLANE: 125/12 · Done or continue',instruction:'Armed · pinch once',detail:'Count is not accuracy',controls:'Look, dwell, pinch'},control:'done',armed:true});
assert.ok(text.includes('Captured plane-125'));assert.ok(text.includes('Done / Stop'));
text=[];const rects=[],labels=[];
paintPanel({fillRect:(...r)=>rects.push(r),fillText:(...t)=>labels.push(t)},'',{controls:['redo','plane','bridge','done'],buttonLabels:['Redo last','Plane','Bridge','Done / Stop'],control:'bridge',armed:true});
assert.deepEqual(labels.filter(t=>t[2]===348).map(x=>x[0]),['Redo last','Plane','Bridge','Done / Stop']);
assert.equal(rects.filter(r=>r[1]===300).length,4);
assert.ok(rects.filter(r=>r[1]===300).every(r=>r[0]>=0&&r[0]+r[2]<=1024));
assert.ok(labels.every(t=>t[1]+t[3]<=1024));
// Exercise the real renderer at a changed head position with identity view/projection.
const identity=Array.from({length:16},(_,i)=>i%5===0?1:0),transforms=[],positions=[];
let head=[0,1.5,0];
const gl=new Proxy({
 getShaderParameter:()=>true,getProgramParameter:()=>true,getAttribLocation:(_p,name)=>name==='point'?0:1,
 getUniformLocation:(_p,name)=>name,
 uniformMatrix4fv:(_loc,_transpose,m)=>transforms.push(Array.from(m)),
 bufferData:(_kind,data)=>positions.push(Array.from(data)),
},{get:(o,k)=>o[k]??(()=>({}))});
globalThis.document={createElement:()=>({getContext:()=>ctx})};
const draw=renderer(gl),matrix=[...identity];matrix[12]=head[0];matrix[13]=head[1];matrix[14]=head[2];
const frame={session:{renderState:{baseLayer:{framebuffer:{},getViewport:()=>({x:0,y:0,width:100,height:100})}}},
 getViewerPose:()=>({transform:{position:{x:head[0],y:head[1],z:head[2]},orientation:{x:0,y:0,z:0,w:1},matrix},views:[{projectionMatrix:identity,transform:{inverse:{matrix:identity}}}]})};
f=pointFeedback(divots.slice(0,2),'back-right','Captured front-right');
const ui={feedback:{...f,title:'NEXT: back-right',instruction:'Armed',detail:'Provisional',controls:'Look, dwell, pinch'}};
draw(frame,{},'',f.markers.map(m=>m.point_m),ui);
const first=transforms.slice(-3);assert.equal(first[0][12],0);assert.ok(Math.abs(first[0][13]-1.026)<1e-6);assert.ok(Math.abs(first[1][12]-.03)<1e-6);
head=[.1,1.5,.1];matrix[12]=head[0];matrix[14]=head[2];draw(frame,{},'',f.markers.map(m=>m.point_m),ui);
assert.deepEqual(transforms.slice(-3),first); // labels and panel retain their world positions
assert.ok(positions.some(a=>a.length===36)); // two 3-axis crosses
console.log('View: persistent divots beyond plane display cap, raw-grip omission, immutable selection, panel cues, and world-positioned labels/panel pass.');
