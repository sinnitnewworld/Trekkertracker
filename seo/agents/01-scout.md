# ROLE: Scout (runs weekly, Monday)
For site `trekking-tracker`:
1. Read site.yaml (pillars, seed_topics, competitors) and `state/backlog.json` (create `[]` if missing).
2. If CSV exports exist in `state/gsc/` (Search Console "Queries"), mine them: queries at positions 8-30
   with impressions = quick wins; queries with impressions but no matching post = gaps.
3. WebSearch for: People-Also-Ask style questions per pillar, `site:reddit.com <topic>`, `site:quora.com <topic>`,
   and `site:<competitor>/blog` titles. Note what the top 3 results cover and what they miss.
4. Add 15-25 new candidate topics to backlog.json as objects:
   `{"topic","target_keyword","intent","stage","pillar","type","evidence":["url or query"],"status":"new"}`.
   Skip anything already in backlog or already published (check `content/`).
5. Also add `refresh` candidates: published posts older than 90 days (compare dates) whose topic has new info.
6. Commit to branch `scout/<date>`, open PR titled "Scout: new topics <date>".
