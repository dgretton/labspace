import assert from 'node:assert/strict';
import {ConductorLink} from './conductor-link.mjs';
let now=0,calls=[],fail=false,finish;const state={format:'labspace-arm-conductor-state-v1',live:false,commands:[],proposal:{id:'p1',xyz_m:[.1,.2,.3]}};
const link=new ConductorLink({now:()=>now,wall:()=>12345,fetcher:async(url,opt)=>{calls.push({url,opt});if(fail)throw Error('offline');if(url.endsWith('/move'))return await new Promise(r=>finish=()=>r({ok:true,json:async()=>({sent:true,command:{id:'c1',send_ok:true}})}));return {ok:true,json:async()=>state};}});
assert.deepEqual(await link.act('move'),{ignored:true});assert.equal(calls.length,0);await link.poll();assert.match(calls[0].url,/client_ms=12345/);assert.ok(link.canAct());
const moving=link.act('move');assert.ok(link.busy);assert.deepEqual(await link.act('move'),{ignored:true});assert.deepEqual(await link.act('skip'),{ignored:true});finish();await moving;assert.equal(link.lastCommand.id,'c1');assert.equal(calls.length,2);assert.equal(JSON.parse(calls[1].opt.body).requested_ms,12345);
await link.poll();assert.ok(!link.canAct(),'same proposal cannot replay even after successful poll');state.proposal.id='p2';await link.poll();assert.ok(link.canAct());now=2001;assert.ok(!link.canAct());now=2100;await link.poll();fail=true;await link.act('move');assert.ok(link.uncertain);fail=false;state.proposal.id='p3';await link.poll();assert.ok(!link.canAct(),'poll cannot resolve an unknown request outcome');
assert.match(link.lines()[0],/DRY RUN/);assert.match(link.lines()[3],/UNKNOWN REQUEST OUTCOME/);
console.log('Conductor link: no pre-poll action, clock stamps, one request, no overlap/replay, stale refusal and unknown outcome latch pass');
