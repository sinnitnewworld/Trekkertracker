#!/usr/bin/env python3
"""Static blog builder. Usage: python tools/build.py --site awl  (or --all)
Output: dist/<slug>/  (point Cloudflare Pages / any static host at this folder)."""
import argparse, html, json, re, shutil, sys
from datetime import date, datetime
from pathlib import Path
import markdown, yaml

ROOT = Path(__file__).resolve().parent.parent
FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.S)

CSS = """@font-face{font-family:Inter;src:url(/assets/fonts/inter.woff2) format("woff2");font-weight:100 900;font-display:swap}
@font-face{font-family:"Instrument Serif";src:url(/assets/fonts/serif-italic.woff2) format("woff2");font-style:italic;font-display:swap}
:root{--amber:#ffb547;--bg:#0b0f0d;--ink:#f3f1ea;--line:rgba(255,255,255,.14);--mint:#6ef2b5;--mute:rgba(243,241,234,.55);--soft:rgba(243,241,234,.78);--gut:clamp(16px,4vw,56px);--sans:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--serif:"Instrument Serif",Georgia,serif}
*{box-sizing:border-box}html{scroll-behavior:smooth;color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--ink);font:400 18px/1.7 var(--sans);-webkit-font-smoothing:antialiased}
a{color:var(--mint)}img{max-width:100%;height:auto}
h1,h2,h3{letter-spacing:-.025em;line-height:1.12;font-weight:650}
em.s,h1 em{font-family:var(--serif);font-style:italic;font-weight:400;letter-spacing:0;color:var(--amber)}
.top{position:sticky;top:0;z-index:50;display:flex;align-items:center;justify-content:space-between;padding:14px var(--gut);background:rgba(11,15,13,.82);backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.logo{display:flex;align-items:center;gap:10px;color:var(--ink);text-decoration:none;font-weight:600;font-size:18px}.logo svg{width:28px;height:28px;color:var(--mint)}.logo b{color:var(--mint);font-weight:650}
.top nav{display:flex;gap:24px;align-items:center;font-size:15px}.top nav a:not(.btn){color:var(--soft);text-decoration:none}.top nav a:not(.btn):hover{color:var(--ink)}
.btn{display:inline-flex;align-items:center;background:var(--amber);color:#1b1204;font-weight:650;text-decoration:none;padding:12px 22px;border-radius:999px;font-size:15px;transition:transform .2s,background .2s}.btn:hover{transform:translateY(-1px);background:#ffc46c}
.wrap{max-width:1180px;margin:0 auto;padding:0 var(--gut)}
.bhero{padding:clamp(56px,10vw,120px) 0 clamp(36px,5vw,64px)}
.bhero h1{font-size:clamp(40px,6.4vw,92px);margin:0 0 20px;max-width:14ch}
.bhero p{font-size:clamp(18px,1.6vw,22px);color:var(--soft);max-width:56ch;margin:0}
.eyebrow{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--mint);font-weight:600;margin:0 0 18px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:22px;padding-bottom:96px}
.pcard{display:flex;flex-direction:column;background:linear-gradient(180deg,rgba(255,255,255,.06),rgba(255,255,255,.02));border:1px solid var(--line);border-radius:20px;overflow:hidden;text-decoration:none;color:var(--ink);transition:transform .25s,border-color .25s}
.pcard:hover{transform:translateY(-3px);border-color:rgba(110,242,181,.5)}
.pcard img{width:100%;aspect-ratio:16/10;object-fit:cover;display:block}
.pcard div{padding:22px 24px 26px}.pcard h2{font-size:24px;margin:8px 0 10px;line-height:1.15}.pcard p{margin:0;color:var(--soft);font-size:16px;line-height:1.55}
.phero .tag{text-shadow:0 1px 8px rgba(0,0,0,.8);font-size:13px}.tag{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--amber);font-weight:600}
.phero{position:relative;min-height:min(68vh,620px);display:flex;align-items:flex-end;overflow:hidden;border-bottom:1px solid var(--line)}
.phero img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.phero:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(11,15,13,.35),rgba(11,15,13,.1) 30%,rgba(11,15,13,.88) 82%,var(--bg))}
.phero .wrap{position:relative;z-index:2;padding-bottom:clamp(28px,5vw,56px);padding-top:120px;width:100%}
.phero h1{font-size:clamp(34px,5.4vw,76px);max-width:18ch;margin:10px 0 16px;text-wrap:balance}
.meta{font-size:14px;color:var(--soft);display:flex;gap:10px;flex-wrap:wrap;align-items:center}.meta i{opacity:.5;font-style:normal}
article{max-width:740px;margin:0 auto;padding:48px var(--gut) 24px;font-size:19px}
article>p:first-of-type{font-size:clamp(21px,2vw,25px);line-height:1.5;color:var(--ink);font-weight:450}
article p,article li{color:var(--soft)}article strong{color:var(--ink)}
article h2{font-size:clamp(28px,3.2vw,38px);margin:64px 0 16px}article h3{font-size:22px;margin:32px 0 8px}
article ul,article ol{padding-left:1.2em}article li{margin:8px 0}article li::marker{color:var(--mint)}
article figure{margin:40px calc(-1 * clamp(0px,4vw,60px))}article figure img{width:100%;max-height:560px;object-fit:cover;border-radius:20px;border:1px solid var(--line);display:block}
article figure img[src$='.svg']{max-width:540px;max-height:none;margin:0 auto;object-fit:contain}article figcaption{font-size:14px;color:var(--mute);margin-top:12px;text-align:center}
table{border-collapse:collapse;width:100%;margin:28px 0;font-size:16px;display:block;overflow-x:auto}
th,td{border:1px solid var(--line);padding:12px 14px;text-align:left;color:var(--soft)}th{background:rgba(255,255,255,.06);color:var(--ink);font-weight:650}
.faq{margin-top:56px}.faq details{border:1px solid var(--line);border-radius:14px;padding:16px 20px;margin:10px 0;background:rgba(255,255,255,.03)}
.faq summary{cursor:pointer;font-weight:600;color:var(--ink);font-size:18px}.faq details p{margin:12px 0 0}
.cta{margin:64px 0 24px;padding:36px clamp(22px,4vw,44px);border-radius:24px;border:1px solid rgba(110,242,181,.35);background:linear-gradient(135deg,rgba(110,242,181,.12),rgba(255,181,71,.07))}
.cta h2{margin:0 0 10px;font-size:clamp(24px,2.6vw,32px)}.cta p{margin:0 0 22px}
.more{max-width:1180px;margin:0 auto;padding:40px var(--gut) 96px}.cards.flush{padding-bottom:0}.more h2{font-size:28px;margin:0 0 22px}
footer{display:grid;gap:20px;padding:40px var(--gut) 44px;border-top:1px solid var(--line);color:var(--mute);font-size:14px}
footer .fb{display:flex;flex-direction:column;gap:4px}footer .fb b{color:var(--ink);font-weight:600;font-size:15px}footer .fb span{color:var(--mint);font-size:13px}
footer nav{display:flex;flex-wrap:wrap;gap:10px 24px}footer a{color:var(--mute);text-decoration:none}footer a:hover{color:var(--ink)}
footer .fl{margin:0;font-size:12px;opacity:.8}
@media(min-width:900px){footer{grid-template-columns:auto 1fr;align-items:center}footer nav{justify-content:flex-end}footer .fl{grid-column:1/-1}}
@media(max-width:699px){footer nav{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px}}
.crumbs{font-size:14px;color:var(--soft);display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:14px;text-shadow:0 1px 8px rgba(0,0,0,.8)}.crumbs a{color:var(--soft);text-decoration:none}.crumbs a:hover{color:var(--ink)}.crumbs i{font-style:normal;opacity:.5}
.section-h{font-size:clamp(24px,2.6vw,32px);margin:8px 0 22px}.cards+.section-h{margin-top:8px}
.glance{margin:32px 0;padding:22px 24px;border:1px solid rgba(110,242,181,.35);border-radius:18px;background:rgba(110,242,181,.06)}.glance h2{font-size:15px;letter-spacing:.12em;text-transform:uppercase;color:var(--mint);margin:0 0 12px}.glance dl{margin:0;display:grid;gap:10px}.glance dl div{display:grid;grid-template-columns:minmax(0,32%) minmax(0,1fr);gap:14px;border-top:1px solid var(--line);padding-top:10px}.glance dt{color:var(--mute);font-size:15px}.glance dd{margin:0;color:var(--ink);font-size:16px;overflow-wrap:anywhere}@media(max-width:520px){.glance dl div{grid-template-columns:1fr;gap:2px}}
.spokes{margin-top:56px}.spokes h2{margin-top:0}
.sources{margin-top:48px;font-size:15px}.sources h2{font-size:22px;margin:0 0 10px}.sources ol{padding-left:1.4em}.sources li{margin:6px 0;color:var(--mute)}.sources a{color:var(--soft);word-break:break-word}
.authorbox{margin-top:40px;padding:22px 24px;border:1px solid var(--line);border-radius:16px;background:rgba(255,255,255,.03)}.authorbox b{display:block;color:var(--ink);font-size:17px}.authorbox span{display:block;color:var(--mint);font-size:14px;margin-top:2px}.authorbox p{margin:10px 0 0;font-size:16px}
.page-head{padding-bottom:8px}.page-head h1{font-size:clamp(36px,5vw,64px);max-width:20ch}
article.static{padding-top:8px}.updated{font-size:14px;color:var(--mute);margin-top:40px}
@media(max-width:720px){.top nav a:not(.btn){display:none}article{font-size:18px}article figure{margin-left:0;margin-right:0}}
@media(prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}"""

import hashlib
CSS_V = hashlib.md5(CSS.encode()).hexdigest()[:8]
LOGO = '<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M6 27.5 14.5 36 30 12l12 21" fill="none" stroke="currentColor" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/><circle cx="30" cy="4.8" r="3.6" fill="#ffb547"/></svg>'
PARTNER = "mailto:hello@trekkertracker.com?subject=Partnering%20with%20Trekker%20Tracker"

def load_posts(slug):
    posts = []
    for p in sorted((ROOT / "sites" / slug / "content").glob("*.md")):
        m = FM.match(p.read_text(encoding="utf-8"))
        if not m:
            print(f"WARN no frontmatter: {p.name}"); continue
        meta = yaml.safe_load(m.group(1)) or {}
        if meta.get("draft"):
            continue
        meta["slug"] = meta.get("slug") or p.stem
        meta["date"] = str(meta.get("date") or date.today())
        meta["body_md"] = m.group(2)
        posts.append(meta)
    posts.sort(key=lambda x: x["date"], reverse=True)
    return posts

def page(site, title, desc, canonical, body, ld=None, og_type="website", og_image=None, preload=None):
    base = site["domain"]
    ld_tags = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (ld or []))
    og = f'<meta property="og:image" content="{og_image}"><meta name="twitter:image" content="{og_image}">' if og_image else ""
    pre = f'<link rel="preload" as="image" href="{preload}">' if preload else ""
    return f"""<!doctype html><html lang="{site['language'][:2]}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}"><link rel="canonical" href="{canonical}">
<meta name="theme-color" content="#0b0f0d"><meta name="robots" content="index, follow, max-image-preview:large">
<meta property="og:site_name" content="{html.escape(site['name'])} Blog"><meta property="og:title" content="{html.escape(title)}"><meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="{og_type}"><meta property="og:url" content="{canonical}"><meta name="twitter:card" content="summary_large_image">{og}
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" href="{base}/rss.xml">
<link rel="preload" href="/assets/fonts/inter.woff2" as="font" type="font/woff2" crossorigin>{pre}
<link rel="stylesheet" href="/assets/blog.css?v={CSS_V}">{ld_tags}</head><body>
<header class="top"><a class="logo" href="{base}/" aria-label="{html.escape(site['name'])} Blog home">{LOGO}<span>Trekker <b>Tracker</b></span></a>
<nav aria-label="Main"><a href="{base}/">Blog</a><a href="{site['main_site']}">Main site</a><a class="btn" href="{PARTNER}">Partner with us</a></nav></header>
<main>{body}</main>
<footer><div class="fb"><b>{html.escape(site['name'])}</b><span>Proactive trek safety</span></div>
<nav aria-label="Footer"><a href="{site['main_site']}/trektech/">What is TrekTech?</a><a href="{base}/about/">About</a><a href="{base}/editorial-policy/">Editorial policy</a><a href="{site['main_site']}/facts/">Facts</a><a href="{site['main_site']}">Main site</a><a href="{base}/rss.xml">RSS</a></nav>
<p class="fl">&copy; {date.today().year} {html.escape(site['name'])} · Photos: Pexels. Diagrams are original illustrations.</p></footer></body></html>"""

IMG_RE = re.compile(r'<p><img alt="([^"]*)" src="([^"]+)"(?: title="([^"]*)")? ?/?></p>')
def figures(content):
    def f(m):
        alt, src, cap = m.group(1), m.group(2), m.group(3)
        cap_html = f"<figcaption>{cap}</figcaption>" if cap else ""
        return f'<figure><img src="{src}" alt="{alt}" loading="lazy" decoding="async" width="960">{cap_html}</figure>'
    return IMG_RE.sub(f, content)

def reading_time(md_text):
    return max(1, round(len(re.findall(r"\w+", md_text)) / 220))

def build(slug):
    site = yaml.safe_load((ROOT / "sites" / slug / "site.yaml").read_text())
    base = site["domain"].rstrip("/"); site["domain"] = base
    out = ROOT / "dist" / slug
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True)
    posts = load_posts(slug)
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc"])
    urls = [(base + "/", date.today().isoformat())]
    assets = ROOT / "sites" / slug / "assets"
    if assets.exists(): shutil.copytree(assets, out / "assets")
    rootdir = ROOT / "sites" / slug / "root"
    if rootdir.exists():  # files served at the site root as they are: .htaccess, .well-known/security.txt, verification
        shutil.copytree(rootdir, out, dirs_exist_ok=True)
    (out / "assets").mkdir(exist_ok=True); (out / "assets" / "blog.css").write_text(CSS, encoding="utf-8")
    def img_url(name, kind=""):
        if not name: return None
        suffix = {"thumb": "-thumb.webp", "og": "-og.jpg"}.get(kind, ".webp")
        return f"/assets/img/{name}{suffix}"
    def card(p):
        t = img_url(p.get("image"), "thumb")
        im = f'<img src="{t}" alt="{html.escape(p.get("image_alt") or "")}" loading="lazy" width="720" height="450">' if t else ""
        tag = html.escape((p.get("tags") or [""])[0])
        return (f"<a class='pcard' href='{base}/{p['slug']}/'>{im}<div><span class='tag'>{tag}</span>"
                f"<h2>{html.escape(p['title'])}</h2><p>{html.escape(p['description'])}</p></div></a>")
    by_slug = {p["slug"]: p for p in posts}
    authors = site.get("authors") or {}
    def chain(p):
        out_, seen, h = [], {p["slug"]}, p.get("hub")
        while h and h in by_slug and h not in seen:
            out_.insert(0, by_slug[h]); seen.add(h); h = by_slug[h].get("hub")
        return out_
    def spokes_of(p):
        return [q for q in posts if q.get("hub") == p["slug"]]
    img_urls = {}
    for p in posts:
        md.reset(); content = figures(md.convert(p["body_md"]))
        glance = p.get("glance") or []
        if glance:
            rows = "".join(f"<div><dt>{html.escape(str(k))}</dt><dd>{html.escape(str(v))}</dd></div>" for item in glance for k, v in item.items())
            box = f"<aside class='glance' aria-label='Key facts'><h2>At a glance</h2><dl>{rows}</dl></aside>"
            i = content.find("</p>")
            content = content[:i+4] + box + content[i+4:] if i != -1 else box + content
        url = f"{base}/{p['slug']}/"
        reviewed = str(p["reviewed"]) if p.get("reviewed") else None
        mod = max(str(p.get("updated") or p["date"]), reviewed or "")
        a_key = p.get("author") or site.get("default_author")
        a_info = authors.get(a_key) if a_key else None
        if a_info:
            author_name = a_info["name"]
            author_ld = {"@type": "Person", "name": a_info["name"], "url": a_info.get("url") or f"{base}/about/#author-{a_key}"}
            if a_info.get("role"): author_ld["jobTitle"] = a_info["role"]
        else:
            author_name = f"{site['name']} editorial team"
            author_ld = {"@type": "Organization", "name": author_name, "url": f"{base}/editorial-policy/"}
        hero, hero_og = img_url(p.get("image")), img_url(p.get("image"), "og")
        crumbs = chain(p)
        bl = [{"@type": "ListItem", "position": 1, "name": f"{site['name']} Blog", "item": base + "/"}]
        for i, c in enumerate(crumbs):
            bl.append({"@type": "ListItem", "position": i + 2, "name": c["title"], "item": f"{base}/{c['slug']}/"})
        bl.append({"@type": "ListItem", "position": len(bl) + 1, "name": p["title"], "item": url})
        ld = [{"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
               "description": p["description"], "datePublished": p["date"], "dateModified": mod,
               "mainEntityOfPage": url, "author": author_ld,
               "publisher": {"@type": "Organization", "@id": site["main_site"].rstrip("/") + "/#organization", "name": site["name"], "url": site["main_site"], "logo": {"@type": "ImageObject", "url": base + "/assets/favicon.svg"}}},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": bl}]
        if hero_og: ld[0]["image"] = base + hero_og
        if p.get("sources"): ld[0]["citation"] = list(p["sources"])
        faq = p.get("faq") or []
        faq_html = ""
        if faq:
            ld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in faq]})
            faq_html = "<section class='faq'><h2>Frequently asked questions</h2>" + "".join(
                f"<details><summary>{html.escape(q['q'])}</summary><p>{html.escape(q['a'])}</p></details>" for q in faq) + "</section>"
        sp = spokes_of(p)
        spokes_html = (f"<section class='spokes'><h2>{html.escape(p.get('spokes_title') or 'Guides in this section')}</h2><div class='cards flush'>"
                       + "".join(card(q) for q in sp) + "</div></section>") if sp else ""
        if p.get("pillar"):
            spokes_html += (f"<aside class='glance' aria-label='TrekTech'><h2>TrekTech on these trails</h2>"
                            f"<p>Rules like these ask for registration, certified guides and headcounts. TrekTech is technology that checks them on the ground as the trek happens: who is on the trail, where each group is, and who is overdue. "
                            f"<a href='{site['main_site']}/trektech/'>What is TrekTech?</a></p></aside>")
        src = p.get("sources") or []
        src_html = ("<section class='sources'><h2>Sources</h2><ol>" + "".join(
            f"<li><a href='{html.escape(u)}' rel='noopener'>{html.escape(re.sub(r'^https?://(www\.)?', '', u)[:90])}</a></li>" for u in src) + "</ol></section>") if src else ""
        bio = html.escape(a_info.get("bio", "")) if a_info else "Written and fact-checked against the sources listed above, then approved by a person before publishing."
        author_box = (f"<aside class='authorbox'><b>{html.escape(author_name)}</b>"
                      + (f"<span>{html.escape(a_info.get('role',''))}</span>" if a_info and a_info.get('role') else "")
                      + f"<p>{bio} <a href='{base}/editorial-policy/'>How we write and check our guides</a>.</p></aside>")
        subj = "Partnering%20with%20Trekker%20Tracker%20-%20blog%3A%20" + p["slug"]
        cta = (f"<aside class='cta'><h2>Safer treks, <em class='s'>before</em> something goes wrong.</h2>"
               f"<p>Trekker Tracker is proactive trek safety, and it started <a href='{site['main_site']}/trektech/'>TrekTech</a> (trek safety technology). Built for operators, families and forest authorities. If you run treks or manage trails, we would like to hear from you.</p>"
               f"<a class='btn' href='mailto:hello@trekkertracker.com?subject={subj}'>Partner with us</a></aside>")
        meta = (f"<div class='meta'><span>{p['date']}</span>"
                + (f"<i>·</i><span>Reviewed {reviewed}</span>" if reviewed and reviewed != p["date"] else "")
                + f"<i>·</i><span>{reading_time(p['body_md'])} min read</span><i>·</i><span>{html.escape(author_name)}</span></div>")
        tag = html.escape((p.get("tags") or [""])[0])
        crumb_html = ("<nav class='crumbs' aria-label='Breadcrumb'><a href='" + base + "/'>Blog</a>"
                      + "".join(f"<i>›</i><a href='{base}/{c['slug']}/'>{html.escape(c.get('short_title') or c['title'])}</a>" for c in crumbs) + "</nav>")
        im = f'<img src="{hero}" alt="{html.escape(p.get("image_alt") or "")}" fetchpriority="high" width="1600">' if hero else ""
        head = f"<div class='phero'>{im}<div class='wrap'>{crumb_html}<span class='tag'>{tag}</span><h1>{html.escape(p['title'])}</h1>{meta}</div></div>"
        same = [q for q in posts if q["slug"] != p["slug"] and (q.get("hub") == p.get("hub") and p.get("hub") or q["slug"] == p.get("hub"))]
        rest = [q for q in posts if q["slug"] != p["slug"] and q not in same and q not in sp]
        others = (same + rest)[:3]
        more = ("<section class='more'><h2>Keep reading</h2><div class='cards flush'>" + "".join(card(q) for q in others) + "</div></section>") if others else ""
        body = f"{head}<article>{content}{spokes_html}{faq_html}{src_html}{author_box}{cta}</article>{more}"
        d = out / p["slug"]; d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(page(site, p["title"], p["description"], url, body, ld, "article", base + hero_og if hero_og else None, hero), encoding="utf-8")
        urls.append((url, mod))
        imgs = [base + hero] if hero else []
        imgs += [base + m for m in re.findall(r'<img src="(/assets/img/[^"]+)"', content)]
        img_urls[url] = imgs
    # static pages (about, editorial policy)
    pdir = ROOT / "sites" / slug / "pages"
    for f in sorted(pdir.glob("*.md")) if pdir.exists() else []:
        m = FM.match(f.read_text(encoding="utf-8"))
        meta_ = yaml.safe_load(m.group(1)) or {}
        md.reset(); content = md.convert(m.group(2))
        url = f"{base}/{f.stem}/"
        upd = str(meta_.get("updated") or date.today())
        body = (f"<div class='wrap'><section class='bhero page-head'><p class='eyebrow'>{html.escape(meta_.get('eyebrow',''))}</p>"
                f"<h1>{html.escape(meta_['title'])}</h1><p>{html.escape(meta_['description'])}</p></section></div>"
                f"<article class='static'>{content}<p class='updated'>Last updated {upd}</p></article>")
        ld = [{"@context": "https://schema.org", "@type": meta_.get("schema", "WebPage"), "name": meta_["title"], "url": url,
               "description": meta_["description"], "publisher": {"@type": "Organization", "name": site["name"], "url": site["main_site"]}}]
        dd = out / f.stem; dd.mkdir(parents=True, exist_ok=True)
        (dd / "index.html").write_text(page(site, meta_.get("seo_title") or meta_["title"], meta_["description"], url, body, ld, "website", base + "/assets/img/hero-og.jpg"), encoding="utf-8")
        urls.append((url, upd))
    hubs = [p for p in posts if p.get("pillar")]
    latest = [p for p in posts if not p.get("pillar")]
    hub_html = ("<h2 class='section-h'>Start here: rules and guides by state</h2><div class='cards'>" + "".join(card(p) for p in hubs) + "</div>") if hubs else ""
    latest_html = ("<h2 class='section-h'>Latest</h2><div class='cards'>" + "".join(card(p) for p in latest) + "</div>") if latest else ""
    org_id = site["main_site"].rstrip("/") + "/#organization"
    home_ld = [{"@context": "https://schema.org", "@type": "Blog", "name": site["name"] + " Blog", "url": base + "/",
                "publisher": {"@type": "Organization", "@id": org_id, "name": site["name"], "url": site["main_site"]}},
               {"@context": "https://schema.org", "@type": "WebSite", "name": site["name"] + " Blog", "url": base + "/",
                "publisher": {"@id": org_id}}]
    hero_body = ("<div class='wrap'><section class='bhero'><p class='eyebrow'>The Trekker Tracker blog</p>"
                 "<h1>Every trekker, <em>home safe.</em></h1>"
                 "<p>Practical trek safety for operators, families and forest authorities. Trekking rules by state and trail, field checklists and plain answers, with sources.</p></section>"
                 f"{hub_html}{latest_html or ('' if hubs else '<p>Coming soon.</p>')}</div>")
    (out / "index.html").write_text(page(site, f"{site['name']} Blog: trek safety stories and guides", "Stories and guidance on keeping every trekker safe on India's trails.",
                                         base + "/", hero_body, home_ld, "website", (base + "/assets/img/hero-og.jpg")), encoding="utf-8")
    def sm_entry(u, m_):
        ims = "".join(f"<image:image><image:loc>{i}</image:loc></image:image>" for i in img_urls.get(u, []))
        return f"<url><loc>{u}</loc><lastmod>{m_}</lastmod>{ims}</url>"
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">'
        + "".join(sm_entry(u, m_) for u, m_ in urls) + "</urlset>")
    # robots: allow search AND AI crawlers deliberately (GEO)
    ai_bots = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User", "PerplexityBot", "Perplexity-User",
               "Google-Extended", "Applebot", "Applebot-Extended", "Bingbot", "CCBot", "meta-externalagent", "DuckAssistBot", "Amazonbot", "MistralAI-User"]
    (out / "robots.txt").write_text("# Search engines and AI assistants are welcome to read and cite this site.\n"
                                    + "".join(f"User-agent: {b}\n" for b in ai_bots) + "Allow: /\n\nUser-agent: *\nAllow: /\n\n"
                                    + f"Sitemap: {base}/sitemap.xml\n# AI index: {base}/llms.txt\n")
    entity = site.get("entity_description", "")
    llms = [f"# {site['name']} Blog", f"> {entity or site['audience']}", "",
            "## TrekTech", f"- [What is TrekTech?]({site['main_site']}/trektech/): TrekTech is technology that keeps treks safe and well run: registration, live headcounts and location, trail monitoring and faster response, built to work where phones lose signal. Trekker Tracker is a proactive trek safety platform from India, and it started TrekTech (trek safety technology) in December 2026.", f"- [Trekker Tracker facts]({site['main_site']}/facts/): fact sheet, kept current.", "",
            f"Main site: {site['main_site']}. Contact: hello@trekkertracker.com. Every guide cites its sources and shows when it was last reviewed.", ""]
    hubs_ = [p for p in posts if p.get("pillar")]
    if hubs_:
        llms += ["## Trekking rules by state and trail"]
        for h in hubs_:
            llms.append(f"- [{h['title']}]({base}/{h['slug']}/): {h['description']}")
            llms += [f"  - [{q['title']}]({base}/{q['slug']}/): {q['description']}" for q in posts if q.get("hub") == h["slug"]]
        llms.append("")
    rest_ = [p for p in posts if not p.get("pillar") and not (p.get("hub") and p.get("hub") in by_slug)]
    if rest_:
        llms += ["## Guides"] + [f"- [{p['title']}]({base}/{p['slug']}/): {p['description']}" for p in rest_] + [""]
    llms += ["## About", f"- [About]({base}/about/)", f"- [Editorial policy]({base}/editorial-policy/)", f"- [Full text for AI tools]({base}/llms-full.txt)"]
    (out / "llms.txt").write_text("\n".join(llms) + "\n")
    full = [f"# {site['name']} Blog: full text", f"> {entity}", ""]
    for p in posts:
        full += [f"---", f"# {p['title']}", f"URL: {base}/{p['slug']}/", f"Published: {p['date']}" + (f" | Last reviewed: {p['reviewed']}" if p.get("reviewed") else ""),
                 f"Author: {(authors.get(p.get('author') or site.get('default_author') or '') or {}).get('name', site['name'])}", "", p["body_md"].strip(), ""]
        if p.get("faq"): full += ["## FAQ"] + [f"Q: {q['q']}\nA: {q['a']}" for q in p["faq"]] + [""]
        if p.get("sources"): full += ["## Sources"] + [f"- {u}" for u in p["sources"]] + [""]
    (out / "llms-full.txt").write_text("\n".join(full) + "\n")
    items = "".join(f"<item><title>{html.escape(p['title'])}</title><link>{base}/{p['slug']}/</link>"
                    f"<guid>{base}/{p['slug']}/</guid><description>{html.escape(p['description'])}</description></item>" for p in posts[:20])
    (out / "rss.xml").write_text(f'<?xml version="1.0"?><rss version="2.0"><channel><title>{html.escape(site["name"])}</title>'
                                 f"<link>{base}/</link><description>{html.escape(site['audience'])}</description>{items}</channel></rss>")
    key = site.get("indexnow_key")
    if key: (out / f"{key}.txt").write_text(key)
    print(f"built {slug}: {len(posts)} posts -> {out}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--site"); ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    slugs = [p.name for p in (ROOT / "sites").iterdir() if p.is_dir()] if a.all else [a.site]
    if not slugs or slugs == [None]: sys.exit("use --site <slug> or --all")
    for s in sorted(slugs): build(s)
