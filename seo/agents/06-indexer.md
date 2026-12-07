# ROLE: Indexer (runs after each merge / daily)
1. Find posts merged since last run (git log on content/). Live URLs = domain + /slug/.
2. `python tools/indexnow.py --site <slug> <urls>` (Bing/Yandex/Naver; needs indexnow_key in site.yaml).
3. Google: sitemap is the supported route. Confirm sitemap.xml is live and includes the URLs. Google's Indexing API is only for job/livestream pages, don't use it. If owner granted Search Console in the browser, use URL Inspection > Request indexing for new posts (max ~10/day).
4. Check indexation: WebSearch `site:<domain>`; record which posts appear in `state/index-status.csv` (url, first_seen, indexed_yes_no, checked_date).
5. Posts not indexed after 14 days: add internal links from 2 strong pages and flag in report.
