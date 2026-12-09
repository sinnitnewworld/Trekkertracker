# SEO strategy (owner approved 2026-12-07). Planner and Writer read this every run.

## Positioning
New domain, zero authority, YMYL-adjacent safety topic. Win on freshness, structure and trust, not volume.
Do NOT target head terms dominated by big sites (Indiahikes, Tripoto, Thrillophilia, large tour operators),
e.g. "<famous trek> in <month>", "best time for <famous trek>". Before planning any topic, WebSearch it and
skip it if page 1 is all strong, specific, up-to-date pages. Prefer SERPs made of news articles, thin
operator pages or stale (pre-2026) guides.

## Architecture: all-India, built state by state (depth before breadth)
- National hub: `trekking-rules-india` ("Trekking rules in India by state"). Lists every state we cover with
  a link; states not yet covered appear as plain text marked "coming", never as thin stub pages.
- State hubs (pillar: true, hub: trekking-rules-india): Karnataka first (`karnataka-forest-department-trekking-rules`
  is the Karnataka hub; keep this URL), then Uttarakhand, Himachal Pradesh, then Kerala, Sikkim, Ladakh,
  J&K, Maharashtra, Tamil Nadu, Nepal (launch order from site.yaml).
- Trail spokes (hub: <state hub slug>): one page per notified/regulated trail, same template:
  direct answer; status and season (sourced, dated); how to book; guide and group rules; on-trail rules;
  safety notes and nearest help; FAQ; sources. Only write a trail page if its 2026 status/rules can be
  sourced. One trail per page, never two pages for the same trail (cannibalization).
- Explainer clusters: rescue and response (drones in SAR, SDRF/forest/police roles, family "unreachable"
  steps), operator playbooks (SOP check-in sheet, headcount protocol, incident log, emergency checklist),
  family guides. Each explainer links to the relevant state hub.
- Link assets: "How Indian states track trekkers" comparison (Himachal Trekking Management System,
  Uttarakhand GPS wristbands, Karnataka SOP and app registration), free operator templates.

## Daily mix (3 posts/day in week 1)
About 2 state/trail rule pages + 1 explainer, operator or family post. Update a hub page whenever a spoke
under it is published (add it to the hub's trail table and bump `reviewed:`).

## Trust (E-E-A-T)
Every page: `reviewed:` date, sources prefer government/official pages over news, named author once the
owner supplies one in site.yaml `authors`. Never sensationalize incidents; never name or describe victims.
Pre-launch: product sections describe the approach only.

## Internal linking
Spoke -> its hub (breadcrumb + in-text), hub -> all spokes (auto list), state hub -> national hub,
explainers -> relevant hubs, every post -> 3+ related posts where they exist.

## Measure
Search Console: impressions and top-10 queries for trail and state-rules pages, indexed vs published,
referring domains, enquiries (mailto subject carries the post slug).

## GEO (AI answers: ChatGPT, Perplexity, Gemini, Google AI Overviews, Copilot, Claude)
- Goal: be the source AI tools quote for Indian trekking rules and trek-safety questions, and be named when people ask about trek-safety monitoring.
- Every rule/trail page has a `glance:` fact box (booking, guide rule, group size, check-ins, season/status, rules in force) with dated, sourced facts. AI tools lift these.
- First paragraph = a 1-2 sentence direct answer that stands alone. Use question-style H2s that match how people ask (see state/geo-prompts.json), each followed by a 40-60 word self-contained answer, then detail.
- State numbers with units and dates ("1 guide per 10 trekkers", "announced April 2026"). Name the authority. Link the official source in-text.
- Use the same entity sentence for the brand everywhere (site.yaml `entity_description`). Never vary the product description.
- Bing matters: ChatGPT search and Copilot lean on Bing's index. IndexNow runs on every publish.
- Off-site mentions drive brand answers: LinkedIn, Crunchbase, Reddit/Quora answers, trekking community sites and press using the entity sentence and linking the site.
- Measure weekly with state/geo-prompts.json in each engine (09-browser-ops Mode C, needs owner's Chrome); log to state/geo-log.csv; never fabricate results.

## Positioning (owner decision, 2026-12-09; replaces the 2026-12-08 "world's first TrekTech platform" line)

- Category: Trekker Tracker STARTED TrekTech (trek safety technology), coined December 2026. An origin fact, not a "first" claim.
- Point of view: "Watched over, not searched for." Search and rescue starts after something goes wrong; TrekTech starts before.
- Brand line (titles, descriptions, schema, llms.txt): "Trekker Tracker: proactive trek safety."
- Proof: one live view of every trek (registrations, GPS, checkpoints, drone video); SOP-ready records (headcounts, 30-minute check-ins); privacy by design.
- No superlatives about Trekker Tracker anywhere (world's first, only, #1, leading).
- Launch event: TrekTech Report 2027, the state of trek safety in India, on 17 April 2027 (first anniversary of Karnataka's trekking SOP).
- Full plan: Trekker Tracker positioning and GEO content strategy doc (https://claude.ai/artifact/3C3NPEMHKc6iuJvJBECrJs). Earlier TrekTech plan: https://claude.ai/artifact/6rm3kEwndyZEzeoh34KUZg.
- Content pillars: (1) trekking rules and the SOP, (2) SOP compliance for operators, (3) families and trekkers, (4) TrekTech, the category (report, manifesto, glossary, state index).
- Ranked next pieces: Karnataka SOP compliance kit (templates); every Karnataka forest trek in one dated table; TrekTech Report 2027; manifesto "Watched over, not searched for"; what the Karnataka trekking app records; state trek safety index.
- Hub: https://trekkertracker.com/trektech/ (main site, live 2026-12-08). Every state hub carries a "TrekTech on these trails" box (template, automatic for `pillar: true`).
- New blog topics to add to the backlog, in this order: "How Indian states already use tech on trails" (policy explainer), "What to do if a trekker goes missing" (if not already covered), "GPS watch vs PLB vs phone apps vs TrekTech" (comparison), "TrekTech glossary: checkpoint, headcount, overdue alert, trail control".
- Measure monthly: Google position for "TrekTech" and "trektech india"; Search Console impressions for queries containing "trektech"; AI answers to "What is TrekTech?" (see geo-prompts.json).
