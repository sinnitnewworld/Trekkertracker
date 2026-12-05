import { useEffect, useState } from 'react';
import { Badge, Button, Card, EmptyState, ReadinessChecklist, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import type { Overview, Readiness } from '../shared/types';
import { Updated } from '../shared/Updated';
import { PlanTrekCard } from './PlanTrek';

interface Blocked { title: string; unresolved_trekkers?: { code: string; status: string }[]; open_incidents?: { code: string }[] }

export function TreksPage({ siteId, canSchedule = false }: { siteId: string; canSchedule?: boolean }) {
  const ov = usePoll<Overview>(siteUrl(siteId, '/overview'));
  const [scheduled, setScheduled] = useState(0);
  const [result, setResult] = useState<Record<string, { ok: boolean; text: string; detail?: string[] }>>({});

  async function close(id: string) {
    try {
      await api(siteUrl(siteId, `/treks/${id}/close`), { method: 'POST' });
      setResult({ ...result, [id]: { ok: true, text: 'Trek closed. Billing counts are final.' } });
      await ov.reload();
    } catch (e) {
      const p = (e as ApiError).problem as unknown as Blocked;
      const detail = [
        ...(p.unresolved_trekkers ?? []).map((t) => `${t.code}: ${t.status.replace('_', ' ')}`),
        ...(p.open_incidents ?? []).map((x) => `${x.code} is still open`),
      ];
      setResult({ ...result, [id]: { ok: false, text: p.title, detail } });
    }
  }

  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Treks today</h1>
        <Updated at={ov.updatedAt} error={ov.error} />
      </div>
      {/* Organisers and their trails first: planning a trek is the first thing a site lead does. */}
      {canSchedule && <PlanTrekCard siteId={siteId} onDone={async () => { setScheduled((n) => n + 1); await ov.reload(); }} />}
      {!ov.data && <Card loading />}
      {ov.data?.treks.length === 0 && <Card><EmptyState icon="route" title="No treks today" text={canSchedule ? 'Plan one above from the trail list.' : 'Treks are scheduled by the site lead.'} /></Card>}
      {ov.data?.treks.map((t) => {
        const groups = ov.data!.groups.filter((g) => g.trek_id === t.id);
        const onTrail = groups.reduce((n, g) => n + g.on_trail, 0);
        const r = result[t.id];
        return (
          <Card key={t.id} title={`${t.route}, ${t.start_time}`}
            actions={t.status === 'closed' ? <Badge tone="ok" icon="check">Closed</Badge>
              : <Button size="sm" onClick={() => close(t.id)}>Close trek</Button>}>
            <div className="stack">
              <p>{groups.length} groups, {onTrail} people on the trail{t.end_date !== t.start_date ? `, ends ${t.end_date}` : ''}.</p>
              {t.status !== 'closed' && <ReadinessPanel siteId={siteId} trekId={t.id} />}
              {r && (
                <div className={`notice ${r.ok ? 'is-ok' : 'is-error'}`} role="status">
                  <p>{r.text}</p>
                  {r.detail && r.detail.length > 0 && <ul>{r.detail.map((x) => <li key={x}>{x}</li>)}</ul>}
                </div>
              )}
            </div>
          </Card>
        );
      })}
      <WearablesCard siteId={siteId} />
      {canSchedule && <ScheduleCard siteId={siteId} onDone={ov.reload} refresh={scheduled} />}
    </div>
  );
}

interface TrekRow { trek_id: string; route_id: string; start_date: string; end_date: string; start_time: string; expected_duration_min: number; status: string; plan: { organiser_name: string; trail_name: string; group_size: number } | null }

/** Site lead schedules a trek on a published route (App API §2.3). Companies then book groups on it. */
function ScheduleCard({ siteId, onDone, refresh = 0 }: { siteId: string; onDone: () => Promise<void>; refresh?: number }) {
  const cfg = usePoll<{ routes: { stable_id: string; name: string }[] }>(siteUrl(siteId, '/config'), 600000);
  const today = new Date();
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const [from] = useState(iso(today));
  const upcoming = usePoll<TrekRow[]>(siteUrl(siteId, '/treks'), 120000);
  const reloadUpcoming = upcoming.reload;
  useEffect(() => { if (refresh) void reloadUpcoming(); }, [refresh, reloadUpcoming]);
  const [route, setRoute] = useState('');
  const [date, setDate] = useState(iso(new Date(today.getTime() + 86400000)));
  const [time, setTime] = useState('06:30');
  const [hours, setHours] = useState('8');
  const [days, setDays] = useState('1');
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const names = Object.fromEntries((cfg.data?.routes ?? []).map((r) => [r.stable_id, r.name]));
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setMsg(null);
    const nDays = Math.max(1, Number(days) || 1);
    const end = new Date(`${date}T00:00:00`); end.setDate(end.getDate() + nDays - 1);
    try {
      await api(siteUrl(siteId, '/treks'), { method: 'POST', json: { route_id: route, start_date: date, start_time: time, expected_duration_min: Math.round(Number(hours) * 60), end_date: nDays > 1 ? iso(end) : null } });
      setMsg({ ok: true, text: `Scheduled: ${names[route]}, ${date} at ${time}. Companies can now book groups on it.` });
      await Promise.all([upcoming.reload(), onDone()]);
    } catch (x) {
      const p = (x as ApiError).problem;
      setMsg({ ok: false, text: p?.errors?.[0] ? `${p.title}: ${p.errors[0].message}` : String(p?.detail ?? p?.title ?? 'Could not schedule') });
    }
  }
  const later = (upcoming.data ?? []).filter((t) => t.end_date >= from && t.status !== 'closed');
  return (
    <Card title="Schedule a trek">
      <div className="stack">
        {cfg.error && <p className="notice" role="status">Publish the map first (Map page): treks run on a published route.</p>}
        <form className="stack" onSubmit={submit}>
          <div className="grid-2">
            <label className="field-label">Route
              <select className="select" aria-label="Route" value={route} onChange={(e) => setRoute(e.target.value)} required>
                <option value="">Choose the route</option>
                {cfg.data?.routes.map((r) => <option key={r.stable_id} value={r.stable_id}>{r.name}</option>)}
              </select>
            </label>
            <TextField id="trek-date" label="Start date" type="date" value={date} min={from} onChange={(e) => setDate(e.target.value)} required />
            <TextField id="trek-time" label="Start time (24-hour)" type="time" value={time} onChange={(e) => setTime(e.target.value)} required />
            <TextField id="trek-hours" label="Expected walking time, hours" inputMode="decimal" value={hours} onChange={(e) => setHours(e.target.value.replace(/[^\d.]/g, ''))} required />
            <TextField id="trek-days" label="Days (1 for a day trek)" inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value.replace(/\D/g, ''))} />
          </div>
          <div><Button type="submit" variant="primary" disabled={!route || !(Number(hours) > 0)}>Schedule trek</Button></div>
          {msg && <p className={`notice ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">{msg.text}</p>}
        </form>
        <div className="table-wrap" tabIndex={0}><table className="table">
          <caption className="text-small muted">Scheduled from today</caption>
          <thead><tr><th>Route</th><th>Organiser and trail</th><th className="num">People</th><th>Date</th><th>Start</th><th className="num">Hours</th></tr></thead>
          <tbody>
            {later.length === 0 && <tr><td colSpan={6} className="muted">Nothing scheduled</td></tr>}
            {later.map((t) => <tr key={t.trek_id}><td>{names[t.route_id] ?? 'Older route'}</td><td>{t.plan ? `${t.plan.organiser_name}, ${t.plan.trail_name}` : '–'}</td><td className="num">{t.plan?.group_size ?? '–'}</td><td className="nowrap">{t.start_date}{t.end_date !== t.start_date ? ` to ${t.end_date}` : ''}</td><td>{t.start_time}</td><td className="num">{(t.expected_duration_min / 60).toFixed(1)}</td></tr>)}
          </tbody>
        </table></div>
      </div>
    </Card>
  );
}

function ReadinessPanel({ siteId, trekId }: { siteId: string; trekId: string }) {
  const r = usePoll<Readiness>(siteUrl(siteId, `/treks/${trekId}/readiness`), 60000);
  const [clock, setClock] = useState<string | null>(null);
  async function checkClock() {
    try {
      const out = await api<{ offset_s: number }>(siteUrl(siteId, '/clock/check'), { method: 'POST', json: { source: 'manual', reference_time: new Date().toISOString() } });
      setClock(`Clock checked: ${Math.abs(out.offset_s)} s difference.`);
      await r.reload();
    } catch (e) {
      setClock((e as ApiError).problem.title);
    }
  }
  if (!r.data) return null;
  const clockItem = r.data.items.find((i) => i.key === 'clock');
  const item = (i: Readiness['items'][number]) => ({ label: i.label, state: i.state, detail: i.detail ?? undefined });
  const todo = r.data.items.filter((i) => i.state !== 'ok');
  const done = r.data.items.filter((i) => i.state === 'ok');
  return (
    <div className="stack">
      <h3 className="text-heading">Ready to start?</h3>
      {/* Only what needs doing is listed; everything that is ready folds away. */}
      {todo.length > 0
        ? <ReadinessChecklist items={todo.map(item)} />
        : <p className="notice is-ok">All {done.length} checks are ready.</p>}
      {todo.length > 0 && done.length > 0 && (
        <details>
          <summary className="text-body-strong">{done.length} checks ready</summary>
          <ReadinessChecklist items={done.map(item)} />
        </details>
      )}
      <div className="row">
        <a className="tt-btn tt-btn--secondary text-body-strong" href={siteUrl(siteId, `/treks/${trekId}/paper-pack`)} target="_blank" rel="noreferrer">Print paper pack</a>
        {clockItem?.state !== 'ok' && <Button onClick={checkClock}>The station time matches my phone: confirm clock</Button>}
      </div>
      {clock && <p className="muted">{clock}</p>}
    </div>
  );
}

interface Wearables {
  bound: { id: string; external_id: string; bound_to: string | null; last_seen_at: string | null; battery_pct: number | null }[];
  unbound: { external_id: string; last_reading_at: string; readings: number }[];
}

/** GPS trackers carried on the trail: last heard and battery (T-DEV-4). A silent tracker is a warning, not an alert:
 * that group's checks rely on scans and the drone (E-DEV-1). Shown only when trackers are in use. */
function WearablesCard({ siteId }: { siteId: string }) {
  const w = usePoll<Wearables>(siteUrl(siteId, '/wearables'), 30000);
  if (!w.data || (w.data.bound.length === 0 && w.data.unbound.length === 0)) return null;
  const mins = (iso: string | null) => (iso ? Math.round((Date.now() - new Date(iso).getTime()) / 60000) : null);
  return (
    <Card title="GPS trackers">
      <div className="stack">
        <div className="table-wrap" tabIndex={0}><table className="table">
          <thead><tr><th>Tracker</th><th>With</th><th>Last heard</th><th className="num">Battery</th></tr></thead>
          <tbody>
            {w.data.bound.map((d) => {
              const m = mins(d.last_seen_at);
              const silent = m == null || m > 15;
              return (
                <tr key={d.id}><td className="text-data">{d.external_id}</td><td>{d.bound_to ?? '—'}</td>
                  <td>{silent ? <Badge tone="warning" icon="warning">{m == null ? 'Not heard yet' : `${m} min ago`}</Badge> : `${m} min ago`}</td>
                  <td className="num">{d.battery_pct != null ? `${Math.round(d.battery_pct)}%` : '—'}</td></tr>
              );
            })}
          </tbody>
        </table></div>
        {w.data.unbound.length > 0 && <p className="muted text-small">Heard but not given to anyone: {w.data.unbound.map((u) => u.external_id).join(', ')}. Their readings are deleted after 24 hours.</p>}
      </div>
    </Card>
  );
}
