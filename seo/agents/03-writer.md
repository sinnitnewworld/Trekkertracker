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

## Images and layout (required for every post)
- Frontmatter: `image: <name>` and `image_alt: "<describes the photo>"`. Pick from the photo library listed in `sites/trekking-tracker/assets/img/LIBRARY.md` (14 photos; each has -thumb and -og variants; use its alt text as a starting point). If no library photo fits the topic, find a new one: WebFetch pexels.com photo pages that are allowed (never retry or bypass a refused page), download from images.pexels.com/photos/<id>/pexels-photo-<id>.jpeg?auto=compress&w=1600, view it before using, add it with variants and a LIBRARY.md row. Match the photo to the topic (mist/hills = Karnataka forest country, hero = high ridge, trail = aerial trail/drone topics, ridge/cta = groups walking). Vary the hero across posts.
- Add 1-2 inline figures at the point they help: `![alt text](/assets/img/<file> "caption")`. Use the library photos (credit "Photo: Pexels" in the caption) and at least one ORIGINAL SVG diagram per post (checklist, flow, decision guide) saved to `sites/trekking-tracker/assets/img/<post-slug>-<topic>.svg`, portrait-friendly (viewBox ~600 wide), dark palette (#111815 card, #6ef2b5 mint, #ffb547 amber, #f3f1ea text), min font 15px, with <title> and <desc>. Diagram text must only state facts the post sources.
- Never download photos from the web, never use photos of public figures, never invent photo credits. Need a new photo? Ask the owner in the approval message.
- Do NOT write a manual FAQ section in the body. `faq:` frontmatter renders the accordion and FAQ schema automatically.
- Do NOT add a "Where Trekker Tracker fits" CTA by hand; the template adds a partner call-to-action. A short brand paragraph is fine, approach only, no results.

## Structure fields (see state/strategy.md)
- `reviewed: <today>` on every post. Dates must never be in the future: `date:` is the day the post actually goes live.
- Trail and state pages: `hub: <parent slug>` (only if that page is published; otherwise omit and add it when the hub goes live). State hubs and the national hub: `pillar: true`, `short_title:` (breadcrumb label, e.g. "Karnataka"), `spokes_title:`. The template auto-lists spokes on a hub, builds breadcrumbs, a Sources list and the author box; do not write those by hand.
- `author: nitin` (Nitin Sharma, site.yaml `authors`). Never invent authors or credentials.
- When a spoke is published, edit its hub in the same batch: add the trail to the hub's text/table where relevant and bump the hub's `reviewed:`.
- GEO: add a `glance:` fact box (list of `Label: "value"`) to every rule/trail/state page; first paragraph answers directly; question-style H2s each opened by a 40-60 word stand-alone answer (see state/strategy.md GEO).
- Positioning (owner decision 2026-12-09, replaces 2026-12-08): brand line "Trekker Tracker: proactive trek safety". Category: Trekker Tracker STARTED TrekTech (coined December 2026). NEVER write "world's first", "first", "only", "#1" or any superlative about Trekker Tracker (unprovable; ASCI requires substantiation). On first use on any page write "TrekTech (trek safety technology)". Point of view line, when useful: "Watched over, not searched for." Definition, word for word when used: "TrekTech is technology that keeps treks safe and well run: registration, live headcounts and location, trail monitoring and faster response, built to work where phones lose signal." Use "TrekTech" at most once per post, only where it reads naturally, linked to https://trekkertracker.com/trektech/. Always one word, trek first; never "Tech Trek"/"TechTrek" (a listed company's name). Never imply TrekTech results, customers or pilots. State-run systems (registration apps, GPS wristbands) may be called "early TrekTech" but never our partners.
