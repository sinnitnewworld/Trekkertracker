#!/usr/bin/env bash
# Builds the copy of V2 that goes live on trekkertracker.com (Hostinger public_html).
# Launch version: no contact form and no draft Privacy/Terms pages yet.
# "Partner with us" opens an email to hello@trekkertracker.com instead.
# Usage: website/build-launch.sh <output-dir>
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?give an output folder}"
rm -rf "$OUT"; mkdir -p "$OUT/assets/fonts" "$OUT/assets/img"

MAIL='mailto:hello@trekkertracker.com?subject=Partnering%20with%20Trekker%20Tracker'

for f in index.html how-it-works.html 404.html main.js v2.css favicon.svg favicon-32.png apple-touch-icon.png \
         icon-192.png icon-512.png og.jpg robots.txt site.webmanifest .htaccess; do
  cp "$SRC/v2/$f" "$OUT/$f"
done
cp "$SRC/site.css" "$OUT/site.css"
cp "$SRC"/assets/fonts/*.woff2 "$SRC"/assets/fonts/*OFL.txt "$OUT/assets/fonts/"

# Only the photos the page uses.
for img in $(grep -oh 'assets/img/[a-z0-9-]*\.webp' "$SRC/v2/index.html" "$SRC/v2/v2.css" | sort -u); do
  cp "$SRC/$img" "$OUT/$img"
done

# The "How it works" film: real drone clips and the detector's boxes.
mkdir -p "$OUT/media"; cp "$SRC"/real/media/*.{mp4,webp,json} "$OUT/media/"
sed -i 's#\.\./real/media/#media/#g; s#\.\./assets/#assets/#g' "$OUT/how-it-works.html"
sed -i "s#href=\"partner\.html\"#href=\"$MAIL\"#g" "$OUT/how-it-works.html"

# Paths: on the live site everything sits at the root.
sed -i 's#\.\./assets/#assets/#g; s#\.\./site\.css#site.css#g' "$OUT/index.html" "$OUT/v2.css"
# Partner links become an email; footer drops the draft legal pages.
sed -i "s#href=\"partner\.html\"#href=\"$MAIL\"#g; s#<a href=\"privacy\.html\">Privacy</a>##; s#<a href=\"terms\.html\">Terms</a>##" "$OUT/index.html"

cat > "$OUT/sitemap.xml" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://trekkertracker.com/</loc><lastmod>$(date +%F)</lastmod></url>
  <url><loc>https://trekkertracker.com/how-it-works.html</loc><lastmod>$(date +%F)</lastmod></url>
</urlset>
EOF

# Fail if anything still points at pages or paths that are not in the launch copy.
if grep -n 'partner\.html\|privacy\.html\|terms\.html\|\.\./' "$OUT"/*.html "$OUT"/*.css; then
  echo "build-launch: leftover links above" >&2; exit 1
fi
echo "Built launch copy in $OUT"
