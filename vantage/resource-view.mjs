export function apply(T,p){return [0,1,2].map(k=>T[k][0]*p[0]+T[k][1]*p[1]+T[k][2]*p[2]+T[k][3]);}
export function current(result,session,reference){return result&&result.session===session&&result.reference?.id===reference.id&&result.reference?.generation===reference.generation&&result.reference?.type===reference.type;}
export function wireGeometry(wire,result,session,reference){
 if(!current(result,session,reference)||result.nullity!==0||!['STATIONARY','STOPPED'].includes(result.solver_status))return [];
 return [{color:[.2,.95,.9,1],vertices:wire.segments.flatMap(edge=>edge.flatMap(n=>apply(result.T_quest_vantage,wire.points_local_m[n])))}];
}
export function overview(canvas,wire){
 const ctx=canvas.getContext('2d'),points=Object.values(wire.points_local_m);ctx.fillStyle='#173038';ctx.fillRect(0,0,canvas.width,canvas.height);
 for(const [index,[a,b,label]] of [[0,1,'Front · x / y'],[0,2,'Top · x / z'],[2,1,'Side · z / y']].entries()){
  const lo=[Math.min(...points.map(p=>p[a])),Math.min(...points.map(p=>p[b]))],hi=[Math.max(...points.map(p=>p[a])),Math.max(...points.map(p=>p[b]))];
  const scale=Math.min(290/(hi[0]-lo[0]),250/(hi[1]-lo[1]));const project=p=>[index*350+30+(p[a]-lo[0])*scale,290-(p[b]-lo[1])*scale];
  ctx.strokeStyle='#67d9c5';ctx.lineWidth=1.5;ctx.beginPath();for(const [na,nb] of wire.segments){ctx.moveTo(...project(wire.points_local_m[na]));ctx.lineTo(...project(wire.points_local_m[nb]));}ctx.stroke();
  ctx.fillStyle='#c2d8d2';ctx.font='16px system-ui';ctx.fillText(label,index*350+30,24);
 }
}
export function describe(result){
 if(!result)return 'No alignment yet. Seat the left hand fiducial at the selected site, show it and press New view; keep it seated for a two-second sample window. Alternatively, Capture three noncollinear named points in Probe mode.';
 const c=result.conditional_covariance,sigma=c?c.map((r,i)=>Math.sqrt(Math.max(0,r[i]))):null;
 const comparison=result.route_comparison;
 return `${comparison?.available?`Probe / hand: ${comparison.angle_deg.toFixed(2)}° · ${comparison.translation_mm.toFixed(1)} mm at Vantage origin (shared errors unqualified)\n`:''}${result.solver_status} · revision ${result.input_revision??result.revision} · ${result.iterations} iterations\nResidual RMS ${(result.rms_m*1000).toFixed(1)} mm · ${result.nullity} unconstrained directions\n${sigma?`Conditional 1σ rotation (deg): ${sigma.slice(0,3).map(v=>(v*180/Math.PI).toFixed(2)).join(', ')}\nConditional 1σ translation at Quest origin (mm): ${sigma.slice(3).map(v=>(v*1000).toFixed(1)).join(', ')}`:'Conditional covariance unavailable'}\nAbsolute accuracy unavailable · no motion approval`;
}
export function describeAssignment(a){
 if(!a)return 'Sites: operator declared';
 return `Sites: ${a.status.toUpperCase()}${a.relative_margin===null||a.relative_margin===undefined?'':` · heuristic margin ${(a.relative_margin*100).toFixed(1)}%`}\n${a.reason??''}${a.selected?`\n${Object.entries(a.selected).map(([id,site])=>`${id}: ${site}`).join('\n')}`:''}`;
}
