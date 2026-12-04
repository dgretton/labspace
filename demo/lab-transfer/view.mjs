// World panel and observed-point crosses. Marker sizes are visual aids.
import {PanelAnchor} from './interaction.mjs';
import {pose} from './point.mjs';
function multiply(a,b) {const c=new Float32Array(16);for(let j=0;j<4;j++)for(let i=0;i<4;i++)for(let k=0;k<4;k++)c[4*j+i]+=a[4*k+i]*b[4*j+k];return c;}
export function renderer(gl) {
  const panel=document.createElement('canvas');panel.width=1024;panel.height=384;const ctx=panel.getContext('2d');let previous='';const anchor=new PanelAnchor();
  function program(vs,fs) {const p=gl.createProgram();for(const [type,src] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]) {const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));gl.attachShader(p,s);}gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return p;}
  const p=program('attribute vec3 point;attribute vec2 uv;uniform mat4 pv;varying vec2 tex;void main(){gl_Position=pv*vec4(point,1.);tex=uv;}', 'precision mediump float;varying vec2 tex;uniform sampler2D picture;void main(){gl_FragColor=texture2D(picture,tex);}');
  const lines=program('attribute vec3 point;uniform mat4 pv;void main(){gl_Position=pv*vec4(point,1.);}', 'precision mediump float;void main(){gl_FragColor=vec4(1.,.68,.13,1.);}');
  const buf=gl.createBuffer(),tex=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tex);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
  const draw=(frame,ref,message,points=[],ui={})=>{
    const layer=frame.session.renderState.baseLayer;gl.bindFramebuffer(gl.FRAMEBUFFER,layer.framebuffer);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    const viewer=frame.getViewerPose(ref);if(!viewer)return;
    const head=pose(viewer);if(!head)return;const model=anchor.update(head,performance.now());if(!model)return;
    const key=message+ui.control+ui.armed;
    if(key!==previous) {ctx.fillStyle='#13202e';ctx.fillRect(0,0,1024,384);ctx.fillStyle='#f2f7ff';ctx.font='31px sans-serif';message.split('\n').slice(0,6).forEach((s,i)=>ctx.fillText(s,24,40+i*43,974));
      for(const [i,name] of ['redo','plane','done'].entries()){ctx.fillStyle=ui.control===name?(ui.armed?'#256f45':'#57683a'):'#294257';ctx.fillRect(i*341+8,300,325,76);ctx.fillStyle='#fff';ctx.fillText(['Redo last','Plane','Done / Stop'][i],i*341+24,348,300);}
      gl.bindTexture(gl.TEXTURE_2D,tex);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,panel);previous=key;}
    const quad=[-.55,-.25,0,0,1,.55,-.25,0,1,1,-.55,.25,0,0,0,.55,.25,0,1,0];
    gl.disable(gl.DEPTH_TEST);
    for(const view of viewer.views) {
      const vp=layer.getViewport(view);gl.viewport(vp.x,vp.y,vp.width,vp.height);
      const pv=multiply(view.projectionMatrix,view.transform.inverse.matrix);
      const verts=[];for(const a of points)for(let k=0;k<3;k++){const l=[...a],r=[...a];l[k]-=.005;r[k]+=.005;verts.push(...l,...r);}
      if(ui.tip){const m=viewer.transform.matrix;for(let i=0;i<Math.floor(32*(ui.progress??0));i++)for(const a of [i/32*Math.PI*2,(i+1)/32*Math.PI*2]){for(let k=0;k<3;k++)verts.push(ui.tip[k]+.016*(Math.cos(a)*m[k]+Math.sin(a)*m[4+k]));}}
      gl.useProgram(lines);gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(verts),gl.DYNAMIC_DRAW);let loc=gl.getAttribLocation(lines,'point');gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,3,gl.FLOAT,false,0,0);gl.uniformMatrix4fv(gl.getUniformLocation(lines,'pv'),false,pv);gl.drawArrays(gl.LINES,0,verts.length/3);gl.disableVertexAttribArray(loc);
      gl.useProgram(p);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(quad),gl.DYNAMIC_DRAW);loc=gl.getAttribLocation(p,'point');const uv=gl.getAttribLocation(p,'uv');gl.enableVertexAttribArray(loc);gl.enableVertexAttribArray(uv);gl.vertexAttribPointer(loc,3,gl.FLOAT,false,20,0);gl.vertexAttribPointer(uv,2,gl.FLOAT,false,20,12);gl.uniformMatrix4fv(gl.getUniformLocation(p,'pv'),false,multiply(pv,model));gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,tex);gl.uniform1i(gl.getUniformLocation(p,'picture'),0);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);gl.disableVertexAttribArray(loc);gl.disableVertexAttribArray(uv);
    }
  };
  draw.aim=(head,now)=>anchor.aim(head,now);draw.reset=()=>anchor.reset();
  return draw;
}
