// Right-only open/close edge, independent of gaze and hand position. The caller
// enables this only while waiting to start a measurement, with a usable left pose.
export class MeasurementAccept {
 constructor(){this.reset();}
 reset(){this.id=null;this.openAt=null;this.closeAt=null;this.armed=false;this.lastAt=null;}
 update(now,right,id,enabled){
  if(!enabled||!right||id==null||!Number.isFinite(now)){this.reset();return false;}
  if(this.id!==id||this.lastAt!==null&&(now-this.lastAt>250||now<=this.lastAt)){this.reset();this.id=id;}
  this.lastAt=now;
  const distance=Math.hypot(...right.thumb.map((x,i)=>x-right.index[i]));
  if(distance>=.04){this.closeAt=null;this.openAt??=now;if(now-this.openAt>=200)this.armed=true;}
  else if(distance<=.025){this.openAt=null;if(this.armed){this.closeAt??=now;if(now-this.closeAt>=100){this.reset();return true;}}}
  else this.closeAt=null;
  return false;
 }
}
