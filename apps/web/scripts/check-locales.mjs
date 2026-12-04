// Checks the phone screens' translations (TRD T-UI-10). Fails when:
//  - a t('…') / tx('…') / tr('…') text on the phone screens has no Kannada or Hindi entry, or an empty one;
//  - an entry's {placeholders} differ from the English;
//  - a locale file has entries no screen uses any more;
//  - English is left in the phone screens' markup without t() (a heuristic: text between tags, and label-like attributes).
// Run: node scripts/check-locales.mjs   (from apps/web)
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

const root = new URL('..', import.meta.url).pathname;
const src = join(root, 'src');
const LOCALES = ['kn', 'hi'];
const files = [
  ...['checkpoint', 'tracker', 'pilot'].flatMap((d) => readdirSync(join(src, d)).filter((f) => /\.tsx?$/.test(f)).map((f) => join(src, d, f))),
  ...['Login.tsx', 'Updated.tsx', 'StatusBanner.tsx', 'Scanner.tsx', 'Language.tsx', 'types.ts'].map((f) => join(src, 'shared', f)),
];
const uiFile = join(root, '../../packages/ui/src/components.tsx');

const STR = String.raw`'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"`;
const unquote = (q) => q.slice(1, -1).replace(/\\(.)/g, '$1');
const keys = new Map(); // text -> first place used
const use = (text, where) => { if (!keys.has(text)) keys.set(text, where); };

function collect(file, fns) {
  const s = readFileSync(file, 'utf8');
  const short = file.replace(root, '');
  for (const fn of fns) {
    // fn('text' ...) and fn(cond ? 'a' : 'b' ...)
    for (const m of s.matchAll(new RegExp(String.raw`\b${fn}\(\s*(${STR})`, 'g'))) use(unquote(m[1]), short);
    for (const m of s.matchAll(new RegExp(String.raw`\b${fn}\(\s*[\w.\s>=!<]+\?\s*(${STR})\s*:\s*(${STR})`, 'g'))) {
      use(unquote(m[1]), short); use(unquote(m[2]), short);
    }
  }
  return s;
}

// Names that stay as they are in every language, and TypeScript that looks like markup.
const KEEP = new Set(['Trekker Tracker', 'DJI Fly (Avata 360):', 'Potensic Atom 2:', 'Language ·', 'Promise']);
const problems = [];
for (const f of files) {
  const s = collect(f, ['t', 'tx']);
  const short = f.replace(root, '');
  s.split('\n').forEach((line, i) => {
    const at = `${short}:${i + 1}`;
    if (/check-locales: ignore/.test(line)) return;
    for (const m of line.matchAll(/>([^<>{}]*[A-Za-z]{2,}[^<>{}]*)</g)) {
      if (/=>|&&|\|\||\(\)/.test(m[1]) || KEEP.has(m[1].trim())) continue; // code or a name, not words to translate
      problems.push(`${at}: English text not translated: "${m[1].trim()}"`);
    }
    for (const m of line.matchAll(/\b(label|title|hint|placeholder|aria-label|alt|text)="([^"]*[A-Za-z]{2,}[^"]*)"/g)) {
      problems.push(`${at}: ${m[1]}="${m[2]}" is not translated`);
    }
  });
}
// The shared components' own words that the phone screens show.
{
  const s = collect(uiFile, ['tr']);
  const level = s.match(/const LEVEL[\s\S]*?\n\};/)[0];
  for (const m of level.matchAll(new RegExp(String.raw`title: (${STR})`, 'g'))) use(unquote(m[1]), 'packages/ui LEVEL');
  for (const m of s.matchAll(new RegExp(String.raw`title: (${STR}), tone: 'warning' as Tone`, 'g'))) use(unquote(m[1]), 'packages/ui SystemBanner');
}

const holes = (x) => [...x.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(',');
for (const code of LOCALES) {
  const table = JSON.parse(readFileSync(join(src, 'locales', `${code}.json`), 'utf8'));
  for (const [text, where] of keys) {
    const v = table[text];
    if (v === undefined) problems.push(`${code}.json: missing "${text}" (${where})`);
    else if (!v.trim()) problems.push(`${code}.json: empty "${text}"`);
    else if (holes(v) !== holes(text)) problems.push(`${code}.json: "${text}" has {${holes(v)}} but the English has {${holes(text)}}`);
  }
  for (const text of Object.keys(table)) if (!keys.has(text)) problems.push(`${code}.json: "${text}" is not used on any phone screen`);
}

if (problems.length) {
  console.error(problems.join('\n'));
  console.error(`\n${problems.length} problem(s) with the phone screens' translations.`);
  process.exit(1);
}
console.log(`Translations complete: ${keys.size} texts in ${LOCALES.join(', ')}.`);
