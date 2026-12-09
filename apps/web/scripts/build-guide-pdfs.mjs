// Makes the printable PDFs of the user guides into docs/guides/pdf/ (one per role, one for everyone together, and
// the index). Run it after changing a guide or its pictures, and commit the PDFs:
//   node apps/web/scripts/build-guide-pdfs.mjs
// Needs Playwright with Chromium (the same as the end-to-end tests).
import { mkdirSync, mkdtempSync, rmSync, statSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { buildGuides, DEFAULT_SRC } from './build-guides.mjs';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const src = process.argv[2] || DEFAULT_SRC;
const tmp = mkdtempSync(join(tmpdir(), 'tt-guides-'));
const { guides, problems } = buildGuides(src, tmp, { mode: 'pdf' });
if (problems.length) {
  console.error(`Guides: ${problems.length} problem(s)\n  ${problems.join('\n  ')}`);
  process.exit(1);
}
const outDir = join(src, 'pdf');
mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage();
const footer = `<div style="width:100%;font:8px system-ui,sans-serif;color:#56605c;padding:0 13mm;display:flex;justify-content:space-between">
  <span class="title"></span><span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>`;
for (const g of guides) {
  await page.goto(pathToFileURL(join(tmp, g.md.replace(/\.md$/, '.html'))).href, { waitUntil: 'load' });
  await page.evaluate(async () => {
    for (const img of document.images) { img.loading = 'eager'; if (!img.complete) await new Promise((r) => { img.onload = img.onerror = r; }); }
  });
  const file = join(outDir, g.pdf);
  await page.pdf({ path: file, format: 'A4', printBackground: true, displayHeaderFooter: true,
    headerTemplate: '<span></span>', footerTemplate: footer, margin: { top: '14mm', bottom: '16mm', left: '13mm', right: '13mm' } });
  console.log(`${g.pdf}  ${(statSync(file).size / 1e6).toFixed(1)} MB`);
}
await browser.close();
rmSync(tmp, { recursive: true, force: true });
