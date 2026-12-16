// Presentation only: no values from this module enter observations or proposals.
export const point=(T,p)=>T.slice(0,3).map(r=>r[3]+r.slice(0,3).reduce((s,v,i)=>s+v*p[i],0));
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],norm=a=>Math.hypot(...a);
export const finite3=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite);
export function rigid(T){
 if(!Array.isArray(T)||T.length!==4||!T.every(r=>Array.isArray(r)&&r.length===4&&r.every(Number.isFinite)))return false;
 const R=T.slice(0,3).map(r=>r.slice(0,3));
 return T[3].every((v,i)=>Math.abs(v-+(i===3))<1e-6)&&R.every((r,i)=>R.every((s,j)=>Math.abs(dot(r,s)-+(i===j))<1e-5))&&dot(R[0],cross(R[1],R[2]))>0;
}
function quat(T){
 const d=[1+T[0][0]+T[1][1]+T[2][2],1+T[0][0]-T[1][1]-T[2][2],1-T[0][0]+T[1][1]-T[2][2],1-T[0][0]-T[1][1]+T[2][2]],k=d.indexOf(Math.max(...d)),s=2*Math.sqrt(Math.max(0,d[k]));
 return k===0?[s/4,(T[2][1]-T[1][2])/s,(T[0][2]-T[2][0])/s,(T[1][0]-T[0][1])/s]:k===1?[(T[2][1]-T[1][2])/s,s/4,(T[0][1]+T[1][0])/s,(T[0][2]+T[2][0])/s]:k===2?[(T[0][2]-T[2][0])/s,(T[0][1]+T[1][0])/s,s/4,(T[1][2]+T[2][1])/s]:[(T[1][0]-T[0][1])/s,(T[0][2]+T[2][0])/s,(T[1][2]+T[2][1])/s,s/4];
}
function matrix(q,t){const [w,x,y,z]=q;return [[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),t[0]],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),t[1]],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),t[2]],[0,0,0,1]];}
export class Drift {
 clear(){this.target=null;this.key=null;}
 update(T,key,now){
  if(!rigid(T)){this.clear();return null;}
  if(this.key!==key||!this.target){this.key=key;this.target=T.map(r=>[...r]);this.from=this.target;this.start=now;this.duration=0;}
  else if(JSON.stringify(this.target)!==JSON.stringify(T)){
   this.from=this.at(now);const angle=2*Math.acos(Math.min(1,Math.abs(dot(quat(this.from),quat(T))))),distance=norm(T.slice(0,3).map((r,i)=>r[3]-this.from[i][3]));
   this.duration=1000+3000*Math.min(1,distance/.25+angle/(Math.PI/4));this.start=now;this.target=T.map(r=>[...r]);
  }
  return this.at(now);
 }
 at(now){
  if(!this.target)return null;const u=this.duration?Math.min(1,Math.max(0,(now-this.start)/this.duration)):1,a=quat(this.from);let b=quat(this.target),d=dot(a,b);if(d<0){b=b.map(v=>-v);d=-d;}
  const theta=Math.acos(Math.min(1,d)),q=d>.9995?a.map((v,i)=>v*(1-u)+b[i]*u):a.map((v,i)=>(v*Math.sin((1-u)*theta)+b[i]*Math.sin(u*theta))/Math.sin(theta)),n=norm(q);
  return matrix(q.map(v=>v/n),this.from.slice(0,3).map((r,i)=>r[3]*(1-u)+this.target[i][3]*u));
 }
}
// Bounded half-space intersection. Closed, full-dimensional convex polyhedra only.
let cachedReach=null,cachedPoly=null;
export function polyhedron(reach){
 const key=JSON.stringify(reach);if(key===cachedReach)return cachedPoly;cachedReach=key;cachedPoly=buildPolyhedron(reach);return cachedPoly;
}
function buildPolyhedron(reach){
 const A=reach?.A,b=reach?.b;if(!Array.isArray(A)||A.length<4||A.length>32||!A.every(finite3)||!Array.isArray(b)||b.length!==A.length||!b.every(Number.isFinite)||A.some(a=>norm(a)<1e-12))return null;
 const planes=A.map((a,i)=>{const n=norm(a);return {a:a.map(v=>v/n),b:b[i]/n};}),vertices=[];
 for(let i=0;i<A.length;i++)for(let j=i+1;j<A.length;j++)for(let k=j+1;k<A.length;k++){
  const [p,q,r]=[planes[i],planes[j],planes[k]],d=dot(p.a,cross(q.a,r.a));if(Math.abs(d)<1e-9)continue;
  const c=[cross(q.a,r.a),cross(r.a,p.a),cross(p.a,q.a)],x=[0,1,2].map(h=>(p.b*c[0][h]+q.b*c[1][h]+r.b*c[2][h])/d);
  if(planes.every(p=>dot(p.a,x)<=p.b+1e-7)&&!vertices.some(y=>norm(x.map((v,h)=>v-y[h]))<1e-6))vertices.push(x);
 }
 if(vertices.length<4)return null;
 const faces=planes.map(p=>vertices.map((x,i)=>Math.abs(dot(p.a,x)-p.b)<1e-6?i:-1).filter(i=>i>=0)).filter(f=>f.length>=3),edges=[];
 for(let i=0;i<vertices.length;i++)for(let j=i+1;j<vertices.length;j++){
  const shared=planes.filter(p=>Math.abs(dot(p.a,vertices[i])-p.b)<1e-6&&Math.abs(dot(p.a,vertices[j])-p.b)<1e-6);
  if(shared.some(p=>shared.some(q=>norm(cross(p.a,q.a))>1e-6)))edges.push([i,j]);
 }
 // Each boundary edge must have two distinct face normals. Euler closure also
 // rejects common open/unbounded intersections; no claim about a measured reach.
 const uniqueFaces=[...new Set(faces.map(f=>f.join(',')))];
 if(vertices.length-edges.length+uniqueFaces.length!==2||vertices.some((_,i)=>edges.filter(e=>e.includes(i)).length<3))return null;
 return {vertices,edges};
}
export function uncertaintyAt(C,q){
 if(!Array.isArray(C)||C.length!==6||!C.every(r=>Array.isArray(r)&&r.length===6&&r.every(Number.isFinite))||!finite3(q))return null;
 if(C.some((r,i)=>r.some((v,j)=>Math.abs(v-C[j][i])>1e-8)))return null;
 const [x,y,z]=q,J=[[0,z,-y,1,0,0],[-z,0,x,0,1,0],[y,-x,0,0,0,1]];
 const v=J.map(a=>a.reduce((s,ai,i)=>s+ai*dot(C[i],a),0));return v.some(x=>x< -1e-9)?null:Math.sqrt(v.reduce((s,x)=>s+Math.max(0,x),0)/3);
}
const line=(a,b)=>[...a,...b];
export function crosses(points,color,size=.005){return {color,vertices:points.flatMap(p=>[0,1,2].flatMap(k=>line(p.map((v,i)=>v-(i===k?size:0)),p.map((v,i)=>v+(i===k?size:0)))))};}
export function armGeometry(T,reach,ghost,why='',current=null){
 const geometry=[],markers=[],P=p=>point(T,p),square=[[-.25,-.25,-.05],[.25,-.25,-.05],[.25,.25,-.05],[-.25,.25,-.05]];
 geometry.push({color:[1,.85,0,1],vertices:square.flatMap((p,i)=>line(P(p),P(square[(i+1)%4])))}); // Dana: bold yellow 2D base square, 0.5 m, 5 cm below the solved origin
 for(let k=0;k<3;k++){
  const end=[0,0,0];end[k]=.35;const wings=[-1,1].map(sign=>end.map((v,i)=>v-(i===k?.035:0)+(i===(k+1)%3?sign*.02:0)));
  geometry.push({color:[[1,.3,.3,1],[.3,1,.4,1],[.3,.6,1,1]][k],vertices:[...line(P([0,0,0]),P(end)),...wings.flatMap(w=>line(P(end),P(w)))]});markers.push({point_m:P(end),label:['arm X','arm Y','arm Z'][k]});
 }
 const poly=polyhedron(reach); // still computed for the panel's reach-vertex uncertainty; not drawn (Dana: no reach prism)
 const points=Object.values(ghost??{});if(points.length===25&&points.every(finite3)){geometry.push(crosses(points,[.4,.45,.55,1],.008));markers.push({point_m:points[0],label:`Proposal: ${why}`});}
 const now=Object.values(current??{});if(now.length===25&&now.every(finite3)){geometry.push(crosses(now,[1,.3,.9,1],.012));markers.push({point_m:now[0],label:'Expected now (last move)'});}
 return {geometry,markers,poly};
}
export function priorMarker(wire,T){
 const p=wire?.points_local_m?.box_FBR;if(!finite3(p)||!rigid(T))return {geometry:[],markers:[]};
 const q=point(T,[p[0],p[1],p[2]+.4]);return {geometry:[crosses([q],[.4,.5,.5,1],.035)],markers:[{point_m:q,label:'arm base guess (display only)'}]};
}
export function boundEstimate(e,session,reference){return e?.session===session&&e.reference?.id===reference.id&&e.reference?.generation===reference.generation&&e.reference?.type===reference.type&&e.nullity===0&&['INITIALIZED','ITERATING','STATIONARY','STOPPED','FAILED'].includes(e.status)&&rigid(e.T_target_source);}
export function estimateLabel(e){return `${e.status}${e.status==='STATIONARY'?'':' · provisional; optimization error unknown'}${e.constraint?` · ${e.constraint}`:''}`;}
export function displayPoint(q,original,display){
 if(!finite3(q)||!rigid(original)||!rigid(display))return null;
 const p=original.slice(0,3).map(r=>r[3]),local=[0,1,2].map(i=>original.slice(0,3).reduce((v,r,k)=>v+r[i]*(q[k]-p[k]),0));
 return point(display,local);
}
export function dockGeometry(d,T){
 const empty={geometry:[],markers:[]};
 if(d?.format!=='labspace-declared-dock-display-v2'||!rigid(T)||!rigid(d.T_vantage_dock_bottom)||d.accepted_for_motion!==false)return empty;
 for(const [key,n] of [['outline_vantage_m',4],['coupling_cue_vantage_m',4],['wings_arrow_vantage_m',2],['slope_arrow_vantage_m',2]])if(!Array.isArray(d[key])||d[key].length!==n||!d[key].every(finite3))return empty;
 const pickups=Object.entries(d.pickup_points_vantage_m??{});if(pickups.length!==2||!pickups.every(([,p])=>finite3(p)))return empty;
 const P=p=>point(T,p),closed=rows=>rows.flatMap((p,i)=>line(P(p),P(rows[(i+1)%rows.length])));
 // Declared pickup/dropoff sequence (display only): named points and the ball path through them.
 const tp=d.transfer_points_vantage_m??{},seq=d.transfer_sequence,names=['pickup','waypoint','dropoff','plate_lift','approach_far','approach_near'];
 const validSteps=Array.isArray(seq?.steps)&&seq.steps.length>0&&seq.steps.length<=64&&seq.steps.every((s,i)=>s?.n===i+1&&['move','grip','release','dwell','excursion'].includes(s.action)&&(s.action!=='move'||names.includes(s.to))&&(s.action!=='dwell'||(Number.isFinite(seq.dwell_s?.[s.seconds_key])&&seq.dwell_s[s.seconds_key]>0)));
 const hasTransfer=seq?.accepted_for_motion===false&&names.every(k=>finite3(tp[k]))&&validSteps;
 const vertices=[],transferMarkers=[];let previous=null;
 if(hasTransfer)for(const step of seq.steps){
  if(step.action==='excursion'){
   if(previous)transferMarkers.push({point_m:P(previous),label:'Excursion TBD — no path declared'});
   previous=null; // Never invent a straight segment through the undefined excursion.
  }else if(step.action==='move'){
   const next=tp[step.to];if(previous)vertices.push(...line(P(previous),P(next)));previous=next;
  }else if(step.action==='dwell'&&previous)transferMarkers.push({point_m:P(previous),label:`Declared dwell ${seq.dwell_s[step.seconds_key]} s; settling unverified`});
 }
 const transferGeometry=hasTransfer?[{color:[.3,.75,1,1],vertices},crosses(['waypoint','approach_far','approach_near'].map(k=>P(tp[k])),[.3,.75,1,1],.006)]:[];
 if(hasTransfer)transferMarkers.push({point_m:P(tp.waypoint),label:'waypoint (declared); final release here'}, {point_m:P(tp.approach_far),label:'approach far (declared)'}, {point_m:P(tp.dropoff),label:'dropoff (hold ball; no release)'});
 const arrow=([a,b])=>{const v=b.map((x,i)=>x-a[i]),n=norm(v);return n<1e-8?[]:[...line(P(a),P(b)),...[-1,1].flatMap(s=>line(P(b),P(b.map((x,i)=>x-v[i]*.012/n+(i===0?s*.008:0)))))];};
 return {geometry:[{color:[1,.75,.2,1],vertices:closed(d.outline_vantage_m)},{color:[.25,.9,.9,1],vertices:closed(d.coupling_cue_vantage_m)},{color:[1,.5,.1,1],vertices:arrow(d.wings_arrow_vantage_m)},{color:[.25,1,.65,1],vertices:arrow(d.slope_arrow_vantage_m)},crosses(pickups.map(([,p])=>P(p)),[1,.4,.9,1],.007),...transferGeometry],markers:[
  {point_m:P(d.T_vantage_dock_bottom.slice(0,3).map(r=>r[3])),label:d.label},
  {point_m:P(d.wings_arrow_vantage_m[1]),label:'wings / door →; seating UNVERIFIED'},
  {point_m:P(d.slope_arrow_vantage_m[1]),label:'coupling slope cue ↑ toward door (nominal)'},
  ...pickups.map(([name,p])=>({point_m:P(p),label:`${name} pickup (declared)`})),...transferMarkers]};
}

// Original source coordinates remain separate from their conditional display.
export function referencePoints(window,estimate,session,reference){
 const same=(a,b)=>a&&b&&a.id===b.id&&a.type===b.type&&a.generation===b.generation;
 if(window.points_m?.length!==25||!window.points_m.every(finite3))return null;
 if(!window.reference||(window.session===session&&same(window.reference,reference)))return {points:window.points_m,projected:false};
 if(!estimate||estimate.session!==session||!same(estimate.reference,reference)||estimate.nullity!==0||!Array.isArray(estimate.references)||estimate.references.length>16)return null;
 const matches=estimate.references.filter(r=>r.session===window.session&&same(r.reference,window.reference));
 if(matches.length!==1||matches[0].relative_nullity!==0||!rigid(matches[0].T_target_reference))return null;
 return {points:window.points_m.map(p=>point(matches[0].T_target_reference,p)),projected:true};
}
