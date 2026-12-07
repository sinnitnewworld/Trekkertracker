#!/usr/bin/env python3
"""Builds blog.trekkertracker.com from the Markdown posts in blog/posts/.

Usage: python3 blog/build.py [output-folder]   (default: blog/_site)
Needs: pip install markdown==3.7 pyyaml==6.0.2   (BSD and MIT licences)

Each post is one .md file, written by the SEO/GEO tool. See blog/README.md for the format.
Output: a home page, one clean URL per post (/<slug>/), RSS feed, sitemap, robots.txt,
llms.txt (a plain list for AI search engines), a 404 page and Hostinger settings.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import re
import shutil
import sys
from pathlib import Path

import markdown
import yaml

SITE = "https://blog.trekkertracker.com"
MAIN = "https://trekkertracker.com"
NAME = "Trekker Tracker"
BLOG_NAME = "Trekker Tracker Blog"
BLOG_DESC = "Stories and guidance on keeping every trekker safe on India's trails."
EMAIL = "hello@trekkertracker.com"
MAILTO = f"mailto:{EMAIL}?subject=Partnering%20with%20Trekker%20Tracker"
DEFAULT_AUTHOR = "Trekker Tracker team"

ROOT = Path(__file__).resolve().parent
POSTS = ROOT / "posts"
IMAGES = ROOT / "images"
STATIC = ROOT / "static"
FONTS = ROOT.parent / "website" / "assets" / "fonts"

LOGO = ('<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M6 27.5 14.5 36 30 12l12 21" fill="none" '
        'stroke="currentColor" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="30" cy="4.8" r="3.6" fill="#ffb547"/></svg>')

e = lambda s: html.escape(str(s or ""), quote=True)


class PostError(Exception):
    pass


def first(meta: dict, *keys, default=None):
    for k in keys:
        v = meta.get(k)
        if v not in (None, "", []):
            return v
    return default


def as_date(v) -> dt.date | None:
    if v in (None, ""):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    for f in ("%d %B %Y", "%B %d, %Y", "%d %b %Y", "%b %d, %Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    raise PostError(f"can't read date {s!r}; use YYYY-MM-DD")


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:80].rstrip("-") or "post"


def as_list(v) -> list[str]:
    if not v:
        return []
    if isinstance(v, str):
        return [t.strip() for t in v.split(",") if t.strip()]
    return [str(t).strip() for t in v if str(t).strip()]


def split_front(text: str) -> tuple[dict, str]:
    text = text.lstrip("﻿")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    meta = yaml.safe_load(m.group(1)) or {}
    if not isinstance(meta, dict):
        raise PostError("front matter must be key: value lines")
    return meta, m.group(2)


def read_faq(meta: dict) -> list[tuple[str, str]]:
    out = []
    for item in first(meta, "faq", "faqs", default=[]) or []:
        if isinstance(item, dict):
            q = first(item, "q", "question")
            a = first(item, "a", "answer")
            if q and a:
                out.append((str(q).strip(), str(a).strip()))
    return out


def load_post(path: Path, today: dt.date) -> dict | None:
    meta, body = split_front(path.read_text(encoding="utf-8"))
    if meta.get("draft") is True or str(meta.get("status", "")).lower() in ("draft", "private"):
        return None
    title = first(meta, "title", "seo_title", "headline")
    if not title:
        m = re.search(r"^#\s+(.+)$", body, re.M)
        if not m:
            raise PostError("no title (add `title:` or a first line starting with '# ')")
        title = m.group(1).strip()
    # Don't repeat the title: drop a leading "# Title" line from the body.
    body = re.sub(r"^\s*#\s+" + re.escape(str(title)) + r"\s*\n", "", body, count=1)
    date = as_date(first(meta, "date", "published", "publish_date", "pubDate", "published_at"))
    if date is None:
        m = re.match(r"(\d{4}-\d{2}-\d{2})", path.stem)
        date = as_date(m.group(1)) if m else as_date(dt.datetime.fromtimestamp(path.stat().st_mtime).date())
    if date > today:
        return None  # scheduled: goes live on its date (the daily rebuild picks it up)
    updated = as_date(first(meta, "updated", "modified", "lastmod", "updated_at")) or date
    stem = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", path.stem)
    slug = slugify(str(first(meta, "slug", "permalink", default=stem)).strip("/").split("/")[-1])

    md = markdown.Markdown(extensions=["extra", "toc", "sane_lists", "smarty"],
                           extension_configs={"toc": {"permalink": False, "toc_depth": "2-3"}})
    content = md.convert(body)
    # Posts come from an automated tool: drop anything that could run code or pull in other pages.
    bad = r"script|style|iframe|object|embed|form|noscript|template"
    content = re.sub(rf"<({bad})\b[^>]*>.*?</\1\s*>", "", content, flags=re.S | re.I)
    content = re.sub(rf"</?({bad})\b[^>]*>", "", content, flags=re.I)
    content = re.sub(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", content, flags=re.I)
    content = re.sub(r"(href|src)\s*=\s*([\"'])\s*javascript:[^\"']*\2", r'\1="#"', content, flags=re.I)
    content = re.sub(r"<img (?![^>]*loading=)", '<img loading="lazy" decoding="async" ', content)
    content = re.sub(r'<a href="(https?://(?!(?:blog\.)?trekkertracker\.com)[^"]+)"',
                     r'<a href="\1" rel="noopener" target="_blank"', content)
    content = re.sub(r"<table>", '<div class="table"><table>', content).replace("</table>", "</table></div>")
    words = len(re.findall(r"\w+", re.sub(r"<[^>]+>", " ", content)))
    plain = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", content))).strip()
    desc = str(first(meta, "description", "meta_description", "excerpt", "summary", "seo_description",
                     default=plain if len(plain) <= 160 else plain[:155].rsplit(" ", 1)[0] + "…")).strip()
    image = first(meta, "image", "cover", "cover_image", "featured_image", "og_image", "hero")
    if image and not re.match(r"https?://", str(image)):
        image = "/" + str(image).lstrip("/").removeprefix("blog/")
    return {
        "src": path.name, "title": str(title).strip(), "slug": slug, "date": date, "updated": max(updated, date),
        "desc": desc, "author": str(first(meta, "author", default=DEFAULT_AUTHOR)),
        "tags": as_list(first(meta, "tags", "keywords", "categories", "category")),
        "image": image, "image_alt": str(first(meta, "image_alt", "cover_alt", "alt", default="")),
        "faq": read_faq(meta), "content": content, "toc": md.toc_tokens, "words": words,
        "minutes": max(1, math.ceil(words / 220)), "canonical": first(meta, "canonical", "canonical_url"),
        "noindex": bool(meta.get("noindex")),
    }


def abs_url(u: str | None) -> str | None:
    if not u:
        return None
    return u if re.match(r"https?://", u) else SITE + u


def fmt(d: dt.date) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


def page(*, title, desc, path, body, head_extra="", og_type="website", image=None, noindex=False) -> str:
    url = SITE + path
    img = abs_url(image) or f"{MAIN}/og.jpg"
    return f"""<!doctype html>
<html lang="en-IN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(url)}">
{'<meta name="robots" content="noindex">' if noindex else '<meta name="robots" content="index, follow, max-image-preview:large">'}
<meta property="og:site_name" content="{BLOG_NAME}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{e(img)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-32.png" sizes="32x32">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="{BLOG_NAME}" href="{SITE}/feed.xml">
<link rel="preload" href="/fonts/inter.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/blog.css?v={STYLE_V}">
<meta name="theme-color" content="#0b0f0d">
{head_extra}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top">
  <a class="logo" href="/" aria-label="{BLOG_NAME} home">{LOGO}<span>Trekker <b>Tracker</b></span><small>Blog</small></a>
  <nav aria-label="Main"><a href="{MAIN}/">Our mission</a><a class="btn" href="{MAILTO}">Partner with us</a></nav>
</header>
<main id="main">
{body}
</main>
<footer class="foot">
  <div class="wrap">
    <p><b>Trekker Tracker</b>: every trekker, home safe.</p>
    <nav aria-label="Footer"><a href="{MAIN}/">trekkertracker.com</a><a href="/">All articles</a><a href="/feed.xml">RSS</a><a href="{MAILTO}">{EMAIL}</a></nav>
    <p class="muted">© {dt.date.today().year} Trekker Tracker</p>
  </div>
</footer>
</body>
</html>
"""


def ld(obj) -> str:
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + "</script>"


ORG = {"@type": "Organization", "name": NAME, "url": MAIN + "/", "logo": MAIN + "/icon-512.png", "email": EMAIL}


def post_page(p: dict, others: list[dict]) -> str:
    url = f"{SITE}/{p['slug']}/"
    graph = [{
        "@type": "BlogPosting", "@id": url + "#article", "headline": p["title"][:110], "description": p["desc"],
        "datePublished": p["date"].isoformat(), "dateModified": p["updated"].isoformat(),
        "mainEntityOfPage": url, "url": url, "wordCount": p["words"], "inLanguage": "en-IN",
        "author": {"@type": "Organization" if p["author"] == DEFAULT_AUTHOR else "Person", "name": p["author"]},
        "publisher": ORG, "isPartOf": {"@type": "Blog", "name": BLOG_NAME, "url": SITE + "/"},
        **({"image": abs_url(p["image"])} if p["image"] else {}),
        **({"keywords": ", ".join(p["tags"])} if p["tags"] else {}),
    }, {
        "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Blog", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": p["title"], "item": url}],
    }]
    if p["faq"]:
        graph.append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in p["faq"]]})
    head = ld({"@context": "https://schema.org", "@graph": graph})
    head += f'\n<meta property="article:published_time" content="{p["date"].isoformat()}">'
    head += f'\n<meta property="article:modified_time" content="{p["updated"].isoformat()}">'

    toc = ""
    h2s = [t for t in p["toc"] if t.get("level") == 2]
    if len(h2s) >= 3:
        toc = '<nav class="toc" aria-label="In this article"><p>In this article</p><ol>' + "".join(
            f'<li><a href="#{e(t["id"])}">{e(html.unescape(t["name"]))}</a></li>' for t in h2s) + "</ol></nav>"
    faq = ""
    if p["faq"]:
        faq = '<section class="faq" aria-labelledby="faq-h"><h2 id="faq-h">Questions people ask</h2>' + "".join(
            f"<details><summary>{e(q)}</summary><div>{markdown.markdown(a)}</div></details>" for q, a in p["faq"]) + "</section>"
    hero = ""
    if p["image"]:
        hero = f'<figure class="hero"><img src="{e(p["image"])}" alt="{e(p["image_alt"])}" fetchpriority="high"></figure>'
    updated = (f' · Updated <time datetime="{p["updated"].isoformat()}">{fmt(p["updated"])}</time>'
               if p["updated"] != p["date"] else "")
    tags = "".join(f"<li>{e(t)}</li>" for t in p["tags"])
    more = "".join(card(o) for o in others[:3])
    body = f"""<article class="post">
  <header class="post-head wrap">
    <nav class="crumbs" aria-label="Breadcrumb"><a href="/">Blog</a> <span aria-hidden="true">/</span></nav>
    <h1>{e(p["title"])}</h1>
    <p class="lede">{e(p["desc"])}</p>
    <p class="meta">{e(p["author"])} · <time datetime="{p["date"].isoformat()}">{fmt(p["date"])}</time>{updated} · {p["minutes"]} min read</p>
  </header>
  {hero}
  <div class="wrap body">
    {toc}
    <div class="prose">{p["content"]}</div>
    {faq}
    {'<ul class="tags" aria-label="Topics">' + tags + '</ul>' if tags else ''}
    <section class="cta" aria-label="Partner with us">
      <h2>Bring Trekker Tracker to your trail</h2>
      <p>We're partnering with a small group of operators and forest departments first. Let's talk about yours.</p>
      <a class="btn" href="{MAILTO}">Partner with us</a>
    </section>
  </div>
</article>
{'<section class="more wrap" aria-labelledby="more-h"><h2 id="more-h">Keep reading</h2><div class="grid">' + more + '</div></section>' if more else ''}"""
    out = page(title=f'{p["title"]} | {BLOG_NAME}', desc=p["desc"], path=f'/{p["slug"]}/', body=body,
               head_extra=head, og_type="article", image=p["image"], noindex=p["noindex"])
    if p["canonical"]:
        out = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{e(p["canonical"])}">', out, 1)
    return out


def card(p: dict, h: str = "h3") -> str:
    img = (f'<img src="{e(p["image"])}" alt="" loading="lazy" decoding="async">' if p["image"] else
           f'<div class="ph" aria-hidden="true">{LOGO}</div>')
    return (f'<a class="card" href="/{p["slug"]}/">{img}<div><p class="meta"><time datetime="{p["date"].isoformat()}">'
            f'{fmt(p["date"])}</time> · {p["minutes"]} min read</p><{h}>{e(p["title"])}</{h}><p>{e(p["desc"])}</p></div></a>')


def index_page(posts: list[dict]) -> str:
    if posts:
        lead, rest = posts[0], posts[1:]
        listing = f'<div class="lead">{card(lead, "h2")}</div>' + (
            f'<div class="grid">{"".join(card(p, "h2") for p in rest)}</div>' if rest else "")
    else:
        listing = '<p class="empty">Our first articles are on their way. Check back soon.</p>'
    head = ld({"@context": "https://schema.org", "@type": "Blog", "name": BLOG_NAME, "url": SITE + "/",
               "description": BLOG_DESC, "publisher": ORG, "inLanguage": "en-IN",
               "blogPost": [{"@type": "BlogPosting", "headline": p["title"], "url": f"{SITE}/{p['slug']}/",
                             "datePublished": p["date"].isoformat()} for p in posts[:20]]})
    body = f"""<section class="intro wrap">
  <p class="kicker">The Trekker Tracker blog</p>
  <h1>Every trekker, <em>home safe.</em></h1>
  <p class="lede">{e(BLOG_DESC)}</p>
</section>
<section class="list wrap" aria-label="Articles">{listing}</section>"""
    return page(title=f"{BLOG_NAME}: trek safety stories and guides", desc=BLOG_DESC, path="/", body=body, head_extra=head)


def not_found() -> str:
    body = """<section class="intro wrap nf"><p class="kicker">404</p><h1>Off the <em>trail.</em></h1>
<p class="lede">We couldn't find that page. It may have moved.</p><p><a class="btn" href="/">See all articles</a></p></section>"""
    return page(title=f"Page not found | {BLOG_NAME}", desc="Page not found.", path="/404.html", body=body, noindex=True)


def rss(posts: list[dict]) -> str:
    items = "".join(f"""
  <item><title>{e(p["title"])}</title><link>{SITE}/{p["slug"]}/</link><guid>{SITE}/{p["slug"]}/</guid>
    <pubDate>{dt.datetime.combine(p["date"], dt.time(6, 0)).strftime("%a, %d %b %Y %H:%M:%S +0530")}</pubDate>
    <description>{e(p["desc"])}</description></item>""" for p in posts[:30])
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
  <title>{BLOG_NAME}</title><link>{SITE}/</link><description>{e(BLOG_DESC)}</description><language>en-in</language>
  <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>{items}
</channel></rss>
"""


def sitemap(posts: list[dict]) -> str:
    last = max([p["updated"] for p in posts], default=dt.date.today())
    urls = [f"  <url><loc>{SITE}/</loc><lastmod>{last.isoformat()}</lastmod></url>"]
    urls += [f"  <url><loc>{SITE}/{p['slug']}/</loc><lastmod>{p['updated'].isoformat()}</lastmod></url>"
             for p in posts if not p["noindex"] and not p["canonical"]]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(urls) + "\n</urlset>\n")


def llms(posts: list[dict]) -> str:
    lines = [f"# {BLOG_NAME}", "", f"> {BLOG_DESC} Trekker Tracker helps trek operators and forest departments "
             "make sure every trekker on a trail is accounted for and gets help fast.", "",
             f"Main site: {MAIN}/", f"Contact: {EMAIL}", "", "## Articles", ""]
    lines += [f"- [{p['title']}]({SITE}/{p['slug']}/): {p['desc']}" for p in posts if not p["noindex"]]
    return "\n".join(lines) + "\n"


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
    posts, errors, seen = [], [], {}
    for f in sorted(POSTS.glob("*.md")) if POSTS.exists() else []:
        if f.name.lower() in ("readme.md",) or f.name.startswith(("_", ".")):
            continue
        try:
            p = load_post(f, today)
        except (PostError, yaml.YAMLError) as ex:
            errors.append(f"{f.name}: {ex}")
            continue
        if p is None:
            continue
        if p["slug"] in seen:
            errors.append(f"{f.name}: same address /{p['slug']}/ as {seen[p['slug']]}; give it a different slug")
            continue
        seen[p["slug"]] = f.name
        posts.append(p)
    if errors:
        print("Blog build stopped. Fix these posts:\n  " + "\n  ".join(errors), file=sys.stderr)
        return 1
    posts.sort(key=lambda p: (p["date"], p["title"]), reverse=True)

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    shutil.copytree(STATIC, out, dirs_exist_ok=True)
    (out / "fonts").mkdir()
    for f in ("inter.woff2", "serif-italic.woff2", "inter-OFL.txt", "instrument-serif-OFL.txt"):
        shutil.copy2(FONTS / f, out / "fonts" / f)
    if IMAGES.exists():
        shutil.copytree(IMAGES, out / "images", ignore=shutil.ignore_patterns(".*"))

    for p in posts:
        d = out / p["slug"]
        d.mkdir()
        (d / "index.html").write_text(post_page(p, [o for o in posts if o is not p]), encoding="utf-8")
    (out / "index.html").write_text(index_page(posts), encoding="utf-8")
    (out / "404.html").write_text(not_found(), encoding="utf-8")
    (out / "feed.xml").write_text(rss(posts), encoding="utf-8")
    (out / "sitemap.xml").write_text(sitemap(posts), encoding="utf-8")
    (out / "llms.txt").write_text(llms(posts), encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8")
    print(f"Built {len(posts)} post(s) into {out}")
    return 0


STYLE_V = "1"

if __name__ == "__main__":
    sys.exit(main())
