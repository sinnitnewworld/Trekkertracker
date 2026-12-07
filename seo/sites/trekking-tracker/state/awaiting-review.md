# Awaiting owner review
- Branch `post/altitude-sickness-signs-on-a-trek` (includes scout/plan state): https://github.com/sinnitnewworld/trekkertracker/compare/seo-engine...post/altitude-sickness-signs-on-a-trek
  - Post held as draft:true. Needs one real owner example at the OWNER marker, then set draft: false.
  - QA: qa_check PASS, build OK, claims checked against CDC and AAFP pages fetched this run. Score 7/10 (no internal links yet; thin brand angle by design, pre-launch).
  - Briefs for the other 5 planned topics are not written yet (next Planner run).
- Branch `post/karnataka-forest-department-trekking-rules` (branched from the altitude branch, so it also carries that post): https://github.com/sinnitnewworld/trekkertracker/compare/seo-engine...post/karnataka-forest-department-trekking-rules
  - draft:false, qa_check pass, builds. Short (575 words, warned). Claims from Outlook Traveller, The News Minute, Indiahikes; fetched this run. Rules are fresh and may change.
- Indexing NOT run: nothing is merged into seo-engine yet, and site.yaml domain is still the placeholder trekkertracker.pages.dev. Needs real domain from owner, then merge, then `python tools/indexnow.py --site trekking-tracker`.
