// Generates src/tokens.css from src/tokens.json (single source of truth).
import fs from 'fs';
const t = JSON.parse(fs.readFileSync(new URL('../src/tokens.json', import.meta.url)));
const themes = t.color.themes.map(x => x.id);
const val = (v, th) => (typeof v === 'string' ? (th === themes[0] ? v : null) : v[th] ?? null);
const decl = (name, v) => `  --${name}: ${String(v).replace(/^\{(.+)\}$/, 'var(--$1)')};`;
const themed = [...t.color.tokens, ...(t.shadow?.tokens ?? [])];
const block = th => themed.map(x => [x.name, val(x.value, th)]).filter(([, v]) => v).map(([n, v]) => decl(n, v)).join('\n');
let css = `/* ${t.name} — generated from tokens.json */\n`;
css += `:root, [data-theme="${themes[0]}"] {\n${block(themes[0])}\n  color-scheme: light;\n}\n`;
for (const th of themes.slice(1)) {
  css += `[data-theme="${th}"] {\n${block(th)}\n  color-scheme: dark;\n}\n`;
  css += `@media (prefers-color-scheme: dark) {\n  :root:not([data-theme="${themes[0]}"]) {\n${block(th).replace(/^/gm, '  ')}\n    color-scheme: dark;\n  }\n}\n`;
}
const flat = Object.entries(t).filter(([k, v]) => !['color', 'type', 'shadow', 'name', 'version'].includes(k) && v?.tokens);
css += `:root {\n${flat.flatMap(([, f]) => f.tokens.map(x => decl(x.name, x.value))).join('\n')}\n`;
css += Object.entries(t.type.families).map(([k, v]) => `  --font-${k}: ${v};`).join('\n') + '\n}\n';
for (const g of t.type.groups) for (const s of g.styles) {
  css += `.${s.name} { font-family: var(--font-${s.family ?? g.family}); font-size: ${s.fontSize}; line-height: ${s.lineHeight}; font-weight: ${s.fontWeight};${s.letterSpacing ? ` letter-spacing: ${s.letterSpacing};` : ''} }\n`;
}
for (const f of t.type.fonts) {
  css += `@font-face { font-family: "${f.family}"; src: url("../${f.file}") format("woff2"); font-weight: ${f.weight}; font-style: ${f.style ?? 'normal'}; font-display: swap; }\n`;
}
fs.writeFileSync(new URL('../src/tokens.css', import.meta.url), css);
console.log('tokens.css written');
