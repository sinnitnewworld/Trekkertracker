// Trekker Tracker: a 3D world you fly through as you scroll.
// Terrain is the real Kudremukh range (Karnataka) from open elevation data.
// The trail, the trekkers and the drone are an illustration placed on it.
import * as THREE from "./vendor/three.module.min.js";

const $ = s => document.querySelector(s);
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a + (b - a) * t;
const smooth = t => t * t * (3 - 2 * t);
const small = Math.min(innerWidth, innerHeight) < 700;
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

const VE = 1.3;            // vertical exaggeration, so the range reads at a glance
const UNIT = 10;           // metres per world unit

// ---------- data ----------
async function loadImage(src) {
  const im = new Image(); im.decoding = "async"; im.src = src; await im.decode(); return im;
}
function pixels(im) {
  const c = document.createElement("canvas"); c.width = im.width; c.height = im.height;
  const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(im, 0, 0);
  return g.getImageData(0, 0, im.width, im.height).data;
}

export async function start(onProgress) {
  const canvas = $("#world");
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: !small, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio, small ? 1.5 : 1.6));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;

  const [meta, hImg, sImg] = await Promise.all([
    fetch("data/world.json").then(r => r.json()),
    loadImage("data/height.png"), loadImage("data/shade.webp"),
  ]);
  onProgress(.45);
  const S = meta.sizeMetres / UNIT;            // world size in units (~1905)
  const HN = hImg.width, hp = pixels(hImg), H = new Float32Array(HN * HN);
  for (let i = 0; i < HN * HN; i++) H[i] = (hp[i * 4] * 256 + hp[i * 4 + 1]) / meta.heightScale;

  // height in world units at world x, z
  function hAt(x, z) {
    const u = clamp(x / S + .5, 0, 1) * (HN - 1), v = clamp(z / S + .5, 0, 1) * (HN - 1);
    const x0 = Math.floor(u), z0 = Math.floor(v), x1 = Math.min(x0 + 1, HN - 1), z1 = Math.min(z0 + 1, HN - 1);
    const fx = u - x0, fz = v - z0;
    const a = H[z0 * HN + x0], b = H[z0 * HN + x1], c = H[z1 * HN + x0], d = H[z1 * HN + x1];
    return mix(mix(a, b, fx), mix(c, d, fx), fz) / UNIT * VE;
  }
  const toWorld = ([u, v], lift = 0) => { const x = (u - .5) * S, z = (v - .5) * S; return new THREE.Vector3(x, hAt(x, z) + lift, z); };

  // ---------- scene ----------
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(small ? 58 : 46, innerWidth / innerHeight, .05, 9000);
  const fog = new THREE.FogExp2(0xc9b8a0, .0009); scene.fog = fog;

  const sunDir = new THREE.Vector3(Math.sin(1.257), Math.tan(.157) * 1.0, -Math.cos(1.257)).normalize(); // dawn, ENE
  const U = {                                     // shared, animated story uniforms
    uSun: { value: sunDir.clone() }, uSunCol: { value: new THREE.Color(1.0, .78, .55) }, uSunK: { value: 1.6 },
    uAmb: { value: new THREE.Color(.36, .42, .54) }, uFogCol: { value: new THREE.Color(.82, .74, .66) }, uFog: { value: .0009 },
    uTime: { value: 0 }, uCover: { value: .52 }, uGloom: { value: 0 }, uHigh: { value: 0 },
  };

  // sky dome
  const sky = new THREE.Mesh(new THREE.SphereGeometry(6000, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { ...U, uTop: { value: new THREE.Color(.30, .42, .62) }, uHor: { value: new THREE.Color(.98, .78, .58) } },
    vertexShader: `varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `uniform vec3 uTop,uHor,uSun,uSunCol,uFogCol; uniform float uGloom; varying vec3 vD;
      void main(){ float y = max(vD.y,0.); vec3 c = mix(uHor, uTop, pow(y,.55));
        float s = max(dot(normalize(vD), normalize(uSun)),0.);
        c += uSunCol*(pow(s,10.)*.28 + pow(s,60.)*.35 + smoothstep(.9994,.9997,s)*2.5)*(1.-uGloom);
        c = mix(c, uFogCol, uGloom*.85); c = mix(c, uFogCol*.9, smoothstep(.0,-.25,vD.y));
        gl_FragColor = vec4(c,1.); }`,
  }));
  scene.add(sky);

  // terrain
  const seg = small ? 260 : 420;
  const tg = new THREE.PlaneGeometry(S, S, seg, seg); tg.rotateX(-Math.PI / 2);
  const pa = tg.attributes.position;
  for (let i = 0; i < pa.count; i++) pa.setY(i, hAt(pa.getX(i), pa.getZ(i)));
  tg.computeVertexNormals();
  const shadeTex = new THREE.Texture(sImg); shadeTex.needsUpdate = true; shadeTex.colorSpace = THREE.NoColorSpace;
  shadeTex.minFilter = THREE.LinearMipmapLinearFilter; shadeTex.anisotropy = 4;
  const terrainMat = new THREE.ShaderMaterial({
    uniforms: { ...U, uShade: { value: shadeTex }, uS: { value: S } },
    vertexShader: `varying vec3 vW, vN; varying vec2 vUv; uniform float uS;
      void main(){ vec4 w = modelMatrix*vec4(position,1.); vW = w.xyz; vN = normal;
        vUv = vec2(w.x/uS+.5, 1.-(w.z/uS+.5)); gl_Position = projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `uniform sampler2D uShade; uniform vec3 uSun,uSunCol,uAmb,uFogCol; uniform float uSunK,uFog,uTime,uGloom,uCover,uHigh;
      varying vec3 vW, vN; varying vec2 vUv;
      float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
      float n2(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
        return mix(mix(h(i),h(i+vec2(1,0)),f.x), mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x), f.y); }
      float fbm(vec2 p){ float a=.5,s=0.; for(int i=0;i<4;i++){ s+=a*n2(p); p*=2.03; a*=.5; } return s; }
      void main(){
        vec3 sh = texture2D(uShade, vUv).rgb;           // r: dawn shadow, g: ambient occlusion, b: forest
        vec3 n = normalize(vN);
        float slope = 1.-n.y;
        float camD = length(vW - cameraPosition), near = 1. - smoothstep(60., 500., camD);
        float d1 = mix(.5, fbm(vW.xz*.045), .35 + .65*near), d2 = mix(.5, fbm(vW.xz*.6), near);
        // Kudremukh: rolling grassland on the tops, dark shola forest in the folds
        vec3 grassA = vec3(.27,.40,.10), grassB = vec3(.55,.50,.18), grassC = vec3(.18,.32,.09);
        vec3 grass = mix(mix(grassA, grassB, smoothstep(.3,.8,d1)*.7 + smoothstep(1500.,1850.,vW.y/1.3*10.)*.3), grassC, smoothstep(.55,.9,d2)*.5);
        vec3 forest = mix(vec3(.025,.085,.035), vec3(.06,.15,.05), d2);
        float fm = smoothstep(.35,.7, sh.b + (d2-.5)*.2);
        vec3 rock = mix(vec3(.30,.28,.24), vec3(.44,.40,.33), d2);
        vec3 alb = mix(grass, forest, fm);
        alb = pow(alb, vec3(2.2));             // picked as screen colours; light in linear space
        alb = mix(alb, rock, smoothstep(.62,.88, slope + (d1-.5)*.15)*(1.-fm*.8));
        // moving cloud shadows
        float cs = smoothstep(.45,.75, fbm(vW.xz*.004 + vec2(uTime*.004, uTime*.0015)));
        float sunVis = mix(sh.r, 1., uHigh*.85) * (1. - cs*.55*(1.-uGloom));
        float lam = max(dot(n, normalize(uSun)), 0.);
        float ao = pow(sh.g, 1.6);
        vec3 col = alb*(pow(uAmb,vec3(2.2))*2.2*(.45+.55*n.y)*ao*(.8+uGloom*.6-uHigh*.2) + uSunCol*uSunK*2.6*lam*sunVis*(1.-uGloom*.85));
        // aerial perspective: fog thicker low down, tinted toward the sun
        float dist = length(vW - cameraPosition);
        float fogAmt = 1. - exp(-pow(dist*uFog, 1.25));
        fogAmt = clamp(fogAmt + (1.-smoothstep(0.,70.,vW.y))*.10*(1.-fogAmt)*(1.-uGloom), 0., 1.);
        vec3 vd = normalize(vW - cameraPosition);
        vec3 fc = uFogCol + uSunCol*pow(max(dot(vd, normalize(uSun)),0.),6.)*.35*(1.-uGloom);
        gl_FragColor = vec4(mix(col, pow(fc, vec3(2.2)), fogAmt), 1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  const terrain = new THREE.Mesh(tg, terrainMat); scene.add(terrain);

  // a lower skirt so the world never ends in a hard edge
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(30000, 30000).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ color: 0x55603a, fog: true })); ground.position.y = 4; scene.add(ground);

  onProgress(.7);

  // cloud sea: three slices of drifting noise, lit from the sun
  const cloudMat = (y, k) => new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { ...U, uK: { value: k } },
    vertexShader: `varying vec3 vW; void main(){ vec4 w = modelMatrix*vec4(position,1.); vW=w.xyz; gl_Position = projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `uniform float uTime,uCover,uK,uGloom,uFog; uniform vec3 uSun,uSunCol,uAmb,uFogCol; varying vec3 vW;
      float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
      float n2(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
        return mix(mix(h(i),h(i+vec2(1,0)),f.x), mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x), f.y); }
      float fbm(vec2 p){ float a=.5,s=0.; for(int i=0;i<${small ? 4 : 5};i++){ s+=a*n2(p); p=p*2.02+vec2(1.7,9.2); a*=.5; } return s; }
      void main(){
        vec2 p = vW.xz*.0042 + vec2(uTime*.006, uTime*.002) + uK*3.1;
        float d = fbm(p);
        float a = smoothstep(1.-uCover, 1.-uCover+.28, d);
        float edge = smoothstep(1.-uCover+.28, 1.-uCover, d);
        vec3 c = mix(vec3(.96,.95,.97), uSunCol*1.15, edge*.6*(1.-uGloom)) * (.75 + .3*uK);
        c = mix(c, uFogCol, uGloom*.5);
        float dist = length(vW - cameraPosition);
        float fade = exp(-pow(dist*uFog*.6, 1.4));
        // soften where the camera is inside the layer
        a *= smoothstep(2., 14., abs(cameraPosition.y - vW.y)) ;
        gl_FragColor = vec4(pow(mix(uFogCol, c, fade), vec3(2.2)), a*.92);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  const clouds = [0, 1, 2].map(k => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(9000, 9000).rotateX(-Math.PI / 2), cloudMat(0, k / 2));
    m.renderOrder = 2 + k; scene.add(m); return m;
  });

  // lights for the small things (people, drone)
  const hemi = new THREE.HemisphereLight(0xdfe7f5, 0x4a5530, 1.3); scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xffd2a0, 2.4); sun.position.copy(sunDir).multiplyScalar(100); scene.add(sun);

  // ---------- the trail ----------
  const tp = meta.trail.map(p => toWorld(p, .25));
  const trailCurve = new THREE.CatmullRomCurve3(tp, false, "centripetal");
  // re-drape the smoothed curve on the ground
  const draped = trailCurve.getSpacedPoints(600).map(v => new THREE.Vector3(v.x, hAt(v.x, v.z) + .22, v.z));
  const trail = new THREE.CatmullRomCurve3(draped, false, "centripetal");
  const tubeSeg = 900;
  const trailMesh = new THREE.Mesh(new THREE.TubeGeometry(trail, tubeSeg, .16, 5, false),
    new THREE.MeshBasicMaterial({ color: 0xfff1cf, transparent: true, opacity: .95, fog: true }));
  scene.add(trailMesh);
  const trailGlow = new THREE.Mesh(new THREE.TubeGeometry(trail, tubeSeg, .7, 6, false),
    new THREE.MeshBasicMaterial({ color: 0xffc977, transparent: true, opacity: .18, depthWrite: false, blending: THREE.AdditiveBlending, fog: true }));
  scene.add(trailGlow);
  const trailWide = new THREE.Mesh(new THREE.TubeGeometry(trail, 400, 2.6, 6, false),
    new THREE.MeshBasicMaterial({ color: 0xffd28a, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, fog: false }));
  scene.add(trailWide);
  const peak = toWorld(meta.peak);

  // checkpoints along the trail (shown in the overview)
  const cps = [.08, .38, .66, .97].map(f => {
    const g = new THREE.Group(); const p = trail.getPointAt(f); g.position.copy(p);
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(.08, .08, 3.2, 6), new THREE.MeshBasicMaterial({ color: 0x7af0bb, fog: true }));
    pole.position.y = 1.6; g.add(pole);
    const cap = new THREE.Mesh(new THREE.SphereGeometry(.35, 12, 8), new THREE.MeshBasicMaterial({ color: 0x7af0bb, fog: true }));
    cap.position.y = 3.3; g.add(cap); g.visible = false; scene.add(g); return g;
  });

  // ---------- the trekkers ----------
  const JACKETS = [0xd9433b, 0x2f6fd6, 0xf2f0ea, 0x2d8a57, 0xe0b23a, 0x7d4bc2, 0x1f2b3a, 0xd9433b, 0x3aa0c9, 0xf08a2c, 0x2f6fd6, 0xe9e2d2, 0x8a2f4a];
  const SKIN = new THREE.MeshLambertMaterial({ color: 0x8a5a3c });
  const PACK = new THREE.MeshLambertMaterial({ color: 0x2a2f2a });
  const LEGS = new THREE.MeshLambertMaterial({ color: 0x24282c });
  const bodyG = new THREE.CapsuleGeometry(.17, .38, 4, 8), headG = new THREE.SphereGeometry(.12, 10, 8),
        packG = new THREE.BoxGeometry(.26, .32, .16), legG = new THREE.CapsuleGeometry(.07, .4, 3, 6);
  const PS = 1.05;                                 // people drawn larger than life so they read from the air
  const people = JACKETS.map((c, i) => {
    const g = new THREE.Group();
    const b = new THREE.Mesh(bodyG, new THREE.MeshLambertMaterial({ color: c })); b.position.y = .82; g.add(b);
    const hd = new THREE.Mesh(headG, SKIN); hd.position.y = 1.2; g.add(hd);
    const pk = new THREE.Mesh(packG, PACK); pk.position.set(0, .9, -.14); g.add(pk);
    const l1 = new THREE.Mesh(legG, LEGS); l1.position.set(.07, .3, 0); g.add(l1);
    const l2 = l1.clone(); l2.position.x = -.07; g.add(l2);
    g.scale.setScalar(PS); g.userData = { l1, l2, k: i }; scene.add(g); return g;
  });
  const LOST = 9;                                   // the one who falls behind
  people[LOST].children[0].material.color.set(0xffb547);

  // where the lost trekker ends up: a few tens of metres down the slope beside the trail
  const LOSTF = .505;
  const lostSpot = (() => {
    const p = trail.getPointAt(LOSTF), t = trail.getTangentAt(LOSTF);
    const side = new THREE.Vector3(-t.z, 0, t.x).normalize();
    const a = p.clone().addScaledVector(side, 7), b = p.clone().addScaledVector(side, -7);
    const q = hAt(a.x, a.z) < hAt(b.x, b.z) ? a : b; q.y = hAt(q.x, q.z); return q;
  })();

  // ---------- the drone ----------
  const drone = new THREE.Group();
  {
    const dark = new THREE.MeshStandardMaterial({ color: 0x23272a, roughness: .45, metalness: .3 });
    const grey = new THREE.MeshStandardMaterial({ color: 0x8b9196, roughness: .5, metalness: .4 });
    const body = new THREE.Mesh(new THREE.BoxGeometry(.5, .14, .78), dark); drone.add(body);
    const shell = new THREE.Mesh(new THREE.SphereGeometry(.3, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2), grey);
    shell.scale.set(.85, .32, 1.25); shell.position.y = .07; drone.add(shell);
    drone.userData.rotors = [];
    [[1, 1], [1, -1], [-1, 1], [-1, -1]].forEach(([sx, sz]) => {
      const arm = new THREE.Mesh(new THREE.CylinderGeometry(.035, .035, .62, 8), dark);
      arm.rotation.z = Math.PI / 2; arm.rotation.y = Math.atan2(sz, sx) * -1;
      arm.position.set(sx * .26, .02, sz * .3); drone.add(arm);
      const motor = new THREE.Mesh(new THREE.CylinderGeometry(.07, .07, .1, 12), dark);
      motor.position.set(sx * .5, .06, sz * .52); drone.add(motor);
      const disc = new THREE.Mesh(new THREE.CircleGeometry(.32, 32), new THREE.MeshBasicMaterial({ color: 0xcfd6dc, transparent: true, opacity: .16, side: THREE.DoubleSide, depthWrite: false }));
      disc.rotation.x = -Math.PI / 2; disc.position.set(sx * .5, .12, sz * .52); drone.add(disc);
      const blade = new THREE.Mesh(new THREE.BoxGeometry(.62, .008, .05), dark);
      blade.position.copy(disc.position); drone.add(blade); drone.userData.rotors.push(blade);
      const led = new THREE.Mesh(new THREE.SphereGeometry(.03, 8, 6), new THREE.MeshBasicMaterial({ color: sz > 0 ? 0xff4b3a : 0x7af0bb }));
      led.position.set(sx * .5, 0, sz * .52); drone.add(led);
    });
    const gimbal = new THREE.Mesh(new THREE.SphereGeometry(.09, 14, 10), dark); gimbal.position.set(0, -.1, -.36); drone.add(gimbal);
    const lens = new THREE.Mesh(new THREE.CircleGeometry(.045, 16), new THREE.MeshBasicMaterial({ color: 0x0a1a2a }));
    lens.position.set(0, -.1, -.45); drone.add(lens);
  }
  scene.add(drone);

  // scan cone under the drone
  const coneH = 24;
  const cone = new THREE.Mesh(new THREE.ConeGeometry(5.5, coneH, 48, 1, true).translate(0, -coneH / 2, 0), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { uTime: U.uTime, uA: { value: 0 } },
    vertexShader: `varying float vY; void main(){ vY = -position.y/${coneH.toFixed(1)}; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `uniform float uTime,uA; varying float vY;
      void main(){ float band = smoothstep(.0,.02, .02-abs(fract(vY*1.0 - uTime*.6)-.5)*.04);
        float a = (1.-vY)*.035 + band*.35 + smoothstep(.95,1.,vY)*.12;
        gl_FragColor = vec4(vec3(.48,.94,.73)*a*uA, 1.); }`,
  }));
  // tip at the drone, opening toward the ground
  cone.position.y = -.1; drone.add(cone);

  onProgress(.9);

  // ---------- the story: camera keys, keyed to scroll (0..1) ----------
  const grpAt = p => mix(.40, .56, p);                       // the group walks up the trail while you scroll
  const lead = p => trail.getPointAt(grpAt(p));
  const off = (v, x, y, z) => v.clone().add(new THREE.Vector3(x, y, z));
  const P0 = peak;
  const T = f => trail.getPointAt(f);
  const lostP = lostSpot;
  // each key: p, camera position, look-at point
  const KEYS = () => [
    [0.00, off(P0, -330, 70, 300), off(P0, 30, 10, -40)],          // above the cloud sea at dawn, the summit ahead
    [0.10, off(P0, -190, 40, 220), off(T(.55), 0, 0, 0)],
    [0.20, off(T(.47), -40, 30, 55), off(T(.5), 0, 2, 0)],          // down through the cloud to the trail
    [0.30, off(T(.48), -14, 9, 18), off(lead(.3), 0, 1.5, 0)],      // thirteen set out
    [0.40, off(T(.49), -10, 12, 26), off(lead(.4), 0, 1, 0)],      // cloud closes in
    [0.50, off(lostP, -9, 7, 12), off(lostP, 0, 1, 0)],            // one falls behind
    [0.60, off(T(.47), -28, 22, 30), off(T(.51), 0, 4, 0)],        // the drone arrives
    [0.70, off(T(.52), -6, 34, 14), off(T(.52), 0, 0, 0)],         // scan and count
    [0.80, off(lostP, -5, 30, 10), off(lostP, 0, 0, 0)],           // found
    [0.90, off(P0, -60, 520, 560), off(P0, 40, 0, 60)],            // the whole trail at a glance
    [1.00, off(P0, -420, 150, 520), off(P0, 0, 20, 0)],
  ];
  let keys = KEYS();
  const posCurve = new THREE.CatmullRomCurve3(keys.map(k => k[1]), false, "centripetal", .5);
  const lookCurve = new THREE.CatmullRomCurve3(keys.map(k => k[2]), false, "centripetal", .5);
  function camAt(p) {
    let i = 0; while (i < keys.length - 2 && p > keys[i + 1][0]) i++;
    const t = clamp((p - keys[i][0]) / (keys[i + 1][0] - keys[i][0]));
    const e = mix(t, smooth(t), .6);                          // ease into each key so the camera settles while the words read
    const u = (i + e) / (keys.length - 1);
    const pos = posCurve.getPoint(u), look = lookCurve.getPoint(u);
    const g = hAt(pos.x, pos.z) + 3; if (pos.y < g) pos.y = g; // never under the ground
    return [pos, look];
  }

  // weather and light along the story
  const W = [ // p, cover, fog, gloom, sunK, cloudY
    [0.00, .55, .0006, 0, 1.7, 132], [0.14, .55, .0007, 0, 1.6, 132], [0.24, .40, .0012, .05, 1.4, 140],
    [0.36, .42, .0018, .25, 1.1, 150], [0.44, .78, .006, .85, .6, 168], [0.56, .74, .0055, .8, .6, 168],
    [0.66, .55, .003, .45, .9, 150], [0.82, .35, .0012, .1, 1.2, 132], [0.92, .28, .00032, 0, 1.25, 112], [1.0, .38, .00045, 0, 1.3, 118],
  ];
  function weather(p) {
    let i = 0; while (i < W.length - 2 && p > W[i + 1][0]) i++;
    const t = smooth(clamp((p - W[i][0]) / (W[i + 1][0] - W[i][0]))), a = W[i], b = W[i + 1];
    return a.map((v, k) => mix(v, b[k], t));
  }
  const fogDawn = new THREE.Color(.78, .70, .64), fogGrey = new THREE.Color(.66, .69, .71);

  // ---------- overlay: rings and count ----------
  const ringsEl = $("#rings"), countEl = $("#count"), countN = $("#countN"), countL = $("#countL");
  const ringEls = people.map((_, i) => { const e = document.createElement("i"); if (i === LOST) e.className = "lost"; ringsEl.appendChild(e); return e; });
  const beats = [...document.querySelectorAll(".beat")];
  const v3 = new THREE.Vector3();

  // ---------- loop ----------
  let target = 0, p = 0, last = performance.now();
  const film = $("#film");
  const read = () => { const r = film.getBoundingClientRect(); target = clamp(-r.top / (r.height - innerHeight)); };
  addEventListener("scroll", read, { passive: true }); read(); p = target;
  addEventListener("resize", () => { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); });
  renderer.setSize(innerWidth, innerHeight, false);

  function frame(now) {
    const dt = Math.min(.05, (now - last) / 1000); last = now;
    U.uTime.value += dt;
    p += (target - p) * (reduce ? 1 : 1 - Math.pow(.0009, dt));   // a soft, camera-like follow

    // weather
    const [, cover, fogD, gloom, sunK, cy] = weather(p);
    U.uCover.value = cover; U.uFog.value = fogD; U.uGloom.value = gloom; U.uSunK.value = sunK;
    U.uFogCol.value.copy(fogDawn).lerp(fogGrey, gloom);
    // the sun climbs as the morning goes on
    const high = smooth(clamp((p - .6) / .3)); U.uHigh.value = high;
    const el = mix(.157, .62, high), az = mix(1.257, 1.9, high);
    U.uSun.value.set(Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el));
    sun.position.copy(U.uSun.value).multiplyScalar(100);
    U.uSunCol.value.setRGB(1.0, mix(.78, .93, high), mix(.55, .82, high));
    fog.color.copy(U.uFogCol.value); fog.density = fogD * .9;
    clouds.forEach((c, k) => c.position.y = cy + k * 5);
    sun.intensity = 2.4 * (1 - gloom * .7); hemi.intensity = 1.3 - gloom * .3;

    // camera
    const [pos, look] = camAt(p);
    camera.position.copy(pos); camera.lookAt(look);

    // trail draws itself as we come down to it, and glows again in the overview
    const draw = clamp((p - .12) / .16);
    const idx = trailMesh.geometry.index.count, gidx = trailGlow.geometry.index.count;
    const n = Math.floor(draw * tubeSeg) * 5 * 6;
    trailMesh.geometry.setDrawRange(0, Math.min(idx, n)); trailGlow.geometry.setDrawRange(0, Math.min(gidx, Math.floor(draw * tubeSeg) * 6 * 6));
    trailGlow.material.opacity = .18;
    trailWide.material.opacity = .55 * smooth(clamp((p - .84) / .06));
    cps.forEach(c => { c.visible = p > .82; c.scale.setScalar(mix(1, 7, smooth(clamp((p - .84) / .06)))); });

    // people walk; one drifts off the trail as the cloud comes in
    const gf = grpAt(p);
    people.forEach((g, i) => {
      const f = clamp(gf - i * .0011, .001, .999);
      let q = trail.getPointAt(f).clone();
      if (i === LOST) {
        const away = smooth(clamp((p - .42) / .08));
        const base = trail.getPointAt(Math.min(f, LOSTF));
        q = base.lerp(lostSpot, away); q.y = hAt(q.x, q.z);
      } else q.y = hAt(q.x, q.z);
      const ta = trail.getTangentAt(f);
      g.position.copy(q); g.rotation.y = Math.atan2(ta.x, ta.z);
      const sw = Math.sin(U.uTime.value * 6 + i) * .35 * (i === LOST && p > .46 ? 0 : 1);
      g.userData.l1.rotation.x = sw; g.userData.l2.rotation.x = -sw;
      if (i === LOST && p > .48) g.rotation.z = mix(0, 1.2, smooth(clamp((p - .48) / .04)));   // sat down, hurt
      else g.rotation.z = 0;
    });

    // drone: hovering near the camera at first, then flying the trail and finding the one missing
    const hover = Math.sin(U.uTime.value * 1.6) * .06;
    let dp, dl;
    if (p < .14) { // foreground hero shot, just ahead of the camera
      const fwd = v3.copy(look).sub(pos).normalize();
      const right = new THREE.Vector3().crossVectors(fwd, camera.up).normalize();
      dp = pos.clone().addScaledVector(fwd, small ? 4.2 : 3.6).addScaledVector(right, small ? .5 : 1.05).add(new THREE.Vector3(0, -.55 + hover, 0));
      dl = dp.clone().add(fwd);
    } else if (p < .56) {
      dp = new THREE.Vector3(0, -999, 0); dl = dp.clone();   // away out of shot
    } else {
      const k = smooth(clamp((p - .56) / .1));
      const over = T(.52).clone(); over.y += 18;
      const into = off(T(.45), -30, 30, 40);
      dp = into.lerp(over, k);
      const findK = smooth(clamp((p - .74) / .06));
      const overLost = lostP.clone(); overLost.y += 14;
      dp.lerp(overLost, findK); dp.y += hover;
      dl = (findK > .01 ? lostP : T(.53)).clone();
    }
    drone.position.copy(dp);
    drone.lookAt(dl.x, dp.y, dl.z); drone.rotateY(Math.PI);   // nose forward
    drone.rotation.x += .06;
    drone.userData.rotors.forEach((r, k) => r.rotation.y += (k % 2 ? 1 : -1) * dt * 60);
    cone.material.uniforms.uA.value = smooth(clamp((p - .64) / .04)) * (1 - smooth(clamp((p - .84) / .04)));
    cone.scale.setScalar(p > .74 ? .7 : 1);

    // rings and the count
    const w = innerWidth, h = innerHeight;
    const scanned = p < .66 ? 0 : Math.round(clamp((p - .66) / .07) * 12);
    const found = p > .78;
    people.forEach((g, i) => {
      const e = ringEls[i];
      v3.copy(g.position); v3.y += 1.2 * PS; v3.project(camera);
      const vis = v3.z < 1 && Math.abs(v3.x) < 1.1 && Math.abs(v3.y) < 1.1;
      const on = i === LOST ? found : (i < LOST ? i : i - 1) < scanned && p < .86;
      e.style.transform = `translate(${(v3.x * .5 + .5) * w}px, ${(-v3.y * .5 + .5) * h}px)`;
      e.classList.toggle("on", vis && on && p < .86);
    });
    const shown = scanned + (found ? 1 : 0);
    countN.textContent = shown;
    countL.textContent = found ? "of 13 · everyone found" : (scanned >= 12 ? "of 13 · one missing" : "of 13 seen");
    countEl.classList.toggle("alert", scanned >= 12 && !found);
    countEl.style.opacity = clamp((p - .655) / .015) * clamp((.87 - p) / .02);

    // words
    beats.forEach(b => {
      const i = +b.dataset.in, o = +b.dataset.out, f = .02;
      const op = clamp((p - i) / f) * clamp((o - p) / f);
      b.style.opacity = op; b.style.transform = `translateY(${(1 - op) * 16}px)`;
      b.style.visibility = op > 0 ? "visible" : "hidden";
    });
    $("#hint").style.opacity = 1 - clamp(p / .02);

    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  onProgress(1);
  requestAnimationFrame(frame);
}
