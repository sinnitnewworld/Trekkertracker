/* Trekker Tracker website, V2: scroll-driven scenes, no libraries.
   Each .scene is tall; its .stage sticks while you scroll through it, and the
   scene's progress (0 to 1) drives what happens on the stage. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const seg = (p, a, b) => clamp((p - a) / (b - a));
  const ease = t => t < .5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
  const NS = "http://www.w3.org/2000/svg";
  const svgEl = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; };

  const scenes = $$(".scene").map(el => { el.style.setProperty("--h", el.dataset.h); return { el, id: el.id, p: -1 }; });

  /* Photos cover their stage, keep a chosen point in view, and zoom towards it. */
  const medias = $$(".stage .media").map(el => ({ el, iw: +el.dataset.w, ih: +el.dataset.h, fx: +el.dataset.fx, fy: +el.dataset.fy }));
  function layoutMedia(m) {
    const st = m.el.parentElement, W = st.clientWidth, H = st.clientHeight;
    const s = Math.max(W / m.iw, H / m.ih), w = m.iw * s, h = m.ih * s;
    const x = clamp(W / 2 - m.fx * w, W - w, 0), y = clamp(H / 2 - m.fy * h, H - h, 0);
    Object.assign(m.el.style, { width: w + "px", height: h + "px", left: x + "px", top: y + "px", transformOrigin: `${m.fx * w}px ${m.fy * h}px` });
  }
  const zoom = (id, z) => { const m = medias.find(m => m.el.closest(".scene").id === id); if (m) m.el.style.transform = `scale(${z})`; return m; };

  /* Boxes around the people in the two photos (pixel boxes in each photo). */
  function drawBoxes(svg, boxes) {
    return boxes.map(([x1, y1, x2, y2, grp]) => {
      const g = svgEl("g", { class: "b" + (grp ? " grp" : "") }, svg);
      svgEl("rect", { x: x1, y: y1, width: x2 - x1, height: y2 - y1, rx: 3 }, g);
      return { g, top: y1 };
    });
  }
  const heroBoxes = drawBoxes($("#hero .boxes"), [
    [937, 1270, 1000, 1438], [1000, 1277, 1040, 1405], [972, 1283, 998, 1425], [1050, 1276, 1098, 1410], [1130, 1280, 1195, 1398],
    [1688, 1302, 1716, 1377], [1719, 1303, 1742, 1367], [1312, 1037, 1348, 1058, 1], [1505, 1023, 1550, 1055, 1]]);
  const ridgeBoxes = drawBoxes($("#drone .boxes"), [
    [428, 73, 450, 143], [410, 114, 434, 188], [371, 156, 399, 227], [383, 214, 413, 317], [320, 252, 354, 342],
    [351, 278, 383, 343], [319, 304, 364, 394], [377, 323, 418, 432], [333, 342, 372, 400], [322, 381, 400, 651]]);

  /* The trail, drawn bottom to top while the view follows it. */
  const pan = $("#plan .pan"), trail = $("#plan .trail"), glow = $("#plan .trail-glow"), head = $("#plan .head");
  const L = trail.getTotalLength();
  [trail, glow].forEach(p => { p.style.strokeDasharray = L; p.style.strokeDashoffset = L; });
  function layoutPan() {
    const st = pan.parentElement, W = st.clientWidth, H = st.clientHeight, w = Math.max(W, H * 1.7 * 675 / 1200), u = 675 / w;
    pan.style.width = w + "px"; pan.style.height = (w * 1200 / 675) + "px";
    trail.style.strokeWidth = 4.5 * u; glow.style.strokeWidth = 16 * u; head.setAttribute("r", 7 * u);
    pan._W = W; pan._H = H; pan._w = w;
  }

  const STATES = [
    ["spotted", "Needs a look", "One trekker behind the group", "Ridge trail"],
    ["alerted", "Team alerted", "Place and picture sent", "Ridge trail"],
    ["moving", "Help on the way", "Guides heading up the ridge", "Ridge trail"],
    ["with", "Team with them", "Guides have reached them", "Ridge trail"],
    ["safe", "Safe", "Back with the group", "Ridge trail"]];
  const set = (el, on, cls = "on") => el && el.classList.toggle(cls, !!on);
  const fade = (el, o, dy = 0) => { el.style.opacity = o; if (dy) el.style.translate = `0 ${dy}px`; };
  const update = {
    hero(p) {
      zoom("hero", 1.02 + .16 * ease(seg(p, 0, .7)));
      const c = seg(p, .1, .28); fade($("#hero .hero-copy"), 1 - c, -40 * c); fade($("#hero .scrollhint"), 1 - seg(p, 0, .06));
      heroBoxes.forEach((b, i) => set(b.g, p > .32 + i * .035));
      fade($("#hero .hero-cap"), seg(p, .66, .74), 16 * (1 - seg(p, .66, .74)));
    },
    why(p) {
      zoom("why", 1 + .12 * p);
      const ls = $$("#why .line");
      ls.forEach((l, i) => { const on = p > .08 + i * .2; set(l, on); set(l, on && i < ls.length - 1 && p > .08 + (i + 1) * .2, "past"); });
    },
    plan(p) {
      const t = ease(seg(p, .05, .9)), drawn = L * t;
      trail.style.strokeDashoffset = glow.style.strokeDashoffset = L - drawn;
      const q = trail.getPointAtLength(drawn), k = pan._w / 675;
      head.setAttribute("cx", q.x); head.setAttribute("cy", q.y); head.style.opacity = t > 0 && t < 1 ? 1 : 0;
      const ph = pan._w * 1200 / 675;
      const tx = clamp(pan._W * (pan._W > 900 ? .62 : .5) - q.x * k, pan._W - pan._w, 0), ty = clamp(pan._H * .45 - q.y * k, pan._H - ph, 0);
      pan.style.transform = `translate3d(${tx}px,${ty}px,0)`;
    },
    drone(p) {
      const m = zoom("drone", 1 + 1.6 * ease(seg(p, 0, .34)));
      fade(m.el, 1 - seg(p, .26, .36)); fade($("#drone .shade"), 1 - seg(p, .26, .36));
      const c1 = seg(p, .14, .24); fade($("#droneCard1"), 1 - c1, -30 * c1);
      const fw = $(".feed-wrap"), f = seg(p, .3, .38); fade(fw, f); fw.style.scale = .94 + .06 * f;
      const s = seg(p, .38, .62), fh = $("#feed").clientHeight;
      $("#scan").style.transform = `translateY(${s * (fh + 130) - 130}px)`; $("#scan").style.opacity = s > 0 && s < 1 ? 1 : 0;
      let n = 0; ridgeBoxes.forEach(b => { const on = s * 1030 > b.top + 40; set(b.g, on); n += on; });
      $("#seen").textContent = n; set($("#miss"), p > .64);
      const c2 = seg(p, .64, .72); fade($("#droneCard2"), c2, 24 * (1 - c2));
    },
    alert(p) {
      set($("#aCard"), p > .1);
      const at = [.18, .34, .5, .66, .82];
      $$("#prog li").forEach((li, i) => { set(li, p > at[i]); li.classList.toggle("last", i === 4); });
      /* The card follows the same milestones as the list. */
      const k = Math.max(0, at.filter(a => p > a).length - 1);
      if (k !== this._k) {
        this._k = k; const st = STATES[k], card = $("#aCard");
        card.dataset.state = st[0]; $("#aBadge").textContent = st[1]; $("#aTitle").textContent = st[2]; $("#aSub").textContent = st[3];
      }
    },
    promise(p) {
      zoom("promise", 1 + .08 * p);
      set($("#promise .b1"), p > .08); set($("#promise .b2"), p > .3); set($("#promise .b3"), p > .55);
    }
  };

  function layout() { medias.forEach(layoutMedia); layoutPan(); scenes.forEach(s => s.p = -1); }

  const bar = $("#bar");
  function frame() {
    const vh = innerHeight, max = document.documentElement.scrollHeight - vh;
    bar.style.transform = `scaleX(${max > 0 ? scrollY / max : 0})`;
    for (const s of scenes) {
      const r = s.el.getBoundingClientRect();
      if (r.bottom < -50 || r.top > vh + 50) continue;
      const p = clamp(-r.top / (r.height - vh));
      if (p !== s.p) { s.p = p; update[s.id] && update[s.id](p); }
    }
    requestAnimationFrame(frame);
  }

  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { threshold: .2 });
  $$(".rv").forEach(el => { const sibs = [...el.parentElement.children].filter(c => c.classList.contains("rv")); el.style.transitionDelay = (sibs.indexOf(el) * 90) + "ms"; io.observe(el); });

  addEventListener("resize", layout);
  $$(".stage img").forEach(img => img.complete || img.addEventListener("load", layout, { once: true }));
  layout(); requestAnimationFrame(frame);
})();

(() => {
  const top = document.querySelector(".top");
  if (!top) return;
  const f = () => top.classList.toggle("solid", scrollY > innerHeight * 0.5);
  addEventListener("scroll", f, { passive: true }); f();
})();
