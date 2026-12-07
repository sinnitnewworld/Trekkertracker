# SEO + GEO Engine

One repo, many sites. Claude scheduled tasks act as the team (scout, planner, writer, QA, technical,
indexer, GEO, reporter). GitHub Actions do the deterministic checks. You approve by merging a pull request.
Runs on your Claude subscription. Everything else is free tier.

## Loop
Scout (Mon) -> Planner (Mon) -> Writer (Tue/Thu/Sat) -> QA (same days) -> you merge -> Cloudflare deploys
-> Indexer pings -> Technical (Wed) / GEO (Fri) -> Reporter (Sun) -> learnings feed the next Planner run.

## One-time setup (about 10 minutes, Trekker Tracker)
1. Cloudflare Pages -> Create project -> connect `sinnitnewworld/trekkertracker`.
   Production branch: `seo-engine`. Root directory: `seo`.
   Build command: `pip install -r requirements.txt && python tools/build.py --site trekking-tracker`
   Output directory: `dist/trekking-tracker`
2. Copy the `*.pages.dev` address Cloudflare gives you into `domain` and `main_site` in
   `seo/sites/trekking-tracker/site.yaml` (or add your own domain later).
3. Verify that address in Google Search Console and Bing Webmaster Tools, submit `/sitemap.xml`.
4. Optional: drop a monthly Search Console "Queries" CSV into `seo/sites/trekking-tracker/state/gsc/`.

## Folders
- `seo/sites/<slug>/site.yaml`  brand, voice, pillars, cap per week
- `seo/sites/<slug>/content/`   published markdown posts
- `seo/sites/<slug>/state/`     backlog, briefs, calendar, GEO log, reports (the team's memory)
- `agents/`                 one playbook per role (the prompts the scheduled tasks run)
- `tools/`                  build.py, qa_check.py, crawl_check.py, indexnow.py
- `templates/post-template.md`

## Honest limits
- Google indexing can be requested, not forced. AI-engine citations can be earned and tracked, not guaranteed.
- AI-engine checks need a logged-in browser on your computer; without it the GEO role logs "not_checked".
- Posts stay in a human-approval queue until you decide otherwise.
