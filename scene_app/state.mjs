const hash=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
export class SceneView {
  constructor(){this.value=null;this.received=null;this.binding=null;this.error='';this.transit=0;this.configuration=null;}
  checkConfiguration(c){
    if(!c||!['operation_id,revision,revision_sha256,scene_sha256','definition_sha256,operation_id,revision,revision_sha256,scene_sha256'].includes(Object.keys(c).sort().join(','))||(Object.hasOwn(c,'definition_sha256')&&!hash(c.definition_sha256))||!Number.isInteger(c.revision)||c.revision<0||c.revision>32||!hash(c.scene_sha256)||!hash(c.revision_sha256)||(c.revision===0?c.operation_id!==null:typeof c.operation_id!=='string'))throw Error('Malformed scene revision');
    const old=this.configuration;
    if(old?.definition_sha256&&!c.definition_sha256)throw Error('Numerical definition history disappeared');
    if(old&&(c.revision<old.revision||(c.revision===old.revision&&['scene_sha256','revision_sha256','operation_id','definition_sha256'].some(k=>c[k]!==old[k]))))throw Error('Scene revision history changed; reopen page');
  }
  expectConfiguration(ack){const c=Object.fromEntries(Object.entries(ack).filter(([k])=>k!=='accepted'));if(this.configuration&&c.revision<this.configuration.revision)return;this.checkConfiguration(c);this.configuration=structuredClone(c);this.fail('Scene revision accepted; awaiting current state');}
  accept(value,now,duration=0){
    const b=value?.binding,p=value?.posterior;
    if(value?.format!=='labspace-scene-state-v1'||!b||!hash(b.scene_sha256)||!hash(b.definition_sha256)||!b.origin||!b.scope||!['waiting','running','local-only','refused'].includes(value.state)||typeof value.reason!=='string'||!value.inputs||!value.observations||!value.selection)throw Error('Malformed scene state');
    const binding=JSON.stringify(b);if(this.binding&&binding!==this.binding)throw Error('Application binding changed; reopen page');
    this.checkConfiguration(value.configuration);
    if(value.configuration.revision===0&&value.configuration.scene_sha256!==b.scene_sha256)throw Error('Initial scene differs');
    const registered=value.registered_references;
    if(registered!==undefined&&registered!==null){if(!Array.isArray(registered)||registered.length<1||registered.length>128||registered.some(r=>!r||Object.keys(r).sort().join(',')!=='frame,generation,native_frame,origin,reference,session'||['frame','native_frame','origin','reference'].some(k=>typeof r[k]!=='string'||!r[k])||typeof r.session!=='string'||!Number.isSafeInteger(r.generation)||r.generation<0)||new Set(registered.map(r=>r.frame)).size!==registered.length)throw Error('Malformed recorded-context registrations');}
    if(p){
      if(!hash(p.basis_sha256)||p.model_sha256!==value.configuration.scene_sha256||!['local-only','local-and-authorized'].includes(p.evidence_scope)||!p.probabilities||!p.interpretation||!Array.isArray(p.waiting)||!Array.isArray(p.tied))throw Error('Malformed posterior');
      const entries=Object.entries(p.probabilities),known=p.interpretation.kind==='known-continuous';
      if(known){const b=p.interpretation.bindings;if(!b||Array.isArray(b)||!Object.keys(b).length||Object.keys(b).length>128||Object.values(b).some(slots=>!slots||Array.isArray(slots)||!Object.keys(slots).length||Object.keys(slots).length>128||Object.values(slots).some(f=>typeof f!=='string'||!f)))throw Error('Malformed declared correspondences');}
      if(known&&(entries.length||p.best!=='declared'||p.tied.length||p.state!=='declared'||p.interpretation.positions||p.interpretation.template||p.interpretation.prior_kind))throw Error('Known correspondences cannot carry alternative probabilities');
      if(!known&&(entries.length>256||entries.some(([id,x])=>!id||!Number.isFinite(x)||x<0||x>1)||(p.best!==null&&!entries.some(([id])=>id===p.best))))throw Error('Invalid probabilities');
      if(!known&&p.state!=='model-mismatch'&&Math.abs(entries.reduce((a,[,x])=>a+x,0)-1)>1e-8)throw Error('Probabilities do not normalize');
      if(p.interpretation.positions){const positions=Object.values(p.interpretation.positions),labels=p.interpretation.condition_labels;
        if(positions.length>8||!labels||Object.keys(labels).sort().join(',')!==Object.keys(p.probabilities).sort().join(',')||Object.values(labels).some(x=>typeof x!=='string'||x.length>2500))throw Error('Malformed site interpretations');
        for(const x of positions){const entries=Object.entries(x.probabilities??{});if(typeof x.label!=='string'||x.label.length>128||!x.site_labels||!entries.length||entries.length>8||entries.some(([s,v])=>typeof x.site_labels[s]!=='string'||x.site_labels[s].length>128||!Number.isFinite(v)||v<0||v>1)||(x.site!==null&&!Object.hasOwn(x.site_labels,x.site))||(p.state!=='model-mismatch'&&Math.abs(entries.reduce((n,[,v])=>n+v,0)-1)>1e-8))throw Error('Malformed position probabilities');}
      }
      if(Object.hasOwn(p.interpretation,'template')){const t=p.interpretation.template;if(!t||typeof t!=='object')throw Error('Malformed shared template probabilities');const entries=Object.entries(t.probabilities??{});
        if(!p.interpretation.positions||!t.labels||!entries.length||entries.length>8||Object.keys(t.labels).sort().join(',')!==Object.keys(t.probabilities).sort().join(',')||entries.some(([id,x])=>typeof t.labels[id]!=='string'||!t.labels[id].length||t.labels[id].length>128||!Number.isFinite(x)||x<0||x>1)||(p.best===null?t.choice!==null:!Object.hasOwn(t.labels,t.choice))||(p.state!=='model-mismatch'&&Math.abs(entries.reduce((s,[,x])=>s+x,0)-1)>1e-8))throw Error('Malformed shared template probabilities');
      }
      if(Object.hasOwn(p.interpretation,'prior_kind')&&(p.interpretation.prior_kind!=='explicit-joint'||!p.interpretation.template||!p.interpretation.positions))throw Error('Malformed joint prior declaration');
      if(p.evidence_scope==='local-and-authorized'&&(!hash(p.input_sha256)||!value.inputs.snapshot_current||value.inputs.snapshot?.content_sha256!==p.input_sha256))throw Error('Posterior input binding differs');
    }
    const s=value.spatial;
    if(p?.interpretation.kind==='known-continuous'&&s?.state==='available')for(const c of s.contexts??[]){if((c.direction_count!==undefined&&(!Number.isInteger(c.direction_count)||c.direction_count<0||c.direction_count>128))||typeof c.origin!=='string'||!c.origin||typeof c.acquisition!=='string'||!(c.numerical_frame===null||typeof c.numerical_frame==='string'))throw Error('Incomplete source-qualified context');if(c.numerical_frame!==null&&!registered?.some(r=>r.origin===c.origin&&r.native_frame===c.frame&&r.session===c.acquisition&&r.reference===c.reference&&r.generation===c.generation&&r.frame===c.numerical_frame))throw Error('Context registration differs');}
    if(s?.state==='available'&&(!p||s.basis_sha256!==p.basis_sha256||!Array.isArray(s.contexts)||s.contexts.length>128||s.contexts.some(c=>!hash(c.key)||typeof c.frame!=='string'||typeof c.reference!=='string'||!Number.isInteger(c.generation)||c.generation<0||!Number.isInteger(c.count)||c.count<0)||(s.geometry_sha256!==null&&!hash(s.geometry_sha256))))throw Error('Malformed spatial context');
    if(value.state==='refused'&&(p!==null||value.calculation!==null))throw Error('Refused application retained details');
    const c=value.calculation;
    if(c?.delivery==='available'&&(!value.inputs.snapshot_current||c.definition_sha256!==(value.configuration.definition_sha256??b.definition_sha256)||c.snapshot?.input_sha256!==value.inputs.snapshot?.content_sha256))throw Error('Calculation input binding differs');
    this.binding=binding;this.configuration=structuredClone(value.configuration);this.value=structuredClone(value);this.received=now;this.transit=Math.max(0,duration)/1000;this.error='';
  }
  fail(reason){this.error=String(reason);this.value=null;}
  current(now){return !this.error&&this.value&&this.transit+Math.max(0,(now-this.received)/1000)<=5;}
  posterior(now){const v=this.value,p=v?.posterior;if(!this.current(now))return null;if(p?.evidence_scope==='local-and-authorized'&&v.inputs.read_age_seconds+this.transit+Math.max(0,(now-this.received)/1000)>v.inputs.maximum_age_seconds)return null;return p;}
  calculation(now){const v=this.value;if(!this.current(now)||!v?.inputs.snapshot_current||v.inputs.read_age_seconds+this.transit+Math.max(0,(now-this.received)/1000)>v.inputs.maximum_age_seconds)return null;return v.calculation?.delivery==='available'?v.calculation.snapshot:null;}
  line(now){const c=this.calculation(now);return c?(c.solver?`Solver ${c.solver.status} · iteration ${c.solver.iteration} · nullity ${c.solver.nullity}${(c.claim_states.pending||c.claim_states.invalid)?' · partial selected coverage':''}`:`Calculation ${c.state} · ${c.waiting_for.join(', ')}`):'No current downstream calculation';}
  panel(now){const p=this.posterior(now),v=this.value;return {controls:['exit'],buttonLabels:['Exit view'],feedback:{notice:'Independent scene · '+(this.current(now)?v.state:'unavailable')+(p?.interpretation.prior_kind==='explicit-joint'?' · joint prior':''),title:p?`Working interpretation: ${p.interpretation.condition_labels?.[p.best]??p.best??'model mismatch'}`:'No current interpretation',progressRow:p?`${p.used_count} used · ${p.waiting_count} waiting · ${p.evidence_scope}`:this.error||'Waiting for current application state',instruction:p?.interpretation.kind==='known-continuous'?'Joint continuous poses · no alternative probabilities':p?Object.entries(p.probabilities).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).slice(0,4).map(([id,x])=>`${p.interpretation.condition_labels?.[id]??id}: ${(100*x).toFixed(1)}%`).join(' · ')+(Object.keys(p.probabilities).length>4?' · more on desktop':''):'',detail:this.line(now),controls:'World panel · right controller selects Exit'},warnings:[p?.interpretation.kind==='known-continuous'?'Declared correspondences · local nonlinear pose uncertainty':'Provisional · probabilities conditional on declared model','Observation recency unknown · no physical frame continuity']};}
}
