import assert from 'node:assert/strict';
import {Bird,BirdIntent,FIT_JOINTS,sphereFit,birdRange} from './bird.mjs';
import {PanelAnchor} from '../lab-transfer/interaction.mjs';
import {paintPanel,paintWarnings,warningLines} from '../lab-transfer/view.mjs';
export function birdHand(origin=[-.458333,1.25,-.15],closed=false){
 const c=[0,0,-.06],r=.04,joints={};
 for(const [i,n] of FIT_JOINTS.entries()){const z=1-2*(i+.5)/16,a=i*2.399963229728653,xy=Math.sqrt(1-z*z);joints[n]=[r*xy*Math.cos(a),r*xy*Math.sin(a),c[2]+r*z];}
 joints['index-finger-phalanx-proximal']=[0,0,-.02];joints['thumb-metacarpal']=[0,0,.03];
 joints['index-finger-tip']=[closed?.02:.06,0,-.06];
 return Object.fromEntries(Object.entries(joints).map(([n,p])=>[n,p.map((v,i)=>v+origin[i])]));
}
const j=birdHand(),fit=sphereFit(FIT_JOINTS.map(n=>j[n]));
assert.ok(Math.abs(fit.radius-.04)<1e-12);assert.ok(Math.abs(fit.center[2]+.21)<1e-12);
assert.equal(sphereFit(Array(16).fill([0,0,0])),null);
assert.equal(sphereFit(Array.from({length:16},(_,i)=>[Math.sin(i),Math.cos(i),0])),null);
assert.equal(sphereFit(Array(16).fill([NaN,0,0])),null);
const bird=new Bird(),cursor=bird.update(0,j,'r');assert.ok(Math.abs(cursor.range-birdRange(.06))<1e-10);assert.ok(cursor.depth<.005);
const shifted=birdHand([3,4,-5]);const b2=new Bird().update(0,shifted,'r');assert.ok(Math.abs(b2.range-cursor.range)<1e-10);
assert.equal(bird.update(100,null,'r'),null);assert.equal(bird.position,null);
const far=birdHand();far['thumb-metacarpal']=[0,0,5];assert.equal(bird.update(200,far,'r'),null);
const anchor=new PanelAnchor(),head={position_m:[0,1.6,0],quaternion_xyzw:[0,0,0,1]};anchor.update(head,0);
assert.equal(anchor.hit(cursor,['view','site','mode','capture','feature','done']).control,'view');
assert.equal(anchor.hit({...cursor,range:.1},['view','site','mode','capture','feature','done']),null);
assert.equal(anchor.hit({...cursor,direction:[1,0,0]}),null);
// A rigid change of pointing direction/position has no angular or positional lag.
const rotated=Object.fromEntries(Object.entries(j).map(([n,p])=>[n,[-p[2]+2,p[1]+3,p[0]+4]]));
const turned=bird.update(300,j,'r');const immediate=bird.update(311,rotated,'r');
assert.ok(Math.abs(immediate.direction[0]+turned.direction[2])<1e-10);
assert.ok(Math.abs(immediate.direction[2]-turned.direction[0])<1e-10);
assert.ok(Math.abs(immediate.origin[0]-(-turned.origin[2]+2))<1e-10);
const intent=new BirdIntent(),tick=(t,depth,target='view',id='r')=>intent.update(t,{depth},target,id);
assert.equal(tick(0,.02).action,null);assert.equal(tick(50,.02).action,null); // held at acquisition
assert.equal(tick(60,0,null).ready,false);assert.equal(tick(100,0,null).ready,true); // release anywhere
assert.equal(tick(110,.02).action,null);assert.equal(tick(150,.02).action,'view');
assert.equal(tick(200,.02,'site').action,null); // dragging held click onto Move never fires
assert.equal(tick(210,0).action,null);assert.equal(tick(250,0).ready,true);
assert.equal(tick(260,.02,null).clicked,false);assert.deepEqual(tick(300,.02,null),{action:null,clicked:true,ready:false});
assert.deepEqual(tick(350,.02,'site'),{action:null,clicked:false,ready:false}); // off-panel down edge was consumed
// Hysteresis band preserves release and press qualification; chatter never latches permanently.
tick(360,0);tick(380,.006);assert.equal(tick(400,0).ready,true);
tick(410,.008);tick(430,.006);assert.equal(tick(450,.008,'site').action,'site');
assert.equal(tick(800,.02).action,null); // stale gap
assert.equal(tick(850,.02,'view','other').action,null); // replaced source
assert.equal(intent.update(900,null,'view','other').action,null);
for(let cycle=0;cycle<100;cycle++){const t=1000+cycle*200;tick(t,0);tick(t+40,0);tick(t+60,.02);assert.equal(tick(t+100,.02).action,'view');}
const rectangles=[],text=[],ctx={fillRect:(...x)=>rectangles.push(x),fillText:(...x)=>text.push(x)};
paintPanel(ctx,'one\ntwo\nthree\nfour\nfive\nsix',{warnings:['restored from previous run']});
assert.ok(text.some(x=>x[0]==='six'));assert.ok(!rectangles.some(x=>x[1]===211));assert.ok(!text.some(x=>x[0].includes('restored')));
const lines=warningLines(['restored from previous run (assumed same)', '/long/path/'.repeat(30),'Tracking interrupted']);assert.ok(lines.length>3);assert.ok(lines.every(x=>x.length<=72));paintWarnings(ctx,lines,lines.length*32+18);assert.ok(text.some(x=>x[0].includes('restored')));
assert.equal(warningLines(Array(20).fill('notice')).length,12);
console.log('Bird sphere/range, singular/lost geometry, SelectBehind debounce/hysteresis/off-panel edges, immediate pointing, and separate wrapped warning layout pass');
