# blog.trekkertracker.com

The blog is built from Markdown files. The SEO/GEO tool writes one file per article; GitHub builds the site and Hostinger publishes it, usually within a few minutes. No one has to press anything.

## Where the tool writes

- **Repository:** `sinnitnewworld/Trekkertracker`
- **Branch:** `ccr-0764290e-nwsxvq` (the default branch)
- **Folder:** `blog/posts/`, one `.md` file per article
- **Images (optional):** `blog/images/`. In a post, refer to them as `/images/name.webp`. Full `https://` image links also work.

Name each file after the article's address, for example `blog/posts/monsoon-trek-safety-checklist.md` → `https://blog.trekkertracker.com/monsoon-trek-safety-checklist/`. A date in front is fine and is left out of the address (`2026-12-07-monsoon-trek-safety-checklist.md`).

To change an article, the tool edits the same file. To remove it, it deletes the file or sets `draft: true`.

## File format

Front matter (between `---` lines), then the article in Markdown:

```markdown
---
title: "How to plan a safe monsoon trek in the Western Ghats"
description: "A practical checklist for trek operators: weather windows, group size, check-in points and what to do when someone falls behind."
date: 2026-12-07
updated: 2026-12-09
slug: monsoon-trek-safety-checklist
tags: [trek safety, Western Ghats, monsoon]
image: /images/monsoon-ridge.webp
image_alt: "Trekkers in rain jackets on a misty ridge"
author: "Trekker Tracker team"
faq:
  - q: "Is it safe to trek in the monsoon?"
    a: "It can be, with small groups, set turnaround times and a way to count everyone."
  - q: "How many guides should a group have?"
    a: "A common rule is one guide for every ten trekkers."
---

Opening paragraph that answers the question directly.

## First section
...
```

| Field | Needed? | What it does |
|---|---|---|
| `title` | yes* | Page title and headline. *If missing, the first `# Heading` line is used. |
| `description` | recommended | Search result snippet and the article's intro line. If missing, the first 155 characters are used. Also accepted: `meta_description`, `excerpt`, `summary`. |
| `date` | recommended | Publish date, `YYYY-MM-DD`. **A future date schedules the post**: it goes live on that day (the blog rebuilds daily at about 6 am IST). Also accepted: `published`, `publish_date`. |
| `updated` | optional | Last-updated date, shown on the page and sent to search engines. |
| `slug` | optional | The address. Defaults to the file name. |
| `tags` | optional | Topics, shown on the page and used as keywords. Also accepted: `keywords`, `categories`. |
| `image`, `image_alt` | optional | Cover image (also the picture shown when the link is shared). Also accepted: `cover`, `featured_image`, `og_image`. |
| `author` | optional | Defaults to "Trekker Tracker team". |
| `faq` | optional | Questions and answers, shown at the end and marked up as an FAQ for Google and AI search. `q`/`a` or `question`/`answer`. |
| `draft: true` | optional | Keeps the post off the site. |
| `canonical` | optional | Only if the article first appeared elsewhere: the original's full URL. |
| `noindex: true` | optional | Publishes the page but asks search engines not to list it. |

Markdown supports headings, lists, tables, quotes, links, images and footnotes. Don't repeat the title as a `#` heading in the body (if it's there, it is removed automatically); start sections at `##`.

**Not allowed in posts:** scripts, embedded frames, forms and inline styles. They are stripped, and the site's security settings block them anyway, so nothing in a post can run code.

## What the build adds for SEO and AI search (GEO)

- One clean, fast page per article: no scripts, self-hosted fonts.
- Title, description, canonical link, Open Graph and Twitter tags.
- Structured data:
  - `BlogPosting` with dates, author and publisher;
  - `BreadcrumbList`;
  - `FAQPage` when `faq` is given;
  - `Blog` on the home page.
- A table of contents when an article has three or more `##` sections.
- `sitemap.xml`, `feed.xml` (RSS), `robots.txt`, and `llms.txt`, a plain list of articles with summaries for AI assistants.
- A "Partner with us" box on every article, linking to hello@trekkertracker.com.

## If a post has a problem

The build stops and nothing changes on the live blog, so one bad file can't break the site. The failed run on GitHub's Actions tab, under "Blog", lists each file and what to fix, for example `bad date 'tomorrow'; use YYYY-MM-DD`, or two posts sharing the same slug.

## How it's wired

1. `.github/workflows/blog.yml` runs `blog/build.py` when anything in `blog/` changes, and daily.
2. It commits the finished site to the `blog-live` branch, which holds only the built pages.
3. Hostinger's Git auto-deploy for blog.trekkertracker.com pulls `blog-live` on every push.

To try it locally: `pip install markdown==3.7 pyyaml==6.0.2 && python3 blog/build.py /tmp/blog && python3 -m http.server -d /tmp/blog`.
