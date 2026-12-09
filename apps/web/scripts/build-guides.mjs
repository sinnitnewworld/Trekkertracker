// Turns the user guides (docs/guides/*.md) into pages the station serves at /guides/, with the PDFs beside them.
// Runs after `vite build` (npm run build). It also checks the guides: every link to another guide, every #section
// and every picture must exist, and every guide must have its PDF (make them with scripts/build-guide-pdfs.mjs).
//   node scripts/build-guides.mjs [docs/guides] [dist/guides]
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, posix, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Marked } from 'marked';

const here = dirname(fileURLToPath(import.meta.url));
export const DEFAULT_SRC = join(here, '../../../docs/guides');

/** Every guide: its markdown file, its page and its PDF (all relative to the guides folder). */
export function listGuides(src) {
  const roles = readdirSync(join(src, 'roles')).filter((f) => f.endsWith('.md')).sort();
  return [
    { md: 'README.md', html: 'index.html', pdf: 'start-here.pdf' },
    { md: 'TOGETHER.md', html: 'together.html', pdf: 'everyone-together.pdf' },
    ...roles.map((f) => ({ md: `roles/${f}`, html: `roles/${f.replace(/\.md$/, '.html')}`, pdf: f.replace(/\.md$/, '.pdf') })),
  ];
}

/** The same anchors GitHub makes from a heading, so links like TOGETHER.md#a9-the-team-gets-ready work here too. */
export function slug(text) {
  return text.toLowerCase().replace(/<[^>]+>/g, '').replace(/[^\p{L}\p{N}\s-]/gu, '').trim().replace(/\s/g, '-');
}

const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/**
 * One guide as a full HTML page.
 * mode 'web': links between guides go to the other pages; 'pdf': they go to the other PDFs in the same folder.
 */
export function renderGuide(src, guide, guides, mode, problems) {
  const byMd = new Map(guides.map((g) => [g.md, g]));
  const text = readFileSync(join(src, guide.md), 'utf8');
  const fromDir = posix.dirname(guide.md);
  const ids = new Set();
  const links = [];
  const marked = new Marked({ gfm: true });
  marked.use({
    renderer: {
      heading({ tokens, depth }) {
        const inner = this.parser.parseInline(tokens);
        let id = slug(inner);
        for (let n = 1; ids.has(id); n++) id = `${slug(inner)}-${n}`;
        ids.add(id);
        return `<h${depth} id="${id}">${inner}</h${depth}>\n`;
      },
      link({ href, title, tokens }) {
        const inner = this.parser.parseInline(tokens);
        if (/^(https?:|mailto:)/.test(href)) return `<a href="${esc(href)}">${inner}</a>`;
        const [path, hash = ''] = href.split('#');
        if (!path) { links.push({ md: guide.md, hash }); return `<a href="#${esc(hash)}">${inner}</a>`; }
        const target = posix.normalize(posix.join(fromDir, path));
        if (target.startsWith('pdf/') && target.endsWith('.pdf')) {
          // A link to one of the PDFs: they sit together in one folder, beside the pages' pdf/ folder.
          const to = mode === 'pdf' ? posix.basename(target) : posix.relative(posix.dirname(guide.html), target);
          return `<a href="${esc(to)}" download>${inner}</a>`;
        }
        const other = byMd.get(target);
        if (!other) {
          // A file outside the guides (for example the installer's README): the station doesn't serve it.
          if (target.startsWith('..')) return `${inner} (in the project files: <code>${esc(posix.normalize(posix.join('docs/guides', target)))}</code>)`;
          problems.push(`${guide.md}: link to a missing guide ${href}`);
          return inner;
        }
        if (hash) links.push({ md: other.md, hash });
        const to = mode === 'pdf' ? other.pdf : posix.relative(posix.dirname(guide.html), other.html);
        return `<a href="${esc(to)}${hash ? `#${esc(hash)}` : ''}"${title ? ` title="${esc(title)}"` : ''}>${inner}</a>`;
      },
      image({ href, text: alt }) {
        if (!existsSync(join(src, fromDir, href))) problems.push(`${guide.md}: missing picture ${href}`);
        return `<img src="${esc(href)}" alt="${esc(alt)}" loading="lazy">`;
      },
    },
  });
  // Wide tables scroll sideways on a phone: the scrolling box can take keyboard focus (WCAG).
  const body = marked.parse(text)
    .replace(/<table>/g, '<div class="table-wrap" tabindex="0" role="region" aria-label="Table, scrolls sideways"><table>')
    .replace(/<\/table>/g, '</table></div>');
  const title = (text.match(/^# (.+)$/m) || [, 'Guide'])[1];
  const up = posix.relative(posix.dirname(guide.html), '.') || '.';
  const nav = mode === 'web'
    ? `<header class="bar"><a href="${up}/index.html">All guides</a><a href="${up}/together.html">Everyone together</a>`
      + `<a class="pdf" href="${up}/pdf/${guide.pdf}" download>Download PDF</a></header>`
    : '';
  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>${esc(title.replace(/<[^>]+>/g, ''))}</title>
<link rel="stylesheet" href="${up}/guides.css">
</head>
<body class="${mode}">
${nav}
<main>
${body}
</main>
</body>
</html>
`;
  return { html, ids, links };
}

export const CSS = `:root { color-scheme: light; --ink: #1d2422; --muted: #56605c; --line: #d5dbd8; --accent: #1f6f50; --bg: #fff; --soft: #f3f6f4; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
.bar { position: sticky; top: 0; display: flex; flex-wrap: wrap; gap: 8px 20px; align-items: center; padding: 10px 16px;
  background: var(--soft); border-bottom: 1px solid var(--line); z-index: 1; }
.bar a { color: var(--accent); font-weight: 600; text-decoration: none; min-height: 44px; display: inline-flex; align-items: center; }
.bar .pdf { margin-left: auto; }
main { max-width: 920px; margin: 0 auto; padding: 16px 16px 64px; }
h1 { font-size: 1.8rem; line-height: 1.2; margin: 16px 0 12px; }
h2 { font-size: 1.35rem; margin: 36px 0 10px; padding-top: 12px; border-top: 1px solid var(--line); }
h3 { font-size: 1.1rem; margin: 26px 0 8px; }
a { color: var(--accent); }
code { background: var(--soft); padding: 1px 5px; border-radius: 4px; font-size: .92em; overflow-wrap: anywhere; }
img { display: block; max-width: 100%; height: auto; margin: 10px 0 14px; border: 1px solid var(--line); border-radius: 6px; }
td img { max-width: 260px; margin: 4px 0; }
.table-wrap { overflow-x: auto; margin: 12px 0; }
.table-wrap:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
table { border-collapse: collapse; font-size: .95rem; }
th, td { border: 1px solid var(--line); padding: 6px 9px; text-align: left; vertical-align: top; }
th { background: var(--soft); }
hr { border: 0; border-top: 2px solid var(--line); margin: 28px 0; }
li { margin: 4px 0; }
@page { size: A4; margin: 14mm 13mm 16mm; }
body.pdf { font-size: 11pt; }
body.pdf main { max-width: none; padding: 0; }
body.pdf h1 { margin-top: 0; }
body.pdf h2, body.pdf h3 { break-after: avoid; }
body.pdf img { max-height: 105mm; width: auto; break-inside: avoid; }
body.pdf td img { max-height: 60mm; }
body.pdf .table-wrap { overflow: visible; }
body.pdf tr { break-inside: avoid; }
`;

/** Writes the pages (and the PDFs, if made) into out. Returns the problems found. */
export function buildGuides(src, out, { mode = 'web', needPdfs = true } = {}) {
  const guides = listGuides(src);
  const problems = [];
  rmSync(out, { recursive: true, force: true });
  mkdirSync(join(out, 'roles'), { recursive: true });
  const pages = new Map();
  for (const g of guides) {
    const page = renderGuide(src, g, guides, mode, problems);
    pages.set(g.md, page);
    writeFileSync(join(out, mode === 'pdf' ? g.md.replace(/\.md$/, '.html') : g.html), page.html);
  }
  const pdfNames = new Set(guides.map((g) => g.pdf));
  for (const g of guides) {
    for (const m of readFileSync(join(src, g.md), 'utf8').matchAll(/\]\((?:\.\.\/)?pdf\/([^)#]+)\)/g)) {
      if (!pdfNames.has(m[1])) problems.push(`${g.md}: link to an unknown PDF ${m[1]}`);
    }
  }
  for (const page of pages.values()) {
    for (const l of page.links) if (!pages.get(l.md).ids.has(l.hash)) problems.push(`link to a missing section ${l.md}#${l.hash}`);
  }
  writeFileSync(join(out, 'guides.css'), CSS);
  mkdirSync(join(out, 'img'), { recursive: true });
  for (const f of readdirSync(join(src, 'img'))) copyFileSync(join(src, 'img', f), join(out, 'img', f));
  if (mode === 'web') {
    mkdirSync(join(out, 'pdf'), { recursive: true });
    for (const g of guides) {
      const p = join(src, 'pdf', g.pdf);
      if (existsSync(p)) copyFileSync(p, join(out, 'pdf', g.pdf));
      else if (needPdfs) problems.push(`no PDF for ${g.md}: run node apps/web/scripts/build-guide-pdfs.mjs`);
    }
  }
  return { guides, problems };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const src = process.argv[2] || DEFAULT_SRC;
  const out = process.argv[3] || join(here, '../dist/guides');
  const { guides, problems } = buildGuides(src, out);
  if (problems.length) {
    console.error(`Guides: ${problems.length} problem(s)\n  ${problems.join('\n  ')}`);
    process.exit(1);
  }
  console.log(`Guides: ${guides.length} pages and their PDFs in ${relative(process.cwd(), out) || '.'}`);
}
