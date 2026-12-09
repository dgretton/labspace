// Delivery of authorized inputs is separate from recorded belief validity.
const states=['waiting','available','stale','disconnected','not-permitted','refused'];
const object=x=>x&&typeof x==='object'&&!Array.isArray(x);
const text=x=>typeof x==='string'&&x.length<=4096;
const count=x=>Number.isSafeInteger(x)&&x>=0;
const seconds=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0;
const hash=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const clone=x=>JSON.parse(JSON.stringify(x));

function validate(s){
  if(!object(s)||!hash(s.content_sha256)||!['observations','samples','claims','mapped_observations','native_clock_only_observations','reference_context_count'].every(k=>count(s[k]))||s.mapped_observations+s.native_clock_only_observations!==s.observations||s.detail_limit!==32||!Array.isArray(s.reference_contexts)||s.reference_contexts.length>32||s.reference_contexts.length>s.reference_context_count)throw Error('Malformed input summary');
  for(const c of s.reference_contexts){
    if(!object(c)||!['origin','native_frame','reference','clock','acquisition_session'].every(k=>text(c[k]))||!count(c.observations))throw Error('Malformed input reference context');
  }
  const v=s.selection;
  if(v!==null&&(!object(v)||!text(v.id)||!text(v.origin)||!count(v.revision)||!count(v.selected_count)||!count(v.missing_claim_count)||v.missing_claim_count>v.selected_count||!Array.isArray(v.missing_claim_ids)||v.missing_claim_ids.length>32||v.missing_claim_ids.length>v.missing_claim_count||!v.missing_claim_ids.every(text)||!text(v.meaning)))throw Error('Malformed retained selection');
}

export class InputsView {
  constructor(){this.value=null;this.received=null;this.error='';this.failure='disconnected';this.binding=null;this.panelOpen=false;}
  accept(value,now){
    if(!object(value)||value.format!=='labspace-input-view-v1'||typeof value.configured!=='boolean')throw Error('Malformed input reader reply');
    if(value.configured){
      const bound=text(value.scope)&&!!value.scope&&text(value.reader_origin)&&!!value.reader_origin;
      const unbound=value.scope===null&&value.reader_origin===null&&value.snapshot===null&&!value.snapshot_current&&value.delivery!=='available';
      if(!states.includes(value.delivery)||!(bound||unbound)||!text(value.reason)||typeof value.snapshot_current!=='boolean'||!(value.read_age_seconds===null||seconds(value.read_age_seconds))||!seconds(value.retry_after_seconds)||!seconds(value.maximum_age_seconds)||value.maximum_age_seconds<=0||value.maximum_age_seconds>60||value.observation_recency!=='unknown'||value.estimate_consistency!=='unknown')throw Error('Malformed input delivery state');
      if(this.binding&&bound&&(value.scope!==this.binding.scope||value.reader_origin!==this.binding.origin))throw Error('Input reader binding changed; reopen this page');
      if(value.snapshot!==null)validate(value.snapshot);
      if(['not-permitted','refused'].includes(value.delivery)&&value.snapshot!==null)throw Error('Refused input reply retained data');
      if(value.snapshot_current&&(value.delivery!=='available'||!value.snapshot||value.read_age_seconds===null||value.read_age_seconds>value.maximum_age_seconds))throw Error('Current input reply lacks a current read');
    }
    this.value=clone(value);this.received=now;this.error='';
    if(value.configured&&value.scope!==null)this.binding={scope:value.scope,origin:value.reader_origin};
  }
  fail(reason,clear=false){this.error=String(reason).slice(0,512);this.failure=clear?'refused':'disconnected';if(clear)this.value=null;}
  status(now){
    const v=this.value;
    if(this.error)return this.failure;
    if(!v)return 'waiting';
    if(!v.configured)return 'unconfigured';
    if(['not-permitted','refused'].includes(v.delivery))return v.delivery;
    const elapsed=Math.max(0,(now-this.received)/1000);
    if(elapsed>5)return 'stale';
    if(v.delivery==='available'&&(!v.snapshot_current||v.read_age_seconds+elapsed>v.maximum_age_seconds))return 'stale';
    return v.delivery;
  }
  reason(now){
    if(this.error)return this.error;
    if(this.status(now)==='unconfigured')return 'Nestbox inputs are not configured for this view';
    if(this.status(now)==='stale')return 'Last readable inputs retained; no current read';
    return this.value?.reason??'Waiting for input reader';
  }
  panel(now){
    const status=this.status(now),s=this.value?.snapshot,selection=s?.selection;
    return {
      controls:['previous','next','inputs','exit'],buttonLabels:['Previous','Next','Beliefs','Exit view'],
      feedback:{notice:'Nestbox input reader · '+status.toUpperCase(),title:this.value?.scope??'No input connection',progressRow:s?s.observations+' observations · '+s.claims+' proposals':'No readable input summary',instruction:selection?selection.missing_claim_count+' selected proposals missing':'No claim selection read',detail:s?s.reference_context_count+' reference contexts · '+s.native_clock_only_observations+' native-clock-only observations':this.reason(now),controls:'Read only · Beliefs returns to recorded state'},
      warnings:['Observation recency and estimate consistency UNKNOWN',...(s?[s.reference_context_count+' contexts · '+s.native_clock_only_observations+' native-clock-only observations']:[]),...(status==='available'?[]:['Last readable history only; no current input read'])],
    };
  }
}
