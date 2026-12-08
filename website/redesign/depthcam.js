/* DepthCam: draws a real photograph in true 3D using its depth map.
   A virtual camera can slide (cam), move forward (dolly), zoom and pull focus (aperture/focus).
   Used by the redesign previews. No libraries. */
(function () {
  const VS = "attribute vec2 p;varying vec2 v;void main(){v=vec2(p.x*.5+.5,.5-p.y*.5);gl_Position=vec4(p,0.,1.);}";
  const FS = `precision highp float;
varying vec2 v;
uniform sampler2D img,dep;
uniform vec2 scale,center,cam,px;
uniform float dolly,d0,focus,aperture,alpha,grain,time,vign;
float D(vec2 q){return texture2D(dep,q).r;}
vec2 src(vec2 u){
  vec2 q=u;
  for(int i=0;i<6;i++){float e=D(q)-d0;q=center+(u-center-cam*e)/(1.+dolly*e);}
  return q;
}
float hash(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233))+time)*43758.5453);}
void main(){
  vec2 u=center+(v-.5)*scale;
  vec2 q=src(u);
  vec3 col=texture2D(img,q).rgb;
  if(aperture>0.){
    float r=aperture*abs(D(q)-focus);
    vec3 acc=col;float n=1.;
    for(int i=1;i<24;i++){
      float a=float(i)*2.39996,rr=r*sqrt(float(i)/24.);
      vec2 o=vec2(cos(a),sin(a))*rr*px;
      vec2 s=q+o;
      float w=1.;
      acc+=texture2D(img,s).rgb*w;n+=w;
    }
    col=acc/n;
  }
  /* gentle film look: contrast, vignette, grain */
  col=mix(col,col*col*(3.-2.*col),.18);
  float d=length((v-.5)*vec2(1.,.8));
  col*=1.-vign*smoothstep(.35,.95,d);
  col+=(hash(v*900.)-.5)*grain;
  gl_FragColor=vec4(col,alpha);
}`;

  function DepthCam(canvas) {
    const gl = canvas.getContext("webgl", { premultipliedAlpha: false, antialias: false, preserveDrawingBuffer: false });
    if (!gl) throw new Error("no webgl");
    this.gl = gl; this.canvas = canvas;
    const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o);
      if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o)); return o; };
    const pr = gl.createProgram();
    gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS));
    gl.linkProgram(pr); gl.useProgram(pr); this.pr = pr;
    const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(pr, "p"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.u = {};
    ["img", "dep", "scale", "center", "cam", "px", "dolly", "d0", "focus", "aperture", "alpha", "grain", "time", "vign"]
      .forEach(n => this.u[n] = gl.getUniformLocation(pr, n));
    gl.uniform1i(this.u.img, 0); gl.uniform1i(this.u.dep, 1);
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    this.scenes = {};
  }
  DepthCam.prototype.tex = function (im) {
    const gl = this.gl, t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, im);
    [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T].forEach(k => gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    return t;
  };
  const load = src => new Promise((ok, no) => { const i = new Image(); i.decoding = "async"; i.onload = () => ok(i); i.onerror = no; i.src = src; });
  /* Adds a scene: photo + depth map. Keeps a small CPU copy of the depth for placing HTML on the photo. */
  DepthCam.prototype.add = async function (name, imgSrc, depSrc) {
    const [im, dp] = await Promise.all([load(imgSrc), load(depSrc)]);
    const c = document.createElement("canvas"); c.width = 256; c.height = Math.round(256 * dp.height / dp.width);
    const cx = c.getContext("2d"); cx.drawImage(dp, 0, 0, c.width, c.height);
    const data = cx.getImageData(0, 0, c.width, c.height).data;
    this.scenes[name] = { im, w: im.width, h: im.height, t: this.tex(im), d: this.tex(dp), dw: c.width, dh: c.height, data };
    return this.scenes[name];
  };
  DepthCam.prototype.depthAt = function (s, x, y) {
    const i = Math.min(s.dw - 1, Math.max(0, Math.round(x * (s.dw - 1)))), j = Math.min(s.dh - 1, Math.max(0, Math.round(y * (s.dh - 1))));
    return s.data[(j * s.dw + i) * 4] / 255;
  };
  DepthCam.prototype.resize = function (maxDpr) {
    const dpr = Math.min(window.devicePixelRatio || 1, maxDpr || 1.5);
    const w = Math.round(this.canvas.clientWidth * dpr), h = Math.round(this.canvas.clientHeight * dpr);
    if (this.canvas.width !== w || this.canvas.height !== h) { this.canvas.width = w; this.canvas.height = h; }
    this.gl.viewport(0, 0, w, h);
  };
  /* view: {zoom, cx, cy, camx, camy, dolly, d0, focus, aperture(px), alpha} */
  DepthCam.prototype.frame = function (s, view) {
    const gl = this.gl, W = this.canvas.width, H = this.canvas.height;
    const ca = W / H, ia = s.w / s.h;
    let sx = ca > ia ? 1 : ca / ia, sy = ca > ia ? ia / ca : 1;
    const z = view.zoom || 1; sx /= z; sy /= z;
    // keep the view inside the photo, with room for the 3D movement
    const m = Math.abs(view.camx || 0) + Math.abs(view.camy || 0) + (view.dolly || 0) * .25 + .004;
    const cx = Math.min(1 - sx / 2 - m, Math.max(sx / 2 + m, view.cx ?? .5));
    const cy = Math.min(1 - sy / 2 - m, Math.max(sy / 2 + m, view.cy ?? .5));
    const u = this.u;
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, s.t);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, s.d);
    gl.uniform2f(u.scale, sx, sy); gl.uniform2f(u.center, cx, cy);
    gl.uniform2f(u.cam, view.camx || 0, view.camy || 0);
    gl.uniform2f(u.px, sx / W * (window.devicePixelRatio > 1 ? Math.min(window.devicePixelRatio, 1.5) : 1), sy / H * (window.devicePixelRatio > 1 ? Math.min(window.devicePixelRatio, 1.5) : 1));
    gl.uniform1f(u.dolly, view.dolly || 0); gl.uniform1f(u.d0, view.d0 ?? .5);
    gl.uniform1f(u.focus, view.focus ?? .5); gl.uniform1f(u.aperture, view.aperture || 0);
    gl.uniform1f(u.alpha, view.alpha ?? 1); gl.uniform1f(u.grain, view.grain ?? .035);
    gl.uniform1f(u.vign, view.vign ?? .45); gl.uniform1f(u.time, (performance.now() / 1000) % 10);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    // what the page needs to place things on the photo: photo point -> screen fraction
    const d0 = view.d0 ?? .5, dl = view.dolly || 0, camx = view.camx || 0, camy = view.camy || 0;
    return (x, y) => {
      const e = this.depthAt(s, x, y) - d0;
      const ux = cx + (x - cx) * (1 + dl * e) + camx * e, uy = cy + (y - cy) * (1 + dl * e) + camy * e;
      return [(ux - cx) / sx + .5, (uy - cy) / sy + .5];
    };
  };
  DepthCam.prototype.clear = function () { const gl = this.gl; gl.clearColor(.043, .059, .051, 1); gl.clear(gl.COLOR_BUFFER_BIT); };
  window.DepthCam = DepthCam;
})();
