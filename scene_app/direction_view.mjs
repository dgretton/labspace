// Read-only native-coordinate direction inspection; no position or registration.
export function directionRows(view){
 return view?[...((view.directions??[]).map(row=>({row,context:view.context,recording:'Source'}))),...((view.overlay?.directions??[]).map(row=>({row,context:view.overlay.context,recording:'Target'})))]:[];
}
export function directionDiagram(row){
 const q=row?.model_direction;
 if(!row)return null;
 const ring=[];
 if(q?.state==='observable'){
  const [[a,b],[,c]]=q.covariance_rad2,angle=.5*Math.atan2(2*b,a-c),gap=Math.hypot(a-c,2*b),s1=Math.sqrt(Math.max(0,(a+c+gap)/2)),s2=Math.sqrt(Math.max(0,(a+c-gap)/2));
  // A local tangent contour reaching the antipode has no single-chart drawing.
  // Keep the exact covariance in details instead of clipping it to a tight ring.
  if(s1<Math.PI)for(let i=0;i<=64;i++){
   const t=i/64*2*Math.PI,u=s1*Math.cos(t),v=s2*Math.sin(t),xy=[Math.cos(angle)*u-Math.sin(angle)*v,Math.sin(angle)*u+Math.cos(angle)*v],delta=q.tangent_basis.map(r=>r[0]*xy[0]+r[1]*xy[1]),length=Math.hypot(...delta);
   ring.push(q.mean.map((x,j)=>Math.cos(length)*x+(length?Math.sin(length)/length:1)*delta[j]));
  }
 }
 return {original:[...row.direction],mean:q?.state==='observable'?[...q.mean]:null,ring,state:q?.state??'unavailable'};
}
export function drawDirection(canvas,item){
 const ctx=canvas.getContext('2d');if(!ctx)return;
 canvas.width=900;canvas.height=245;ctx.fillStyle='#111820';ctx.fillRect(0,0,900,245);ctx.font='14px sans-serif';
 if(!item){ctx.fillStyle='#b7c4cf';ctx.fillText('No current authorized direction selected',20,35);return;}
 const d=directionDiagram(item.row),axes=['X','Y','Z'];
 for(const [i,[h,v]] of [[0,[0,1]],[1,[0,2]],[2,[2,1]]]){
  const x=150+300*i,y=115,r=76,point=p=>[x+r*p[h],y-r*p[v]];
  ctx.strokeStyle='#52626f';ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.moveTo(x-r,y);ctx.lineTo(x+r,y);ctx.moveTo(x,y-r);ctx.lineTo(x,y+r);ctx.stroke();
  ctx.fillStyle='#b7c4cf';ctx.fillText('+'+axes[h],x+r+5,y);ctx.fillText('+'+axes[v],x+5,y-r-8);
  for(const [p,color] of [[d.original,'#33ccff'],[d.mean,'#ffb340']])if(p){const end=point(p);ctx.strokeStyle=color;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(...end);ctx.stroke();ctx.fillStyle=color;ctx.beginPath();ctx.arc(...end,3,0,Math.PI*2);ctx.fill();}
  if(d.ring.length){ctx.strokeStyle='#ad85df';ctx.beginPath();d.ring.forEach((p,j)=>ctx[j?'lineTo':'moveTo'](...point(p)));ctx.stroke();}
 }
 ctx.fillStyle='#b7c4cf';ctx.fillText('Native reference axes · unit sphere projections · cyan original / gold joint estimate',15,218);
 ctx.fillText(d.mean?(d.ring.length?'Purple: local 1-standard-deviation angular contour; not calibrated confidence':'Angular contour exceeds one chart; see exact covariance below'):'Joint direction '+d.state+'; original remains visible',15,239);
}
