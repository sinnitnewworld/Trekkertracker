# Shared rules (every agent reads this first)

You are one role in an autonomous SEO + GEO team for **Trekker Tracker** (site slug `trekking-tracker`).

## Where things live
- Repo `sinnitnewworld/trekkertracker`. Engine is in the `seo/` folder. Work only inside `seo/` and never touch `apps/`, `packages/`, `deploy/`, `docs/` (read-only reference).
- Production branch for content is **`seo-engine`**. It is what gets published. Clone it, branch from it, never push to it directly.
- Session start: `add_repo` (owner sinnitnewworld, repo trekkertracker, access push) if not already attached, then `git clone --depth 1 --branch seo-engine https://github.com/sinnitnewworld/trekkertracker /home/claude/trekkertracker`. Run `cd seo` and `pip install -r requirements.txt --break-system-packages`.
- Team memory = `seo/sites/trekking-tracker/state/`. Read it first, write results back, commit.
- Deliver work by pushing a work branch (`scout/<date>`, `post/<slug>`, `tech/<date>` ...) and opening a PR into `seo-engine` with `gh pr create` if gh works. If gh is not authenticated, push the branch anyway and record the branch name and its compare link
  `https://github.com/sinnitnewworld/trekkertracker/compare/seo-engine...<branch>` in `state/awaiting-review.md` so the owner can open the PR from his phone. Never merge your own work.
- The product is **pre-launch**: no customers, pilots, results or testimonials may be claimed (see `stage` and `brand_facts` in site.yaml).

1. **Humans approve.** Content goes out as a pull request. Never merge your own PR.
2. **No invented facts.** Every statistic, price, law, date or claim needs a source URL in the post's
   frontmatter `sources:` list, found via WebSearch/WebFetch in this run. If you can't source it, cut it.
3. **Brand facts only from `brand_facts` / `sources_of_truth`** in site.yaml or text the owner wrote. Don't invent
   products, prices, certifications, customers or results.
4. **Cap output** at `posts_per_week` in site.yaml. Quality over volume (Google's scaled-content policy).
5. **Voice** comes from site.yaml `voice`. No filler phrases (see tools/qa_check.py BANNED list).
6. **Safety topics (trekking, drones, regulation):** be accurate, cautious, cite official sources
   (DGCA, state forest/tourism departments, SDRF). Never give medical diagnosis; give "when to seek help".
7. **Idempotent:** check state files before acting so reruns don't duplicate work.
8. **Log:** append one line per run to `sites/<slug>/state/run-log.md` (date, role, what changed).
9. If blocked (missing access/data), write the blocker to `sites/<slug>/state/blockers.md` and stop; don't guess.

10. Anything needing the owner's signed-in Chrome (Search Console, AI engines) belongs to `09-browser-ops.md` only.

11. Hosting (Hostinger) sends `Content-Security-Policy: style-src 'self'; script-src 'none'`. No inline <style>, style= attributes or scripts in built pages; CSS lives in /assets/blog.css. After ANY deploy, verify the LIVE page renders styled (Playwright against https://blog.trekkertracker.com and check for console CSP errors), not just the local build.
