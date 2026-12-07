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
footer{display:flex;flex-wrap:wrap;gap:12px 28px;justify-content:space-between;padding:28px var(--gut);border-top:1px solid var(--line);color:var(--mute);font-size:14px}
footer nav{display:flex;gap:22px}footer a{color:var(--mute);text-decoration:none}footer a:hover{color:var(--ink)}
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
<footer><span>&copy; {date.today().year} {html.escape(site['name'])}</span><span>Photos: Pexels. Diagrams are original illustrations.</span>
<nav aria-label="Footer"><a href="{PARTNER}">Partner with us</a><a href="{site['main_site']}">Main site</a><a href="{base}/rss.xml">RSS</a></nav></footer></body></html>"""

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
    if rootdir.exists():
        for f in rootdir.iterdir():
            if f.is_file(): shutil.copy(f, out / f.name)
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
    for p in posts:
        md.reset(); content = figures(md.convert(p["body_md"]))
        url = f"{base}/{p['slug']}/"
        mod = str(p.get("updated") or p["date"])
        author = p.get("author") or site["name"]
        hero, hero_og = img_url(p.get("image")), img_url(p.get("image"), "og")
        ld = [{"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
               "description": p["description"], "datePublished": p["date"], "dateModified": mod,
               "mainEntityOfPage": url, "author": {"@type": "Organization", "name": author},
               "publisher": {"@type": "Organization", "name": site["name"], "url": site["main_site"]}},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": site["name"], "item": base + "/"},
                  {"@type": "ListItem", "position": 2, "name": p["title"], "item": url}]}]
        if hero_og: ld[0]["image"] = base + hero_og
        faq = p.get("faq") or []
        faq_html = ""
        if faq:
            ld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in faq]})
            faq_html = "<section class='faq'><h2>Frequently asked questions</h2>" + "".join(
                f"<details><summary>{html.escape(q['q'])}</summary><p>{html.escape(q['a'])}</p></details>" for q in faq) + "</section>"
        cta = (f"<aside class='cta'><h2>Safer treks, <em class='s'>before</em> something goes wrong.</h2>"
               f"<p>Trekker Tracker is a trekking safety platform for operators, families and forest authorities. If you run treks or manage trails, we would like to hear from you.</p>"
               f"<a class='btn' href='{PARTNER}'>Partner with us</a></aside>")
        meta = f"<div class='meta'><span>{p['date']}</span>" + (f"<i>·</i><span>Updated {mod}</span>" if mod != p["date"] else "") + f"<i>·</i><span>{reading_time(p['body_md'])} min read</span><i>·</i><span>{html.escape(author)}</span></div>"
        tag = html.escape((p.get("tags") or [""])[0])
        im = f'<img src="{hero}" alt="{html.escape(p.get("image_alt") or "")}" fetchpriority="high" width="1600">' if hero else ""
        head = f"<div class='phero'>{im}<div class='wrap'><span class='tag'>{tag}</span><h1>{html.escape(p['title'])}</h1>{meta}</div></div>"
        others = [q for q in posts if q["slug"] != p["slug"]][:3]
        more = ("<section class='more'><h2>Keep reading</h2><div class='cards flush'>" + "".join(card(q) for q in others) + "</div></section>") if others else ""
        body = f"{head}<article>{content}{faq_html}{cta}</article>{more}"
        d = out / p["slug"]; d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(page(site, p["title"], p["description"], url, body, ld, "article", base + hero_og if hero_og else None, hero), encoding="utf-8")
        urls.append((url, mod))
    cards = "".join(card(p) for p in posts)
    home_ld = [{"@context": "https://schema.org", "@type": "Blog", "name": site["name"] + " Blog", "url": base + "/"}]
    hero_body = ("<div class='wrap'><section class='bhero'><p class='eyebrow'>The Trekker Tracker blog</p>"
                 "<h1>Every trekker, <em>home safe.</em></h1>"
                 "<p>Practical trek safety for operators, families and forest authorities. Route rules, field checklists and plain answers, with sources.</p></section>"
                 f"<div class='cards'>{cards or '<p>Coming soon.</p>'}</div></div>")
    (out / "index.html").write_text(page(site, f"{site['name']} Blog: trek safety stories and guides", "Stories and guidance on keeping every trekker safe on India's trails.",
                                         base + "/", hero_body, home_ld, "website", (base + "/assets/img/hero-og.jpg")), encoding="utf-8")
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{u}</loc><lastmod>{m}</lastmod></url>" for u, m in urls) + "</urlset>")
    # robots: allow search AND AI crawlers deliberately (GEO)
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n")
    llms = [f"# {site['name']}", f"> {site['audience']}", "", "## Articles"]
    llms += [f"- [{p['title']}]({base}/{p['slug']}/): {p['description']}" for p in posts]
    (out / "llms.txt").write_text("\n".join(llms) + "\n")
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
