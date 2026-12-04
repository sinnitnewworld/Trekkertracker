import { useMemo, useState } from 'react';
import type { MapDto } from './types';

type XY = [number, number];
const STATUS_FILL: Record<string, string> = {
  alert: 'var(--status-alert-tint)', warning: 'var(--status-warning-tint)', stale: 'var(--status-warning-tint)',
  clear: 'var(--status-ok-tint)', unknown: 'var(--surface-sunken)', aerial_unavailable: 'var(--status-neutral-tint)',
};
const STATUS_LINE: Record<string, string> = {
  alert: 'var(--status-alert)', warning: 'var(--status-warning)', stale: 'var(--status-warning)',
  clear: 'var(--status-ok)', unknown: 'var(--border-strong)', aerial_unavailable: 'var(--status-neutral)',
};

/** Station map drawn from the site's own geometry: no map tiles or internet needed. North is up. */
export function SiteMap({ map, height = 360 }: { map: MapDto; height?: number }) {
  const [hover, setHover] = useState<string | null>(null);
  const proj = useMemo(() => {
    const pts: XY[] = [];
    const walk = (c: unknown) => {
      if (Array.isArray(c) && typeof c[0] === 'number') pts.push(c as XY);
      else if (Array.isArray(c)) c.forEach(walk);
    };
    [...map.routes, ...map.zones, ...map.areas].forEach((f) => walk(f.geometry.coordinates));
    map.points.forEach((p) => pts.push([p.lon, p.lat]));
    if (!pts.length) return null;
    const lons = pts.map((p) => p[0]), lats = pts.map((p) => p[1]);
    const [x0, x1, y0, y1] = [Math.min(...lons), Math.max(...lons), Math.min(...lats), Math.max(...lats)];
    const k = Math.cos(((y0 + y1) / 2) * Math.PI / 180);
    const w = Math.max((x1 - x0) * k, 1e-6), h = Math.max(y1 - y0, 1e-6);
    const W = 1000, H = Math.max(260, Math.min(700, (W * h) / w)), pad = 40;
    const s = Math.min((W - 2 * pad) / w, (H - 2 * pad) / h);
    const ox = (W - w * s) / 2, oy = (H - h * s) / 2;
    const metres = s / 111_320; // svg units per metre
    return { W, H, metres, p: ([lon, lat]: XY): XY => [ox + (lon - x0) * k * s, H - (oy + (lat - y0) * s)] };
  }, [map]);
  if (!proj) return <p className="muted">No published map yet.</p>;
  const { p, W, H, metres } = proj;
  const path = (coords: XY[]) => coords.map((c, i) => `${i ? 'L' : 'M'}${p(c).map((v) => v.toFixed(1)).join(',')}`).join('');
  const ring = (g: { coordinates: unknown }) => `${path((g.coordinates as XY[][])[0])}Z`;
  const scaleM = [50, 100, 200, 500, 1000, 2000].find((m) => m * metres > 80) ?? 2000;
  const label = (s: string) => <title>{s}</title>;

  return (
    <figure className="sitemap">
      <svg viewBox={`0 0 ${W} ${H}`} style={{ maxHeight: height }} role="img" aria-label="Site map: trail, zones, groups and drone sightings">
        <defs>
          <pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2="8" stroke="var(--status-alert)" strokeWidth="2" opacity="0.5" />
          </pattern>
        </defs>
        {map.zones.map((z) => (
          <path key={z.id} d={ring(z.geometry)} fill={STATUS_FILL[z.status ?? 'unknown']} stroke={STATUS_LINE[z.status ?? 'unknown']}
            strokeWidth={hover === z.id ? 3 : 1} onMouseEnter={() => setHover(z.id)} onMouseLeave={() => setHover(null)}>
            {label(`${z.label}: ${z.status ?? 'unknown'}${z.expected ? `, ${z.expected} expected` : ''}`)}
          </path>
        ))}
        {map.areas.map((a) => (
          <path key={a.id} d={ring(a.geometry)} fill={a.kind === 'restricted' ? 'url(#hatch)' : 'none'}
            stroke={a.kind === 'restricted' ? 'var(--status-alert)' : 'var(--status-ok)'} strokeDasharray={a.kind === 'restricted' ? undefined : '6 4'} strokeWidth="1.5">
            {label(`${a.label} (${a.kind})`)}
          </path>
        ))}
        {map.zones.map((z) => (
          <clipPath key={`c${z.id}`} id={`zone-${z.id}`}><path d={ring(z.geometry)} /></clipPath>
        ))}
        {map.zones.map((z) => (
          <g key={`b${z.id}`} clipPath={`url(#zone-${z.id})`}>
            {map.routes.map((r) => (
              <path key={r.id} d={path(r.geometry.coordinates as XY[])} fill="none" stroke={STATUS_LINE[z.status ?? 'unknown']}
                strokeOpacity={z.status === 'unknown' || !z.status ? 0.35 : 0.75} strokeWidth="18" strokeLinecap="butt" />
            ))}
          </g>
        ))}
        {map.routes.map((r) => (
          <g key={r.id}>
            <path d={path(r.geometry.coordinates as XY[])} fill="none" stroke="var(--surface)" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
            <path d={path(r.geometry.coordinates as XY[])} fill="none" stroke="var(--brand)" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round">{label(r.name)}</path>
          </g>
        ))}
        {map.zones.map((z) => {
          const ring0 = (z.geometry.coordinates as XY[][])[0];
          const c = ring0.slice(0, -1).reduce((a, b) => [a[0] + b[0] / (ring0.length - 1), a[1] + b[1] / (ring0.length - 1)], [0, 0] as XY);
          const [x, y] = p(c);
          return <text key={`l${z.id}`} x={x} y={y - 14} className="sitemap-zone" textAnchor="middle">{z.label}</text>;
        })}
        {map.checkpoints.map((c) => {
          const [x, y] = p([c.lon, c.lat]);
          return <rect key={c.id} x={x - 6} y={y - 6} width="12" height="12" fill="var(--surface)" stroke="var(--ink)" strokeWidth="2">{label(c.label)}</rect>;
        })}
        {map.points.map((pt) => {
          const [x, y] = p([pt.lon, pt.lat]);
          return (
            <g key={pt.id}>
              <circle cx={x} cy={y} r="7" fill="var(--ink)" />
              <text x={x} y={y + 22} textAnchor="middle" className="sitemap-label">{pt.label}</text>
            </g>
          );
        })}
        {map.observations.map((o) => {
          const [x, y] = p([o.lon, o.lat]);
          const r = Math.max(4, (o.error_radius_m ?? 0) * metres);
          const approx = o.geo_quality !== 'fine';
          return (
            <g key={o.id}>
              {approx && <circle cx={x} cy={y} r={r} fill="var(--status-warning)" fillOpacity="0.08" stroke="var(--status-warning)" strokeDasharray="4 3" />}
              <circle cx={x} cy={y} r="4.5" fill="var(--status-warning)" stroke="var(--surface)" strokeWidth="1.5">
                {label(`Drone saw: ${o.class} ${Math.round(o.conf * 100)}%${approx ? ` (approximate, ±${Math.round(o.error_radius_m ?? 0)} m)` : ''}`)}
              </circle>
            </g>
          );
        })}
        {map.groups.map((g) => {
          const [x, y] = p([g.lon, g.lat]);
          return (
            <g key={g.group_id}>
              <circle cx={x} cy={y} r="8" fill="var(--brand)" stroke="var(--surface)" strokeWidth="2">{label(`${g.code} GPS`)}</circle>
              <text x={x + 11} y={y + 4} className="sitemap-label">{g.code}</text>
            </g>
          );
        })}
        {map.patrols.map((t) => {
          const [x, y] = p([t.lon, t.lat]);
          return (
            <g key={t.patrol_id} stroke="var(--ink)" strokeWidth="2" fill="none">
              <circle cx={x} cy={y} r="11" strokeDasharray={t.status === 'scanning' ? undefined : '4 3'} />
              <line x1={x - 16} y1={y} x2={x - 6} y2={y} /><line x1={x + 6} y1={y} x2={x + 16} y2={y} />
              <line x1={x} y1={y - 16} x2={x} y2={y - 6} /><line x1={x} y1={y + 6} x2={x} y2={y + 16} />
              {label(t.status === 'scanning' ? 'Drone scanning here' : 'Next drone check point')}
            </g>
          );
        })}
        <g transform={`translate(24 ${H - 24})`}>
          <line x1="0" y1="0" x2={scaleM * metres} y2="0" stroke="var(--ink)" strokeWidth="2" />
          <line x1="0" y1="-5" x2="0" y2="5" stroke="var(--ink)" strokeWidth="2" />
          <line x1={scaleM * metres} y1="-5" x2={scaleM * metres} y2="5" stroke="var(--ink)" strokeWidth="2" />
          <text x={scaleM * metres / 2} y="-8" textAnchor="middle" className="sitemap-label">{scaleM >= 1000 ? `${scaleM / 1000} km` : `${scaleM} m`}</text>
        </g>
        <text x={W - 24} y="30" textAnchor="middle" className="sitemap-label">N ↑</text>
      </svg>
      <MapLegend />
    </figure>
  );
}

/** What the map's colours and marks mean; shared by the plain and the detailed map. */
export function MapLegend({ terrain = false }: { terrain?: boolean }) {
  return (
    <figcaption className="sitemap-legend">
      <span><i className="lg lg-route" />Trail</span>
      <span><i className="lg lg-band" style={{ background: 'var(--status-ok)' }} />Zone clear</span>
      <span><i className="lg lg-band" style={{ background: 'var(--status-warning)' }} />Fewer seen or check overdue</span>
      <span><i className="lg lg-band" style={{ background: 'var(--status-alert)' }} />Alert</span>
      <span><i className="lg lg-band" style={{ background: 'var(--status-neutral)' }} />No drone check</span>
      <span><i className="lg lg-band" style={{ background: 'var(--border-strong)', opacity: 0.35 }} />Not checked yet</span>
      <span><i className="lg lg-group" />Group (GPS)</span>
      <span><i className="lg lg-cp" />Checkpoint</span>
      <span><i className="lg lg-obs" />Drone sighting (dashed ring: approximate)</span>
      <span><i className="lg lg-restricted" />Restricted area</span>
      <span><i className="lg lg-target" />Drone check point</span>
      {terrain && <span><i className="lg lg-contour" />Contour line (every 20 m)</span>}
    </figcaption>
  );
}
