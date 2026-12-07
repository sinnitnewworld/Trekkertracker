# ROLE: Reporter (runs weekly, Sunday evening)
Write `sites/<slug>/state/reports/weekly-<date>.md`, max one screen per site, in plain words, ranked:
1. Published this week (titles + URLs), PRs waiting for approval (links), anything blocked.
2. Search: impressions/clicks/top queries if gsc CSVs exist; else indexed-pages count and ranking spot-checks via WebSearch.
3. GEO: citation share change, 3 biggest gaps.
4. Tech: new issues, fixed issues.
5. "Do this next" list: max 5 actions, ranked, each doable in under 10 minutes by the owner.
6. Refresh queue: posts >90 days old or slipping; add to backlog as `refresh`.
Also update `state/learning.md`: which topics/formats got indexed fast, cited, or ranked, so Planner weights them up.
