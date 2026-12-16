// Explicit convention-derived direction. No defaults for uncertainty or time mapping.
export function validateAxis(profile){
 if(!profile||Object.keys(profile).sort().join(',')!=='format,frame,group,slot,uncertainty'||profile.format!=='labspace-reference-axis-profile-v1'||['frame','group','slot'].some(k=>typeof profile[k]!=='string'||!profile[k]))throw Error('Complete reference-axis profile required');
 const u=profile.uncertainty;
 if(!u||Object.keys(u).sort().join(',')!=='complete,conditions,covariance_rad2,model_id,shared,tangent_basis'||u.complete!==true||typeof u.model_id!=='string'||!u.model_id||typeof u.conditions!=='string'||!u.conditions.trim()||!Array.isArray(u.shared)||u.shared.length>16)throw Error('Explicit complete angular uncertainty and cross-reference dependencies required');
 const mat=(a,n,m)=>Array.isArray(a)&&a.length===n&&a.every(r=>Array.isArray(r)&&r.length===m&&r.every(Number.isFinite));
 const b=u.tangent_basis,c=u.covariance_rad2;
 if(!mat(b,3,2)||!mat(c,2,2))throw Error('Explicit 3×2 tangent basis and 2×2 angular covariance required');
 for(let i=0;i<2;i++){if(Math.abs(b[1][i])>1e-10)throw Error('Basis must be tangent at reference +Y');for(let j=0;j<2;j++)if(Math.abs(b.reduce((s,r)=>s+r[i]*r[j],0)-(i===j?1:0))>1e-10)throw Error('Orthonormal tangent basis required');}
 if(c[0][0]<=0||c[1][1]<=0||Math.abs(c[0][1]-c[1][0])>1e-12||c[0][0]*c[1][1]-c[0][1]*c[1][0]<=0)throw Error('Positive angular covariance required');
 for(const t of u.shared){const n=t.covariance?.length;if(Object.keys(t).sort().join(',')!=='covariance,id,loading'||typeof t.id!=='string'||!t.id||!Number.isInteger(n)||n<1||n>64||!mat(t.covariance,n,n)||!mat(t.loading,2,n))throw Error('Dimension-correct explicit shared angular errors required');}
 if(new TextEncoder().encode(JSON.stringify(profile)).byteLength>2*1024*1024)throw Error('Axis profile exceeds 2 MiB');
 return structuredClone(profile);
}
export function axisContext(capture){return capture.context&&capture.axisProfile&&capture.binding?{origin:capture.binding.origin,native_frame:capture.axisProfile.frame,session:capture.acquisition,...capture.context}:null;}
export function axisKey(capture){const c=axisContext(capture);return JSON.stringify([c&&[c.origin,c.session,c.reference,c.generation],capture.axisProfile?.uncertainty.model_id]);}
