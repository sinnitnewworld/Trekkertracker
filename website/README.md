# trekkertracker.com: public website

A static site: no build step, no tracking, no requests to other sites.

- `index.html`, `site.css`, `main.js`, `assets/`: the main page. It is a scroll story in nine scenes. The photo stays on screen while you scroll, and the scroll drives what happens: people get marked in the hero photo, the route draws itself up a forest trail, a guide's phone checks a group in, a drone feed counts 10 of 11, and the control room works the alert through to "Resolved". No libraries are used.
- `plain.html`, `style.css`: a plain, fast text version, linked from the main page.

Preview: https://sinnitnewworld.github.io/Trekkertracker/ (first version, kept for review) and https://sinnitnewworld.github.io/Trekkertracker/v2/ (V2: aspirational, impact-led, in `v2/`; it reuses `assets/` and `site.css`). Both are (published from this folder by `.github/workflows/website.yml` on every change).

Upload everything in this folder to the domain's `public_html`, keeping the folder layout.

## Assets and licences
- Photos are from Pexels (free for commercial use, no credit required), resized to WebP. The Pexels photo numbers are:
  - hero: 2161920
  - mist: 5540015
  - trail: 19028281
  - gate: 2385271
  - drone: 28861949
  - ridge: 30867724 (cropped below the flag)
  - hills: 29890282
  - cta: 15847936
- The detection boxes are drawn by hand for this page. They are illustrations, not detector output.
- The control-room and phone screens are rebuilt in HTML from the real app screens (incident progress steps, check-in counts and wristbands).
- Fonts: Inter and Instrument Serif, self-hosted, under the SIL Open Font License (licences in `assets/fonts/`).

## Checked
Checked in Chromium at 1440×900 and 390×844, at several points in every scene. Nothing scrolls sideways, there are no console errors, and the page makes no outside requests.
Not tested: Safari, real phones, and slow connections. Total images are about 2.3 MB, and phones load the smaller versions.

Before it goes live, check the contact address (`hello@trekkertracker.com`) exists as a mailbox.

## V2 (`v2/`): ready for trekkertracker.com
Pages: `index.html` (story), `partner.html` (partner form), `privacy.html` and `terms.html` (drafts, to be reviewed by a lawyer, placeholders marked), `404.html`.
Also: `sitemap.xml`, `robots.txt`, share image `og.jpg`, icons and `site.webmanifest`, and Organization details for search engines in `index.html`.

The partner form posts to `contact.php`, which emails `hello@trekkertracker.com` (change `$to` in the file) and keeps no copy. It has spam traps, checks every field, and blocks header injection. Where PHP isn't available (the GitHub preview), the page offers to open the visitor's email app with the message already written.

`.htaccess` is for Hostinger. It forces HTTPS on the bare domain, adds security headers, compression and caching, and serves `404.html`. `/404.html` at the top of this folder is a copy of `v2/404.html`, so the GitHub preview shows it too.

To go live on Hostinger, upload into `public_html`:
- the contents of `v2/`, including `.htaccess`;
- `assets/`;
- `site.css`, because `v2.css` imports it.

Pages refer to `../assets` and `../site.css`, which resolve to the site root.
