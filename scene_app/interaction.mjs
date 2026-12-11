// Foreground UI only. Right-hand pointing is never ingested as measurement evidence.
import {Bird,BirdIntent,FIT_JOINTS} from '../demo/lab-view/bird.mjs';
import {pickReach} from './spatial.mjs';
const names=[...FIT_JOINTS,'thumb-metacarpal','index-finger-tip'];
export class ScenePointer {
 constructor(){this.bird=new Bird();this.intent=new BirdIntent();this.ids=new WeakMap();this.sequence=0;this.reset();}
 reset(){this.bird.reset();this.intent.reset();this.basis=null;}
 update({frame,reference,now,head,draw,controls,basis,value,offset,capturing}){
  const sources=Array.from(frame.session.inputSources).filter(s=>s.handedness==='right');
  const source=sources.length===1&&sources[0].hand?sources[0]:null;
  if(!source){this.reset();return null;}
  if(this.basis!==basis){this.reset();this.basis=basis;}
  if(!this.ids.has(source))this.ids.set(source,++this.sequence);
  const joints={};
  try{for(const name of names){const space=source.hand.get(name),p=space&&frame.getJointPose(space,reference);if(!p||p.emulatedPosition!==false)throw Error('Missing UI pose');const v=p.transform.position;joints[name]=[v.x,v.y,v.z];}}
  catch{this.reset();return null;}
  const cursor=this.bird.update(now,joints,this.ids.get(source));
  const button=cursor&&draw.pointer(head,cursor,now,controls),surface=cursor&&draw.surface(head,cursor,now);
  const point=value&&offset&&pickReach(value,cursor,offset,Math.min(cursor?.range??0,surface?.distance??Infinity));
  const target=point?'point:'+point.id:button?'control:'+button.control:null;
  const intent=this.intent.update(now,cursor,target,this.ids.get(source));
  // Any fresh Bird click stops active acquisition and consumes the entire action.
  const action=intent.clicked&&capturing?'stop':intent.action;
  const end=point?.point??button?.point??cursor?.position;
  const geometry=cursor&&end?[{color:intent.ready?[.35,1,.65,1]:[.7,.8,1,1],vertices:[...cursor.origin,...end]},{color:[1,1,.6,1],vertices:[...end.map((v,i)=>v-(i===0?.006:0)),...end.map((v,i)=>v+(i===0?.006:0)),...end.map((v,i)=>v-(i===1?.006:0)),...end.map((v,i)=>v+(i===1?.006:0))]}]:[];
  return {action,clicked:intent.clicked,ready:intent.ready,control:point?null:button?.control??null,point:point?.id??null,geometry};
 }
}
