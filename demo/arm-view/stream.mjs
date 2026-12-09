// Same exact-JSON/sha256 receipt convention as lab-transfer/client.mjs.
export const sha=async raw=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw)))].map(x=>x.toString(16).padStart(2,'0')).join('');
export async function request(path,body){
  const r=await fetch(path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:typeof body==='string'?body:JSON.stringify(body),signal:AbortSignal.timeout(5000),cache:'no-store'});
  if(!r.ok)throw Error(`${r.status}: ${await r.text()}`);return r.json();
}
export class ReceiptStream {
  constructor(session,owner,onFailure,startSequence=0){if(!Number.isSafeInteger(startSequence)||startSequence<0)throw Error("Invalid starting packet sequence");Object.assign(this,{session,owner,onFailure,startSequence,packets:[],acknowledged:0,bytes:0,waitingBytes:0,upload:null,failure:null,pending:[]});}
  send(records){
    this.pending.push(...records);if(this.failure)return;
    const raw=JSON.stringify({session:this.session,owner:this.owner,seq:this.startSequence+this.packets.length,records:this.pending}),bytes=new TextEncoder().encode(raw).byteLength;
    if(bytes>2*1024*1024||this.bytes+bytes>32*1024*1024||this.waitingBytes+bytes>2*1024*1024){this.fail('Journal or upload byte budget; export fallback');return;}
    this.packets.push({raw,ack:null,bytes});this.bytes+=bytes;this.waitingBytes+=bytes;this.pending=[];this.pump();
  }
  fail(reason){if(this.failure)return;this.failure=String(reason);this.onFailure(this.failure);}
  pump(){
    if(this.upload||this.failure||this.acknowledged===this.packets.length)return;
    const seq=this.acknowledged,item=this.packets[seq];
    this.upload=(async()=>{const ack=await request('/ingest',item.raw);if(ack.session!==this.session||ack.owner!==this.owner||ack.seq!==this.startSequence+seq||ack.sha256!==await sha(item.raw)||ack.records!==JSON.parse(item.raw).records.length)throw Error('Packet receipt mismatch');item.ack=ack;this.acknowledged++;this.waitingBytes-=item.bytes;})().catch(e=>this.fail(e)).finally(()=>{this.upload=null;this.pump();});
  }
  async drain(){while(this.upload&&!this.failure)await this.upload;}
}
