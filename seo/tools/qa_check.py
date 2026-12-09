#!/usr/bin/env python3
"""Deterministic QA gate for posts. Exit 1 if any post fails.
Usage: python tools/qa_check.py [--site slug] [files...]"""
import re, sys, argparse
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parent.parent
FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.S)
BANNED = ["world's first", "worlds first", "india's first", "the only platform", "#1 trek", "in today's fast-paced world", "delve", "game-changer", "unlock the power", "in conclusion,",
          "it is important to note", "tapestry", "navigating the landscape"]
STAT = re.compile(r"\b\d+(\.\d+)?\s?(%|percent|crore|lakh|million|billion)\b", re.I)

def check(path):
    errs, warns = [], []
    m = FM.match(path.read_text(encoding="utf-8"))
    if not m: return [f"{path.name}: missing frontmatter"], []
    meta = yaml.safe_load(m.group(1)) or {}; body = m.group(2)
    t, d = meta.get("title", ""), meta.get("description", "")
    if not 30 <= len(t) <= 65: errs.append(f"title length {len(t)} (want 30-65)")
    if not 110 <= len(d) <= 160: errs.append(f"description length {len(d)} (want 110-160)")
    if not meta.get("date"): errs.append("missing date")
    if re.search(r"^# ", body, re.M): errs.append("body must not contain an H1 (title is the H1)")
    words = len(re.findall(r"\w+", body))
    if words < 600 and not meta.get("allow_short"): warns.append(f"only {words} words")
    if len(re.findall(r"^## ", body, re.M)) < 3 and words >= 600: warns.append("fewer than 3 H2 sections")
    if not meta.get("faq"): warns.append("no FAQ block (helps AI answers)")
    if not meta.get("image"): warns.append("no hero image (set image: and image_alt:)")
    elif not meta.get("image_alt"): errs.append("image set but image_alt missing")
    for alt_, src in re.findall(r"!\[([^\]]*)\]\(([^)\s]+)", body):
        if not alt_.strip(): errs.append(f"inline image without alt text: {src}")
    if not re.search(r"^!\[", body, re.M): warns.append("no inline figure/diagram in body")
    if re.search(r"^## (Frequently asked|FAQ)", body, re.M | re.I): errs.append("manual FAQ section in body; use faq: frontmatter only")
    links = re.findall(r"\]\((https?://[^)]+|/[^)]*)\)", body)
    if not links: warns.append("no links at all (add internal + source links)")
    low = body.lower()
    for b in BANNED:
        if b in low: errs.append(f"banned phrase: '{b}'")
    stats = STAT.findall(body)
    if stats and not meta.get("sources"):
        errs.append("statistics present but no 'sources:' list in frontmatter")
    if "TODO" in body or "[CITATION" in body or "lorem" in low: errs.append("placeholder text left in body")
    return errs, warns

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--site"); ap.add_argument("files", nargs="*")
    a = ap.parse_args()
    files = [Path(f) for f in a.files]
    if not files:
        dirs = [ROOT / "sites" / a.site / "content"] if a.site else list((ROOT / "sites").glob("*/content"))
        files = [f for d in dirs for f in d.glob("*.md")]
    bad = 0
    for f in files:
        e, w = check(f)
        for x in e: print(f"FAIL {f}: {x}")
        for x in w: print(f"warn {f}: {x}")
        bad += bool(e)
    print(f"{len(files)} file(s), {bad} failing"); sys.exit(1 if bad else 0)
