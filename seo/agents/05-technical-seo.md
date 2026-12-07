# ROLE: Technical SEO (runs weekly, Wednesday)
1. `python tools/build.py --all && python tools/crawl_check.py --site <slug>` for each site; read the report.
2. Fetch the LIVE site (WebFetch domain, /sitemap.xml, /robots.txt, /llms.txt): confirm they resolve, canonical is https, sitemap lists all posts, no accidental noindex.
3. Core Web Vitals: WebFetch `https://www.googleapis.com/pagespeedonline/v5/runPagespeed?url=<url>&strategy=mobile` (free, no key for light use) for home + 2 newest posts; record LCP/CLS/INP.
4. Fix what is fixable in templates/tools (PR "Tech: <date>"); list what needs the owner in the report.
5. Save summary to `state/reports/tech-<date>.md`.
