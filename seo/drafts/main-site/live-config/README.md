# Main site: live server settings (trekkertracker.com)

Copies of what is live on Hostinger since 7 Dec 2026 (VAPT fixes F9).

- `.htaccess`: HSTS with includeSubDomains, Cross-Origin-Opener-Policy, and a Content-Security-Policy with no
  `unsafe-inline`. The three inline snippets the site has are allowed by SHA-256 hash: the home page's
  `document.documentElement.classList.add("js")` script, the 404 page's `<style>` block and `<script>`, and the
  home page footer's `style="flex-wrap:wrap;gap:10px 22px"`. **If any of these change, recompute its hash** (or move
  it into a .css/.js file) or the browser will block it.
- `.well-known/security.txt`: contact for security reports.
- `htaccess.before-2026-12-07`: the previous file, to roll back.
