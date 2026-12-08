// Trekker Tracker: a 3D world filmed like drone footage, driven by scroll.
// Mountains: real 9 m elevation of Kudremukh (AWS Terrain Tiles) under a real
// Copernicus Sentinel-2 image (31 Dec 2024). The trail, the people and the story are an illustration.
import * as THREE from "./vendor/three.module.min.js";

const $ = s => document.querySelector(s);
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a + (b - a) * t;
const smooth = t => t * t * (3 - 2 * t);
const small = Math.min(innerWidth, innerHeight) < 700 || /Android|iPhone|iPad/.test(navigator.userAgent);
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const VE = 1.3, UNIT = 10;
const DEBUG_NC = /[?&]nc\b/.test(location.search);                    // vertical exaggeration; metres per world unit

async function loadImage(src) { const im = new Image(); im.decoding = "async"; im.src = src; await im.decode(); return im; }
function pixels(im, size) {
  const c = document.createElement("canvas"); c.width = c.height = size || im.width;
  const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(im, 0, 0, c.width, c.height);
  return g.getImageData(0, 0, c.width, c.height).data;
}
function tex(im, srgb) {
  const t = new THREE.Texture(im); t.needsUpdate = true; t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.anisotropy = 8; t.generateMipmaps = true; return t;
}
// tileable 3D noise for the clouds (value noise fbm with a billowy, eroded look)
function cloudNoise(n) {
  const d = new Uint8Array(n * n * n), P = new Float32Array(n * n * n);
  let s = 1234567; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < P.length; i++) P[i] = rnd();
  const at = (x, y, z) => P[((z % n + n) % n) * n * n + ((y % n + n) % n) * n + ((x % n + n) % n)];
  function vn(x, y, z, f) {
    const X = x * f / n, Y = y * f / n, Z = z * f / n, k = n / f;
    const xi = Math.floor(X), yi = Math.floor(Y), zi = Math.floor(Z);
    let fx = X - xi, fy = Y - yi, fz = Z - zi; fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz);
    const g = (a, b, c) => at(((xi + a) % f) * k | 0, ((yi + b) % f) * k | 0, ((zi + c) % f) * k | 0);
    const l = (a, b, t) => a + (b - a) * t;
    return l(l(l(g(0,0,0), g(1,0,0), fx), l(g(0,1,0), g(1,1,0), fx), fy), l(l(g(0,0,1), g(1,0,1), fx), l(g(0,1,1), g(1,1,1), fx), fy), fz);
  }
  for (let z = 0; z < n; z++) for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    let v = vn(x, y, z, 4) * .5 + vn(x, y, z, 8) * .25 + vn(x, y, z, 16) * .15 + vn(x, y, z, 32) * .1;
    v = 1 - Math.abs(v * 2 - 1) * .35 - (1 - v) * .5;       // puffier
    d[z * n * n + y * n + x] = Math.max(0, Math.min(255, v * 255));
  }
  const t = new THREE.Data3DTexture(d, n, n, n); t.format = THREE.RedFormat; t.wrapS = t.wrapT = t.wrapR = THREE.RepeatWrapping;
  t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t;
}

export async function start(onProgress) {
  const canvas = $("#world");
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance" });
  const DPR = Math.min(devicePixelRatio, small ? 1.25 : 1.5);
  renderer.setPixelRatio(DPR);
  renderer.toneMapping = THREE.NoToneMapping;           // done in our own final pass
  const sfx = small ? "-s" : "";
  const [meta, hImg, satImg, nrmImg, shImg] = await Promise.all([
    fetch("data/world.json").then(r => r.json()), loadImage("data/height.png"),
    loadImage(`data/sat${sfx}.webp`), loadImage(`data/normal${sfx}.webp`), loadImage("data/shade.webp"),
  ]);
  onProgress(.4);

  // ---------- terrain data ----------
  const S = meta.sizeMetres / UNIT;
  const HN = hImg.width, hp = pixels(hImg), H = new Float32Array(HN * HN);
  for (let i = 0; i < HN * HN; i++) H[i] = (hp[i * 4] * 256 + hp[i * 4 + 1]) / 8;
  function hAt(x, z) {
    const u = clamp(x / S + .5) * (HN - 1), v = clamp(z / S + .5) * (HN - 1);
    const x0 = Math.floor(u), z0 = Math.floor(v), x1 = Math.min(x0 + 1, HN - 1), z1 = Math.min(z0 + 1, HN - 1), fx = u - x0, fz = v - z0;
    return mix(mix(H[z0 * HN + x0], H[z0 * HN + x1], fx), mix(H[z1 * HN + x0], H[z1 * HN + x1], fx), fz) / UNIT * VE;
  }
  const SN = 512, shp = pixels(shImg, SN), sp = pixels(satImg, SN);
  const forestAt = (x, z) => { const u = clamp(x / S + .5) * (SN - 1) | 0, v = clamp(z / S + .5) * (SN - 1) | 0; return shp[(v * SN + u) * 4 + 2] / 255; };
  const satAt = (x, z) => { const u = clamp(x / S + .5) * (SN - 1) | 0, v = clamp(z / S + .5) * (SN - 1) | 0, i = (v * SN + u) * 4; return [sp[i] / 255, sp[i + 1] / 255, sp[i + 2] / 255]; };
  const toWorld = ([u, v], lift = 0) => { const x = (u - .5) * S, z = (v - .5) * S; return new THREE.Vector3(x, hAt(x, z) + lift, z); };
  // real coordinates for the camera read-out
  const lonLat = (x, z) => {
    const tx = 5807 + 4 * (x / S + .5), ty = 3793 + 4 * (z / S + .5), n = Math.PI - 2 * Math.PI * ty / 8192;
    return [tx / 8192 * 360 - 180, 180 / Math.PI * Math.atan(Math.sinh(n))];
  };

  // ---------- scene ----------
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(small ? 62 : 50, innerWidth / innerHeight, .08, 12000);
  const fog = new THREE.FogExp2(0x9fa6a8, .0006); scene.fog = fog;
  const U = {
    uSun: { value: new THREE.Vector3() }, uSunCol: { value: new THREE.Color() }, uSunK: { value: 3 },
    uAmb: { value: new THREE.Color(.20, .25, .33) }, uFogCol: { value: new THREE.Color() }, uFog: { value: .0006 },
    uTime: { value: 0 }, uGloom: { value: 0 }, uHigh: { value: 0 },
  };
  const sunLight = new THREE.DirectionalLight(0xffffff, 3); scene.add(sunLight);
  const hemi = new THREE.HemisphereLight(0xbfd0e8, 0x3a4520, .9); scene.add(hemi);

  // sky (linear HDR so the sun blooms)
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(9000, 48, 24), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false, uniforms: U,
    vertexShader: `varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); gl_Position.z = gl_Position.w*.99999; }`,
    fragmentShader: `uniform vec3 uSun,uSunCol,uFogCol; uniform float uGloom,uHigh; varying vec3 vD;
      void main(){ vec3 d = normalize(vD); float y = max(d.y,0.);
        vec3 zen = mix(vec3(.03,.09,.30), vec3(.08,.22,.58), uHigh);
        float toSun = pow(max(dot(normalize(d.xz+1e-4), normalize(uSun.xz+1e-4)),0.), 2.);
        vec3 hor = mix(mix(vec3(.50,.58,.72), vec3(1.10,.62,.36), toSun), vec3(.70,.80,.94), uHigh);
        vec3 c = mix(hor, zen, smoothstep(0.,.42,y));
        float s = max(dot(d, normalize(uSun)),0.);
        c += uSunCol*(pow(s,8.)*.25 + pow(s,80.)*.6)*(1.-uGloom);
        c += uSunCol*smoothstep(.99975,.99992,s)*24.*(1.-uGloom);
        c = mix(c, uFogCol, uGloom*.9);
        c = mix(c, uFogCol, smoothstep(.06,-.2,d.y));
        gl_FragColor = vec4(c,1.); }`,
  })));

  // terrain: real satellite colour, real normals, a little procedural detail up close
  const seg = small ? 384 : 640;
  const tg = new THREE.PlaneGeometry(S, S, seg, seg); tg.rotateX(-Math.PI / 2);
  const pa = tg.attributes.position; for (let i = 0; i < pa.count; i++) pa.setY(i, hAt(pa.getX(i), pa.getZ(i)));
  const terrainMat = new THREE.ShaderMaterial({
    uniforms: { ...U, uSat: { value: tex(satImg, true) }, uNrm: { value: tex(nrmImg, false) }, uShade: { value: tex(shImg, false) }, uS: { value: S } },
    vertexShader: `varying vec3 vW; varying vec2 vUv; uniform float uS;
      void main(){ vec4 w = modelMatrix*vec4(position,1.); vW = w.xyz; vUv = vec2(w.x/uS+.5, 1.-(w.z/uS+.5)); gl_Position = projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `uniform sampler2D uSat,uNrm,uShade; uniform vec3 uSun,uSunCol,uAmb,uFogCol; uniform float uSunK,uFog,uGloom,uHigh,uTime,uS;
      varying vec3 vW; varying vec2 vUv;
      float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
      float n2(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f); return mix(mix(h(i),h(i+vec2(1,0)),f.x), mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x), f.y); }
      float fbm(vec2 p){ float a=.5,s=0.; for(int i=0;i<4;i++){ s+=a*n2(p); p=p*2.03+1.7; a*=.5; } return s; }
      void main(){
        vec3 alb = texture2D(uSat, vUv).rgb;                       // linear (sRGB texture)
        alb = mix(vec3(dot(alb, vec3(.2126,.7152,.0722))), alb, .82);
        vec3 nm = texture2D(uNrm, vUv).rgb; vec3 n = normalize(vec3(nm.r*2.-1., nm.b, nm.g*2.-1.));
        vec3 sh = texture2D(uShade, vUv).rgb;
        float dist = length(vW - cameraPosition), near = 1. - smoothstep(40., 380., dist);
        // fine detail so close-ups are not one blurry pixel: grass tufts and canopy clumps
        float dA = fbm(vW.xz*1.7), dB = fbm(vW.xz*6.5);
        float forest = smoothstep(.3,.7, sh.b);
        alb *= mix(1., mix(.78 + .44*dA*dB*1.6, .62 + .75*dA, forest), near*.9);
        n = normalize(n + near*vec3(dB-.5, 0., dA-.5)*.35);
        float lam = max(dot(n, normalize(uSun)), 0.);
        float shadow = mix(sh.r, 1., uHigh*.9);
        // the image already holds some daylight shading, so light it gently
        vec3 L = uAmb*(.6+.4*n.y)*(.55+.45*sh.g)*1.9 + uSunCol*uSunK*lam*shadow*(1.-uGloom*.9);
        vec3 col = alb*L*1.25;
        // aerial perspective
        vec3 vd = normalize(vW - cameraPosition);
        float fa = 1. - exp(-dist*uFog);
        fa = clamp(fa + (1.-smoothstep(130.,230.,vW.y))*fa*.4, 0., 1.);
        vec3 fc = uFogCol + uSunCol*pow(max(dot(vd, normalize(uSun)),0.), 5.)*.6*(1.-uGloom);
        float edge = smoothstep(.36*uS, .49*uS, max(abs(vW.x), abs(vW.z)));
        gl_FragColor = vec4(mix(col, fc, max(fa, edge)), 1.);
      }`,
  });
  scene.add(new THREE.Mesh(tg, terrainMat));
  const skirt = new THREE.Mesh(new THREE.PlaneGeometry(40000, 40000).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x888888, fog: false }));
  skirt.position.y = 8; scene.add(skirt);
  onProgress(.55);

  // ---------- the trail ----------
  const tp = meta.trail.map(p => toWorld(p, 0));
  const rough = new THREE.CatmullRomCurve3(tp, false, "centripetal");
  const trail = new THREE.CatmullRomCurve3(rough.getSpacedPoints(700).map(v => new THREE.Vector3(v.x, hAt(v.x, v.z) + .05, v.z)), false, "centripetal");
  const T = f => trail.getPointAt(clamp(f, 0, 1));
  const tan = f => trail.getTangentAt(clamp(f, 0, 1));
  const side = f => { const t = tan(f); return new THREE.Vector3(-t.z, 0, t.x).normalize(); };
  // a worn earth path, draped: a flat ribbon following the ground
  {
    const N = 1400, w = .16, pos = [], idx = [];
    for (let i = 0; i <= N; i++) {
      const f = i / N, p = T(f), s = side(f);
      for (const k of [-1, 1]) { const q = p.clone().addScaledVector(s, k * w); pos.push(q.x, hAt(q.x, q.z) + .04, q.z); }
      if (i < N) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
    scene.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: 0x9a7d5a, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -4 })));
  }
  // the glowing route (only in the overview)
  const route = new THREE.Mesh(new THREE.TubeGeometry(trail, 600, 3.2, 6, false),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(2.2, 1.6, .9), transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, fog: false }));
  scene.add(route);
  const peak = toWorld(meta.peak);
  const cps = [.06, .36, .66, .97].map(f => {
    const m = new THREE.Mesh(new THREE.SphereGeometry(5, 16, 10), new THREE.MeshBasicMaterial({ color: new THREE.Color(.8, 3, 1.8), transparent: true, opacity: 0, fog: false }));
    m.position.copy(T(f)).y += 6; scene.add(m); return m;
  });

  // ---------- forest: real tree canopies where the satellite image shows forest, near the route ----------
  {
    const max = small ? 9000 : 26000, R = small ? 170 : 260;
    const geo = (() => {
      const parts = [[0, 0, 0, .75], [.45, -.1, .2, .55], [-.35, -.05, .35, .5], [.05, .15, -.4, .55]];
      const P = [], Nn = [], C = [], I = []; let off = 0;
      for (const [cx, cy, cz, r] of parts) {
        const g = new THREE.SphereGeometry(r, 10, 7), gp = g.attributes.position, gn = g.attributes.normal;
        for (let i = 0; i < gp.count; i++) {
          let x = gp.getX(i), y = gp.getY(i), z = gp.getZ(i);
          const k = 1 + .18 * Math.sin(x * 9.1 + z * 6.7) * Math.cos(y * 7.3);
          x = x * k + cx; y = Math.max(y * k * .8, -r * .3) + cy; z = z * k + cz;
          P.push(x, y, z); Nn.push(gn.getX(i), gn.getY(i), gn.getZ(i));
          const shade = .42 + .58 * Math.min(1, Math.max(0, (y + .35) / 1.0)), j = .88 + .24 * Math.abs(Math.sin(x * 41 + z * 17));
          C.push(shade * j, shade * j, shade * j);
        }
        for (let i = 0; i < g.index.count; i++) I.push(g.index.getX(i) + off);
        off += gp.count;
      }
      const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(P, 3));
      g.setAttribute("normal", new THREE.Float32BufferAttribute(Nn, 3)); g.setAttribute("color", new THREE.Float32BufferAttribute(C, 3)); g.setIndex(I); return g;
    })();
    const mesh = new THREE.InstancedMesh(geo, new THREE.MeshLambertMaterial({ color: 0xffffff, vertexColors: true }), max);
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), sc = new THREE.Vector3(), ps = new THREE.Vector3(), col = new THREE.Color();
    let s = 99; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
    const centre = T(.5); let n = 0, tries = 0;
    const TP = trail.getSpacedPoints(1600);
    const LS = (() => { const p = T(.505), sd = side(.505), a = p.clone().addScaledVector(sd, 4.5), b = p.clone().addScaledVector(sd, -4.5); return hAt(a.x, a.z) < hAt(b.x, b.z) ? a : b; })();
    while (n < max && tries < max * 14) {
      tries++;
      const a = rnd() * Math.PI * 2, r = Math.sqrt(rnd()) * R;
      const x = centre.x + Math.cos(a) * r * 1.3, z = centre.z + Math.sin(a) * r;
      const f = forestAt(x, z) * smooth(clamp((R - r) / (R * .35))); if (rnd() > f * 1.15) continue;
      if (Math.hypot(x - LS.x, z - LS.z) < 9) continue;
      { let near = false; for (let k = 0; k < TP.length; k += 2) if (Math.abs(TP[k].x - x) < 3.5 && Math.abs(TP[k].z - z) < 3.5) { near = true; break; } if (near) continue; }
      const rad = .55 + rnd() * .75;
      ps.set(x, hAt(x, z) + rad * .25, z); q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), rnd() * 6.28);
      sc.set(rad * (.9 + rnd() * .3), rad * (.8 + rnd() * .5), rad * (.9 + rnd() * .3));
      m4.compose(ps, q, sc); mesh.setMatrixAt(n, m4);
      const [r0, g0, b0] = satAt(x, z), v = .95 + rnd() * .4;
      col.setRGB(r0 * v, g0 * v * 1.04, b0 * v * .9, THREE.SRGBColorSpace); mesh.setColorAt(n, col); n++;
    }
    mesh.count = n; mesh.instanceMatrix.needsUpdate = true; mesh.instanceColor.needsUpdate = true; scene.add(mesh);
  }
  onProgress(.7);

  // ---------- people (life size, slightly larger to read from the air) ----------
  const JACKETS = [0xc23b33, 0x2c63c4, 0xe9e6de, 0x2b7d50, 0xd4a434, 0x6d44aa, 0x222a35, 0xb8352e, 0x3590b5, 0xe07a26, 0x2c5fb8, 0xdcd4c0, 0x7a2a44];
  const PS = .42, LOST = 9;                   // ~2.5 m: a touch larger than life so they read from the air
  const SKIN = new THREE.MeshLambertMaterial({ color: 0x6e4630 }), PACK = new THREE.MeshLambertMaterial({ color: 0x2b2e2a }), LEGS = new THREE.MeshLambertMaterial({ color: 0x23272b });
  const bodyG = new THREE.CapsuleGeometry(.075, .2, 3, 8), headG = new THREE.SphereGeometry(.05, 10, 8), packG = new THREE.BoxGeometry(.12, .15, .08), legG = new THREE.CapsuleGeometry(.03, .22, 2, 6);
  const shadowTex = (() => { const c = document.createElement("canvas"); c.width = c.height = 64; const g = c.getContext("2d");
    const gr = g.createRadialGradient(32, 32, 0, 32, 32, 32); gr.addColorStop(0, "rgba(0,0,0,.55)"); gr.addColorStop(1, "rgba(0,0,0,0)"); g.fillStyle = gr; g.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c); })();
  const shadowMat = new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false });
  const people = JACKETS.map((c, i) => {
    const g = new THREE.Group();
    const b = new THREE.Mesh(bodyG, new THREE.MeshLambertMaterial({ color: i === LOST ? 0xf0a030 : c })); b.position.y = .36; g.add(b);
    const hd = new THREE.Mesh(headG, SKIN); hd.position.y = .55; g.add(hd);
    const pk = new THREE.Mesh(packG, PACK); pk.position.set(0, .4, -.07); g.add(pk);
    const l1 = new THREE.Mesh(legG, LEGS); l1.position.set(.03, .13, 0); g.add(l1); const l2 = l1.clone(); l2.position.x = -.03; g.add(l2);
    g.scale.setScalar(PS); scene.add(g);
    const sh = new THREE.Mesh(new THREE.PlaneGeometry(.9, .45).rotateX(-Math.PI / 2), shadowMat); scene.add(sh);
    return { g, l1, l2, sh };
  });
  const LOSTF = .505;
  const lostSpot = (() => {
    const p = T(LOSTF), s = side(LOSTF), a = p.clone().addScaledVector(s, 4.5), b = p.clone().addScaledVector(s, -4.5);
    const q = hAt(a.x, a.z) < hAt(b.x, b.z) ? a : b; q.y = hAt(q.x, q.z); return q;
  })();
  const grpAt = p => mix(.44, .53, p);

  // ---------- story: camera, weather ----------
  const up = new THREE.Vector3(0, 1, 0);
  const at = (base, s, u, t, f) => base.clone().addScaledVector(side(f), s).addScaledVector(up, u).addScaledVector(tan(f), t);
  const lead = p => T(grpAt(p));
  const g1 = grpAt(.24), g2 = grpAt(.34), g3 = grpAt(.42), g4 = grpAt(.66);
  const KEYS = [
    [0.00, peak.clone().add(new THREE.Vector3(40, 48, 470)), peak.clone().add(new THREE.Vector3(-30, -14, -10))],
    [0.08, peak.clone().add(new THREE.Vector3(20, 30, 360)), peak.clone().add(new THREE.Vector3(0, -24, 40))],
    [0.16, at(T(.40), -40, 28, -30, .40), T(.47)],
    [0.24, at(T(g1 - .004), 5.5, 3.2, -4.5, g1), T(g1 - .001).clone().add(up.clone().multiplyScalar(.15))],
    [0.33, at(T(g2 - .003), -4.5, 2.6, 3.5, g2), T(g2 - .002).clone().add(up.clone().multiplyScalar(.15))],
    [0.42, at(T(g3), -9, 5, -5, g3), T(g3 - .003)],
    [0.50, at(lostSpot, -2.4, 2.1, -2.2, LOSTF), lostSpot.clone().add(up.clone().multiplyScalar(.08))],
    [0.58, at(T(.5), 2, 11, -4, .5), T(.505)],
    [0.67, at(T(g4 - .004), .3, 7.5, -.8, g4), T(g4 - .004)],
    [0.76, at(lostSpot, .3, 6.5, -.8, LOSTF), lostSpot],
    [0.86, peak.clone().add(new THREE.Vector3(-120, 210, 420)), T(.55)],
    [0.94, peak.clone().add(new THREE.Vector3(-520, 160, 700)), T(.5)],
    [1.00, peak.clone().add(new THREE.Vector3(-580, 175, 760)), T(.48)],
  ];
  const posC = new THREE.CatmullRomCurve3(KEYS.map(k => k[1]), false, "centripetal");
  const lookC = new THREE.CatmullRomCurve3(KEYS.map(k => k[2]), false, "centripetal");
  function camAt(p) {
    let i = 0; while (i < KEYS.length - 2 && p > KEYS[i + 1][0]) i++;
    const t = clamp((p - KEYS[i][0]) / (KEYS[i + 1][0] - KEYS[i][0]));
    const u = (i + mix(t, smooth(t), .45)) / (KEYS.length - 1);
    const pos = posC.getPoint(u), look = lookC.getPoint(u);
    const g = hAt(pos.x, pos.z) + 1.2; if (pos.y < g) pos.y = g;
    return [pos, look];
  }
  // p, cover, cloud bottom, cloud top, fog, gloom
  const W = [
    [0.00, .58, 92, 134, .00022, 0], [0.12, .58, 92, 134, .0003, 0], [0.22, .52, 95, 136, .0006, .02],
    [0.33, .58, 118, 158, .0009, .12], [0.42, .7, 198, 250, .0065, .7], [0.53, .68, 198, 250, .006, .65],
    [0.60, .6, 110, 150, .0012, .25], [0.70, .5, 95, 136, .0008, .05], [0.88, .5, 92, 134, .0003, 0], [1.0, .54, 92, 134, .00035, 0],
  ];
  const weather = p => { let i = 0; while (i < W.length - 2 && p > W[i + 1][0]) i++;
    const t = smooth(clamp((p - W[i][0]) / (W[i + 1][0] - W[i][0]))); return W[i].map((v, k) => mix(v, W[i + 1][k], t)); };
  const fogDawn = new THREE.Color(.62, .55, .52), fogGrey = new THREE.Color(.56, .59, .62), fogDay = new THREE.Color(.55, .63, .72);

  // ---------- post: clouds (ray-marched), bloom, sun rays, grade, grain ----------
  const W0 = () => Math.floor(innerWidth * DPR), H0 = () => Math.floor(innerHeight * DPR);
  const hdr = { type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter };
  const rtScene = new THREE.WebGLRenderTarget(W0(), H0(), { ...hdr, samples: 0, depthTexture: new THREE.DepthTexture(W0(), H0()) });
  const cScale = small ? .5 : .75;
  const rtCloud = new THREE.WebGLRenderTarget(W0() * cScale, H0() * cScale, hdr);
  const rtComp = new THREE.WebGLRenderTarget(W0(), H0(), hdr);
  const rtB1 = new THREE.WebGLRenderTarget(W0() / 4, H0() / 4, hdr), rtB2 = rtB1.clone();
  const fsScene = new THREE.Scene(), fsCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const fsGeo = new THREE.BufferGeometry(); fsGeo.setAttribute("position", new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
  fsGeo.setAttribute("uv", new THREE.Float32BufferAttribute([0, 0, 2, 0, 0, 2], 2));
  const fs = new THREE.Mesh(fsGeo); fs.frustumCulled = false; fsScene.add(fs);
  const pass = (mat, target) => { fs.material = mat; renderer.setRenderTarget(target); renderer.render(fsScene, fsCam); };
  const VS = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy,0.,1.); }`;

  const noise3 = cloudNoise(small ? 48 : 64);
  const cloudMat = new THREE.ShaderMaterial({
    uniforms: { ...U, tDepth: { value: rtScene.depthTexture }, tNoise: { value: noise3 }, uPInv: { value: new THREE.Matrix4() }, uCam: { value: new THREE.Matrix4() }, uCamPos: { value: new THREE.Vector3() },
      uCover: { value: .6 }, uY0: { value: 130 }, uY1: { value: 170 }, uSteps: { value: small ? 22 : 40 }, uFrame: { value: 0 } },
    vertexShader: VS,
    fragmentShader: `precision highp sampler3D;
      uniform sampler2D tDepth; uniform sampler3D tNoise; uniform mat4 uPInv, uCam; uniform vec3 uSun,uSunCol,uFogCol,uAmb,uCamPos;
      uniform float uCover,uY0,uY1,uTime,uGloom,uSteps,uFrame,uFog; varying vec2 vUv;
      float hash(vec2 p){ return fract(sin(dot(p,vec2(12.9898,78.233))+uFrame*.618)*43758.5453); }
      float dens(vec3 p){
        float hy = (p.y-uY0)/(uY1-uY0); if (hy<0.||hy>1.) return 0.;
        vec3 w = vec3(uTime*.9, 0., uTime*.35);
        float a = texture(tNoise, (p+w)*.0042).r;
        float b = texture(tNoise, (p+w*1.6)*.016).r;
        float shape = smoothstep(0.,.18,hy)*smoothstep(1.,.55,hy);
        float d = a*.85 + b*.3 - (1.-uCover) - smoothstep(.25,1.,hy)*.5 - (1.-smoothstep(0.,.12,hy))*.6;
        return clamp(d*4., 0., 1.);
      }
      void main(){
        float z = texture2D(tDepth, vUv).r;
        vec4 v = uPInv*vec4(vUv*2.-1., z*2.-1., 1.); v /= v.w;
        vec3 wp = (uCam*v).xyz, ro = uCamPos, rd = normalize(wp-ro);
        float sceneT = z >= .99999 ? 1e6 : length(wp-ro);
        float t0 = (uY0-ro.y)/rd.y, t1 = (uY1-ro.y)/rd.y; if (t0>t1){ float k=t0; t0=t1; t1=k; }
        t0 = max(t0, 0.); t1 = min(t1, min(sceneT, 6000.));
        if (t1 <= t0) { gl_FragColor = vec4(0.,0.,0.,1.); return; }
        float steps = uSteps, dt = (t1-t0)/steps, t = t0 + dt*hash(gl_FragCoord.xy);
        float Tr = 1.; vec3 S = vec3(0.);
        vec3 sd = normalize(uSun); float mu = dot(rd, sd);
        float phase = .55 + .9*pow(max(mu,0.),8.) + .25*pow(max(mu,0.),2.);
        for (int i=0;i<64;i++){
          if (float(i) >= steps || Tr < .02) break;
          vec3 p = ro + rd*t; float d = dens(p);
          if (d > .002){
            float ls = 0.; for (int j=1;j<=3;j++) ls += dens(p + sd*float(j)*float(j)*4.);
            float sunT = exp(-ls*1.6) * (1.-uGloom*.85);
            float hy = clamp((p.y-uY0)/(uY1-uY0),0.,1.);
            vec3 amb = mix(uAmb*.7+uFogCol*.18, uFogCol*.75+vec3(.05), hy) * (1.-uGloom*.1) + uFogCol*uGloom*.45;
            vec3 lit = amb + uSunCol*5.*sunT*phase*(1.-exp(-d*3.));
            float fa = 1.-exp(-t*uFog*.8); lit = mix(lit, uFogCol, fa);
            float a = 1.-exp(-d*dt*.22);
            S += Tr*a*lit; Tr *= 1.-a;
          }
          t += dt;
        }
        gl_FragColor = vec4(S, Tr);
      }`,
  });
  const compMat = new THREE.ShaderMaterial({
    uniforms: { tScene: { value: rtScene.texture }, tCloud: { value: rtCloud.texture } }, vertexShader: VS,
    fragmentShader: `uniform sampler2D tScene,tCloud; varying vec2 vUv;
      void main(){ vec4 c = texture2D(tCloud, vUv); gl_FragColor = vec4(texture2D(tScene, vUv).rgb*c.a + c.rgb, 1.); }`,
  });
  const brightMat = new THREE.ShaderMaterial({
    uniforms: { tIn: { value: rtComp.texture } }, vertexShader: VS,
    fragmentShader: `uniform sampler2D tIn; varying vec2 vUv; void main(){ vec3 c = texture2D(tIn, vUv).rgb; float l = max(max(c.r,c.g),c.b);
      gl_FragColor = vec4(c*smoothstep(.9,2.2,l), 1.); }`,
  });
  const blurMat = new THREE.ShaderMaterial({
    uniforms: { tIn: { value: null }, uDir: { value: new THREE.Vector2() } }, vertexShader: VS,
    fragmentShader: `uniform sampler2D tIn; uniform vec2 uDir; varying vec2 vUv;
      void main(){ vec3 s = texture2D(tIn,vUv).rgb*.227; float w[4]; w[0]=.194; w[1]=.121; w[2]=.054; w[3]=.016;
        for(int i=0;i<4;i++){ vec2 o = uDir*float(i+1)*1.6; s += (texture2D(tIn,vUv+o).rgb + texture2D(tIn,vUv-o).rgb)*w[i]; } gl_FragColor = vec4(s,1.); }`,
  });
  const finalMat = new THREE.ShaderMaterial({
    uniforms: { tIn: { value: rtComp.texture }, tBloom: { value: rtB1.texture }, uSunUv: { value: new THREE.Vector3() }, uTime: U.uTime,
      uExpo: { value: 1 }, uBars: { value: 0 }, uAspect: { value: 1 }, uSunCol: U.uSunCol, uGloom: U.uGloom }, vertexShader: VS,
    fragmentShader: `uniform sampler2D tIn,tBloom; uniform vec3 uSunUv,uSunCol; uniform float uTime,uExpo,uBars,uAspect,uGloom; varying vec2 vUv;
      vec3 aces(vec3 x){ return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.); }
      float h(vec2 p){ return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453); }
      void main(){
        vec2 d = vUv-.5; float r2 = dot(d,d);
        vec2 ca = d*r2*.012;
        vec3 c = vec3(texture2D(tIn, vUv+ca).r, texture2D(tIn, vUv).g, texture2D(tIn, vUv-ca).b);
        c += texture2D(tBloom, vUv).rgb*.55;
        // sun rays: march the bright buffer toward the sun
        if (uSunUv.z > 0.) {
          vec2 dir = (uSunUv.xy - vUv)/24.; vec2 q = vUv; vec3 rays = vec3(0.); float w = 1.;
          for (int i=0;i<24;i++){ q += dir; rays += texture2D(tBloom, q).rgb*w; w *= .94; }
          float fall = 1.-smoothstep(0.,.9, length((uSunUv.xy-vUv)*vec2(uAspect,1.)));
          c += rays*.09*fall*uSunUv.z*(1.-uGloom);
        }
        c *= uExpo;
        c = aces(c);
        // grade: cool shadows, warm highlights
        float l = dot(c, vec3(.2126,.7152,.0722));
        c = mix(c, c*vec3(.95,1.0,1.05), (1.-l)*.3); c = mix(c, c*vec3(1.05,1.0,.94), l*.3);
        c = pow(c, vec3(1./2.2));
        c *= 1. - r2*.9;                                         // vignette
        c += (h(vUv*vec2(1789.,997.)+fract(uTime*7.))-.5)*.045;  // grain
        float bar = uBars*.5; if (vUv.y < bar || vUv.y > 1.-bar) c = vec3(0.);
        gl_FragColor = vec4(c, 1.);
      }`,
  });
  [cloudMat, compMat, brightMat, blurMat, finalMat].forEach(m => { m.depthTest = false; m.depthWrite = false; });
  function resize() {
    const w = W0(), h = H0();
    renderer.setSize(innerWidth, innerHeight, false);
    rtScene.setSize(w, h); rtComp.setSize(w, h); rtCloud.setSize(Math.floor(w * cScale), Math.floor(h * cScale));
    rtB1.setSize(Math.floor(w / 4), Math.floor(h / 4)); rtB2.setSize(Math.floor(w / 4), Math.floor(h / 4));
    camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
    finalMat.uniforms.uAspect.value = camera.aspect;
    finalMat.uniforms.uBars.value = innerWidth / innerHeight > 1.5 ? .07 : 0;   // a touch of letterbox on wide screens
  }
  addEventListener("resize", resize); resize();
  onProgress(.9);

  // ---------- overlay ----------
  const boxes = $("#boxes"), countEl = $("#count"), countN = $("#countN"), countL = $("#countL");
  const boxEls = people.map((_, i) => { const e = document.createElement("i"); e.innerHTML = i === LOST ? "<b>Person · not moving</b>" : "<b>Person</b>"; if (i === LOST) e.className = "lost"; boxes.appendChild(e); return e; });
  const beats = [...document.querySelectorAll(".beat")];
  const altEl = $("#alt"), gpsEl = $("#gps"), tcEl = $("#tc"), hud = $("#hudframe");
  const v3 = new THREE.Vector3(), v4 = new THREE.Vector3();

  // ---------- loop ----------
  let target = 0, p = 0, last = performance.now(), frameN = 0;
  const film = $("#film");
  const read = () => { const r = film.getBoundingClientRect(); target = clamp(-r.top / (r.height - innerHeight)); };
  addEventListener("scroll", read, { passive: true }); read(); p = target;

  function frame(now) {
    const dt = Math.min(.05, (now - last) / 1000); last = now; frameN++;
    U.uTime.value += dt;
    p += (target - p) * (reduce ? 1 : 1 - Math.pow(.004, dt));     // heavy, camera-like follow

    // light and weather
    const [, cover, y0, y1, fogD, gloom] = weather(p);
    const high = smooth(clamp((p - .6) / .3)); U.uHigh.value = high; U.uGloom.value = gloom;
    const el = mix(.11, .62, high), az = mix(1.22, 1.95, high);
    U.uSun.value.set(Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el)).normalize();
    U.uSunCol.value.setRGB(1.0, mix(.66, .92, high), mix(.40, .80, high)).multiplyScalar(mix(1.15, 1.0, high));
    U.uSunK.value = mix(2.4, 2.0, high);
    U.uFogCol.value.copy(fogDawn).lerp(fogDay, high).lerp(fogGrey, gloom);
    U.uFog.value = fogD; fog.color.copy(U.uFogCol.value); fog.density = fogD;
    sunLight.position.copy(U.uSun.value).multiplyScalar(100); sunLight.color.copy(U.uSunCol.value); sunLight.intensity = 3.2 * (1 - gloom * .8);
    hemi.intensity = .9 - gloom * .2;
    skirt.material.color.copy(U.uFogCol.value); cloudMat.uniforms.uCover.value = cover; cloudMat.uniforms.uY0.value = y0; cloudMat.uniforms.uY1.value = y1;

    // camera: the drone's view, with a little float
    const [pos, look] = camAt(p);
    const t = U.uTime.value;
    pos.x += Math.sin(t * .7) * .06 + Math.sin(t * 1.9) * .02; pos.y += Math.sin(t * .9) * .05; pos.z += Math.cos(t * .6) * .06;
    camera.position.copy(pos); camera.lookAt(look);
    camera.rotateZ(Math.sin(t * .5) * .004 + (posC.getTangent(.5).x * 0));
    camera.updateMatrixWorld();

    // overview
    const ov = smooth(clamp((p - .83) / .06));
    route.material.opacity = ov * .9; cps.forEach(c => c.material.opacity = ov);

    // people
    const gf = grpAt(p);
    people.forEach(({ g, l1, l2, sh }, i) => {
      const f = clamp(gf - i * .00045 - (i > 6 ? .0006 : 0), .001, .999);
      let q = T(f).clone();
      const sd = side(f); q.addScaledVector(sd, ((i * 37) % 7 - 3) * .03);
      let walking = 1;
      if (i === LOST) {
        const away = smooth(clamp((p - .41) / .08));
        q = T(Math.min(f, LOSTF)).clone().lerp(lostSpot, away); walking = away > .98 ? 0 : 1;
      }
      q.y = hAt(q.x, q.z);
      const ta = tan(f); g.position.copy(q); g.rotation.set(0, Math.atan2(ta.x, ta.z), 0);
      if (i === LOST && p > .47) { g.rotation.z = 0; g.rotation.x = 0; g.scale.set(PS, PS * mix(1, .55, smooth(clamp((p - .47) / .03))), PS); }  // sat down
      else g.scale.setScalar(PS);
      const sw = Math.sin(t * 5.5 + i * 1.3) * .45 * walking; l1.rotation.x = sw; l2.rotation.x = -sw;
      sh.position.set(q.x - U.uSun.value.x * .25, q.y + .03, q.z - U.uSun.value.z * .25);
      sh.rotation.y = Math.atan2(U.uSun.value.x, U.uSun.value.z) + Math.PI / 2;
      sh.scale.set(mix(2.2, 1, high) * PS, 1, PS);
    });

    // render: scene, clouds, composite, bloom, final
    renderer.setRenderTarget(rtScene); renderer.render(scene, camera);
    cloudMat.uniforms.uPInv.value.copy(camera.projectionMatrixInverse); cloudMat.uniforms.uCam.value.copy(camera.matrixWorld); cloudMat.uniforms.uCamPos.value.copy(camera.position);
    cloudMat.uniforms.uFrame.value = frameN % 64;
    if (DEBUG_NC) cloudMat.uniforms.uSteps.value = 0;
    pass(cloudMat, rtCloud); pass(compMat, rtComp); pass(brightMat, rtB1);
    blurMat.uniforms.tIn.value = rtB1.texture; blurMat.uniforms.uDir.value.set(1 / rtB1.width, 0); pass(blurMat, rtB2);
    blurMat.uniforms.tIn.value = rtB2.texture; blurMat.uniforms.uDir.value.set(0, 1 / rtB1.height); pass(blurMat, rtB1);
    blurMat.uniforms.tIn.value = rtB1.texture; blurMat.uniforms.uDir.value.set(2 / rtB1.width, 0); pass(blurMat, rtB2);
    blurMat.uniforms.tIn.value = rtB2.texture; blurMat.uniforms.uDir.value.set(0, 2 / rtB1.height); pass(blurMat, rtB1);
    v3.copy(camera.position).addScaledVector(U.uSun.value, 5000).project(camera);
    const sunVis = v3.z < 1 && Math.abs(v3.x) < 1.4 && Math.abs(v3.y) < 1.4 ? 1 : 0;
    finalMat.uniforms.uSunUv.value.set(v3.x * .5 + .5, v3.y * .5 + .5, sunVis);
    finalMat.uniforms.uExpo.value = mix(.92, 1.0, gloom);
    pass(finalMat, null);

    // detection boxes: what the drone's own person detection would draw
    const w = innerWidth, h = innerHeight;
    const scanned = p < .63 ? 0 : Math.round(clamp((p - .63) / .07) * 12), found = p > .755, boxesOn = p > .62 && p < .845;
    people.forEach(({ g }, i) => {
      const e = boxEls[i];
      v3.copy(g.position).project(camera); v4.copy(g.position); v4.y += .62 * PS; v4.project(camera);
      const x = (v3.x * .5 + .5) * w, yb = (-v3.y * .5 + .5) * h, yt = (-v4.y * .5 + .5) * h;
      const hh = Math.max(14, (yb - yt) * 1.35), ww = Math.max(10, hh * .6);
      const vis = v3.z < 1 && x > -40 && x < w + 40 && yb > -40 && yb < h + 40;
      const on = boxesOn && vis && (i === LOST ? found : (i < LOST ? i : i - 1) < scanned);
      e.style.transform = `translate(${x - ww / 2}px, ${yb - hh * .95}px)`; e.style.width = ww + "px"; e.style.height = hh + "px";
      e.classList.toggle("on", on); e.classList.toggle("tiny", hh < 30);
    });
    countN.textContent = scanned + (found ? 1 : 0);
    countL.textContent = found ? "of 13 · everyone found" : scanned >= 12 ? "of 13 · one missing" : "of 13 counted";
    countEl.classList.toggle("alert", scanned >= 12 && !found);
    countEl.style.opacity = clamp((p - .625) / .015) * clamp((.85 - p) / .02);

    // drone camera read-out
    const agl = Math.max(0, (camera.position.y - hAt(camera.position.x, camera.position.z)) * UNIT / VE);
    const [lon, lat] = lonLat(camera.position.x, camera.position.z);
    altEl.textContent = Math.round(agl) + " m"; gpsEl.textContent = `${lat.toFixed(4)}° N  ${lon.toFixed(4)}° E`;
    const secs = Math.floor(p * 540); tcEl.textContent = `06:${String(12 + Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`;
    hud.style.opacity = clamp((p - .17) / .03) * clamp((.85 - p) / .03);

    beats.forEach(b => {
      const i = +b.dataset.in, o = +b.dataset.out, f = .02, op = clamp((p - i) / f) * clamp((o - p) / f);
      b.style.opacity = op; b.style.transform = `translateY(${(1 - op) * 14}px)`; b.style.visibility = op > 0 ? "visible" : "hidden";
    });
    $("#hint").style.opacity = 1 - clamp(p / .02);
    requestAnimationFrame(frame);
  }
  onProgress(1);
  requestAnimationFrame(frame);
}
