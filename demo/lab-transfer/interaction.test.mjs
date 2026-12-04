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
const atDistance=distance=>({...base,left:{...base.left,thumb:[0,1.2,-.4],index:[distance,1.2,-.4]}});
// A normal 90 Hz pinch passes through the band; it need not jump 40 -> 25 mm.
g=new PinchIntent();stable(g,0,1500);
const gradual=[.045,.035,.028,.020,...Array(11).fill(.030)].map((distance,i)=>g.update({now:1500+(i+1)*1000/90,...atDistance(distance)}));
assert.equal(gradual.filter(x=>x.action==='capture').length,1);
assert.ok(gradual.every(x=>!x.rejected));
assert.equal(g.phase,'held');
assert.equal(stable(g,1700,1950,atDistance(.039)).action,null);
assert.equal(g.phase,'held'); // Band-only release does not rearm a held pinch.
// Crossing the open boundary aborts a short closure and starts a NEW open timer.
g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...atDistance(.025)});
assert.equal(g.phase,'closing');g.update({now:1590,...atDistance(.035)});
assert.equal(g.update({now:1600,...atDistance(.040)}).rejected,'Pinch did not stay closed');
assert.equal(g.openAt,1600);g.update({now:1650,...atDistance(.025)});
assert.equal(g.update({now:1750,...atDistance(.025)}).action,null);
stable(g,1800,2300,atDistance(.040));g.update({now:2350,...atDistance(.025)});
assert.equal(g.update({now:2450,...atDistance(.035)}).action,'capture');
// An initially ambiguous distance does not create an open edge.
g=new PinchIntent();stable(g,0,1500,atDistance(.030));
assert.equal(g.update({now:1550,...atDistance(.025)}).rejected,'Open left pinch before closing');
assert.equal(g.update({now:1650,...atDistance(.025)}).action,null);
// The band keeps the open timer through harmless bounces above the close edge.
g=new PinchIntent();stable(g,0,1500);
for(const [now,distance] of [[1550,.035],[1600,.039],[1650,.045],[1700,.026]]){
 assert.equal(g.update({now,...atDistance(distance)}).progress,1);assert.equal(g.openAt,0);
}
g.update({now:1750,...atDistance(.025)});assert.equal(g.update({now:1850,...atDistance(.035)}).action,'capture');
// Gaps, source changes, intent changes and missing data still erase band state.
for(const change of [{now:2000},{ids:'new/right'},{intent:'done'},{left:null}]){
 g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...atDistance(.030),...change});
 const now=change.now??1550;
 assert.equal(g.update({now:now+50,...atDistance(.025),ids:change.ids??base.ids,intent:change.intent??'capture'}).action,null);
 assert.equal(g.update({now:now+150,...atDistance(.030),ids:change.ids??base.ids,intent:change.intent??'capture'}).action,null);
}
// Dwell, volume and source freshness remain required at completion in the band.
for(const change of [{right:[.32,1.2,-.4]},{left:{...atDistance(.030).left,wrist:[1,1.2,-.4]}},{fresh:false}]){
 g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...atDistance(.020)});
 assert.equal(g.update({now:1650,...atDistance(.030),...change}).action,null);
}
g=new PinchIntent();stable(g,0,1500);g.update({now:1550,...close});assert.equal(g.update({now:1650,...close,fresh:false}).action,null);
g=new PinchIntent();stable(g,0,1500,{...base,intent:'done'});g.update({now:1550,...close,intent:'done'});assert.equal(g.update({now:1650,...close,intent:'done'}).action,'done');
const panel=new PanelAnchor(),first=panel.update(head,0);
const smallTurn={...head,quaternion_xyzw:[0,Math.sin(.1),0,Math.cos(.1)]};
assert.deepEqual(panel.update(smallTurn,100),first);
assert.deepEqual(panel.update({...head,position_m:[.1,1.6,0]},200),first);
const far={...head,position_m:[2,1.6,0]},moving=panel.update(far,300);assert.ok(moving[12]>0&&moving[12]<2);
const retained=panel.matrix();panel.reset();const reset=panel.update(far,400);assert.notDeepEqual(reset,retained);assert.equal(reset[12],2);
panel.reset();panel.update(head,0);const d=[.366,-.35,-1.25],norm=Math.hypot(...d),u=d.map(x=>x/norm),s=Math.sqrt(2*(1-u[2])),look={...head,quaternion_xyzw:[u[1]/s,-u[0]/s,0,s/2]};
assert.equal(panel.aim(look,100).control,'done');for(let t=150;t<=750;t+=50)panel.aim(look,t);assert.equal(panel.aim(look,799).ready,false);assert.equal(panel.aim(look,800).ready,true);
console.log('Pinch intent: dwell, volume, transitions, frame gaps, clean edges, held pinches and fresh-sample guards pass. World anchor, smooth follow, reset and gaze control checks pass.');
