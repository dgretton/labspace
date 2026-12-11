// A prepared model is an explicit proposal, never a reference-continuity estimate.
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export class CaptureSetup {
 constructor(){this.clear();}
 clear(){this.preview=null;this.source=null;}
 begin(descriptor,configuration,reference,declaration,id){
  this.clear();
  if(!descriptor||!reference||!configuration)throw Error('Open XR with a loaded capture profile and current application state');
  const value={format:'labspace-capture-scene-setup-v1',operation_id:id,expected_scene_sha256:configuration.scene_sha256,descriptor:structuredClone(descriptor),declaration};
  this.source={descriptor:structuredClone(descriptor),configuration:structuredClone(configuration),reference,id};
  return JSON.stringify(value);
 }
 matches(descriptor,configuration,reference){return !!this.source&&reference===this.source.reference&&same(descriptor,this.source.descriptor)&&same(configuration,this.source.configuration);}
 accept(value,descriptor,configuration,reference,elapsed){
  if(!this.matches(descriptor,configuration,reference)||!Number.isFinite(elapsed)||elapsed<0||elapsed>5000)throw Error('Capture reference or scene changed while preparing; prepare again');
  const r=value?.request;
  // Compare fields rather than JSON property ordering across HTTP canonicalization.
  const d=value?.review?.descriptor,s=this.source.descriptor;
  if(value?.format!=='labspace-capture-scene-preview-v1'||!d||Object.keys(s).some(k=>d[k]!==s[k])||r?.operation_id!==this.source.id||r.expected_scene_sha256!==configuration.scene_sha256||value.configuration?.revision_sha256!==configuration.revision_sha256||!r.scene||!Object.hasOwn(r,'geometry'))throw Error('Prepared model response differs from request');
  this.preview=structuredClone(value);
 }
 request(descriptor,configuration,reference){
  if(!this.preview||!this.matches(descriptor,configuration,reference))throw Error('Capture reference or scene changed; prepare again');
  return {id:this.source.id,raw:JSON.stringify(this.preview.request)};
 }
}
