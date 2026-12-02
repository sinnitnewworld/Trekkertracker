import fs from 'fs';
const t = JSON.parse(fs.readFileSync(new URL('../src/tokens.json', import.meta.url)));
const col = Object.fromEntries(t.color.tokens.map(x => [x.name, x.value]));
const hex = h => { h = h.slice(1); return [0,2,4].map(i => parseInt(h.slice(i,i+2),16)/255); };
const lum = h => { const [r,g,b] = hex(h).map(c => c <= 0.03928 ? c/12.92 : ((c+0.055)/1.055)**2.4); return 0.2126*r+0.7152*g+0.0722*b; };
const cr = (a,b) => { const [x,y] = [lum(a),lum(b)].sort((p,q)=>q-p); return (x+0.05)/(y+0.05); };
const pairs = [];
for (const fg of ['ink','ink-muted']) for (const bg of ['surface','surface-raised','surface-sunken']) pairs.push([fg,bg,4.5]);
pairs.push(['on-brand','brand',4.5],['on-brand','brand-hover',4.5],['brand','surface-raised',4.5],['brand','surface',4.5]);
for (const s of ['clear','warning','alert','stale','unknown','aerial']) {
  pairs.push([`status-${s}`,`status-${s}-tint`,4.5],[`status-${s}`,'surface-raised',4.5],[`status-${s}`,'surface',4.5]);
  if (col[`on-status-${s}`]) pairs.push([`on-status-${s}`,`status-${s}`,4.5]);
}
for (const bg of ['surface','surface-raised','surface-sunken']) pairs.push(['border-strong',bg,3],['focus',bg,3]);
pairs.push(['map-drone','surface-raised',3],['map-trail','surface-raised',3]);
let fails=0;
for (const theme of ['light','dark']) for (const [f,b,min] of pairs) {
  const r = cr(col[f][theme], col[b][theme]);
  if (r < min) { fails++; console.log(`FAIL ${theme} ${f} on ${b}: ${r.toFixed(2)} < ${min}`); }
}
// status colours must differ in lightness from each other (colour-blind safety): clear vs alert
for (const theme of ['light','dark']) console.log(theme, 'clear vs alert', cr(col['status-clear'][theme], col['status-alert'][theme]).toFixed(2), '| clear vs warning', cr(col['status-clear'][theme], col['status-warning'][theme]).toFixed(2));
console.log(fails ? `${fails} failing pairs` : 'all pairs pass');
process.exit(fails ? 1 : 0);
