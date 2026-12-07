# Main-site buyer pages (DRAFT, not deployed)

Four inner pages for https://trekkertracker.com/, for the owner's review. Nothing here is live.

| Page | URL when live | Target search queries |
|---|---|---|
| `for-forest-departments/index.html` | https://trekkertracker.com/for-forest-departments/ | trek safety monitoring, trekking management system for forest department, Karnataka trekking SOP compliance, forest department trek monitoring, trail headcount system |
| `for-trek-operators/index.html` | https://trekkertracker.com/for-trek-operators/ | trek safety software, trekking management system, GPS tracking for trekkers India, trek group tracking app, trek operator safety tools |
| `how-it-works/index.html` | https://trekkertracker.com/how-it-works/ | drone trail surveillance, drone monitoring for trekking, how trek safety monitoring works, trekker tracking with drones and GPS |
| `about/index.html` | https://trekkertracker.com/about/ | Trekker Tracker, trekking safety platform India, about Trekker Tracker |

Shared styles: `pages.css` (goes at the site root next to `v2.css`). Pages load `/v2.css?v=7` (which imports `site.css`) and `/pages.css?v=1`. No JavaScript, no inline styles. All asset paths are root-absolute (`/assets/img/...`), so the pages work from their slug folders.

Each page has: a unique title and meta description, canonical, Open Graph tags reusing `/og.jpg`, JSON-LD (Organization + WebSite + WebPage/AboutPage with BreadcrumbList; FAQPage on the operators page), one H1, the home page header and footer (nav links made absolute, footer links to all four pages), and a page-specific mailto subject.

## To go live

1. Upload `pages.css` to the site root and each folder to the root (e.g. `/for-forest-departments/index.html`).
2. Add to `sitemap.xml`:

```xml
  <url><loc>https://trekkertracker.com/for-forest-departments/</loc><lastmod>YYYY-MM-DD</lastmod></url>
  <url><loc>https://trekkertracker.com/for-trek-operators/</loc><lastmod>YYYY-MM-DD</lastmod></url>
  <url><loc>https://trekkertracker.com/how-it-works/</loc><lastmod>YYYY-MM-DD</lastmod></url>
  <url><loc>https://trekkertracker.com/about/</loc><lastmod>YYYY-MM-DD</lastmod></url>
```

3. Consider linking the pages from the home page footer too (the home page footer currently has only "Partner with us" and "Blog").

## Points for the owner to check

- Karnataka SOP details are from the Outlook Traveller report (linked on the pages); re-check against the current Forest Department SOP before publishing.
- The pages say we have no connection to the Aranya Vihaara portal today, and that which GPS sources we connect is agreed trail by trail. Correct these if that has changed.
- "Each count sits next to the number registered" and "checkpoints marked overdue" describe the checkpoint/registration features as presented on the earlier site; confirm they match the product.
- The "can / cannot see" list on How it works is general drone physics (canopy, weather, one stretch at a time), not test results. No accuracy figures are given.

Screenshots of each page (desktop, 1280 wide, scaled to 1000px) are in `screens/`.
