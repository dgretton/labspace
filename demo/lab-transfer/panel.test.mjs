import assert from 'node:assert/strict';
import {PanelAnchor} from './interaction.mjs';
const head={position_m:[0,1.6,0],quaternion_xyzw:[0,0,0,1]};
function look(x,y=-.35){const v=[x,y,-1.25],n=Math.hypot(...v),d=v.map(a=>a/n),s=Math.sqrt(2*(1-d[2]));return {...head,quaternion_xyzw:[d[1]/s,-d[0]/s,0,s/2]};}
const panel=new PanelAnchor();panel.update(head,0);
for(let t=100;t<=800;t+=50)panel.aim(look(.366),t);
assert.equal(panel.aim(look(.366,-.41),850).control,'done');
assert.equal(panel.aim(look(.366,-.41),900).ready,true);
console.log('Gaze latch survives small boundary motion.');

// Grace is bounded, requires nearby gaze, and never transfers to another button.
for(let t=950;t<=2300;t+=50)assert.equal(panel.aim(look(.366,-.41),t).ready,true);
assert.equal(panel.aim(look(.366,-.41),2301).ready,false);
function armed(){const p=new PanelAnchor();p.update(head,0);for(let t=100;t<=800;t+=50)p.aim(look(.366),t);return p;}
let p=armed();assert.equal(p.aim(look(0),850).control,'plane');assert.equal(p.aim(look(0),900).ready,false);
p=armed();assert.equal(p.aim(look(.366,-.8),850).control,null);
p=armed();assert.equal(p.aim(look(.366),1100).ready,false);
p=armed();assert.equal(p.aim(look(.366),850,['redo','divots','done']).ready,false);
p=armed();p.clearAim();assert.equal(p.aim(look(.366),850).ready,false);
p=armed();assert.equal(p.aim(look(.1375),850,['redo','plane','bridge','done']).control,'bridge');
const {PanelPinch}=await import('./interaction.mjs');
const left={wrist:[-.15,1.2,-.4],thumb:[0,1.2,-.4],index:[.06,1.2,-.4]},aim={control:'done',ready:true};
const input={left,head,id:1,aim};
function at(g,now,distance=.06,extra={}){return g.update({...input,now,left:{...left,index:[distance,1.2,-.4]},...extra});}
function settle(g){for(let t=0;t<=1500;t+=50)at(g,t);}
let g=new PanelPinch();settle(g);
at(g,1550,.02);assert.equal(at(g,1650,.03).action,'done');
for(let t=1700;t<=2100;t+=50)assert.equal(at(g,t,.03).action,null);
for(let t=2150;t<=2500;t+=50)at(g,t);
at(g,2550,.02);assert.equal(at(g,2650,.03).action,'done');
// No right-hand data/freshness is involved. Left continuity, volume, open and close still matter.
for(const extra of [{left:null},{id:2},{now:2000},{head:null},{left:{...left,wrist:[2,1.2,-.4]}}]){
 g=new PanelPinch();settle(g);at(g,1550,.02,extra);assert.equal(at(g,2100,.02).action,null);
}
g=new PanelPinch();settle(g);at(g,1550,.02);assert.equal(at(g,1650,.02,{aim:{control:'plane',ready:true}}).action,null);
g=new PanelPinch();settle(g);at(g,1550,.02,{aim:{control:'done',ready:false}});assert.equal(at(g,1650,.02).action,null);
for(let t=1700;t<=2000;t+=50)at(g,t);at(g,2050,.02);assert.equal(at(g,2150,.02).action,'done');
g=new PanelPinch();for(let t=0;t<=1500;t+=50)at(g,t,.02);assert.equal(at(g,1550,.02).action,null);
console.log('Panel latch: bounded nearby grace, other target/layout/gap/reset cancellation; independent left-pinch clean edges and guards pass.');
