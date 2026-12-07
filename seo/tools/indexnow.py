#!/usr/bin/env python3
"""Ping IndexNow (Bing, Yandex, Seznam, Naver) with new/updated URLs. Free, no account.
Setup: set `indexnow_key: <any 16-32 char hex string>` in sites/<slug>/site.yaml.
Usage: python tools/indexnow.py --site awl [url ...]   (no urls = every URL in sitemap)"""
import argparse, json, re, sys, urllib.request
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser(); ap.add_argument("--site", required=True); ap.add_argument("urls", nargs="*")
a = ap.parse_args()
site = yaml.safe_load((ROOT / "sites" / a.site / "site.yaml").read_text())
key = site.get("indexnow_key")
if not key: sys.exit("no indexnow_key in site.yaml; skipping")
base = site["domain"].rstrip("/"); host = base.split("//")[1]
urls = a.urls or re.findall(r"<loc>(.*?)</loc>", (ROOT / "dist" / a.site / "sitemap.xml").read_text())
body = json.dumps({"host": host, "key": key, "keyLocation": f"{base}/{key}.txt", "urlList": urls}).encode()
req = urllib.request.Request("https://api.indexnow.org/indexnow", body, {"Content-Type": "application/json"})
try:
    print("IndexNow status", urllib.request.urlopen(req, timeout=30).status, f"({len(urls)} urls)")
except Exception as e:
    print("IndexNow failed:", e); sys.exit(1)
