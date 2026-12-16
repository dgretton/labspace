// Original declared uncertainty only; never combine it with a fitted marginal.
const keys=(value,want)=>value&&Object.keys(value).sort().join(',')===want;
const hash=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
const int64=x=>typeof x==='string'&&/^-?(0|[1-9][0-9]*)$/.test(x)&&BigInt(x)>=-(1n<<63n)&&BigInt(x)<(1n<<63n);
function matrix(value,n,m){return Array.isArray(value)&&value.length===n&&value.every(r=>Array.isArray(r)&&r.length===m&&r.every(Number.isFinite));}
function covariance(c,n,positive=false){
 if(!matrix(c,n,n))throw Error('Malformed original covariance');
 const scale=Math.max(1e-30,...c.flat().map(Math.abs)),tol=1e-12*scale,a=c.map(r=>r.map(x=>x/scale));
 for(let i=0;i<n;i++)for(let j=0;j<n;j++)if(Math.abs(c[i][j]-c[j][i])>tol)throw Error('Asymmetric original covariance');
 // Pivoted LDL check of the display copy. Original numbers remain untouched.
 for(let i=0;i<n;i++){
  let p=i;for(let j=i+1;j<n;j++)if(a[j][j]>a[p][p])p=j;
  [a[i],a[p]]=[a[p],a[i]];for(const row of a)[row[i],row[p]]=[row[p],row[i]];
  if(a[i][i]<-1e-12)throw Error('Indefinite original covariance');
  if(positive&&a[i][i]<=0)throw Error('Original independent covariance must be positive');
  if(!positive&&a[i][i]<=1e-12){if(a.slice(i).some(row=>row.slice(i).some(x=>Math.abs(x)>1e-12)))throw Error('Invalid original covariance nullspace');break;}
  for(let j=i+1;j<n;j++)for(let k=i+1;k<n;k++)a[j][k]-=a[j][i]*a[i][k]/a[i][i];
 }
}
export function validateMeasurement(value){
 const m=value.original_measurement;if(m===undefined)return;
 if(!keys(m,'acquisition,clock,context_key,id,mapped_time,native_time_ns,noise,observation_id,observation_sha256,origin,provenance,sample_sha256,shared'))throw Error('Malformed original measurement');
 const pages=[value,value.overlay].filter(Boolean),matches=pages.flatMap(p=>p.points.filter(r=>r.id===m.id).map(row=>({row,context:p.context})));
 if(matches.length!==1)throw Error('Original measurement is not on the displayed pages');
 const {row,context}=matches[0],p=m.provenance;
 if(m.context_key!==context.key||m.acquisition!==row.acquisition||m.clock!==row.clock||m.native_time_ns!==row.time_ns||!int64(m.native_time_ns)||typeof m.origin!=='string'||!m.origin||context.origin!==undefined&&context.origin!==m.origin||context.acquisition!==undefined&&context.acquisition!==m.acquisition||typeof m.observation_id!=='string'||!m.observation_id||!hash(m.observation_sha256)||!hash(m.sample_sha256))throw Error('Original measurement binding differs');
 if(!keys(p,'model_id,noise_model_complete,origin,source_ids')||JSON.stringify(p.source_ids)!==JSON.stringify(row.sources)||typeof p.model_id!=='string'||!p.model_id||p.noise_model_complete!==true||!['RAW_OBSERVATION','CURATED'].includes(p.origin))throw Error('Original provenance differs');
 if(m.mapped_time!==null&&(!keys(m.mapped_time,'acquired_ns,uncertainty_ns')||!int64(m.mapped_time.acquired_ns)||typeof m.mapped_time.uncertainty_ns!=='string'||! /^(0|[1-9][0-9]*)$/.test(m.mapped_time.uncertainty_ns)||BigInt(m.mapped_time.uncertainty_ns)>=(1n<<64n)))throw Error('Malformed original mapped time');
 if(!keys(m.noise,'covariance_m2,kernel,kernel_scale')||m.noise.kernel!=='GAUSSIAN'||!Number.isFinite(m.noise.kernel_scale))throw Error('Unsupported original point noise');covariance(m.noise.covariance_m2,3,true);
 if(!Array.isArray(m.shared)||m.shared.length>128)throw Error('Malformed original shared terms');
 const ids=new Set();for(const t of m.shared){const n=t.covariance?.length;if(!keys(t,'covariance,id,loading')||typeof t.id!=='string'||!t.id||ids.has(t.id)||!Number.isInteger(n)||n<1||n>64||!matrix(t.loading,3,n))throw Error('Malformed original shared loading');covariance(t.covariance,n);ids.add(t.id);}
}
