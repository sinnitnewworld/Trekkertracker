/* Trekker Tracker: the 3D trail on the home page (A-Frame). An illustration, not real data.
   Everything is made in code: terrain, trail, checkpoints, trees, trekkers, drone and its scan cone, an alert.
   The page scroll picks the "stage" (window.TT_STAGE) and the camera glides to it. */
(function () {
  const THREE = AFRAME.THREE;
  const reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const rand = (s => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; })(7);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const mix = (a, b, k) => a + (b - a) * k;

  function H(x, z) {  // ground height
    const n = Math.sin(x * .055 + 1.2) * 4 + Math.sin(z * .07 - .4) * 3.2 + Math.sin((x + z) * .11) * 2 +
      Math.sin(x * .19) * Math.sin(z * .17) * 1.4;
    return n + Math.max(0, -z - 5) * .34 + Math.pow(Math.abs(x) / 90, 2) * 14 - 4;
  }
  const STOPS = [[0, "#4b7a43"], [5, "#6a9150"], [11, "#8d9460"], [17, "#8f8579"], [24, "#efefea"]].map(
    ([h, c]) => [h, new THREE.Color(c)]);
  function ground(y, out) {
    for (let i = 1; i < STOPS.length; i++) if (y <= STOPS[i][0] || i === STOPS.length - 1) {
      const [h0, c0] = STOPS[i - 1], [h1, c1] = STOPS[i];
      return out.copy(c0).lerp(c1, clamp((y - h0) / (h1 - h0), 0, 1));
    }
  }

  AFRAME.registerComponent("tt-world", {
    init() {
      const scene = this.el.object3D, V3 = THREE.Vector3;
      this.t = 0; this.alert = 0; this.uA = .1; this.uB = .38; this.freezeU = 0;
      this.look = new V3(5, 6, -5);
      this.aim = new THREE.Matrix4(); this.up = new V3(0, 1, 0); this.tmp = new V3(); this.drone = new V3(0, 30, 0);

      // Light: low warm sun from the left, cool sky fill.
      scene.add(new THREE.HemisphereLight(0xcfe0ff, 0x6b5a46, 1.25));
      const sun = new THREE.DirectionalLight(0xffd9a8, 2.1); sun.position.set(-80, 70, 50); scene.add(sun);

      // Sky: dusk gradient (the fog colour matches its horizon).
      const sky = new THREE.Mesh(new THREE.SphereGeometry(700, 24, 16), new THREE.ShaderMaterial({
        side: THREE.BackSide, depthWrite: false, fog: false,
        vertexShader: "varying float vY; void main(){ vY = normalize(position).y; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }",
        fragmentShader: "varying float vY; void main(){ vec3 top = vec3(.10,.19,.34), mid = vec3(.55,.52,.62), hor = vec3(.97,.74,.55);" +
          " vec3 c = mix(hor, mid, smoothstep(0.,.18,vY)); c = mix(c, top, smoothstep(.12,.7,vY)); gl_FragColor = vec4(c,1.);" +
          "\n#include <colorspace_fragment>\n }"}));
      sky.renderOrder = -1000; sky.material.depthTest = false; sky.frustumCulled = false;  // always drawn first, behind everything
      scene.add(sky);

      // Terrain, faceted and coloured by height.
      const g = new THREE.PlaneGeometry(300, 300, 150, 150); g.rotateX(-Math.PI / 2);
      const p = g.attributes.position, col = new Float32Array(p.count * 3), c = new THREE.Color();
      for (let i = 0; i < p.count; i++) {
        const x = p.getX(i), z = p.getZ(i), y = H(x, z);
        p.setY(i, y); ground(y + (rand() - .5) * 1.4, c); col.set([c.r, c.g, c.b], i * 3);
      }
      g.setAttribute("color", new THREE.BufferAttribute(col, 3)); g.computeVertexNormals();
      scene.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true })));

      // The trail: a smooth curve that follows the ground.
      const flat = new THREE.CatmullRomCurve3([[-62, 62], [-42, 44], [-18, 46], [2, 26], [14, 6], [36, -4], [52, -24],
        [40, -46], [18, -58]].map(([x, z]) => new V3(x, 0, z)));
      const pts = flat.getPoints(240).map(q => new V3(q.x, H(q.x, q.z) + .25, q.z));
      this.curve = new THREE.CatmullRomCurve3(pts);
      const tube = new THREE.Mesh(new THREE.TubeGeometry(this.curve, 400, .5, 6),
        new THREE.MeshBasicMaterial({ color: 0xf6e6bd }));
      tube.scale.y = .35; tube.position.y = -.05; scene.add(tube);

      // Checkpoints: a gate with a glowing top bar.
      [.17, .5, .83].forEach(u => {
        const P = this.curve.getPointAt(u), T = this.curve.getTangentAt(u), gate = new THREE.Group();
        const post = new THREE.CylinderGeometry(.22, .22, 5, 8), pm = new THREE.MeshLambertMaterial({ color: 0xeaf2ec });
        [-2.6, 2.6].forEach(s => { const m = new THREE.Mesh(post, pm); m.position.set(s, 2.5, 0); gate.add(m); });
        const bar = new THREE.Mesh(new THREE.BoxGeometry(5.6, .5, .5), new THREE.MeshBasicMaterial({ color: 0x7dffc4 }));
        bar.position.y = 5.1; gate.add(bar);
        gate.position.copy(P); gate.position.y -= .1; gate.rotation.y = Math.atan2(T.x, T.z); scene.add(gate);
      });

      // Trees on the lower slopes, away from the trail.
      const near = pts.filter((_, i) => i % 3 === 0), cone = new THREE.ConeGeometry(1.5, 4.6, 7);
      const trees = new THREE.InstancedMesh(cone, new THREE.MeshLambertMaterial({ flatShading: true }), 420);
      const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), tc = new THREE.Color(); let n = 0;
      for (let tries = 0; tries < 3000 && n < 420; tries++) {
        const x = (rand() - .5) * 260, z = (rand() - .5) * 240, y = H(x, z);
        if (y > 13 || y < -3.5 || near.some(a => (a.x - x) ** 2 + (a.z - z) ** 2 < 36)) continue;
        const s = .8 + rand() * 1.1;
        m4.compose(new V3(x, y + 2.2 * s, z), q, new V3(s, s * (.9 + rand() * .5), s));
        trees.setMatrixAt(n, m4); trees.setColorAt(n, tc.setHSL(.33 + rand() * .06, .38, .18 + rand() * .1)); n++;
      }
      trees.count = n; scene.add(trees);

      // Trekkers: group A (amber), group B (teal) with one straggler.
      const mk = color => {
        const grp = new THREE.Group(), mat = new THREE.MeshLambertMaterial({ color });
        const b = new THREE.Mesh(new THREE.CylinderGeometry(.3, .36, 1.2, 8), mat); b.position.y = .6;
        const h = new THREE.Mesh(new THREE.SphereGeometry(.3, 8, 6), mat); h.position.y = 1.5;
        grp.add(b, h); grp.userData.mat = mat; scene.add(grp); return grp;
      };
      this.people = [];
      for (let i = 0; i < 6; i++) this.people.push({ g: "A", du: -i * .0055, lat: (i % 2 ? .9 : -.9), mesh: mk(0xffa63d) });
      for (let i = 0; i < 5; i++) this.people.push({ g: "B", du: -i * .0055, lat: (i % 2 ? -.9 : .9), mesh: mk(0x35d6c3),
        strag: i === 4 });
      this.strag = this.people.find(x => x.strag); this.strag.du = -.012;

      // Drone, its scan cone and the ring it makes on the ground.
      const d = this.droneObj = new THREE.Group(), dm = new THREE.MeshLambertMaterial({ color: 0x2b3a35 });
      d.add(new THREE.Mesh(new THREE.BoxGeometry(1.6, .5, 1.6), dm));
      this.rotors = [];
      [[-1.1, -1.1], [1.1, -1.1], [-1.1, 1.1], [1.1, 1.1]].forEach(([x, z]) => {
        const r = new THREE.Mesh(new THREE.CylinderGeometry(.75, .75, .06, 16), new THREE.MeshBasicMaterial({ color: 0xdfe9e4,
          transparent: true, opacity: .55 }));
        r.position.set(x, .35, z); d.add(r); this.rotors.push(r);
      });
      const lamp = new THREE.Mesh(new THREE.SphereGeometry(.22, 8, 6), new THREE.MeshBasicMaterial({ color: 0xff4d4d }));
      lamp.position.set(0, -.35, .85); d.add(lamp);
      d.scale.setScalar(1.6); scene.add(d);
      this.R = 10;
      this.cone = new THREE.Mesh(new THREE.ConeGeometry(this.R, 1, 36, 1, true), new THREE.MeshBasicMaterial({ color: 0x7dffc4,
        transparent: true, opacity: .13, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
      scene.add(this.cone);
      this.ring = new THREE.Mesh(new THREE.RingGeometry(this.R - .3, this.R, 56).rotateX(-Math.PI / 2),
        new THREE.MeshBasicMaterial({ color: 0x7dffc4, transparent: true, opacity: .75, side: THREE.DoubleSide }));
      scene.add(this.ring);

      // Detection brackets, one per trekker, drawn only inside the scan ring.
      const edge = new THREE.EdgesGeometry(new THREE.PlaneGeometry(1.7, 2.9));
      this.people.forEach(o => { o.box = new THREE.LineSegments(edge, new THREE.LineBasicMaterial({ color: 0x7dffc4 }));
        o.box.visible = false; scene.add(o.box); });

      // Alert marker over the straggler.
      this.beacon = new THREE.Mesh(new THREE.RingGeometry(1.6, 2.1, 40).rotateX(-Math.PI / 2),
        new THREE.MeshBasicMaterial({ color: 0xff3b30, transparent: true, opacity: .9, side: THREE.DoubleSide }));
      this.beam = new THREE.Mesh(new THREE.CylinderGeometry(.12, .12, 26, 8), new THREE.MeshBasicMaterial({ color: 0xff3b30,
        transparent: true, opacity: .55 }));
      this.beacon.visible = this.beam.visible = false; scene.add(this.beacon, this.beam);

      this.rig = document.getElementById("rig").object3D; this.cam = document.getElementById("cam").object3D;
      window.dispatchEvent(new Event("tt-ready"));
    },

    place(o, u, lat, out) {  // a point beside the trail at u, `lat` metres to the side, on the ground
      const P = this.curve.getPointAt(clamp(u, .001, .999)), T = this.curve.getTangentAt(clamp(u, .001, .999));
      out.set(P.x - T.z * lat, 0, P.z + T.x * lat); out.y = H(out.x, out.z) + .1; return out;
    },

    tick(_, dtms) {
      const dt = Math.min(dtms / 1000, .1), stage = window.TT_STAGE | 0; this.t += dt;
      const sp = reduce ? .0008 : .0034;
      this.uA += sp * dt; this.uB += sp * dt; if (this.uA > .92) this.uA = .06; if (this.uB > .92) this.uB = .06;

      // The alert comes up in stages 3 and 4 and goes away again after that.
      const want = stage === 3 || stage === 4 ? 1 : 0;
      this.alert = clamp(this.alert + Math.sign(want - this.alert) * dt * .6, 0, 1);
      if (this.alert === 0) this.freezeU = this.uB + this.strag.du;

      const alertCol = new THREE.Color(0xffd84a).lerp(new THREE.Color(0xff3b30), this.alert);
      const s = clamp(this.rig.position.distanceTo(this.look) / 34, 1, 3.2);  // keep people visible from far away
      const out = new THREE.Vector3();
      this.people.forEach(o => {
        const base = o.g === "A" ? this.uA : this.uB;
        let u = base + o.du, lat = o.lat;
        if (o.strag) { u = mix(u, this.freezeU, this.alert); lat = o.lat + -17 * this.alert; }
        this.place(o, u, lat, out); o.mesh.position.copy(out); o.mesh.scale.setScalar(1.7 * s * (o.strag ? 1 + .7 * this.alert : 1));
        o.pos = o.mesh.position;
        if (o.strag) o.mesh.userData.mat.color.copy(this.alert > 0 ? alertCol : new THREE.Color(0x35d6c3));
      });

      // The drone hovers over group B and swings to the straggler when the alert is up.
      const centre = this.place(null, this.uB - .012, 0, new THREE.Vector3());
      const tgt = centre.lerp(this.strag.pos, this.alert);
      tgt.x += Math.cos(this.t * .35) * 3; tgt.z += Math.sin(this.t * .35) * 3;
      const gy = H(tgt.x, tgt.z);
      this.drone.lerp(this.tmp.set(tgt.x, gy + 14, tgt.z), 1 - Math.exp(-dt * 1.4));
      const dr = this.drone; this.droneObj.position.copy(dr);
      this.droneObj.rotation.y = this.t * .2; this.rotors.forEach(r => r.rotation.y += dt * 40);
      const g0 = H(dr.x, dr.z), hgt = Math.max(2, dr.y - g0);
      this.cone.scale.set(1, hgt, 1); this.cone.position.set(dr.x, g0 + hgt / 2, dr.z); this.cone.rotation.x = Math.PI;
      this.ring.position.set(dr.x, g0 + .35, dr.z);

      this.people.forEach(o => {
        const inside = Math.hypot(o.pos.x - dr.x, o.pos.z - dr.z) < this.R;
        o.box.visible = inside; if (!inside) return;
        o.box.position.set(o.pos.x, o.pos.y + 1.6 * 1.7 * s, o.pos.z); o.box.scale.setScalar(1.7 * s);
        o.box.quaternion.copy(this.cam.getWorldQuaternion(new THREE.Quaternion()));
        o.box.material.color.set(o.strag && this.alert > .3 ? 0xff3b30 : 0x7dffc4);
      });
      const on = this.alert > .02, sp0 = this.strag.pos;
      this.beacon.visible = this.beam.visible = on;
      if (on) {
        const k = (this.t * 1.2) % 1;
        this.beacon.position.set(sp0.x, sp0.y + .3, sp0.z); this.beacon.scale.setScalar(1 + k * 2.4 * s);
        this.beacon.material.opacity = (1 - k) * this.alert;
        this.beam.position.set(sp0.x, sp0.y + 13, sp0.z); this.beam.material.opacity = .55 * this.alert;
      }

      // Camera: glide to the shot for this stage.
      const L = new THREE.Vector3(), wob = Math.sin(this.t * .06) * 6, want3 = new THREE.Vector3();
      const shots = [
        () => { want3.set(-88 + wob, 44, 86); L.set(6, 7, -6); },
        () => { want3.set(-34 + wob, 30, 66); L.set(8, 7, 18); },
        () => { want3.set(dr.x - 17, dr.y + 3, dr.z + 22); L.set(dr.x, g0 + 1, dr.z); },
        () => { const q = this.strag.pos; want3.set(q.x + 14, q.y + 38, q.z + 24); L.copy(q).setY(q.y + 2); },
        () => { want3.set(78 + wob, 38, 62); L.set(0, 6, -6); },
        () => { want3.set(-24 + wob, 62, 104); L.set(12, 8, -24); }];
      const dbg = window.TT_DEBUG_SHOT;  // for testing: { pos: [x, y, z], look: [x, y, z] } sets the camera directly
      if (dbg) { want3.fromArray(dbg.pos); L.fromArray(dbg.look); } else (shots[clamp(stage, 0, shots.length - 1)])();
      if (!dbg && innerHeight > innerWidth * 1.1) L.y -= want3.distanceTo(L) * .15;  // portrait: the text card covers the lower half, so lift the subject
      const k = reduce || dbg ? 1 : 1 - Math.exp(-dt * 1.5);
      this.rig.position.lerp(want3, k); this.look.lerp(L, k);
      if (!this.el.is("vr-mode")) {  // aim: a camera looks down its -z, so build the view matrix, don't use Object3D.lookAt
        this.cam.quaternion.setFromRotationMatrix(this.aim.lookAt(this.rig.position, this.look, this.up));
      }
    }
  });
})();
