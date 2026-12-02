// Assembles the design-system page's files (project/…) from this package.
// Usage: node scripts/build-design-system.mjs <outDir> <path to index.d.ts>
import fs from 'fs';
import path from 'path';
const [outDir, dts] = process.argv.slice(2);
const root = new URL('..', import.meta.url).pathname;
const P = (p) => path.join(outDir, 'project', p);
const put = (p, data) => { fs.mkdirSync(path.dirname(P(p)), { recursive: true }); fs.writeFileSync(P(p), data); };
const cp = (src, p) => put(p, fs.readFileSync(path.join(root, src)));
cp('design-system/README.md', 'README.md');
cp('src/tokens.json', 'tokens.json');
const tokens = JSON.parse(fs.readFileSync(path.join(root, 'src/tokens.json')));
for (const f of tokens.type.fonts) cp(f.file, f.file);
for (const f of fs.readdirSync(path.join(root, 'fonts')).filter((f) => f.startsWith('LICENSE'))) cp(`fonts/${f}`, `fonts/${f}`);
cp('dist/bundle.js', 'components/bundle.js');
cp('src/styles.css', 'components/bundle.css');
put('components/index.d.ts', fs.readFileSync(dts));
const compDir = path.join(root, 'design-system/components');
for (const c of fs.readdirSync(compDir)) for (const f of fs.readdirSync(path.join(compDir, c))) cp(`design-system/components/${c}/${f}`, `components/${c}/${f}`);
const files = [];
(function walk(d) { for (const e of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, e.name); e.isDirectory() ? walk(p) : files.push(path.relative(outDir, p)); } })(path.join(outDir, 'project'));
console.log(JSON.stringify(files));
