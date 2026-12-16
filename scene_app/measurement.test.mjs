import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {validateMeasurement} from './measurement.mjs';
import {SceneView} from './state.mjs';
import {SpatialView} from './spatial.mjs';
for(const path of process.argv.slice(2)){
 const d=JSON.parse(await fs.readFile(path,'utf8')),state=new SceneView();state.accept(d.early,0);const view=new SpatialView();view.accept(d.detail,state,0,0);
 const exact=JSON.stringify(d.detail);validateMeasurement(d.detail);assert.equal(JSON.stringify(d.detail),exact);
 for(const mutate of [m=>m.id='wrong',m=>m.context_key='wrong',m=>m.native_time_ns='1',m=>m.acquisition='other',m=>m.clock='other',m=>m.provenance.source_ids=['other'],m=>m.provenance.noise_model_complete=false,m=>m.provenance.origin='SOLVED_OUTPUT',m=>m.noise.kernel='HUBER',m=>m.noise.covariance_m2[0][0]=-1,m=>m.noise.covariance_m2=[[1,2,0],[2,1,0],[0,0,1]],m=>m.noise.covariance_m2=[[0,0,0],[0,0,0],[0,0,0]],m=>m.shared[0].loading.push([0,0,0]),m=>m.shared.push(m.shared[0]),m=>m.shared[0].covariance[0][1]+=.1,m=>m.observation_sha256='bad',m=>m.mapped_time={acquired_ns:'0',uncertainty_ns:'18446744073709551616'}]){const bad=structuredClone(d.detail);mutate(bad.original_measurement);assert.throws(()=>new SpatialView().accept(bad,state,0,0));}
 const small=structuredClone(d.detail);small.original_measurement.noise.covariance_m2=[[1e-20,0,0],[0,2e-20,0],[0,0,3e-20]];small.original_measurement.shared[0].covariance=[[0,0,0],[0,0,0],[0,0,0]];validateMeasurement(small);
 small.original_measurement.mapped_time={acquired_ns:'-9223372036854775808',uncertainty_ns:'18446744073709551615'};validateMeasurement(small);
 assert.ok(view.current(state,0));assert.equal(view.current(state,6000),null);const aged=new SpatialView();aged.accept(d.detail,state,0,5001);assert.equal(aged.current(state,0),null);
 if(d.dual){state.accept(d.state,0);validateMeasurement(d.dual);assert.equal(d.dual.original_measurement.context_key,d.dual.overlay.context.key);}
}
console.log('Original uncertainty validation: fresh known/native/mapped/finite HTTP, exact source and context binding, independent/shared separation, PSD and uint64 edges, malformed refusal and no input mutation PASS');
