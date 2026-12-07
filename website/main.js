/* Trekker Tracker website: scroll-driven scenes. No libraries.
   Each .scene is tall; its .stage sticks to the screen while you scroll through it,
   and the scene's progress (0 to 1) drives what happens on the stage. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const seg = (p, a, b) => clamp((p - a) / (b - a));
  const ease = t => t < .5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
  const NS = "http://www.w3.org/2000/svg";
  const svgEl = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; };
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const scenes = $$(".scene").map(el => { el.style.setProperty("--h", el.dataset.h); return { el, id: el.id, stage: $(".stage", el), p: -1 }; });
  const byId = Object.fromEntries(scenes.map(s => [s.id, s]));

  /* Photos fill their stage like object-fit: cover, but keep a chosen point in view,
     and can zoom towards that point without the boxes drawn on them drifting. */
  const medias = $$(".stage .media").map(el => ({ el, iw: +el.dataset.w, ih: +el.dataset.h, fx: +el.dataset.fx, fy: +el.dataset.fy }));
  function layoutMedia(m) {
    const st = m.el.parentElement, W = st.clientWidth, H = st.clientHeight;
    const s = Math.max(W / m.iw, H / m.ih), w = m.iw * s, h = m.ih * s;
    const x = clamp(W / 2 - m.fx * w, W - w, 0), y = clamp(H / 2 - m.fy * h, H - h, 0);
    Object.assign(m.el.style, { width: w + "px", height: h + "px", left: x + "px", top: y + "px", transformOrigin: `${m.fx * w}px ${m.fy * h}px` });
  }
  const zoom = (id, z) => { const m = medias.find(m => m.el.closest(".scene").id === id); if (m) m.el.style.transform = `scale(${z})`; return m; };

  /* Detection boxes, as found in the two photos (pixel boxes in each photo). */
  function drawBoxes(svg, boxes, labels) {
    return boxes.map(([x1, y1, x2, y2, kind, lab]) => {
      const g = svgEl("g", { class: "b" + (kind ? " grp" : "") }, svg);
      svgEl("title", {}, g).textContent = kind ? "group of people" : "person";
      svgEl("rect", { x: x1, y: y1, width: x2 - x1, height: y2 - y1, rx: 3 }, g);
      if (labels && lab) {
        const t = kind ? "group" : "person", w = t.length * 12.5 + 14;
        svgEl("rect", { class: "lab", x: x1, y: y1 - 30, width: w, height: 28, rx: 4 }, g);
        svgEl("text", { x: x1 + 7, y: y1 - 9 }, g).textContent = t;
      }
      return { g, top: y1, grp: !!kind };
    });
  }
  const heroBoxes = drawBoxes($("#hero .boxes"), [
    [937, 1270, 1000, 1438, 0, 1], [1000, 1277, 1040, 1405], [972, 1283, 998, 1425], [1050, 1276, 1098, 1410, 0, 1], [1130, 1280, 1195, 1398, 0, 1],
    [1688, 1302, 1716, 1377, 0, 1], [1719, 1303, 1742, 1367], [1312, 1037, 1348, 1058, 1, 1], [1505, 1023, 1550, 1055, 1, 1]], true);
  const ridgeBoxes = drawBoxes($("#drone .boxes"), [
    [428, 73, 450, 143], [410, 114, 434, 188], [371, 156, 399, 227], [383, 214, 413, 317], [320, 252, 354, 342],
    [351, 278, 383, 343], [319, 304, 364, 394], [377, 323, 418, 432], [333, 342, 372, 400], [322, 381, 400, 651]], false);

  /* Step 1: the route, drawn bottom to top. */
  const pan = $("#plan .pan"), routeSvg = $("#plan .route"), trail = $("#plan .trail"), glow = $("#plan .trail-glow"), head = $("#plan .head");
  const L = trail.getTotalLength();
  [trail, glow].forEach(p => { p.style.strokeDasharray = L; p.style.strokeDashoffset = L; });
  const along = (x, y) => { let best = 0, bd = 1e9; for (let l = 0; l <= L; l += 4) { const q = trail.getPointAtLength(l), d = (q.x - x) ** 2 + (q.y - y) ** 2; if (d < bd) { bd = d; best = l; } } return best; };
  const cps = [[292, 1180, "Forest gate"], [410, 795, "CP 1 · Rock bend"], [212, 590, "CP 2 · Ridge"], [470, 150, "Summit"]].map(([x, y, name]) => {
    const d = document.createElement("div"); d.className = "cp-h" + (x > 400 ? " flip" : "");
    d.innerHTML = `<svg viewBox="-14 -14 28 28" width="28" height="28" aria-hidden="true"><circle r="9"/></svg><span>${name}</span>`;
    d.style.left = (x / 675 * 100) + "%"; d.style.top = (y / 1200 * 100) + "%"; pan.appendChild(d);
    return { d, at: along(x, y) };
  });
  const planItems = $$("#planList li");
  function layoutPan() {
    const st = pan.parentElement, W = st.clientWidth, H = st.clientHeight;
    const w = Math.max(W, H * 1.7 * 675 / 1200);
    pan.style.width = w + "px"; pan.style.height = (w * 1200 / 675) + "px";
    const u = 675 / w; $(".zone-t", routeSvg).style.fontSize = (13 * u) + "px";
    trail.style.strokeWidth = 4.5 * u; glow.style.strokeWidth = 16 * u; head.setAttribute("r", 7 * u);
    pan._W = W; pan._H = H; pan._w = w;
  }

  /* Step 2: the guide's phone. */
  const codes = ["Mp4QP-8R9X9mTBD8", "GldMY-9RJObHsgAt", "Oh80K-zPZHcI4k8a", "Tu36u-1VTxp3LQkS", "MFXLc-qpX3XC24nn", "IdAMX-ynjDebDdLy"];
  const bands = codes.map((c, i) => { const r = document.createElement("div"); r.className = "band"; r.innerHTML = `<span>${i < 5 ? "Trekker " + (i + 1) : "Guide 1"}</span><code>${c}</code><i>✓</i>`; $("#bands").appendChild(r); return r; });

  /* Step 4: the radio script. */
  const script = "Ground team, this is control. Incident 0001.\nG-1 is one person short near Checkpoint 2.\nLast seen on drone 1 at 06:58.\nConfirm when you are on the way.";

  /* The offline diagram. */
  const links = $$("#offline .links path"), pulses = $$("#offline .pulses circle"), nodes = $$("#offline .nodes > g");
  links.forEach(p => { const l = p.getTotalLength(); p._l = l; if (!p.classList.contains("cloud")) p.style.setProperty("--len", l); });

  /* Scene updates: p is the progress through the scene, from 0 to 1. */
  const set = (el, on, cls = "on") => el && el.classList.toggle(cls, !!on);
  const fade = (el, o, dy = 0) => { el.style.opacity = o; if (dy) el.style.translate = `0 ${dy}px`; };
  const update = {
    hero(p) {
      zoom("hero", 1.02 + .16 * ease(seg(p, 0, .7)));
      const c = seg(p, .08, .24); fade($("#hero .hero-copy"), 1 - c, -40 * c); fade($("#hero .scrollhint"), 1 - seg(p, 0, .06));
      fade($("#hero .hud"), seg(p, .24, .3));
      let n = 0, g = 0;
      heroBoxes.forEach((b, i) => { const on = p > .3 + i * .035; set(b.g, on); if (on) b.grp ? g++ : n++; });
      $("#heroCount").textContent = n; $("#heroGroups").textContent = g;
      fade($("#hero .hero-cap"), seg(p, .66, .74), 16 * (1 - seg(p, .66, .74)));
    },
    problem(p) {
      zoom("problem", 1 + .12 * p);
      const ls = $$("#problem .line");
      ls.forEach((l, i) => { const on = p > .06 + i * .16; set(l, on); set(l, on && i < ls.length - 1 && p > .06 + (i + 1) * .16, "past"); });
    },
    plan(p) {
      const t = ease(seg(p, .04, .86)), drawn = L * t;
      trail.style.strokeDashoffset = glow.style.strokeDashoffset = L - drawn;
      const q = trail.getPointAtLength(drawn), k = pan._w / 675;
      head.setAttribute("cx", q.x); head.setAttribute("cy", q.y); head.style.opacity = t > 0 && t < 1 ? 1 : 0;
      const hx = q.x * k, hy = q.y * k, ph = pan._w * 1200 / 675;
      const tx = clamp(pan._W * (pan._W > 900 ? .62 : .5) - hx, pan._W - pan._w, 0), ty = clamp(pan._H * .45 - hy, pan._H - ph, 0);
      pan.style.transform = `translate3d(${tx}px,${ty}px,0)`;
      let placed = 0; cps.forEach(c => { const on = drawn >= c.at - 2 && t > 0; set(c.d, on); placed += on; });
      set(routeSvg, p > .55, "zon");
      [t > .02, placed >= 2, p > .55, p > .9].forEach((on, i) => set(planItems[i], on));
    },
    checkin(p) {
      zoom("checkin", 1 + .1 * p);
      const tr = Math.round(5 * seg(p, .1, .3)), gd = p > .32 ? 1 : 0;
      $("#cTrek").textContent = tr; $("#cGuide").textContent = gd;
      let nb = 0; bands.forEach((b, i) => { const on = p > .36 + i * .06; set(b, on); nb += on; });
      $("#ckN").textContent = tr + gd;
      set($("#ckBtn"), p > .76 && p < .8, "press"); set($("#ckToast"), p > .79);
      const sent = p > .86; set($("#sent"), sent, "sent"); $("#sent").textContent = sent ? "Sent to station" : "Saved on phone";
    },
    drone(p) {
      const m = zoom("drone", 1 + 1.6 * ease(seg(p, 0, .34)));
      fade(m.el, 1 - seg(p, .26, .36)); fade($("#drone .shade"), 1 - seg(p, .26, .36));
      const c1 = seg(p, .14, .24); fade($("#droneCard1"), 1 - c1, -30 * c1);
      const fw = $(".feed-wrap"), f = seg(p, .3, .38); fade(fw, f); fw.style.scale = .94 + .06 * f; set(fw, f > .5, "live");
      const s = seg(p, .38, .6), fh = $("#feed").clientHeight;
      $("#scan").style.transform = `translateY(${s * (fh + 130) - 130}px)`; $("#scan").style.opacity = s > 0 && s < 1 ? 1 : 0;
      let n = 0; ridgeBoxes.forEach(b => { const on = s * 1030 > b.top + 40; set(b.g, on); n += on; });
      $("#seen").textContent = n; set($("#miss"), p > .62);
      const c2 = seg(p, .63, .71); fade($("#droneCard2"), c2, 24 * (1 - c2));
    },
    alert(p) {
      const a = p > .08; set($("#aCard"), a); set($("#aCount"), a); $("#aCount").textContent = a ? 1 : 0;
      set($("#inc"), p > .2);
      $("#script").textContent = script.slice(0, Math.round(script.length * seg(p, .22, .55)));
      $$("#prog li").forEach((li, i) => { set(li, p > [.21, .6, .7, .8, .9][i]); li.classList.toggle("last", i === 4); });
    },
    offline(p) {
      zoom("offline", 1 + .08 * p);
      set(nodes[4], p > .05);
      links.forEach((l, i) => { if (!l.classList.contains("cloud")) l.style.strokeDashoffset = l._l * (1 - seg(p, .12 + i * .1, .3 + i * .1)); });
      nodes.slice(0, 4).forEach((n, i) => set(n, p > .22 + i * .1)); set(nodes[5], p > .62);
      links[4].style.opacity = seg(p, .6, .7);
      $("#offline .pulses").style.display = p > .6 ? "" : "none";
    }
  };

  /* Data flowing into the station along each link, once the diagram is complete. */
  function pulsesTick(t) {
    pulses.forEach((c, i) => {
      const l = links[i], k = ((t / 1600 + i * .27) % 1), q = l.getPointAtLength(l._l * k);
      c.setAttribute("cx", q.x); c.setAttribute("cy", q.y); c.style.opacity = Math.sin(k * Math.PI);
    });
  }

  function layout() { medias.forEach(layoutMedia); layoutPan(); scenes.forEach(s => s.p = -1); }

  const bar = $("#bar");
  function frame(t) {
    const vh = innerHeight, y = scrollY, max = document.documentElement.scrollHeight - vh;
    bar.style.transform = `scaleX(${max > 0 ? y / max : 0})`;
    for (const s of scenes) {
      const r = s.el.getBoundingClientRect();
      if (r.bottom < -50 || r.top > vh + 50) continue;
      const p = clamp(-r.top / (r.height - vh));
      if (p !== s.p) { s.p = p; update[s.id] && update[s.id](p); }
    }
    if (!reduce && byId.offline.p > .6) { const r = byId.offline.el.getBoundingClientRect(); if (r.top < vh && r.bottom > 0) pulsesTick(t); }
    requestAnimationFrame(frame);
  }

  $("#boxToggle").addEventListener("change", e => { $("#drone .boxes").classList.toggle("hide", !e.target.checked); });

  /* Cards that slide in as they come into view. */
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { threshold: .2 });
  $$(".rv").forEach(el => { const sibs = [...el.parentElement.children].filter(c => c.classList.contains("rv")); el.style.transitionDelay = (sibs.indexOf(el) * 90) + "ms"; io.observe(el); });

  addEventListener("resize", layout);
  $$(".stage img").forEach(img => img.complete || img.addEventListener("load", layout, { once: true }));
  layout(); requestAnimationFrame(frame);
})();
