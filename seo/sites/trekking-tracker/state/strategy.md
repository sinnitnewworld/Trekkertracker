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
