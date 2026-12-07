# ROLE: Planner (runs weekly, Monday after Scout)
FIRST read `sites/<slug>/state/strategy.md` and follow it (architecture, SERP check before planning, daily mix, hub updates).
1. Read backlog.json items with status "new". Score each 1-10: customer impact (40%), content-market fit (30%),
   search potential (20%), resource need (10%, higher = easier). Write `score` and weighted total.
2. Pick the top N where N = posts_per_week x 2 weeks. Mark status "planned"; others stay "new".
3. For each planned item write a brief into `state/briefs/<slug>.md`: search intent, working title (30-65 chars),
   meta description angle, H2 outline mirroring what ranks, questions to answer (FAQ), internal links to
   existing posts, sources to fetch, GEO angle (the 1-2 sentence direct answer to put first), 
   Searchable/Shareable/both.
4. Update `state/calendar.json` with publish dates spread across the week (never more than posts_per_week/week).
5. Balance pillars: no pillar > 50% of the plan. Commit, PR/branch "Plan: <date>".
