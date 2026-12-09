export const STATES=['unknown','hypothesised','confirmed','stale','conflicting','absent'];
export const FRESH_RESPONSE_MS=5000;
const clone=x=>JSON.parse(JSON.stringify(x));
const object=x=>x&&typeof x==='object'&&!Array.isArray(x);
const text=x=>typeof x==='string'&&x.length<=4096;
function validate(s){
  if(!object(s)||s.format!=='labspace-belief-view-v1'||!/^[a-f0-9]{64}$/.test(s.journal_sha256)||!/^[a-f0-9]{64}$/.test(s.declaration_id)||!Number.isSafeInteger(s.journal_events)||s.journal_events<0||s.journal_events>10000||s.detail_limit!==16||!object(s.entities)||Object.keys(s.entities).length>128)throw Error('Unsupported belief snapshot');
  for(const [id,e] of Object.entries(s.entities)){
    if(!text(id)||!object(e)||!STATES.includes(e.status)||!text(e.reason)||!(e.option===null||text(e.option))||!Array.isArray(e.waiting_for)||!e.waiting_for.every(text)||!Array.isArray(e.evidence)||e.evidence.length>16||!Array.isArray(e.proposals)||e.proposals.length>16||!object(e.declared)||!Array.isArray(e.declared.options)||!e.declared.options.every(text)||!Array.isArray(e.declared.required_gates)||!e.declared.required_gates.every(text)||!Number.isSafeInteger(e.event_count)||e.event_count<0||!Number.isSafeInteger(e.proposal_count)||e.proposal_count<0)throw Error('Malformed entity state');
  }
}
export class BeliefView {
  constructor(){this.snapshot=null;this.source='Waiting for journal';this.delivery='unavailable';this.reason='Connecting to local observer';this.received=null;this.selected=null;}
  accept(value,now){
    if(!object(value)||!['available','unavailable'].includes(value.delivery)||!text(value.reason)||!text(value.source))throw Error('Malformed observer reply');
    const next=value.snapshot;
    if(next!==null){
      validate(next);
      const old=this.snapshot;
      if(old&&(next.declaration_id!==old.declaration_id||next.journal_events<old.journal_events||(next.journal_events===old.journal_events&&next.journal_sha256!==old.journal_sha256)))throw Error('Observer history changed or rolled back; reopen explicitly');
      this.snapshot=clone(next);
      if(this.selected===null||!Object.hasOwn(next.entities,this.selected))this.selected=Object.keys(next.entities)[0]??null;
    }else if(value.delivery==='available')throw Error('Available reply lacks a snapshot');
    this.source=value.source;this.delivery=value.delivery;this.reason=value.reason;this.received=now;
  }
  fail(reason){this.delivery='unavailable';this.reason=String(reason).slice(0,512);}
  status(now){return this.delivery==='available'&&this.received!==null&&now-this.received<=FRESH_RESPONSE_MS?'available':'unavailable';}
  reasonAt(now){return this.delivery==='available'&&this.status(now)!=='available'?'Observer reply is stale; showing last readable state':this.reason;}
  choose(id){if(this.snapshot&&Object.hasOwn(this.snapshot.entities,id))this.selected=id;}
  step(delta){const ids=Object.keys(this.snapshot?.entities??{});if(ids.length)this.selected=ids[(Math.max(0,ids.indexOf(this.selected))+delta+ids.length)%ids.length];}
  entity(){return this.snapshot?.entities[this.selected]??null;}
  panel(now){
    const e=this.entity(),ids=Object.keys(this.snapshot?.entities??{}),available=this.status(now)==='available';
    return {
      controls:['previous','next','exit'],buttonLabels:['Previous','Next','Exit view'],
      feedback:{notice:available?'Beliefs · local journal':'OBSERVER UNAVAILABLE · retained state',title:this.selected??'Waiting for beliefs',progressRow:e?e.status.toUpperCase()+' · '+(ids.indexOf(this.selected)+1)+'/'+ids.length:'UNKNOWN',instruction:e?'Waiting: '+(e.waiting_for.join(', ')||'none recorded'):this.reasonAt(now),detail:e?e.event_count+' source events · '+e.declared.options.length+' declared options':'No observation is inferred from absence',controls:'Read only · gaze, then right controller trigger'},
      warnings:[...(available?[]:['Retained history; not current observation or placement']),...(e?.status==='confirmed'?['Confirmed = declared gates passed only']:[])],
    };
  }
}
