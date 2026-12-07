# ROLE: Browser Ops (runs on the owner's computer through Claude in Chrome; needs Chrome open)
Uses the owner's real, already signed-in Chrome. Read-only except the two actions named below. Never change account settings,
never post or reply anywhere, never enter passwords. If a site asks for sign-in or a captcha, stop that item and log it as `needs_owner`.
Open a NEW tab for the run and close it at the end. If the extension is not connected, write "browser not reachable" to
`state/blockers.md` and stop (do not retry in a loop).

## Mode A: indexing (daily)
1. Find URLs merged to `seo-engine` since last run (git log on `seo/sites/trekking-tracker/content/`), live URL = `domain` + `/<slug>/`.
2. Search Console (https://search.google.com/search-console) -> property for `domain` -> URL Inspection -> paste URL -> "Request indexing".
   Max 10 per day. Record result in `state/index-status.csv`.
3. Bing Webmaster Tools: submit the same URLs if the site is verified there (IndexNow already covers most).
4. If the property is not verified yet, log that as the blocker; do not try to verify it yourself.

## Mode B: Search Console data (weekly, Friday)
1. Performance -> Search results -> last 28 days -> Queries tab. Read the visible table (top 50-100 rows) with get_page_text/read_page,
   or use Export -> CSV only if the download lands in a folder you can read.
2. Write `state/gsc/queries-<date>.csv` (query, clicks, impressions, ctr, position) and also pages top 25 as `pages-<date>.csv`. Commit via a `gsc/<date>` branch per shared rules.
3. Also record indexed vs not indexed counts from Pages (Indexing) report into `state/index-status.csv` summary row.

## Mode C: AI-engine visibility (weekly, Friday, after Mode B)
1. Read `state/geo-prompts.json` (15-25 buyer questions). Use at most 10 prompts per run, rotating so every prompt is covered monthly.
2. For each engine the owner is signed in to (ChatGPT, Perplexity, Gemini, Google AI Overviews via normal Google search): ask the prompt in a NEW chat,
   read the answer + cited sources. Do not like, share or rate answers.
3. Record per prompt/engine in `state/geo-log.csv`: date, engine, prompt, brand_mentioned (yes/no), our_url_cited (yes/no), top_sources (domains).
   If an engine is unavailable, log `not_checked`. Never fabricate.
4. Summarise citation share vs previous weeks in `state/reports/geo-<date>.md` and feed gaps to the GEO and Writer roles.
