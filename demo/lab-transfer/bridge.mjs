// Operator-selected, bounded clips. A runtime handle does not prove physical identity.
export const BRIDGE_POLICY=Object.freeze({clip_ms:10000,sample_ms:100,settle_ms:1000,max_gap_ms:250});
export function bridgePlan(p){
  if(!p||p.format!=='labspace-bridge-plan-v1'||!Array.isArray(p.placements)||p.placements.length<1||p.placements.length>20)throw Error('Expected 1–20 declared bridge placements');
  const ids=new Set();
  for(const x of p.placements){
    for(const k of ['id','site_id','label','occupancy','orientation'])if(typeof x[k]!=='string'||!x[k].trim()||x[k].length>160)throw Error(`Declare placement ${k}`);
    if(ids.has(x.id))throw Error('Duplicate placement ID');ids.add(x.id);
    if(x.track!==null&&(!Number.isInteger(x.track)||x.track<1||x.track>100))throw Error('Invalid track');
    if(x.grid_index!==null&&(!Number.isInteger(x.grid_index)||x.grid_index<0||x.grid_index>4))throw Error('Invalid grid index');
  }
  return JSON.parse(JSON.stringify(p));
}
export class BridgeCapture {
  constructor(plan){this.plan=bridgePlan(plan);this.index=0;this.clip=null;this.views=0;}
  get placement(){return this.plan.placements[this.index];}
  start(now,id){
    if(this.clip)return null;
    this.clip={id,placement:this.placement,view_index:++this.views,began_ms:now,count:0};
    this.lastFrame=null;this.source=null;this.sourceAt=null;this.lastSample=-Infinity;this.lastXYZ=null;
    return {...this.clip};
  }
  end(reason,now){if(!this.clip)return null;const out={...this.clip,ended_ms:now,reason};this.clip=null;return out;}
  next(){if(this.clip||this.index+1>=this.plan.placements.length)return false;this.index++;this.views=0;return true;}
  step(now,joints,source){
    if(!this.clip)return {};
    if(this.lastFrame!==null&&now-this.lastFrame>BRIDGE_POLICY.max_gap_ms)return {end:this.end('Frame gap',now)};
    if(now-this.clip.began_ms>=BRIDGE_POLICY.clip_ms)return {end:this.end('Clip complete',now)};
    this.lastFrame=now;
    if(!joints||source===null)return {end:this.end('Selected left hand missing, malformed or ambiguous',now)};
    if(this.source!==null&&source!==this.source)return {end:this.end('Source replaced',now)};
    if(this.source===null){this.source=source;this.sourceAt=now;}
    const xyz=joints.flatMap(j=>j.position_m),repeat=this.lastXYZ&&xyz.every((v,i)=>v===this.lastXYZ[i]);this.lastXYZ=xyz;
    if(repeat||now-this.sourceAt<BRIDGE_POLICY.settle_ms||now-this.lastSample<BRIDGE_POLICY.sample_ms)return {};
    this.lastSample=now;this.clip.count++;
    return {sample:{clip_id:this.clip.id,placement_id:this.placement.id,site_id:this.placement.site_id,view_index:this.clip.view_index}};
  }
}
