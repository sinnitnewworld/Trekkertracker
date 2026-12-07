#!/usr/bin/env python3
"""Technical SEO check on built output in dist/<slug>. Offline, no network.
Checks: title/description/canonical/H1 present, duplicate titles, broken internal links,
orphan pages, sitemap coverage, valid JSON-LD. Writes sites/<slug>/state/reports/tech-<date>.md"""
import re, sys, json, argparse
from datetime import date
from pathlib import Path
from urllib.parse import urlparse
import yaml
ROOT = Path(__file__).resolve().parent.parent

def run(slug):
    site = yaml.safe_load((ROOT / "sites" / slug / "site.yaml").read_text())
    base = site["domain"].rstrip("/"); dist = ROOT / "dist" / slug
    if not dist.exists(): sys.exit(f"build first: {dist} missing")
    pages = {p.relative_to(dist).as_posix(): p for p in dist.rglob("index.html")}
    issues, titles, inlinks = [], {}, {k: 0 for k in pages}
    for rel, p in pages.items():
        h = p.read_text(encoding="utf-8")
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        if not t: issues.append(f"{rel}: no <title>")
        else: titles.setdefault(t.group(1), []).append(rel)
        for need, pat in [("meta description", r'<meta name="description" content="[^"]{50,}'),
                          ("canonical", r'<link rel="canonical" href="https?://'),
                          ("single H1", None)]:
            if need == "single H1":
                if len(re.findall(r"<h1", h)) != 1: issues.append(f"{rel}: H1 count != 1")
            elif not re.search(pat, h): issues.append(f"{rel}: missing/short {need}")
        for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
            try: json.loads(blob)
            except Exception: issues.append(f"{rel}: invalid JSON-LD")
        if re.search(r"<style\b|\sstyle=|<script(?![^>]*ld\+json)", h): issues.append(f"{rel}: inline <style>/style=/<script> (host CSP blocks it; use /assets/blog.css)")
        for href in re.findall(r'href="([^"#]+)"', h):
            u = urlparse(href)
            if u.netloc and not href.startswith(base): continue
            path = (u.path if u.netloc else href.split("?")[0]).lstrip("/")
            if path.endswith(".xml") or path.endswith(".txt") or (path and (dist / path).is_file()): continue
            target = (path.rstrip("/") + "/index.html").lstrip("/") if path else "index.html"
            if target in pages: inlinks[target] += 1
            elif u.netloc or href.startswith("/"): issues.append(f"{rel}: broken internal link {href}")
    for t, rels in titles.items():
        if len(rels) > 1: issues.append(f"duplicate title on {', '.join(rels)}")
    for rel, n in inlinks.items():
        if rel != "index.html" and n == 0: issues.append(f"{rel}: orphan page (no internal links in)")
    sm = (dist / "sitemap.xml").read_text()
    for rel in pages:
        loc = base + "/" + rel.replace("index.html", "")
        if rel != "index.html" and loc not in sm: issues.append(f"{rel}: not in sitemap")
    rep = ROOT / "sites" / slug / "state" / "reports"; rep.mkdir(parents=True, exist_ok=True)
    out = rep / f"tech-{date.today()}.md"
    out.write_text(f"# Technical check {date.today()} ({slug})\n\nPages: {len(pages)}\n\n" +
                   ("\n".join(f"- {i}" for i in issues) or "No issues found.") + "\n")
    print(out.read_text()); return 1 if issues else 0

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--site", required=True)
    sys.exit(run(ap.parse_args().site))
