// A prepared model is an explicit proposal, never a reference-continuity estimate.
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const deepEqual=(a,b)=>a===b||!!a&&!!b&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(b).every(k=>Object.hasOwn(a,k)&&deepEqual(a[k],b[k]));
const descriptorEqual=(a,b)=>!!a&&!Array.isArray(a)&&deepEqual(a,b);
const identityEqual=(a,b)=>Array.isArray(b)?Array.isArray(a)&&a.length===b.length&&b.every((d,i)=>descriptorEqual(a[i],d)):descriptorEqual(a,b);
const contextFields=['origin','native_frame','session','reference','generation'];
const contextKey=r=>JSON.stringify(contextFields.map(k=>r[k]));
const tableEqual=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&deepEqual([...a].sort((x,y)=>contextKey(x).localeCompare(contextKey(y))),[...b].sort((x,y)=>contextKey(x).localeCompare(contextKey(y))));
export class CaptureSetup {
 constructor(){this.clear();}
 clear(){this.preview=null;this.source=null;}
 begin(descriptor,configuration,reference,declaration,id,definitionHash=null,registrations=null){
  this.clear();
  if(!descriptor||!reference||!configuration)throw Error('Open XR with a loaded capture profile and current application state');
  const known=definitionHash!==null;
  if(known&&(!Array.isArray(descriptor)||!Array.isArray(registrations)||!registrations.length||typeof definitionHash!=='string'||!/^[0-9a-f]{64}$/.test(definitionHash)))throw Error('Current numerical definition, registrations and complete known capture descriptors required');
  const value={format:known?'labspace-known-capture-setup-v1':Array.isArray(descriptor)?'labspace-capture-placements-setup-v1':'labspace-capture-scene-setup-v1',operation_id:id,expected_scene_sha256:configuration.scene_sha256,[Array.isArray(descriptor)?'descriptors':'descriptor']:structuredClone(descriptor),declaration,...(known?{expected_definition_sha256:definitionHash}:{})};
  this.source={descriptor:structuredClone(descriptor),configuration:structuredClone(configuration),reference,id,definitionHash,declaration:structuredClone(declaration),registrations:structuredClone(registrations)};
  return JSON.stringify(value);
 }
 matches(descriptor,configuration,reference){return !!this.source&&reference===this.source.reference&&same(descriptor,this.source.descriptor)&&same(configuration,this.source.configuration);}
 accept(value,descriptor,configuration,reference,elapsed){
  if(!this.matches(descriptor,configuration,reference)||!Number.isFinite(elapsed)||elapsed<0||elapsed>5000)throw Error('Capture reference or scene changed while preparing; prepare again');
  const r=value?.request;
  // Compare fields rather than JSON property ordering across HTTP canonicalization.
  const s=this.source.descriptor,d=value?.review?.[Array.isArray(s)?'descriptors':'descriptor'];
  if(value?.format!=='labspace-capture-scene-preview-v1'||!identityEqual(d,s)||r?.operation_id!==this.source.id||r.expected_scene_sha256!==configuration.scene_sha256||value.configuration?.revision_sha256!==configuration.revision_sha256||!r.scene||!Object.hasOwn(r,'geometry'))throw Error('Prepared model response differs from request');
  if(this.source.definitionHash!==null&&(r.expected_definition_sha256!==this.source.definitionHash||!r.definition||typeof r.definition!=='object'||Array.isArray(r.definition)||value.review.kind!=='known-capture'||!deepEqual(value.review.declaration,this.source.declaration)))throw Error('Prepared known reference or declaration differs from request');
  if(this.source.definitionHash!==null){
   const expected=new Map(this.source.registrations.map(row=>[contextKey(row),row]));
   for(const d of s){const row=Object.fromEntries(contextFields.map(k=>[k,d[k]]));row.frame=d.native_frame;expected.set(contextKey(row),row);}
   if(!tableEqual(value.review.registered_references_before,this.source.registrations)||!tableEqual(value.review.registered_references_after,[...expected.values()])||!tableEqual(r.definition.reference_frames,[...expected.values()]))throw Error('Prepared registration table differs from current and requested contexts');
  }
  this.preview=structuredClone(value);
 }
 request(descriptor,configuration,reference){
  if(!this.preview||!this.matches(descriptor,configuration,reference))throw Error('Capture reference or scene changed; prepare again');
  return {id:this.source.id,raw:JSON.stringify(this.preview.request)};
 }
}
