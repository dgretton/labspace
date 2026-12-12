// Browser-side human actions only. No queued move, retry, replay or arrival claim.
export class ConductorLink {
 constructor({fetcher=(...args)=>fetch(...args),now=()=>performance.now(),wall=()=>Date.now(),url='http://localhost:18777'}={}){Object.assign(this,{fetcher,now,wall,url,state:null,received:-Infinity,polling:false,busy:false,error:null,uncertain:false,lastCommand:null,used:new Set()});}
 fresh(){return this.state!==null&&this.now()-this.received<2000&&!this.error;}
 async call(path,body){
  const r=await this.fetcher(this.url+path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body),cache:'no-store',signal:AbortSignal.timeout(body===undefined?1500:30000)});
  if(!r.ok)throw Error(`Conductor HTTP ${r.status}`);return r.json();
 }
 async poll(){
  if(this.polling)return;this.polling=true;
  try{const s=await this.call(`/state?client_ms=${this.wall()}`);if(s.format!=='labspace-arm-conductor-state-v1'||typeof s.live!=='boolean'||!Array.isArray(s.commands))throw Error('Invalid conductor state');this.state=s;this.received=this.now();this.error=null;}
  catch(e){this.error=String(e);}finally{this.polling=false;}
 }
 canAct(){const p=this.state?.proposal;return this.fresh()&&!this.busy&&!this.state.in_flight&&!this.state.sequence_unknown&&!this.uncertain&&typeof p?.id==='string'&&!this.used.has(p.id)&&Array.isArray(p.xyz_m)&&p.xyz_m.length===3&&p.xyz_m.every(Number.isFinite);}
 async act(kind){
  if(!['move','skip'].includes(kind)||!this.canAct())return {ignored:true};
  const proposal_id=this.state.proposal.id;this.used.add(proposal_id);this.busy=true;this.lastCommand=null;
  try{
   const reply=await this.call('/'+kind,{proposal_id,...(kind==='move'?{requested_ms:this.wall()}: {})});
   if(kind==='move'){
    if(reply.sent===true&&typeof reply.command?.id==='string'&&reply.command.send_ok===true)this.lastCommand={...reply.command};
    else if(reply.sent===false&&reply.command?.send_ok===false&&reply.command?.reply?.outcome==='refused-before-dispatch'){this.error=`Arm refused before dispatch: ${reply.command.reply.message??''}`;}
    else if(reply.sent!==false){this.uncertain=true;throw Error('Unknown move outcome; inspect locally before another Move');}
   }
   this.received=-Infinity;return reply;
  }catch(e){this.uncertain=true;this.error=String(e);return {error:this.error};}finally{this.busy=false;}
 }
 lines(){
  const s=this.state,p=s?.proposal,e=s?.estimate;
  return [`${s?(s.live?'LIVE':'DRY RUN'):'MODE UNKNOWN'} · ${this.fresh()?'conductor connected':'conductor unreachable / stale'}`,
   `${p?.why??'Waiting for proposal'}${Array.isArray(p?.xyz_m)?` · xyz ${p.xyz_m.map(v=>Number(v).toFixed(3)).join(', ')} m`:''}`,
   `${s?.commands?.length??0} commands · ${e?`${e.status} · ${(e.rms_m*1000).toFixed(1)} mm RMS · ${e.views} views${e.constraint?` · ${e.constraint}`:''}`:'waiting for fit'}`,
   this.uncertain||s?.sequence_unknown?'UNKNOWN REQUEST OUTCOME — inspect locally; no replay':s?.fit_error?`Fit stale: ${s.fit_error}`:this.error??(s?.noise_override?'Explicit noise override; covariance uncalibrated':'Model prediction; physical accuracy unavailable')];
 }
}
