// Copies the self-hosted font files (the field station is offline, so no web fonts at runtime).
import fs from 'fs';
const out = new URL('../fonts/', import.meta.url);
fs.mkdirSync(out, { recursive: true });
const tokens = JSON.parse(fs.readFileSync(new URL('../src/tokens.json', import.meta.url)));
const pkgs = { 'Barlow Semi Condensed': 'barlow-semi-condensed', 'Atkinson Hyperlegible': 'atkinson-hyperlegible', 'JetBrains Mono': 'jetbrains-mono' };
for (const f of tokens.type.fonts) {
  const file = f.file.replace(/^fonts\//, '');
  fs.copyFileSync(new URL(`../node_modules/@fontsource/${pkgs[f.family]}/files/${file}`, import.meta.url), new URL(file, out));
}
for (const p of Object.values(pkgs)) {
  const lic = new URL(`../node_modules/@fontsource/${p}/LICENSE`, import.meta.url);
  if (fs.existsSync(lic)) fs.copyFileSync(lic, new URL(`LICENSE-${p}.txt`, out));
}
console.log('fonts copied');
