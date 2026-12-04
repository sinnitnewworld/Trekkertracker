import { useCallback, useEffect, useMemo, useState } from 'react';
import { Badge, Button, Card, DashboardGrid, EmptyState, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl, uuid } from '../shared/api';
import { StationMap } from '../shared/StationMap';
import { usePoll } from '../shared/hooks';
import { when } from '../shared/when';
import { errorText, useStepUp } from '../shared/StepUp';
import type { MapDto, MapPackInfo } from '../shared/types';

type XY = [number, number];
type Geo = { type: string; coordinates: unknown };
interface Pt { id: string; kind: string; label: string; geometry: Geo }
interface Cp { id: string; seq: number; label: string; geometry: Geo; expected_offset_min: number; tolerance_min: number }
interface RouteDto { id: string; stable_id: string; name: string; geometry: Geo; zone_ids: string[]; points: Pt[]; checkpoints: Cp[]; segments: { corridor_width_m: number }[] }
interface Config { version_id: string; number: number; status: string; zones: { id: string; label: string; geometry: Geo }[]; routes: RouteDto[]; areas: { id: string; kind: string; label: string; geometry: Geo }[] }
type Msg = { ok: boolean; text: string; list?: string[] } | null;

const Note = ({ m }: { m: Msg }) => (m ? (
  <div className={`notice ${m.ok ? 'is-ok' : 'is-error'}`} role="status"><p>{m.text}</p>{m.list && <ul>{m.list.map((x) => <li key={x}>{x}</li>)}</ul>}</div>
) : null);

const POINT_KIND: Record<string, string> = { entry: 'Entry', exit: 'Exit', turnaround: 'Turn-back point', camp: 'Camp' };
const AREA_KIND: Record<string, string> = { restricted: 'Restricted (no entry)', hazard: 'Hazard', allowed: 'Allowed off-route area', populated: 'Village or road (no drone overflight)' };

/** Metres between two lon/lat points. */
function dist([a, b]: XY, [c, d]: XY): number {
  const r = Math.PI / 180, x = (c - a) * r * Math.cos(((b + d) / 2) * r), y = (d - b) * r;
  return Math.sqrt(x * x + y * y) * 6_371_000;
}
/** The point `m` metres along a line, so points can be placed without a map editor. */
function along(line: XY[], m: number): XY {
  let left = m;
  for (let i = 1; i < line.length; i++) {
    const d = dist(line[i - 1], line[i]);
    if (left <= d) { const t = d ? left / d : 0; return [line[i - 1][0] + (line[i][0] - line[i - 1][0]) * t, line[i - 1][1] + (line[i][1] - line[i - 1][1]) * t]; }
    left -= d;
  }
  return line[line.length - 1];
}
const lengthOf = (line: XY[]) => line.slice(1).reduce((s, p, i) => s + dist(line[i], p), 0);
/** How far along the line a point is (nearest vertex), for showing existing points. */
function position(line: XY[], p: XY): number {
  let best = 0, bestD = Infinity, run = 0;
  line.forEach((q, i) => { if (i) run += dist(line[i - 1], q); const d = dist(q, p); if (d < bestD) { bestD = d; best = run; } });
  return best;
}
const km = (m: number) => `${(m / 1000).toFixed(m < 10000 ? 2 : 1)} km`;
const coordsOf = (g: Geo) => g.coordinates as XY;

function toMap(c: Config): MapDto {
  return {
    routes: c.routes.map((r) => ({ id: r.id, name: r.name, geometry: r.geometry })),
    zones: c.zones.map((z) => ({ id: z.id, label: z.label, geometry: z.geometry, status: null, reason: null, expected: 0 })),
    areas: c.areas.map((a) => ({ id: a.id, label: a.label, kind: a.kind, geometry: a.geometry })),
    points: c.routes.flatMap((r) => r.points.map((p) => ({ id: p.id, label: p.label, kind: p.kind, lon: coordsOf(p.geometry)[0], lat: coordsOf(p.geometry)[1] }))),
    checkpoints: c.routes.flatMap((r) => r.checkpoints.map((p) => ({ id: p.id, label: p.label, lon: coordsOf(p.geometry)[0], lat: coordsOf(p.geometry)[1] }))),
    groups: [], observations: [], patrols: [],
  } as unknown as MapDto;
}

/** Reads a GPX, KML or GeoJSON file for the route import. */
async function readRouteFile(f: File): Promise<{ format: 'gpx' | 'kml' | 'geojson'; data: unknown }> {
  const text = await f.text();
  const name = f.name.toLowerCase();
  if (name.endsWith('.gpx')) return { format: 'gpx', data: text };
  if (name.endsWith('.kml')) return { format: 'kml', data: text };
  return { format: 'geojson', data: JSON.parse(text) };
}
/** The first polygon in a GeoJSON or KML file, for restricted and hazard areas. */
async function readPolygon(f: File): Promise<Geo> {
  const text = await f.text();
  if (f.name.toLowerCase().endsWith('.kml')) {
    const doc = new DOMParser().parseFromString(text, 'application/xml');
    const c = doc.getElementsByTagName('Polygon')[0]?.getElementsByTagName('coordinates')[0]?.textContent ?? '';
    const ring = c.trim().split(/\s+/).map((t) => t.split(',').slice(0, 2).map(Number) as XY).filter((p) => p.length === 2 && !p.some(Number.isNaN));
    if (ring.length < 4) throw new Error('No polygon in that KML file');
    return { type: 'Polygon', coordinates: [ring] };
  }
  const j = JSON.parse(text);
  const feats = j.type === 'FeatureCollection' ? j.features.map((x: { geometry: Geo }) => x.geometry) : [j.type === 'Feature' ? j.geometry : j];
  const g = feats.find((x: Geo) => x?.type === 'Polygon');
  if (!g) throw new Error('No polygon in that file');
  return g;
}

/** Site lead: the map the whole system runs on — routes, zones, points, checkpoints, restricted areas — edited as a
 * draft, checked, then published (T-SITE-1..12, F-MAP-1..4). Positions are picked by distance along the route, so it
 * works without map tiles or internet. */
export function MapSetupPage({ siteId }: { siteId: string }) {
  const [published, setPublished] = useState<Config | null | undefined>(undefined);
  const [draft, setDraft] = useState<Config | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  const base = siteUrl(siteId, '/config');

  const loadPublished = useCallback(async () => {
    try { setPublished(await api<Config>(base)); } catch { setPublished(null); }
  }, [base]);
  useEffect(() => void loadPublished(), [loadPublished]);
  const reloadDraft = async (id = draft?.version_id) => { if (id) setDraft(await api<Config>(`${base}/drafts/${id}`)); };

  async function act<T>(fn: () => Promise<T>, ok?: string, reload = true): Promise<T | undefined> {
    setMsg(null);
    try { const r = await run(fn); if (ok) setMsg({ ok: true, text: ok }); if (reload) await reloadDraft(); return r; }
    catch (x) {
      const p = (x as ApiError).problem;
      if (p?.errors?.length) setMsg({ ok: false, text: p.title, list: p.errors.map((e) => `${e.field}: ${e.message}`) });
      else { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
      return undefined;
    }
  }
  async function startDraft() {
    const r = await act(() => api<{ draft_id: string; reused: boolean }>(`${base}/drafts`, { method: 'POST' }), undefined, false);
    if (r) { await reloadDraft(r.draft_id); setMsg({ ok: true, text: r.reused ? 'Opened the draft already in progress.' : 'Draft started from the published map. Nothing changes on the trail until you publish.' }); }
  }
  async function publish() {
    const r = await act(() => api<{ number: number }>(`${base}/drafts/${draft!.version_id}/publish`, { method: 'POST' }), undefined, false);
    if (r) { setDraft(null); await loadPublished(); setMsg({ ok: true, text: `Version ${r.number} is published. Treks scheduled from now use it.` }); }
  }
  async function discard() {
    if (!window.confirm('Throw away this draft? The published map stays as it is.')) return;
    const r = await act(() => api(`${base}/drafts/${draft!.version_id}`, { method: 'DELETE' }).then(() => true), undefined, false);
    if (r) { setDraft(null); setMsg({ ok: true, text: 'Draft discarded.' }); }
  }

  const shown = draft ?? published ?? null;
  return (
    <div className="stack-lg">
      <div className="row-between wrap">
        <h1 className="text-title">Map and routes</h1>
        {draft ? <Badge tone="warning" icon="warning">Editing draft {draft.number}</Badge>
          : published ? <Badge tone="ok" icon="check">Version {published.number} published</Badge> : null}
      </div>
      <Note m={msg} />
      {prompt}
      {published === undefined && <Card loading loadingHeight={300} />}
      {published === null && !draft && (
        <Card><EmptyState icon="map" title="No map yet" text="Start with the route: import its GPS track (GPX, KML or GeoJSON), split it into zones, then add the entry, exit and checkpoints." action={<Button variant="primary" onClick={startDraft}>Start the map</Button>} /></Card>
      )}
      {shown && (
        <Card title={draft ? `Draft ${draft.number}` : `Published map, version ${shown.number}`}
          actions={draft ? (
            <div className="row wrap"><Button variant="ghost" onClick={discard}>Discard draft</Button><Button variant="primary" onClick={publish}>Check and publish</Button></div>
          ) : <Button variant="primary" onClick={startDraft}>Edit the map</Button>}>
          <div className="stack">
            <StationMap siteId={siteId} map={toMap(shown)} height={420} />
            <p className="muted text-small">{shown.routes.length} route{shown.routes.length === 1 ? '' : 's'}, {shown.zones.length} zones, {shown.areas.length} marked areas. {draft ? 'Publishing checks that every route has an entry and an exit, its zones cover it, and checkpoints are on it.' : 'Changes are made in a draft; the trail keeps this version until the draft is published.'}</p>
          </div>
        </Card>
      )}
      {published && !draft && <MapPackCard siteId={siteId} />}
      {draft && (
        <DashboardGrid>
          {draft.routes.map((r) => (
            <div key={r.id} className="tt-span-full"><RouteEditor siteId={siteId} draftId={draft.version_id} route={r} act={act} /></div>
          ))}
          <div className="tt-span-half"><ImportRoute base={`${base}/drafts/${draft.version_id}`} act={act} /></div>
          <div className="tt-span-half"><AreasCard base={`${base}/drafts/${draft.version_id}`} areas={draft.areas} act={act} /></div>
        </DashboardGrid>
      )}
    </div>
  );
}

const mb = (b: number) => `${(b / 1e6).toFixed(b < 1e7 ? 1 : 0)} MB`;

/** The offline map pack (D72): made once while the station is online, then used with no internet. */
function MapPackCard({ siteId }: { siteId: string }) {
  const info = usePoll<MapPackInfo>(siteUrl(siteId, '/map-pack'), 5000);
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  const st = info.data?.status;
  const man = info.data?.manifest;
  const busy = st?.state === 'requested' || st?.state === 'building';
  async function make() {
    setMsg(null);
    try {
      await run(() => api(siteUrl(siteId, '/map-pack/build'), { method: 'POST', json: {} }));
      setMsg({ ok: true, text: 'Asked for the map pack. The background process makes it; this takes a few minutes. Keep the station online until it is done.' });
      await info.reload();
    } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  return (
    <Card title="Offline map" loading={!info.data}
      actions={<Button variant={man && !man.sample ? 'secondary' : 'primary'} onClick={make} disabled={busy}>{man && !man.sample ? 'Make it again' : 'Make the offline map'}</Button>}>
      <div className="stack">
        <Note m={msg} />
        {prompt}
        {busy && <p className="notice" role="status">Making the map pack. {st?.step ?? 'Waiting for the background process'}.</p>}
        {st?.state === 'failed' && <p className="notice is-error" role="alert">The last try didn't work: {st.error}. The map you had before is kept.</p>}
        {man ? (
          <dl className="kv">
            <dt>Contents</dt><dd>{[man.has_basemap && 'base map (roads, rivers, villages, names)', man.has_terrain && 'terrain (hill shading, contour lines, ground heights for placing sightings)'].filter(Boolean).join('; ')}</dd>
            <dt>Made</dt><dd>{when(man.created_at)}</dd>
            <dt>Size</dt><dd>{mb(man.size_bytes)} on this station</dd>
            <dt>From</dt><dd>{man.sample ? 'Sample terrain (demo data, not real)' : man.sources.map((x) => x.source).join('; ')}</dd>
            <dt>Credit shown on the map</dt><dd>{man.attribution}</dd>
          </dl>
        ) : (
          <p>No offline map yet. The map above shows your routes and zones on a plain background. Make the offline map once, while the station has internet, to add roads, rivers, villages, hill shading and contour lines. It covers your routes and zones plus 3 km around them, and needs no internet after that.</p>
        )}
        {man?.sample && <p className="muted text-small">This site has made-up demo terrain. Making the offline map replaces it with the real ground.</p>}
      </div>
    </Card>
  );
}

type Act = <T>(fn: () => Promise<T>, ok?: string) => Promise<T | undefined>;

function RouteEditor({ siteId, draftId, route, act }: { siteId: string; draftId: string; route: RouteDto; act: Act }) {
  const base = siteUrl(siteId, `/config/drafts/${draftId}/routes/${route.id}`);
  const line = route.geometry.coordinates as XY[];
  const total = useMemo(() => lengthOf(line), [line]);
  const [zoneLen, setZoneLen] = useState('500');
  const [kind, setKind] = useState('entry');
  const [label, setLabel] = useState('');
  const [at, setAt] = useState(0);
  const [cpLabel, setCpLabel] = useState('');
  const [cpAt, setCpAt] = useState(Math.round(total / 2));
  const [cpMin, setCpMin] = useState('60');
  const [cpTol, setCpTol] = useState('20');
  const width = route.segments[0]?.corridor_width_m ?? 25;
  const points = [...route.points].sort((a, b) => position(line, coordsOf(a.geometry)) - position(line, coordsOf(b.geometry)));
  const missing = ['entry', 'exit'].filter((k) => !route.points.some((p) => p.kind === k));
  return (
    <Card title={route.name} actions={<span className="text-small muted">{km(total)} · path {width} m wide</span>}>
      <div className="stack">
        {missing.length > 0 && <p className="notice" role="status">Still needs: {missing.map((k) => POINT_KIND[k].toLowerCase()).join(' and ')} point.</p>}
        <form className="code-row" aria-label={`Split ${route.name} into zones`} onSubmit={(e) => { e.preventDefault(); void act(() => api<{ created: number; reused: number }>(siteUrl(siteId, `/config/drafts/${draftId}/zones/auto-split`), { method: 'POST', json: { route_id: route.id, zone_length_m: Number(zoneLen) } }), 'Zones made along the route.'); }}>
          <TextField id={`zl-${route.id}`} label={`Zones (${route.zone_ids.length} now): length of each, metres`} inputMode="numeric" value={zoneLen} onChange={(e) => setZoneLen(e.target.value.replace(/\D/g, ''))} hint="One drone check covers one zone. 300–800 m suits most trails." />
          <Button type="submit" disabled={Number(zoneLen) <= 50}>Split into zones</Button>
        </form>

        <div className="grid-2">
          <div className="stack">
            <p className="text-body-strong">Points</p>
            <ul className="list">
              {points.length === 0 && <li className="muted">None yet</li>}
              {points.map((p) => <li key={p.id}><strong>{p.label}</strong> <span className="muted text-small">{POINT_KIND[p.kind] ?? p.kind} · {km(position(line, coordsOf(p.geometry)))} along</span></li>)}
            </ul>
            <form className="stack panel" aria-label={`Add a point on ${route.name}`} onSubmit={async (e) => { e.preventDefault(); const ok = await act(() => api(`${base}/points/${uuid()}`, { method: 'PUT', json: { kind, label, geometry: { type: 'Point', coordinates: along(line, at) } } }), 'Point added.'); if (ok !== undefined) setLabel(''); }}>
              <label className="field-label">Kind
                <select className="select" aria-label="Kind of point" value={kind} onChange={(e) => { setKind(e.target.value); if (e.target.value === 'entry') setAt(0); if (e.target.value === 'exit') setAt(Math.round(total)); }}>
                  {Object.entries(POINT_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              <TextField id={`pl-${route.id}`} label="Name" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Forest gate" required />
              <AlongField id={`pa-${route.id}`} total={total} value={at} onChange={setAt} />
              <div><Button type="submit" disabled={!label.trim()}>Add point</Button></div>
            </form>
          </div>
          <div className="stack">
            <p className="text-body-strong">Checkpoints</p>
            <ul className="list">
              {route.checkpoints.length === 0 && <li className="muted">None yet</li>}
              {route.checkpoints.map((c) => <li key={c.id}><strong>{c.seq}. {c.label}</strong> <span className="muted text-small">{km(position(line, coordsOf(c.geometry)))} along · expected {c.expected_offset_min} min after start, ± {c.tolerance_min} min</span></li>)}
            </ul>
            <form className="stack panel" aria-label={`Add a checkpoint on ${route.name}`} onSubmit={async (e) => { e.preventDefault(); const ok = await act(() => api(`${base}/checkpoints/${uuid()}`, { method: 'PUT', json: { seq: route.checkpoints.length + 1, label: cpLabel, geometry: { type: 'Point', coordinates: along(line, cpAt) }, expected_offset_min: Number(cpMin), tolerance_min: Number(cpTol) } }), 'Checkpoint added.'); if (ok !== undefined) setCpLabel(''); }}>
              <TextField id={`cl-${route.id}`} label="Name" value={cpLabel} onChange={(e) => setCpLabel(e.target.value)} placeholder="e.g. Bhattara Mane" required />
              <AlongField id={`ca-${route.id}`} total={total} value={cpAt} onChange={setCpAt} />
              <div className="grid-2">
                <TextField id={`cm-${route.id}`} label="Expected, minutes after start" inputMode="numeric" value={cpMin} onChange={(e) => setCpMin(e.target.value.replace(/\D/g, ''))} />
                <TextField id={`ct-${route.id}`} label="Late after, extra minutes" inputMode="numeric" value={cpTol} onChange={(e) => setCpTol(e.target.value.replace(/\D/g, ''))} />
              </div>
              <div><Button type="submit" disabled={!cpLabel.trim() || cpMin === ''}>Add checkpoint</Button></div>
            </form>
          </div>
        </div>
      </div>
    </Card>
  );
}

/** Distance along the route, as a slider and a number in metres. */
function AlongField({ id, total, value, onChange }: { id: string; total: number; value: number; onChange: (m: number) => void }) {
  const max = Math.round(total);
  return (
    <div className="tt-field">
      <label htmlFor={id} className="text-body-strong">Where: distance from the start, metres</label>
      <div className="row">
        <input id={id} type="range" className="range" min={0} max={max} step={10} value={Math.min(value, max)} onChange={(e) => onChange(Number(e.target.value))} />
        <input className="tt-input text-data along-num" aria-label="Distance from the start in metres" inputMode="numeric" value={Math.round(value)}
          onChange={(e) => onChange(Math.min(max, Number(e.target.value.replace(/\D/g, '')) || 0))} />
      </div>
      <span className="text-small tt-muted">{km(value)} of {km(total)}</span>
    </div>
  );
}

function ImportRoute({ base, act }: { base: string; act: Act }) {
  const [name, setName] = useState('');
  const [width, setWidth] = useState('25');
  const [file, setFile] = useState<File | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setErr(null);
    let body;
    try { body = await readRouteFile(file!); } catch { setErr("That file couldn't be read. Use GPX, KML or GeoJSON."); return; }
    const r = await act(() => api(`${base}/routes/import`, { method: 'POST', json: { name, corridor_width_m: Number(width), ...body } }), 'Route imported. Next: split it into zones and add its points.');
    if (r) { setName(''); setFile(null); }
  }
  return (
    <Card title="Add a route">
      <form className="stack" onSubmit={submit}>
        <p className="muted text-small">From a GPS track walked on the trail, or drawn in Google Earth (KML) or any GIS tool.</p>
        <TextField id="route-name" label="Route name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Kukke to the peak" required />
        <label className="field-label">Track file (GPX, KML or GeoJSON)
          <input type="file" accept=".gpx,.kml,.geojson,.json,application/gpx+xml,application/vnd.google-earth.kml+xml,application/geo+json" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        <TextField id="route-width" label="Path width, metres" inputMode="numeric" value={width} onChange={(e) => setWidth(e.target.value.replace(/\D/g, ''))} hint="People more than this far from the line count as off the path. 25 m suits forest trails." />
        <div><Button type="submit" variant="primary" disabled={!file || !name.trim() || !Number(width)}>Import route</Button></div>
        {err && <p className="notice is-error" role="alert">{err}</p>}
      </form>
    </Card>
  );
}

function AreasCard({ base, areas, act }: { base: string; areas: Config['areas']; act: Act }) {
  const [kind, setKind] = useState('restricted');
  const [label, setLabel] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [dwell, setDwell] = useState('');
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setErr(null);
    let geometry;
    try { geometry = await readPolygon(file!); } catch (x) { setErr((x as Error).message || "That file couldn't be read."); return; }
    const r = await act(() => api(`${base}/areas/${uuid()}`, { method: 'PUT', json: { kind, label, geometry, max_dwell_min: dwell ? Number(dwell) : null } }), 'Area added.');
    if (r) { setLabel(''); setFile(null); setDwell(''); }
  }
  return (
    <Card title="Marked areas">
      <div className="stack">
        <ul className="list">
          {areas.length === 0 && <li className="muted">None yet</li>}
          {areas.map((a) => <li key={a.id}><strong>{a.label}</strong> <span className="muted text-small">{AREA_KIND[a.kind] ?? a.kind}</span></li>)}
        </ul>
        <form className="stack panel" aria-label="Add an area" onSubmit={submit}>
          <label className="field-label">Kind
            <select className="select" aria-label="Kind of area" value={kind} onChange={(e) => setKind(e.target.value)}>
              {Object.entries(AREA_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <TextField id="area-label" label="Name" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Cliff edge" required />
          <label className="field-label">Shape file (KML or GeoJSON polygon)
            <input type="file" accept=".kml,.geojson,.json" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          {kind === 'allowed' && <TextField id="area-dwell" label="Longest stay, minutes (optional)" inputMode="numeric" value={dwell} onChange={(e) => setDwell(e.target.value.replace(/\D/g, ''))} />}
          <div><Button type="submit" disabled={!file || !label.trim()}>Add area</Button></div>
          {err && <p className="notice is-error" role="alert">{err}</p>}
        </form>
      </div>
    </Card>
  );
}
