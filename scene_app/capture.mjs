import {validateAxis,axisContext,axisKey} from './reference_axis.mjs';
// Original foreground measurements, never fitted geometry or inferred sensor noise.
export const JOINTS=['wrist',...['thumb','index-finger','middle-finger','ring-finger','pinky-finger'].flatMap(f=>(f==='thumb'?['metacarpal','phalanx-proximal','phalanx-distal','tip']:['metacarpal','phalanx-proximal','phalanx-intermediate','phalanx-distal','tip']).map(p=>`${f}-${p}`))];
const finite=v=>v.every(Number.isFinite);
const bounded=value=>{if(new TextEncoder().encode(JSON.stringify(value)).byteLength>2*1024*1024)throw Error('Capture profiles exceed 2 MiB');};
function validateProfile(profile){
 if(!profile||Object.keys(profile).sort().join(',')!=='frame,group,interval_ms,maximum_samples,maximum_seconds,uncertainty'||typeof profile.frame!=='string'||!profile.frame||typeof profile.group!=='string'||!profile.group)throw Error('Complete collector profile required');
 for(const [k,lo,hi] of [['interval_ms',500,60000],['maximum_samples',1,128],['maximum_seconds',1,3600]])if(!Number.isInteger(profile[k])||profile[k]<lo||profile[k]>hi)throw Error('Collector settings exceed bounds');
 if(!profile.uncertainty||typeof profile.uncertainty!=='object'||Array.isArray(profile.uncertainty))throw Error('Explicit uncertainty declaration required');
}
export class HandCapture {
 constructor(send,changed=()=>{}){this.send=send;this.changed=changed;this.profile=null;this.profiles=[];this.profileId=null;this.pending=null;this.busy=false;this.active=false;this.referenceSpace=null;this.context=null;this.sources=new WeakMap();this.notice='Choose an explicit uncertainty profile before capture.';this.saved=0;this.axisProfile=null;this.axisArmed=false;this.axisDone=new Set();}
 mutable(){if(this.active||this.axisArmed||this.busy||this.pending)throw Error('Stop capture and resolve the pending sample before changing its profile');}
 configure(profile,binding){
  this.loadProfiles({format:'labspace-capture-profiles-v1',profiles:[{id:'single',label:typeof profile?.group==='string'?profile.group.slice(0,80):null,profile}]},binding);
 }
 loadProfiles(value,binding){
  this.mutable();bounded(value);
  if(!value||value.format!=='labspace-capture-profiles-v1'||Object.keys(value).sort().join(',')!=='format,profiles'||!Array.isArray(value.profiles)||value.profiles.length<1||value.profiles.length>8)throw Error('Supply one to eight complete named capture profiles');
  const ids=new Set();for(const item of value.profiles){
   if(!item||Object.keys(item).sort().join(',')!=='id,label,profile'||typeof item.id!=='string'||!item.id||item.id.length>128||ids.has(item.id)||typeof item.label!=='string'||!item.label.trim()||item.label.length>80)throw Error('Distinct profile IDs and short labels required');
   ids.add(item.id);validateProfile(item.profile);
  }
  if(!binding?.origin||!binding.scope)throw Error('Current application binding required');
  this.profiles=structuredClone(value.profiles);this.binding={origin:binding.origin,scope:binding.scope};this.selectProfile(this.profiles[0].id);
 }
 selectProfile(id){this.mutable();const selected=this.profiles.find(p=>p.id===id);if(!selected)throw Error('Unknown capture profile');this.profileId=id;this.profile=structuredClone(selected.profile);this.notice=`Profile loaded: selected ${selected.label} · ${this.profile.group}. Server validates full uncertainty on acceptance. Start is explicit.`;this.changed();}
 choices(){return this.profiles.map(({id,label,profile})=>({id,label,frame:profile.frame,group:profile.group}));}
 open(session,referenceSpace,referenceType=null){this.referenceType=referenceType;this.stop('New XR reference; capture remains stopped');this.session=session;this.referenceSpace=referenceSpace;this.acquisition=crypto.randomUUID();this.clock='xr-display-'+crypto.randomUUID();this.generation=0;this.context={reference:crypto.randomUUID(),generation:0};this.changed();}
 reset(){this.stop('XR reference reset; start explicitly with the new reference');this.generation++;this.context={reference:crypto.randomUUID(),generation:this.generation};this.changed();}
 close(){this.stop('XR closed; accepted measurements remain');this.referenceSpace=null;this.context=null;this.session=null;this.changed();}
 stop(reason='Capture stopped; accepted measurements remain'){this.active=false;this.axisArmed=false;this.notice=reason;this.changed();}
 clear(){if(this.busy)throw Error('Wait for the in-flight attempt');this.pending=null;this.stop('Pending retry cleared locally; any accepted sample remains. Export first to retain an unaccepted sample.');}
 loadPending(raw){
  if(this.active||this.axisArmed||this.busy||this.pending)throw Error('Stop and resolve the current pending sample first');
  if(typeof raw!=='string'||new TextEncoder().encode(raw).byteLength>2*1024*1024)throw Error('Bounded original request required');
  const d=JSON.parse(raw);if(!['labspace-current-xr-v1','labspace-reference-axis-v1'].includes(d.format)||!d.profile?.frame||!d.profile.group||!d.sample?.reference)throw Error('Original capture envelope required');
  this.pending={raw,sample:d.sample,frame:d.profile.frame,group:d.profile.group};this.stop('Original request loaded; retry explicitly. Its original reference is unchanged.');
 }
 start(now){
  if(!this.profile||!this.referenceSpace||this.session?.visibilityState!=='visible')throw Error('Open visible XR and load an explicit profile first');
  if(this.busy||this.pending||this.axisArmed)throw Error('Resolve the pending sample before starting again');
  this.active=true;this.count=0;this.started=now;this.next=now;this.source=null;this.notice='Collecting original left-hand poses';this.changed();
 }
 recordedContext(){return this.context&&this.profile&&this.binding?{origin:this.binding.origin,native_frame:this.profile.frame,session:this.acquisition,reference:this.context.reference,generation:this.context.generation}:null;}
 descriptor(){return this.context&&this.profile?{frame:this.profile.frame,...this.context,group:this.profile.group,clock:this.clock}:null;}
 descriptors(){
  if(!this.context||!this.profiles.length)return null;
  const seen=new Set();return this.profiles.flatMap(({profile})=>{const key=JSON.stringify([profile.frame,profile.group]);if(seen.has(key))return [];seen.add(key);return [{frame:profile.frame,...this.context,group:profile.group,clock:this.clock}];});
 }
 setupDescriptors(all=false,includeAxis=false){
  if(!this.context||!this.binding||!this.referenceSpace)return null;
  const profiles=all?this.profiles.map(p=>p.profile):this.profile?[this.profile]:[],seen=new Set(),result=[];
  const add=(profile,kind,slots)=>{const key=JSON.stringify([profile.frame,profile.group,kind]);if(seen.has(key))return;seen.add(key);result.push({origin:this.binding.origin,native_frame:profile.frame,session:this.acquisition,...this.context,group:profile.group,clock:this.clock,kind,slots});};
  for(const profile of profiles)add(profile,'hand',[...JOINTS]);
  if(includeAxis){if(!this.axisProfile)return null;add(this.axisProfile,'reference-axis',[this.axisProfile.slot]);}
  return result.length?result:null;
 }
 matches(context,referenceSpace){const d=this.descriptor();return !!d&&this.referenceSpace===referenceSpace&&this.session?.visibilityState==='visible'&&context?.frame===d.frame&&context.reference===d.reference&&context.generation===d.generation&&(context.origin===undefined||(context.origin===this.recordedContext().origin&&context.acquisition===this.acquisition));}
 configureAxis(profile,binding){this.mutable();const validated=validateAxis(profile);if(!binding?.origin||!binding.scope)throw Error('Current application binding required');this.axisProfile=validated;this.binding={origin:binding.origin,scope:binding.scope};this.notice='Reference-axis profile loaded; record explicitly once per context/model. Not calibrated gravity.';this.changed();}
 axisContext(){return axisContext(this);}
 requestAxis(){this.mutable();if(!axisContext(this)||!this.referenceSpace||this.referenceType!=='local-floor'||this.session?.visibilityState!=='visible')throw Error('Visible actual local-floor reference and explicit axis profile required');if(this.axisDone.has(axisKey(this)))throw Error('Reference axis already submitted for this context/model; it is not a new independent sample');this.axisArmed=true;this.notice='Record reference axis on the next visible XR frame';this.changed();}
 sample(frame,referenceSpace,timestamp,now){
  if(this.axisArmed){
   if(frame.session!==this.session||referenceSpace!==this.referenceSpace||this.session.visibilityState!=='visible'||this.referenceType!=='local-floor'){this.stop('Reference-axis request stopped: reference or visibility changed');return;}
   if(!finite([timestamp,now,performance.timeOrigin])||timestamp<0||now<0){this.stop('Original browser clocks unavailable');return;}
   const sample={session:this.acquisition,...this.context,clock:this.clock,reference_type:this.referenceType,callback_timestamp_ms:timestamp,performance_now_ms:now,time_origin_ms:performance.timeOrigin,wallclock_ms:Date.now()};
   const raw=JSON.stringify({format:'labspace-reference-axis-v1',...this.binding,profile:this.axisProfile,sample});
   if(new TextEncoder().encode(raw).byteLength>2*1024*1024){this.stop('Axis request exceeds 2 MiB');return;}
   this.axisDone.add(axisKey(this));this.axisArmed=false;this.pending={raw,sample,frame:this.axisProfile.frame,group:this.axisProfile.group};void this.retry();return;
  }
  if(!this.active)return;
  if(frame.session!==this.session||referenceSpace!==this.referenceSpace||this.session.visibilityState!=='visible'){this.stop('Capture stopped: reference or visibility changed');return;}
  if(now-this.started>=this.profile.maximum_seconds*1000||this.count>=this.profile.maximum_samples){this.stop('Configured capture bound reached; history retained');return;}
  if(this.busy||this.pending||now<this.next)return;
  const sources=Array.from(this.session.inputSources).filter(s=>s.handedness==='left'&&s.hand);
  if(sources.length!==1||(this.source&&this.source!==sources[0])){this.stop('Capture stopped: a fresh unambiguous left-hand source is required');return;}
  const source=sources[0];this.source=source;
  if(!this.sources.has(source))this.sources.set(source,crypto.randomUUID());
  const joints=[];
  for(const name of JOINTS){
   const space=source.hand.get(name),p=space&&frame.getJointPose(space,referenceSpace),v=p?.transform?.position,q=p?.transform?.orientation;
   if(!p||p.emulatedPosition!==false||!v||!q||!finite([v.x,v.y,v.z,q.x,q.y,q.z,q.w,p.radius])||p.radius<=0||p.radius>=1){this.stop('Capture stopped: complete original joint poses are unavailable');return;}
   joints.push({name,position_m:[v.x,v.y,v.z],quaternion_xyzw:[q.x,q.y,q.z,q.w],radius_m:p.radius,emulated_position:false});
  }
  if(!finite([timestamp,now,performance.timeOrigin])||timestamp<0||now<0){this.stop('Original browser clocks unavailable');return;}
  const sample={id:crypto.randomUUID(),session:this.acquisition,...this.context,clock:this.clock,source:{id:this.sources.get(source),handedness:'left',profiles:[...source.profiles]},callback_timestamp_ms:timestamp,performance_now_ms:now,time_origin_ms:performance.timeOrigin,wallclock_ms:Date.now(),joints};
  const raw=JSON.stringify({format:'labspace-current-xr-v1',...this.binding,profile:this.profile,sample});
  if(new TextEncoder().encode(raw).byteLength>2*1024*1024){this.stop('Sample/profile exceeds 2 MiB');return;}
  this.pending={raw,sample,frame:this.profile.frame,group:this.profile.group};this.count++;this.next=now+this.profile.interval_ms;
  void this.retry();
 }
 async retry(){
  if(!this.pending||this.busy)return;this.busy=true;this.changed();const request=this.pending;
  try{
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(request.raw))),v=>v.toString(16).padStart(2,'0')).join('');
   const ack=await this.send('/xr-observations',request.raw,'application/json');
   if(ack.accepted!==true||typeof ack.added!=='boolean'||ack.sha256!==hash||ack.frame!==request.frame||ack.group!==request.group||ack.reference!==request.sample.reference||ack.generation!==request.sample.generation||typeof ack.native_time_ns!=='string'||!ack.id)throw Error('Capture acknowledgement differs');
   this.pending=null;this.saved++;this.notice=`${this.saved} observations acknowledged by durable queue${this.active?' · collecting':' · stopped'}`;
  }catch(e){this.stop(e.message+' · outcome unknown; keep/export this sample and retry explicitly');}
  finally{this.busy=false;this.changed();}
 }
}
