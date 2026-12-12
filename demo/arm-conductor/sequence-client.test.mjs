import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {ConductorLink} from '../lab-view/conductor-link.mjs';
const root=process.argv[2], read=name=>JSON.parse(fs.readFileSync(path.join(root,name)));
const state=read('http-sequence-state.json'), ack=read('http-sequence-reply.json'), unknown=read('http-sequence-unknown-reply.json'), blocked=read('http-sequence-unknown-state.json');
let current=state, reply=ack, calls=[];
const link=new ConductorLink({now:()=>100,wall:()=>1000,fetcher:async(url,options)=>{
 calls.push({url,options});return {ok:true,json:async()=>options.method==='GET'?current:reply};
}});
await link.poll();assert(link.canAct());assert(calls.every(c=>c.options.method==='GET'));
await link.act('move');assert.equal(link.lastCommand.id,ack.command.id);assert(!link.canAct());
assert.equal(calls.filter(c=>c.options.method==='POST').length,1);
current={...state,proposal:{...state.proposal,id:'new-proposal'}};reply=unknown;
await link.poll();await link.act('move');assert(link.uncertain);assert.equal(link.lastCommand,null);
current=blocked;await link.poll();assert(!link.canAct());await link.act('move');
assert.equal(calls.filter(c=>c.options.method==='POST').length,2);
// A newly opened browser must also respect the server's unknown-outcome latch.
link.uncertain=false;link.state={...state,sequence_unknown:true};assert(!link.canAct());
console.log('PASS fresh HTTP sequence proposals, one explicit send, unknown latch and no replay');

link.state={...state,noise_override:{status:'explicit uncalibrated'}};assert.match(link.lines()[3],/noise override; covariance uncalibrated/);
