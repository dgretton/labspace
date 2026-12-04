import assert from 'node:assert/strict';
import {PinchIntent,PanelAnchor} from './interaction.mjs';
const head={position_m:[0,1.6,0],quaternion_xyzw:[0,0,0,1]};
const base={right:[.3,1.2,-.4],left:{wrist:[-.15,1.2,-.4],thumb:[-.1,1.2,-.4],index:[-.04,1.2,-.4]},head,ids:'left/right',fresh:true};
const close={...base,left:{...base.left,index:[-.09,1.2,-.4]}};
function stable(g,start,end,value=base){let result;for(let now=start;now<=end;now+=50)result=g.update({now,...value});return result;}
let g=new PinchIntent();stable(g,0,1500,close);assert.equal(g.phase,'held');assert.equal(stable(g,1550,2200,close).action,null);
stable(g,2250,3400);g.update({now:3450,...close});assert.equal(g.update({now:3550,...close}).action,'capture');assert.equal(stable(g,3600,4500,close).action,null);
for(const bad of [
 {...base,left:{...base.left,wrist:[-.15,.2,-.4]}},
 {...base,left:{...base.left,wrist:[1,1.2,-.4]}},
 {...base,left:{...base.left,wrist:[-.15,1.2,.2]}},
]){g=new PinchIntent();stable(g,0,1500,bad);g.update({now:1550,...bad,left:{...bad.left,index:close.left.index}});assert.equal(g.update({now:1650,...bad,left:{...bad.left,index:close.left.index}}).action,null);}
g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...base,left:null});stable(g,1600,1900);g.update({now:1950,...close});assert.equal(g.update({now:2050,...close}).action,null);
g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...close,right:[.32,1.2,-.4]});assert.equal(g.update({now:1650,...close,right:[.32,1.2,-.4]}).action,null);
g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...close,ids:'new/right'});assert.equal(g.update({now:1650,...close,ids:'new/right'}).action,null);
g=new PinchIntent();stable(g,0,1500);g.update({now:2500,...close});assert.equal(g.update({now:2600,...close}).action,null);
g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...base,left:{...base.left,index:[-.065,1.2,-.4]}});g.update({now:1600,...close});assert.equal(g.update({now:1700,...close}).action,null);
g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...close});assert.equal(g.update({now:1650,...close,fresh:false}).action,null);
g=new PinchIntent();stable(g,0,1500,{...base,intent:'done'});g.update({now:1550,...close,intent:'done'});assert.equal(g.update({now:1650,...close,intent:'done'}).action,'done');
const panel=new PanelAnchor(),first=panel.update(head,0);
const smallTurn={...head,quaternion_xyzw:[0,Math.sin(.1),0,Math.cos(.1)]};
assert.deepEqual(panel.update(smallTurn,100),first);
assert.deepEqual(panel.update({...head,position_m:[.1,1.6,0]},200),first);
const far={...head,position_m:[2,1.6,0]},moving=panel.update(far,300);assert.ok(moving[12]>0&&moving[12]<2);
const retained=panel.matrix();panel.reset();const reset=panel.update(far,400);assert.notDeepEqual(reset,retained);assert.equal(reset[12],2);
panel.reset();panel.update(head,0);const d=[.366,-.35,-1.25],norm=Math.hypot(...d),u=d.map(x=>x/norm),s=Math.sqrt(2*(1-u[2])),look={...head,quaternion_xyzw:[u[1]/s,-u[0]/s,0,s/2]};
assert.equal(panel.aim(look,100).control,'done');assert.equal(panel.aim(look,799).ready,false);assert.equal(panel.aim(look,800).ready,true);
console.log('Pinch intent: dwell, volume, transitions, frame gaps, clean edges, held pinches and fresh-sample guards pass. World anchor, smooth follow, reset and gaze control checks pass.');
