// Joint point marginal in its ORIGINAL recording, without comparison transforms.
export function pointDiagram(row){
 if(!row)return null;
 const q=row.model_point,mean=q?.state==='observable'?[...q.mean]:null;
 const planes=[[0,1],[0,2],[2,1]].map(([h,v])=>{
  const ring=[];
  if(mean){
   const c=q.covariance_m2,m=Math.max(Math.abs(c[h][h]),Math.abs(c[v][v]),Math.abs(c[h][v]),Math.abs(c[v][h]),Number.MIN_VALUE),a=c[h][h]/m,b=(c[h][v]/m+c[v][h]/m)/2,d=c[v][v]/m,gap=Math.hypot(a-d,2*b),angle=.5*Math.atan2(2*b,a-d),s1=Math.sqrt(Math.max(0,(a+d+gap)/2))*Math.sqrt(m),s2=Math.sqrt(Math.max(0,(a+d-gap)/2))*Math.sqrt(m);
   for(let i=0;i<=64;i++){const t=i/64*2*Math.PI,u=s1*Math.cos(t),w=s2*Math.sin(t);ring.push([Math.cos(angle)*u-Math.sin(angle)*w,Math.sin(angle)*u+Math.cos(angle)*w]);}
  }
  return {axes:[h,v],ring};
 });
 return {original:[...row.point],mean,planes,state:q?.state??'unavailable'};
}
export function drawPoint(canvas,item){
 const ctx=canvas.getContext('2d');if(!ctx)return;
 canvas.width=900;canvas.height=270;ctx.fillStyle='#111820';ctx.fillRect(0,0,900,270);ctx.font='14px sans-serif';
 if(!item?.row?.model_point){ctx.fillStyle='#b7c4cf';ctx.fillText('Select a point with a current joint query to inspect',15,35);return;}
 const d=pointDiagram(item.row),anchor=d.mean??d.original;
 // One common scale for all three planes; preserve the whole covariance contour.
 const extent=Math.max(1e-6,...d.original.map((x,i)=>Math.abs(x-anchor[i])),...d.planes.flatMap(p=>p.ring.flat().map(Math.abs))),scale=76/extent,axes=['X','Y','Z'];
 if(!Number.isFinite(extent)){ctx.fillStyle='#b7c4cf';ctx.fillText('Point diagram unavailable at this numerical scale; exact values remain below',15,35);return;}
 for(const [i,p] of d.planes.entries()){
  const [h,v]=p.axes,x=150+300*i,y=110,pos=a=>[x+(a[h]-anchor[h])*scale,y-(a[v]-anchor[v])*scale];
  ctx.strokeStyle='#52626f';ctx.beginPath();ctx.moveTo(x-85,y);ctx.lineTo(x+85,y);ctx.moveTo(x,y-85);ctx.lineTo(x,y+85);ctx.stroke();ctx.fillStyle='#b7c4cf';ctx.fillText('+'+axes[h],x+86,y);ctx.fillText('+'+axes[v],x+5,y-87);
  if(p.ring.length){ctx.strokeStyle='#ad85df';ctx.beginPath();p.ring.forEach((a,j)=>ctx[j?'lineTo':'moveTo'](x+a[0]*scale,y-a[1]*scale));ctx.stroke();}
  for(const [a,color] of [[d.original,'#33ccff'],[d.mean,'#ffb340']])if(a){ctx.fillStyle=color;ctx.beginPath();ctx.arc(...pos(a),3,0,Math.PI*2);ctx.fill();}
 }
 ctx.fillStyle='#b7c4cf';ctx.fillText('Original native axes · cyan original / gold joint point · half-span '+extent.toPrecision(4)+' m',15,218);
 ctx.fillText('Centre ['+anchor.map(x=>x.toPrecision(5)).join(', ')+'] m in '+item.context.frame,15,240);
 ctx.fillText(d.mean?'Purple: projected local 1σ covariance ellipse; not residual noise or calibrated confidence':'Joint point '+d.state+'; original remains visible',15,262);
}
