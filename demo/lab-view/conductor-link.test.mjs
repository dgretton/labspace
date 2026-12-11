import assert from 'node:assert/strict';
import {ConductorLink} from './conductor-link.mjs';
let now=0,calls=[],fail=false,finish;const state={format:'labspace-arm-conductor-state-v1',live:false,commands:[],proposal:{id:'p1',xyz_m:[.1,.2,.3]}};
const link=new ConductorLink({now:()=>now,wall:()=>12345,fetcher:async(url,opt)=>{calls.push({url,opt});if(fail)throw Error('offline');if(url.endsWith('/move'))return await new Promise(r=>finish=()=>r({ok:true,json:async()=>({sent:true,command:{id:'c1',send_ok:true,device_message:'Servo ID:15 status: failed; Servo ID:11 status: failed'}})}));return {ok:true,json:async()=>state};}});
assert.deepEqual(await link.act('move'),{ignored:true});assert.equal(calls.length,0);await link.poll();assert.match(calls[0].url,/client_ms=12345/);assert.ok(link.canAct());
const moving=link.act('move');assert.ok(link.busy);assert.deepEqual(await link.act('move'),{ignored:true});assert.deepEqual(await link.act('skip'),{ignored:true});finish();await moving;assert.equal(link.lastCommand.id,'c1');assert.equal(link.uncertain,false);assert.match(link.lastCommand.device_message,/status: failed/);assert.equal(calls.length,2);assert.equal(JSON.parse(calls[1].opt.body).requested_ms,12345);
await link.poll();assert.ok(!link.canAct(),'same proposal cannot replay even after successful poll');state.proposal.id='p2';await link.poll();assert.ok(link.canAct());now=2001;assert.ok(!link.canAct());now=2100;await link.poll();fail=true;await link.act('move');assert.ok(link.uncertain);fail=false;state.proposal.id='p3';await link.poll();assert.ok(!link.canAct(),'poll cannot resolve an unknown request outcome');
assert.match(link.lines()[0],/DRY RUN/);assert.match(link.lines()[3],/UNKNOWN REQUEST OUTCOME/);
console.log('Conductor link: no pre-poll action, clock stamps, one request, no overlap/replay, stale refusal and unknown outcome latch pass');
// Real default global fetch path, with an owned loopback listener and no robot.
const {createServer}=await import('node:http');
const http=createServer((req,res)=>{res.setHeader('Content-Type','application/json');res.end(JSON.stringify(state));});
await new Promise((resolve,reject)=>{http.once('error',reject);http.listen(0,'127.0.0.1',resolve);});
try{const real=new ConductorLink({url:`http://127.0.0.1:${http.address().port}`});await real.poll();assert.equal(real.error,null);assert.ok(real.fresh());assert.equal(real.state.format,state.format);}finally{await new Promise(resolve=>http.close(resolve));}
// Browser fetch additionally checks its receiver; exercise the default lexical wrapper.
const original=globalThis.fetch;let receiver;
try{globalThis.fetch=function(){receiver=this;return Promise.resolve({ok:true,json:async()=>state});};const browserLike=new ConductorLink();await browserLike.poll();assert.notEqual(receiver,browserLike);assert.equal(browserLike.error,null);}finally{globalThis.fetch=original;}
console.log('Real global default fetch and browser receiver binding pass');
// A generic error can occur after dispatch. Only the explicit boundary is known.
for(const [reply,unknown] of [
 [{sent:false,command:{id:'refused',send_ok:false,reply:{status:'error',outcome:'refused-before-dispatch',message:'outside shoulder limit'}}},false],
 [{sent:true,command:{id:'unknown',send_ok:false,reply:{status:'error',message:'connection lost'}}},true],
 [{sent:true,command:{id:'inconsistent',send_ok:false,reply:{status:'error',outcome:'refused-before-dispatch'}}},true]
]){
 const refused=new ConductorLink({fetcher:async url=>({ok:true,json:async()=>url.endsWith('/move')?reply:state})});
 await refused.poll();await refused.act('move');assert.equal(refused.uncertain,unknown);assert.equal(refused.lastCommand,null);
 if(!unknown)assert.match(refused.error,/refused before dispatch/);
 await refused.poll();assert.equal(refused.uncertain,unknown);
}
console.log('Explicit pre-dispatch refusal and generic/contradictory error outcomes pass');
