// Builds src/icons.ts from Lucide (ISC licence). Only the icons the product uses.
import fs from 'fs';
const names = { check: 'circle-check', warning: 'triangle-alert', alert: 'circle-alert', stale: 'clock', unknown: 'circle-dashed', help: 'circle-help', menu: 'menu', map: 'map', dashboard: 'layout-dashboard', bell: 'bell', report: 'file-text', settings: 'settings', chevronDown: 'chevron-down',
  noFly: 'ban', drone: 'radar', radio: 'radio', offline: 'wifi-off', sync: 'refresh-cw', battery: 'battery-low', users: 'users',
  checkpoint: 'flag', route: 'route', eye: 'eye', siren: 'siren', x: 'x', tick: 'check', mapPin: 'map-pin', info: 'info',
  timer: 'timer', crosshair: 'crosshair', footprints: 'footprints', failed: 'circle-x' };
let out = '// Generated from lucide-static (ISC licence, https://lucide.dev). Do not edit; run scripts/build-icons.mjs.\n';
out += '// "drone" uses Lucide\'s radar glyph: Lucide has no drone icon.\nexport const icons = {\n';
for (const [k, file] of Object.entries(names)) {
  const svg = fs.readFileSync(new URL(`../node_modules/lucide-static/icons/${file}.svg`, import.meta.url), 'utf8');
  const inner = svg.replace(/^[\s\S]*?<svg[^>]*>/, '').replace(/<\/svg>[\s\S]*$/, '').replace(/\s+/g, ' ').trim();
  out += `  ${k}: ${JSON.stringify(inner)},\n`;
}
out += '} as const;\nexport type IconName = keyof typeof icons;\n';
fs.writeFileSync(new URL('../src/icons.ts', import.meta.url), out);
console.log('icons.ts written');
