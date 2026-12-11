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
const intent=new BirdIntent();
for(let t=0;t<=300;t+=100)assert.equal(intent.update(t,{depth:-.01},'view','r').action,null);
assert.equal(intent.update(400,{depth:.02},'view','r').action,null);
assert.equal(intent.update(500,{depth:.02},'view','r').action,'view');
for(let t=600;t<=1000;t+=100)assert.equal(intent.update(t,{depth:.02},'view','r').action,null);
for(let t=1100;t<=1400;t+=100)intent.update(t,{depth:-.01},'view','r');
assert.equal(intent.update(1500,{depth:.02},'site','r').action,null); // retarget held never activates Move
assert.equal(intent.update(1600,{depth:.02},'site','r').action,null);
for(let t=1700;t<=2000;t+=100)intent.update(t,{depth:-.01},'site','r');
assert.equal(intent.update(2400,{depth:.02},'site','r').action,null); // stale gap resets
assert.equal(intent.update(2500,{depth:.02},'site','other').action,null);
assert.equal(intent.update(2600,null,'site','other').action,null);
const rectangles=[],text=[],ctx={fillRect:(...x)=>rectangles.push(x),fillText:(...x)=>text.push(x)};
paintPanel(ctx,'one\ntwo\nthree\nfour\nfive\nsix',{warnings:['restored from previous run']});
assert.ok(text.some(x=>x[0]==='six'));assert.ok(!rectangles.some(x=>x[1]===211));assert.ok(!text.some(x=>x[0].includes('restored')));
const lines=warningLines(['restored from previous run (assumed same)', '/long/path/'.repeat(30),'Tracking interrupted']);assert.ok(lines.length>3);assert.ok(lines.every(x=>x.length<=72));paintWarnings(ctx,lines,lines.length*32+18);assert.ok(text.some(x=>x[0].includes('restored')));
assert.equal(warningLines(Array(20).fill('notice')).length,12);
console.log('Bird sphere/range, singular/lost geometry, SelectBehind release/curl/target/gap, and separate wrapped warning layout pass');
