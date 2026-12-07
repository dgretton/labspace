import {currentDock,sub,norm} from './geometry.mjs';
// Small tessellated spheres, line and observed grip trail. Sizes are visual aids.
function sphere(center,radius,color){
  const vertices=[],point=(a,b)=>[center[0]+radius*Math.sin(a)*Math.cos(b),center[1]+radius*Math.cos(a),center[2]+radius*Math.sin(a)*Math.sin(b)];
  for(let i=0;i<8;i++)for(let j=0;j<12;j++){
    const a=i*Math.PI/8,b=j*Math.PI/6,c=(i+1)*Math.PI/8,d=(j+1)*Math.PI/6;
    vertices.push(...point(a,b),...point(c,b),...point(c,d),...point(a,b),...point(c,d),...point(a,d));
  }return {vertices,color,triangles:true};
}
export function scene({live,dock,target,session,reference,moves=[]}){
  const geometry=[],markers=[],valid=currentDock(dock,session,reference);let error_mm=null;
  if(live?.role==='arm')geometry.push(sphere(live.grip,.008,[.25,1,.6,1]));
  if(valid){for(const [name,p] of Object.entries(dock.pickups))geometry.push(sphere(p,.006,name===target?[1,.65,.15,1]:[.2,.65,1,1]));
    if(live?.role==='arm'){const p=dock.pickups[target];error_mm=norm(sub(live.grip,p))*1000;geometry.push({vertices:[...live.grip,...p],color:[1,.7,.2,1]});}}
  for(const m of moves.slice(-300))geometry.push(sphere(m.grip,.0025,[.25,.32,.38,1]));
  if(live?.role==='arm')markers.push({point_m:live.grip,label:'Grip'});
  if(valid)for(const [label,point_m] of Object.entries(dock.pickups))markers.push({point_m,label});
  if(error_mm!==null)markers.push({point_m:live.grip.map((v,i)=>(v+dock.pickups[target][i])/2),label:`${error_mm.toFixed(1)} mm`});
  return {geometry,markers,error_mm,valid};
}
