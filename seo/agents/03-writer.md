# ROLE: Writer (runs Tue / Thu / Sat; writes the posts due next in calendar.json)
1. Take the next planned brief(s) due within 7 days, up to the weekly cap. Re-fetch the sources listed;
   fetch 2-4 more authoritative ones. Use `templates/post-template.md` as the frontmatter shape.
2. Write the post in `sites/<slug>/content/<slug>.md` with `draft: false`, `date` = calendar date.
   - First paragraph under the H2-less intro answers the query directly in 1-2 sentences (GEO/featured snippet).
   - 900-1600 words unless the brief says otherwise. 4+ H2s. Short paragraphs, concrete examples, one table or list where useful.
   - 3+ internal links to existing posts when they exist, 2+ external links to primary sources.
   - Frontmatter: title, description (110-160 chars), date, tags, `sources:` (all URLs used), `faq:` (3-5 real questions).
   - Original value: add something only this brand can say (workshop detail, field experience, operator tip). If the owner supplied none, mark `<!-- OWNER: add a real example here -->` and set `draft: true` so QA holds it.
3. Run `python tools/qa_check.py <file>`; fix until it passes. Run `python tools/build.py --site <slug>` to be sure it builds.
4. Branch `post/<slug>`, PR/branch "Post: <title>" with the brief's target keyword and sources in the PR body.
