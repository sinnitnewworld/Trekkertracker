import { useMemo, useState } from 'react';
import { Badge, Button, Card, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import { StationMap } from '../shared/StationMap';
import { errorText, useStepUp } from '../shared/StepUp';
import type { MapDto, MapPackInfo } from '../shared/types';

interface TrailPoint { kind: 'trailhead' | 'high_point' | 'camp'; label: string; lat: number; lon: number; source: string }
interface Trail {
  id: string; name: string; state: string; area: string; organisers: string[]; days: number; max_altitude_m: number | null;
  season: string; protected_area: string | null; access_note: string; points: TrailPoint[]; sources: string[];
  route: { route_id: string; name: string } | null; map_pack: MapPackInfo;
}
interface Organiser { id: string; name: string; based_in: string; kind: string; website: string | null; listing?: string }
interface Catalogue { checked: string; about: string; organisers: Organiser[]; trails: Trail[] }
type Msg = { ok: boolean; text: string } | null;

const POINT_KIND: Record<string, string> = { trailhead: 'Start', high_point: 'Highest point', camp: 'Camp' };
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
/** Groups items for <optgroup>s, keeping first-seen order of the groups and sorting items by name. */
function groupBy<T extends { name: string }>(items: T[], key: (t: T) => string): [string, T[]][] {
  const m = new Map<string, T[]>();
  for (const t of [...items].sort((a, b) => a.name.localeCompare(b.name))) m.set(key(t), [...(m.get(key(t)) ?? []), t]);
  return [...m.entries()].sort(([a], [b]) => a.localeCompare(b));
}
const host = (u: string) => { try { return new URL(u).host.replace(/^www\./, ''); } catch { return u; } };

/** Kilometres from the linked route to the nearest of the trail's known points: a route far away is probably not
 * this trail. */
function routeGapKm(t: Trail, site: MapDto | null): number | null {
  const r = t.route && site?.routes.find((x) => x.stable_id === t.route!.route_id);
  if (!r || !t.points.length) return null;
  const line = r.geometry.coordinates as [number, number][];
  const km = ([a, b]: [number, number], [c, d]: [number, number]) => {
    const k = Math.PI / 180, x = (c - a) * k * Math.cos(((b + d) / 2) * k), y = (d - b) * k;
    return Math.sqrt(x * x + y * y) * 6371;
  };
  return Math.min(...t.points.flatMap((p) => line.map((q) => km(q, [p.lon, p.lat]))));
}

/** The trail's map: its known points, and its route once linked, over the trail's own offline map pack. */
function trailMap(t: Trail, site: MapDto | null): MapDto {
  const route = t.route && site ? site.routes.filter((r) => r.stable_id === t.route!.route_id) : [];
  return {
    routes: route, zones: [], areas: [], checkpoints: [], groups: [], observations: [], patrols: [],
    points: t.points.map((p, i) => ({ id: `${t.id}-${i}`, label: `${p.label} (${POINT_KIND[p.kind]})`, kind: p.kind, lon: p.lon, lat: p.lat })),
  };
}

/** Plan a trek by organiser, trail, group size, date and time (PRD D73). The trail's map loads from its own offline
 * pack; the trek runs on the route on this site's map that the trail is linked to. */
export function PlanTrekCard({ siteId, onDone }: { siteId: string; onDone: () => Promise<void> }) {
  const cat = usePoll<Catalogue>(siteUrl(siteId, '/catalogue'), 30000);
  const siteMap = usePoll<MapDto>(siteUrl(siteId, '/map'), 600000);
  const cfg = usePoll<{ routes: { stable_id: string; name: string }[] }>(siteUrl(siteId, '/config'), 600000);
  const { run, prompt } = useStepUp();
  const today = new Date();
  const [org, setOrg] = useState('');
  const [trailId, setTrailId] = useState('');
  const [size, setSize] = useState('12');
  const [date, setDate] = useState(iso(new Date(today.getTime() + 86400000)));
  const [time, setTime] = useState('06:30');
  const [hours, setHours] = useState('6');
  const [days, setDays] = useState('1');
  const [link, setLink] = useState('');
  const [msg, setMsg] = useState<Msg>(null);

  const organisers = cat.data?.organisers ?? [];
  const trails = useMemo(() => (cat.data?.trails ?? []).filter((t) => !org || t.organisers.includes(org)), [cat.data, org]);
  const trail = trails.find((t) => t.id === trailId) ?? null;
  const orgName = Object.fromEntries(organisers.map((o) => [o.id, o.name]));
  const chosen = organisers.find((o) => o.id === org);
  const pack = trail?.map_pack;
  const busy = pack?.status.state === 'requested' || pack?.status.state === 'building';
  const gap = trail ? routeGapKm(trail, siteMap.data) : null;

  function pickTrail(id: string) {
    setTrailId(id); setMsg(null); setLink('');
    const t = cat.data?.trails.find((x) => x.id === id);
    if (t) setDays(String(t.days));
  }
  async function act(fn: () => Promise<unknown>, ok: string) {
    setMsg(null);
    try { await run(fn); setMsg({ ok: true, text: ok }); await cat.reload(); }
    catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  async function schedule(e: React.FormEvent) {
    e.preventDefault(); setMsg(null);
    if (!trail?.route) return;
    const nDays = Math.max(1, Number(days) || 1);
    const end = new Date(`${date}T00:00:00`); end.setDate(end.getDate() + nDays - 1);
    try {
      await api(siteUrl(siteId, '/treks'), { method: 'POST', json: {
        route_id: trail.route.route_id, start_date: date, start_time: time, expected_duration_min: Math.round(Number(hours) * 60),
        end_date: nDays > 1 ? iso(end) : null, plan: { organiser_id: org, trail_id: trail.id, group_size: Number(size) } } });
      setMsg({ ok: true, text: `Scheduled: ${trail.name} with ${orgName[org]}, ${size} people, ${date} at ${time}.` });
      await onDone();
    } catch (x) {
      const p = (x as ApiError).problem;
      setMsg({ ok: false, text: p?.errors?.[0] ? `${p.title}: ${p.errors[0].message}` : String(p?.detail ?? p?.title ?? 'Could not schedule') });
    }
  }

  return (
    <Card title="Plan a trek from the trail list" loading={!cat.data}>
      <form className="stack" aria-label="Plan a trek from the trail list" onSubmit={schedule}>
        <div className="grid-2">
          <label className="field-label">Organiser
            <select className="select" aria-label="Organiser" value={org} onChange={(e) => { setOrg(e.target.value); setTrailId(''); }} required>
              <option value="">Choose the organiser</option>
              {groupBy(organisers, (o) => `Based in ${o.based_in}`).map(([g, os]) => (
                <optgroup key={g} label={g}>{os.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</optgroup>
              ))}
            </select>
          </label>
          <label className="field-label">Trail
            <select className="select" aria-label="Trail" value={trailId} onChange={(e) => pickTrail(e.target.value)} required disabled={!org}>
              <option value="">{org ? 'Choose the trail' : 'Choose the organiser first'}</option>
              {groupBy(trails, (t) => t.state).map(([g, ts]) => (
                <optgroup key={g} label={g}>{ts.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</optgroup>
              ))}
            </select>
          </label>
          <TextField id="plan-size" label="Group size (people, including guides)" inputMode="numeric" value={size} onChange={(e) => setSize(e.target.value.replace(/\D/g, ''))} required />
          <TextField id="plan-date" label="Start date" type="date" value={date} min={iso(today)} onChange={(e) => setDate(e.target.value)} required />
          <TextField id="plan-time" label="Start time (24-hour)" type="time" value={time} onChange={(e) => setTime(e.target.value)} required />
          <TextField id="plan-hours" label="Walking time on day 1, hours" inputMode="decimal" value={hours} onChange={(e) => setHours(e.target.value.replace(/[^\d.]/g, ''))} required />
          <TextField id="plan-days" label="Days" inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value.replace(/\D/g, ''))} />
        </div>

        {trail && (
          <div className="stack">
            <div className="row wrap">
              <Badge tone="warning" icon="warning">Drone permission not checked</Badge>
              {trail.protected_area && <Badge tone="neutral">{trail.protected_area}</Badge>}
            </div>
            <dl className="kv">
              <dt>Where</dt><dd>{trail.area}, {trail.state}</dd>
              <dt>Organisers</dt><dd>{trail.organisers.map((o) => orgName[o]).join(', ')}</dd>
              {chosen && <><dt>About {chosen.name}</dt><dd>{chosen.kind}, based in {chosen.based_in}. <a href={(chosen.website ?? chosen.listing)!} target="_blank" rel="noreferrer">{host((chosen.website ?? chosen.listing)!)}</a>{!chosen.website && ' (public event page; no website found)'}</dd></>}
              <dt>Usual length</dt><dd>{trail.days} day{trail.days === 1 ? '' : 's'}{trail.max_altitude_m ? `, up to ${trail.max_altitude_m.toLocaleString('en-IN')} m` : ''}</dd>
              <dt>Season</dt><dd>{trail.season}</dd>
              <dt>Permits</dt><dd>{trail.access_note}</dd>
              <dt>Drones</dt><dd>Not checked. Drone patrols stay off until the site records its permission to fly (Setup). {trail.protected_area ? 'Inside or next to a protected area: flying usually needs forest department and DGCA approval.' : 'Check the DGCA Digital Sky map and the forest department.'}</dd>
              <dt>Known points</dt><dd>{trail.points.length ? trail.points.map((p) => `${p.label} (${p.source})`).join('; ') : 'None published with a reliable position. Import the GPX track on the Map page.'}</dd>
              <dt>Sources</dt><dd>{trail.sources.map((u, i) => <span key={u}>{i ? ', ' : ''}<a href={u} target="_blank" rel="noreferrer">{host(u)}</a></span>)}</dd>
            </dl>

            {trail.points.length > 0 || trail.route ? (
              <StationMap key={trail.id} siteId={siteId} map={trailMap(trail, siteMap.data)} height={380}
                packUrl={siteUrl(siteId, `/catalogue/trails/${trail.id}/map-pack`)}
                sampleNote="Sample terrain: made-up hills for the demo, not the real ground around this trail. Make the trail's map below."
                legend={<p className="sitemap-legend"><span><i className="lg lg-group" style={{ background: 'var(--ink)' }} />Known point (start, highest point, camp)</span><span><i className="lg lg-route" />Linked route</span><span><i className="lg lg-contour" />Contour line</span></p>} />
            ) : null}
            {!pack?.manifest && trail.points.length > 0 && (
              <p className="notice" role="status">No map of this trail's area on the station yet: only its known points are shown. Make it once while the station is online.</p>
            )}
            {busy && <p className="notice" role="status">Making the map of {trail.name}. {pack?.status.step ?? 'Waiting for the background process'}.</p>}
            {pack?.status.state === 'failed' && <p className="notice is-error" role="alert">The last try didn't work: {pack.status.error}</p>}
            {trail.points.length > 0 && (
              <div className="row wrap">
                <Button type="button" variant="secondary" disabled={busy}
                  onClick={() => act(() => api(siteUrl(siteId, `/catalogue/trails/${trail.id}/map-pack/build`), { method: 'POST', json: {} }),
                    `Asked for the map of ${trail.name}. It takes a few minutes; keep the station online.`)}>
                  {pack?.manifest && !pack.manifest.sample ? "Make the trail's map again" : "Make the trail's map"}
                </Button>
                <span className="muted text-small">Base map and terrain for 5 km around the known points.</span>
              </div>
            )}

            {trail.route ? (
              <div className="stack">
                <p><Badge tone="ok" icon="check">Route linked</Badge> Treks on this trail run on <strong>{trail.route.name}</strong> on this site's map.</p>
                {(gap ?? 0) > 5 && <p className="notice" role="alert">{trail.route.name} is {Math.round(gap!)} km from {trail.name}'s known points. Check that it is the right route before scheduling.</p>}
              </div>
            ) : (
              <div className="stack panel">
                <p>No route on this site's map is linked to {trail.name} yet. A trek needs the trail's path: import its GPX track on the Map page and publish, then pick that route here.</p>
                <div className="code-row">
                  <label className="field-label">Route on this site's map
                    <select className="select" aria-label="Route for this trail" value={link} onChange={(e) => setLink(e.target.value)}>
                      <option value="">Choose the route</option>
                      {cfg.data?.routes.map((r) => <option key={r.stable_id} value={r.stable_id}>{r.name}</option>)}
                    </select>
                  </label>
                  <Button type="button" disabled={!link}
                    onClick={() => act(() => api(siteUrl(siteId, `/catalogue/trails/${trail.id}/route`), { method: 'PUT', json: { route_id: link } }),
                      `Linked: ${trail.name} runs on ${cfg.data?.routes.find((r) => r.stable_id === link)?.name}.`)}>
                    Link route
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}

        <div><Button type="submit" variant="primary" disabled={!trail?.route || !(Number(size) > 0) || !(Number(hours) > 0)}>Schedule trek</Button></div>
        {msg && <p className={`notice ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">{msg.text}</p>}
        <p className="muted text-small">{cat.data?.about} List checked {cat.data?.checked}.</p>
      </form>
      {/* Outside the form: a form inside a form is ignored by the browser. */}
      {prompt}
    </Card>
  );
}
