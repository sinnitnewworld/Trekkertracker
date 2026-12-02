// Builds dist/bundle.js: one classic script assigning window.TT, using the page's React global.
import { build } from 'esbuild';
import fs from 'fs';
const reactShim = new URL('./react-global.cjs', import.meta.url).pathname;
await build({
  entryPoints: [new URL('../src/bundle-entry.ts', import.meta.url).pathname],
  bundle: true, format: 'iife', target: 'es2019', minify: false, legalComments: 'none',
  jsx: 'transform', jsxFactory: 'React.createElement', jsxFragment: 'React.Fragment',
  alias: { react: reactShim },
  outfile: new URL('../dist/bundle.js', import.meta.url).pathname,
});
const names = ['AppShell','DashboardGrid','Card','MetricCard','SystemBanner','StatusBadge','Badge','ZoneStrip','AlertCard','ConfidenceMeter','IncidentTimeline','RadioScript','ReadinessChecklist','Button','TextField','Skeleton','EmptyState','Icon'];
const header = `/* @ds-bundle: ${JSON.stringify({ format: 4, namespace: 'TT', components: names.map(name => ({ name })) })} */\n`;
let js = fs.readFileSync(new URL('../dist/bundle.js', import.meta.url), 'utf8');
if (/<\/script|<!--/i.test(js)) throw new Error('bundle contains </script or <!--');
fs.writeFileSync(new URL('../dist/bundle.js', import.meta.url), header + js);
console.log('dist/bundle.js', (header + js).length, 'bytes');
