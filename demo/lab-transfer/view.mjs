// World panel and observed-point crosses. Marker sizes are visual aids.
import {PanelAnchor} from './interaction.mjs';
import {pose} from './point.mjs';
const DIVOTS=['front-left','front-right','back-right','back-left'],SHORT=['FL','FR','BR','BL'];
// Capture marks describe the active local selection, not receipt or accuracy status.
export function pointFeedback(captured,next,notice,highlight=false){
  const done=new Set(captured.map(r=>r.feature));
  const divots=captured.filter(r=>DIVOTS.includes(r.feature)&&r.point_m);
  const planes=captured.filter(r=>r.feature.startsWith('plane-')&&r.point_m).slice(-100);
  const lastPlane=planes.at(-1)?.id;
  const markers=[...divots,...planes].map(r=>({id:r.id,point_m:r.point_m,label:DIVOTS.includes(r.feature)?`${SHORT[DIVOTS.indexOf(r.feature)]} ✓`:r.id===lastPlane?`P${r.feature.slice(6)} ✓`:null}));
  return {notice,highlight,progressRow:DIVOTS.map((f,i)=>`${SHORT[i]} ${done.has(f)?'✓':f===next?'→':'○'}`).join('     '),markers};
}
export function paintPanel(ctx,message,ui={}){
  ctx.fillStyle='#13202e';ctx.fillRect(0,0,1024,384);
  if(ui.feedback){
    const f=ui.feedback;
    ctx.fillStyle=f.highlight?'#245e49':'#1b3444';ctx.fillRect(0,0,1024,112);
    ctx.fillStyle='#c8f3de';ctx.font='29px sans-serif';ctx.fillText(f.notice,24,34,974);
    ctx.fillStyle='#ffffff';ctx.font='bold 49px sans-serif';ctx.fillText(f.title,24,94,974);
    ctx.fillStyle='#ffe2a0';ctx.font='bold 34px sans-serif';ctx.fillText(f.progressRow,24,155,974);
    ctx.fillStyle='#f2f7ff';ctx.font='29px sans-serif';ctx.fillText(f.instruction,24,204,974);
    ctx.fillStyle='#cbd9e5';ctx.font='24px sans-serif';ctx.fillText(f.detail,24,245,974);ctx.fillText(f.controls,24,280,974);
  }else{
    ctx.fillStyle='#f2f7ff';ctx.font='31px sans-serif';message.split('\n').slice(0,6).forEach((s,i)=>ctx.fillText(s,24,40+i*43,974));
  }
  if(ui.staleText){ctx.fillStyle='#999';ctx.font='24px sans-serif';ctx.fillText(ui.staleText,24,280,974);}
  ctx.font='31px sans-serif';
  const controls=ui.controls??['redo','plane','done'],width=1024/controls.length;
  for(const [i,name] of controls.entries()){ctx.fillStyle=ui.control===name?(ui.armed?'#256f45':'#57683a'):'#294257';ctx.fillRect(i*width+8,300,width-16,76);ctx.fillStyle='#fff';ctx.fillText((ui.buttonLabels??['Redo last','Plane','Done / Stop'])[i],i*width+18,348,width-32);}
}
export function warningLines(warnings){
  const lines=[];
  for(const warning of warnings??[]){for(const paragraph of String(warning).split('\n')){let rest=paragraph;while(rest.length>72){let end=rest.lastIndexOf(' ',72);if(end<24)end=72;lines.push(rest.slice(0,end));rest=rest.slice(end).trimStart();}lines.push(rest);}}
  return lines.length>12?[...lines.slice(0,11),'More warnings and full paths on desktop.']:lines;
}
export function paintWarnings(ctx,lines,height){
  ctx.fillStyle='#492d22';ctx.fillRect(0,0,1024,height);ctx.fillStyle='#ffe1ad';ctx.font='26px sans-serif';
  lines.forEach((s,i)=>ctx.fillText(s,24,34+i*32,976));
}
function multiply(a,b) {const c=new Float32Array(16);for(let j=0;j<4;j++)for(let i=0;i<4;i++)for(let k=0;k<4;k++)c[4*j+i]+=a[4*k+i]*b[4*j+k];return c;}
export function renderer(gl) {
  const panel=document.createElement('canvas');panel.width=1024;panel.height=384;const ctx=panel.getContext('2d');let previous='';const anchor=new PanelAnchor();
  function program(vs,fs) {const p=gl.createProgram();for(const [type,src] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]) {const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));gl.attachShader(p,s);}gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return p;}
  const p=program('attribute vec3 point;attribute vec2 uv;uniform mat4 pv;varying vec2 tex;void main(){gl_Position=pv*vec4(point,1.);tex=uv;}', 'precision mediump float;varying vec2 tex;uniform sampler2D picture;void main(){gl_FragColor=texture2D(picture,tex);}');
  const lines=program('attribute vec3 point;uniform mat4 pv;void main(){gl_Position=pv*vec4(point,1.);}', 'precision mediump float;uniform vec4 ink;void main(){gl_FragColor=ink;}');
  const buf=gl.createBuffer();
  function texture(){const tex=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tex);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);return tex;}
  const tex=texture(),labels=[],warningCanvas=document.createElement('canvas');warningCanvas.width=1024;
  const warningContext=warningCanvas.getContext('2d'),warningTexture=texture();let previousWarnings='';
  function labelTexture(text,index){
    if(!labels[index]){const canvas=document.createElement('canvas');canvas.width=256;canvas.height=80;labels[index]={canvas,ctx:canvas.getContext('2d'),tex:texture(),text:null};}
    const l=labels[index];if(l.text!==text){l.ctx.fillStyle='#17352f';l.ctx.fillRect(0,0,256,80);l.ctx.fillStyle='#e6fff0';l.ctx.font='bold 44px sans-serif';l.ctx.fillText(text,12,57,232);gl.bindTexture(gl.TEXTURE_2D,l.tex);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,l.canvas);l.text=text;}return l.tex;
  }
  function texturedQuad(matrix,texture,quad){
    gl.useProgram(p);gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(quad),gl.DYNAMIC_DRAW);const loc=gl.getAttribLocation(p,'point'),uv=gl.getAttribLocation(p,'uv');gl.enableVertexAttribArray(loc);gl.enableVertexAttribArray(uv);gl.vertexAttribPointer(loc,3,gl.FLOAT,false,20,0);gl.vertexAttribPointer(uv,2,gl.FLOAT,false,20,12);gl.uniformMatrix4fv(gl.getUniformLocation(p,'pv'),false,matrix);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,texture);gl.uniform1i(gl.getUniformLocation(p,'picture'),0);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);gl.disableVertexAttribArray(loc);gl.disableVertexAttribArray(uv);
  }
  const draw=(frame,ref,message,points=[],ui={})=>{
    const layer=frame.session.renderState.baseLayer;gl.bindFramebuffer(gl.FRAMEBUFFER,layer.framebuffer);gl.enable(gl.DEPTH_TEST);gl.depthMask(true);gl.depthFunc(gl.LEQUAL);gl.clearDepth(1);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    const viewer=frame.getViewerPose(ref);if(!viewer)return;
    const head=pose(viewer);if(!head)return;const model=anchor.update(head,performance.now());if(!model)return;
    const key=JSON.stringify([message,ui.control,ui.armed,ui.feedback,ui.buttonLabels,ui.controls,ui.staleText,ui.warnings]);
    if(key!==previous) {paintPanel(ctx,message,ui);
      gl.bindTexture(gl.TEXTURE_2D,tex);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,panel);previous=key;}
    const warning=warningLines(ui.warnings),warningKey=JSON.stringify(warning),warningHeight=warning.length*32+18;
    if(warning.length&&warningKey!==previousWarnings){warningCanvas.height=warningHeight;paintWarnings(warningContext,warning,warningHeight);gl.bindTexture(gl.TEXTURE_2D,warningTexture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,warningCanvas);}
    previousWarnings=warningKey;
    const labelled=(ui.markers??ui.feedback?.markers??[]).filter(m=>m.label).map((m,i)=>({...m,tex:labelTexture(m.label,i)}));
    const quad=[-.55,-.25,0,0,1,.55,-.25,0,1,1,-.55,.25,0,0,0,.55,.25,0,1,0];
    for(const view of viewer.views) {
      const vp=layer.getViewport(view);gl.viewport(vp.x,vp.y,vp.width,vp.height);
      const pv=multiply(view.projectionMatrix,view.transform.inverse.matrix);
      const verts=[];for(const a of points)for(let k=0;k<3;k++){const l=[...a],r=[...a];l[k]-=.005;r[k]+=.005;verts.push(...l,...r);}
      if(ui.tip){const m=viewer.transform.matrix;for(let i=0;i<Math.floor(32*(ui.progress??0));i++)for(const a of [i/32*Math.PI*2,(i+1)/32*Math.PI*2]){for(let k=0;k<3;k++)verts.push(ui.tip[k]+.016*(Math.cos(a)*m[k]+Math.sin(a)*m[4+k]));}}
      gl.useProgram(lines);gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(verts),gl.DYNAMIC_DRAW);let loc=gl.getAttribLocation(lines,'point');gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,3,gl.FLOAT,false,0,0);gl.uniformMatrix4fv(gl.getUniformLocation(lines,'pv'),false,pv);gl.uniform4fv(gl.getUniformLocation(lines,'ink'),[1,.68,.13,1]);gl.drawArrays(gl.LINES,0,verts.length/3);gl.disableVertexAttribArray(loc);
      // Optional world-space overlays used by the arm viewer; old point UI is unchanged.
      for(const group of ui.geometry??[]){
        gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(group.vertices),gl.DYNAMIC_DRAW);gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,3,gl.FLOAT,false,0,0);gl.uniform4fv(gl.getUniformLocation(lines,'ink'),group.color);gl.drawArrays(group.triangles?gl.TRIANGLES:gl.LINES,0,group.vertices.length/3);gl.disableVertexAttribArray(loc);
      }
      for(const marker of labelled){const m=Array.from(viewer.transform.matrix);m[12]=marker.point_m[0];m[13]=marker.point_m[1]+.026;m[14]=marker.point_m[2];texturedQuad(multiply(pv,m),marker.tex,[-.035,-.011,0,0,1,.035,-.011,0,1,1,-.035,.011,0,0,0,.035,.011,0,1,0]);}
      texturedQuad(multiply(pv,model),tex,quad);
      // Separate world-space notice above the panel: no text/control overpainting.
      if(warning.length){const bottom=.275,top=bottom+warningHeight/384*.5;texturedQuad(multiply(pv,model),warningTexture,[-.55,bottom,0,0,1,.55,bottom,0,1,1,-.55,top,0,0,0,.55,top,0,1,0]);}
    }
  };
  draw.aim=(head,now,controls)=>anchor.aim(head,now,controls);draw.clearAim=()=>anchor.clearAim();draw.reset=()=>anchor.reset();
  draw.pointer=(head,ray,now,controls)=>{anchor.update(head,now);return anchor.hit(ray,controls);};
  draw.surface=(head,ray,now)=>{anchor.update(head,now);return anchor.surface(ray);};
  return draw;
}
