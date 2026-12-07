// Display-only: cache only one source in one reference, never feed capture data.
import {pose,transformPoint} from './point.mjs';
// Rounded guide supplied in the December 7 patch. No calibration file/provenance
// was supplied with it; show its status and never use it to create a measurement.
export const REPORTED_GUIDE_M = Object.freeze([-.02422,-.18803,-.02494]);
function segments(p,tip){
  const vertices=[];
  for(const offset of [[.04,0,0],[0,.04,0],[0,0,.04],...(tip?[tip]:[])])vertices.push(...p.position_m,...transformPoint(p,offset));
  return vertices;
}
export class ControllerView {
  constructor(){this.reset();}
  reset(){this.last=new Map();this.reference=null;}
  update(frame,ref,tip=null){
    if(ref!==this.reference){this.reset();this.reference=ref;}
    const geometry=[],warnings=[];
    for(const side of ['left','right']){
      const sources=[...frame.session.inputSources].filter(s=>s.handedness===side&&!s.hand&&s.gripSpace);
      if(sources.length!==1){this.last.delete(side);if(sources.length>1)warnings.push(`AMBIGUOUS: ${side} controllers`);continue;}
      const source=sources[0],previous=this.last.get(side);
      if(previous?.source!==source)this.last.delete(side);
      const current=pose(frame.getPose(source.gripSpace,ref));
      if(current)this.last.set(side,{source,pose:current});
      const shown=current??this.last.get(side)?.pose;
      const guide=side==='left'?(tip??REPORTED_GUIDE_M):null;
      if(shown)geometry.push({vertices:segments(shown,guide),color:current?[.2,1,.35,1]:[1,.15,.15,1]});
      if(!current)warnings.push(`TRACKING LOST: ${side} controller${shown?' (red = last pose)':''}`);
      else if(side==='left'&&!tip)warnings.push('Reported tip guide only; capture calibration missing');
    }
    return {geometry,warnings};
  }
}
