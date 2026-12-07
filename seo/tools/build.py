#!/usr/bin/env python3
"""Static blog builder. Usage: python tools/build.py --site awl  (or --all)
Output: dist/<slug>/  (point Cloudflare Pages / any static host at this folder)."""
import argparse, html, json, re, shutil, sys
from datetime import date, datetime
from pathlib import Path
import markdown, yaml

ROOT = Path(__file__).resolve().parent.parent
FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.S)

CSS = """body{font:18px/1.7 Georgia,serif;max-width:720px;margin:0 auto;padding:24px;color:#1a1a1a}
a{color:#0b5fff}h1,h2,h3{font-family:system-ui,sans-serif;line-height:1.25}
nav,footer{font:14px system-ui,sans-serif;color:#555}.meta{font:14px system-ui;color:#666}
.card{padding:16px 0;border-bottom:1px solid #eee}img{max-width:100%}
table{border-collapse:collapse}td,th{border:1px solid #ddd;padding:6px 10px}"""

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

def page(site, title, desc, canonical, body, ld=None, og_type="website"):
    ld_tags = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (ld or []))
    return f"""<!doctype html><html lang="{site['language'][:2]}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}"><link rel="canonical" href="{canonical}">
<meta property="og:title" content="{html.escape(title)}"><meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="{og_type}"><meta property="og:url" content="{canonical}">
<link rel="alternate" type="application/rss+xml" href="{site['domain']}/rss.xml">
<style>{CSS}</style>{ld_tags}</head><body>
<nav><a href="{site['domain']}/">{html.escape(site['name'])}</a> · <a href="{site['main_site']}">Main site</a></nav>
{body}
<footer><p>&copy; {date.today().year} {html.escape(site['name'])}</p></footer></body></html>"""

def build(slug):
    site = yaml.safe_load((ROOT / "sites" / slug / "site.yaml").read_text())
    base = site["domain"].rstrip("/"); site["domain"] = base
    out = ROOT / "dist" / slug
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True)
    posts = load_posts(slug)
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc"])
    urls = [(base + "/", date.today().isoformat())]
    for p in posts:
        md.reset(); content = md.convert(p["body_md"])
        url = f"{base}/{p['slug']}/"
        mod = str(p.get("updated") or p["date"])
        author = p.get("author") or site["name"]
        ld = [{"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
               "description": p["description"], "datePublished": p["date"], "dateModified": mod,
               "mainEntityOfPage": url, "author": {"@type": "Organization", "name": author},
               "publisher": {"@type": "Organization", "name": site["name"], "url": site["main_site"]}},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": site["name"], "item": base + "/"},
                  {"@type": "ListItem", "position": 2, "name": p["title"], "item": url}]}]
        faq = p.get("faq") or []
        faq_html = ""
        if faq:
            ld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in faq]})
            faq_html = "<h2>FAQ</h2>" + "".join(f"<h3>{html.escape(q['q'])}</h3><p>{html.escape(q['a'])}</p>" for q in faq)
        body = (f"<article><h1>{html.escape(p['title'])}</h1>"
                f"<p class='meta'>{p['date']}" + (f" · updated {mod}" if mod != p["date"] else "") + f" · {html.escape(author)}</p>"
                f"{content}{faq_html}</article>")
        d = out / p["slug"]; d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(page(site, p["title"], p["description"], url, body, ld, "article"), encoding="utf-8")
        urls.append((url, mod))
    cards = "".join(f"<div class='card'><h2><a href='{base}/{p['slug']}/'>{html.escape(p['title'])}</a></h2>"
                    f"<p class='meta'>{p['date']}</p><p>{html.escape(p['description'])}</p></div>" for p in posts)
    home_ld = [{"@context": "https://schema.org", "@type": "Blog", "name": site["name"] + " Blog", "url": base + "/"}]
    (out / "index.html").write_text(page(site, f"{site['name']} Blog", f"Guides, playbooks and answers from {site['name']} for {site['audience'].rstrip('.')}.",
                                         base + "/", f"<h1>{html.escape(site['name'])} Blog</h1>{cards or '<p>Coming soon.</p>'}", home_ld), encoding="utf-8")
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
