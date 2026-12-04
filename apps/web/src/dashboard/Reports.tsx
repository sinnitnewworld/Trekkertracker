import { useState } from 'react';
import { Badge, Button, Card, DashboardGrid, EmptyState, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, usePoll } from '../shared/hooks';
import { ExportsCard } from '../shared/Exports';
import type { IncidentDto, ZoneRow } from '../shared/types';

interface Daily {
  date: string; treks: number; checked_in: number; checked_out: number; incidents: number; hazard_events: number;
  billable_trekkers: number; alerts: { critical: number; warning: number; info: number };
  zone_coverage: { zone: string; drone_checks: number; average_coverage_pct: number }[];
  trek_summaries: { route: string; start_time: string; status: string; trekkers: number; staff: number; checked_out: number; alerts: number; incidents: number }[];
}
interface Mode { mode: 'closed' | 'open'; searches: { zone_id: string; zone: string | null; until: string; reason: string }[] }
interface Billing { payer: string | null; account_ref: string | null }
interface Overview { treks: { id: string; route: string; start_time: string; start_date: string }[] }

/** Reports, evidence exports and site settings for the day (T-UI-8, T-ROLE-8, T-SITE-2, T-SITE-10). */
const TREK_STATUS: Record<string, string> = { planned: 'Planned', running: 'Running', closed: 'Closed', cancelled: 'Cancelled' };

export function ReportsPage({ siteId, roles }: { siteId: string; roles: Set<string> }) {
  const [day, setDay] = useState(() => new Date().toISOString().slice(0, 10));
  const daily = usePoll<Daily>(siteUrl(siteId, `/reports/daily?date=${day}`), 60000);
  const ov = usePoll<Overview>(siteUrl(siteId, '/overview'), 60000);
  const incidents = usePoll<IncidentDto[]>(siteUrl(siteId, '/incidents'), 60000);
  const lead = roles.has('site_lead');
  const d = daily.data;
  const url = (fmt: string) => siteUrl(siteId, `/reports/daily?date=${day}&format=${fmt}`);
  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Reports</h1>
        <label className="field-label">Day<input className="select" type="date" value={day} onChange={(e) => setDay(e.target.value)} /></label>
      </div>
      <DashboardGrid>
        <Card span="full" title={`Daily summary · ${day}`} loading={!d}
          actions={<div className="row"><a className="tt-btn tt-btn--ghost text-body-strong" href={url('csv')}>CSV</a><a className="tt-btn tt-btn--secondary text-body-strong" href={url('html')} target="_blank" rel="noreferrer">Printable page</a></div>}>
          {d && (
            <div className="stack">
              <div className="metrics">
                <Num label="Checked in" v={d.checked_in} /><Num label="Checked out" v={d.checked_out} />
                <Num label="Alerts" v={d.alerts.critical + d.alerts.warning + d.alerts.info} sub={`${d.alerts.critical} critical`} />
                <Num label="Incidents" v={d.incidents} /><Num label="Billable trekkers" v={d.billable_trekkers} sub="Treks closed this day" />
              </div>
              {d.trek_summaries.length === 0 ? <EmptyState title="No treks on this day" /> : (
                <div className="table-wrap" tabIndex={0}><table className="table">
                  <thead><tr><th>Trek</th><th>Status</th><th className="num">Trekkers</th><th className="num">Staff</th><th className="num">Out</th><th className="num">Alerts</th><th className="num">Incidents</th></tr></thead>
                  <tbody>{d.trek_summaries.map((t, i) => <tr key={i}><td>{t.route} {t.start_time}</td><td>{TREK_STATUS[t.status] ?? t.status}</td><td className="num">{t.trekkers}</td><td className="num">{t.staff}</td><td className="num">{t.checked_out}</td><td className="num">{t.alerts}</td><td className="num">{t.incidents}</td></tr>)}</tbody>
                </table></div>
              )}
              {ov.data && ov.data.treks.length > 0 && (
                <div className="row">{ov.data.treks.map((t) => (
                  <a key={t.id} className="tt-btn tt-btn--ghost text-body-strong" href={siteUrl(siteId, `/reports/trek/${t.id}?format=html`)} target="_blank" rel="noreferrer">Trek report: {t.route} {t.start_time}</a>
                ))}</div>
              )}
            </div>
          )}
        </Card>
        <div className="tt-span-half"><TrailCard siteId={siteId} lead={lead} /></div>
        <div className="tt-span-half stack-lg">
          {(lead || roles.has('compliance_officer')) && (
            <ExportsCard siteId={siteId} incidents={(incidents.data ?? []).map((i) => ({ id: i.id, code: i.code }))}
              can={{ request: lead || roles.has('compliance_officer'), approve: lead, execute: roles.has('compliance_officer') }} />
          )}
          {lead && <BillingCard siteId={siteId} />}
        </div>
      </DashboardGrid>
    </div>
  );
}

function Num({ label, v, sub }: { label: string; v: number; sub?: string }) {
  return <div className="stack" style={{ gap: 2 }}><span className="muted text-small">{label}</span><span className="text-number">{v}</span>{sub && <span className="muted text-small">{sub}</span>}</div>;
}

function TrailCard({ siteId, lead }: { siteId: string; lead: boolean }) {
  const mode = usePoll<Mode>(siteUrl(siteId, '/trail-mode'), 30000);
  const zones = usePoll<ZoneRow[]>(siteUrl(siteId, '/zones'), 60000);
  const [zone, setZone] = useState('');
  const [minutes, setMinutes] = useState('60');
  const [reason, setReason] = useState('');
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  async function act(fn: () => Promise<unknown>, ok: string) {
    setMsg(null);
    try { await fn(); setMsg({ ok: true, text: ok }); void mode.reload(); }
    catch (e) { const p = (e as ApiError).problem; setMsg({ ok: false, text: p.code === 'step_up_required' ? 'Log out and in again with a fresh code to change this.' : p.title }); }
  }
  const m = mode.data;
  return (
    <Card title="Trail mode and searches" loading={!m}>
      {m && (
        <div className="stack">
          <div className="row-between">
            <span className="row"><strong>{m.mode === 'closed' ? 'Closed trail' : 'Open trail'}</strong><Badge tone="neutral">{m.mode === 'closed' ? 'Everyone on it is booked' : 'Anyone may walk it'}</Badge></span>
            {lead && <Button onClick={() => act(() => api(siteUrl(siteId, '/trail-mode'), { method: 'PUT', json: { mode: m.mode === 'closed' ? 'open' : 'closed' } }), 'Trail mode changed.')}>
              Switch to {m.mode === 'closed' ? 'open' : 'closed'}</Button>}
          </div>
          <p className="muted text-small">{m.mode === 'open'
            ? 'On an open trail, people the drone sees off the path or in unexpected numbers are normal, so those alerts are off. GPS, checkpoint and restricted-area alerts still work. Start a search on a zone to turn drone off-trail alerts back on there.'
            : 'On a closed trail, everyone should be booked: the drone alerts when it sees people off the path or fewer people than expected.'}</p>
          {m.searches.length > 0 && (
            <ul className="list">{m.searches.map((s) => (
              <li key={s.zone_id}><span><strong>Searching {s.zone}</strong> until {hhmm(s.until)} · {s.reason}</span>
                <Button variant="ghost" onClick={() => act(() => api(siteUrl(siteId, `/zones/${s.zone_id}/search`), { method: 'DELETE' }), 'Search ended.')}>End search</Button></li>
            ))}</ul>
          )}
          {m.mode === 'open' && (
            <form className="stack" onSubmit={(e) => { e.preventDefault(); void act(() => api(siteUrl(siteId, `/zones/${zone}/search`), { method: 'POST', json: { minutes: Number(minutes), reason } }), 'Search started.'); }}>
              <label className="field-label">Zone to search
                <select className="select" aria-label="Zone to search" value={zone} onChange={(e) => setZone(e.target.value)} required>
                  <option value="">Choose a zone</option>
                  {zones.data?.map((z) => <option key={z.zone_id} value={z.zone_id}>{z.label}</option>)}
                </select>
              </label>
              <label className="field-label">For how long
                <select className="select" aria-label="For how long" value={minutes} onChange={(e) => setMinutes(e.target.value)}>
                  {[30, 60, 120, 240].map((x) => <option key={x} value={x}>{x < 60 ? `${x} min` : `${x / 60} h`}</option>)}
                </select>
              </label>
              <TextField id="search-reason" label="Why" value={reason} onChange={(e) => setReason(e.target.value)} hint="e.g. a walker reported missing" required />
              <div><Button type="submit" variant="primary" disabled={!zone}>Start search</Button></div>
            </form>
          )}
          {msg && <p className={`notice ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">{msg.text}</p>}
        </div>
      )}
    </Card>
  );
}

function BillingCard({ siteId }: { siteId: string }) {
  const b = usePoll<Billing>(siteUrl(siteId, '/billing-policy'), 300000);
  const [payer, setPayer] = useState<string | null>(null);
  const [ref, setRef] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const cur = payer ?? b.data?.payer ?? '';
  return (
    <Card title="Who pays for walk-in bookings">
      <form className="stack" onSubmit={async (e) => {
        e.preventDefault(); setMsg(null);
        try { await api(siteUrl(siteId, '/billing-policy'), { method: 'PUT', json: { payer: cur, account_ref: (ref ?? b.data?.account_ref) || null } }); setMsg({ ok: true, text: 'Saved.' }); void b.reload(); }
        catch (err) { const p = (err as ApiError).problem; setMsg({ ok: false, text: p.code === 'step_up_required' ? 'Log out and in again with a fresh code to change this.' : p.title }); }
      }}>
        <p className="muted text-small">Bookings from companies are billed to the company. This decides who pays for people registered at the gate.</p>
        <label className="field-label">Payer
          <select className="select" aria-label="Payer" value={cur} onChange={(e) => setPayer(e.target.value)} required>
            <option value="">Not set</option><option value="site_authority">The site authority</option>
            <option value="onsite_fee">A fee collected at the gate</option><option value="none">No charge</option>
          </select>
        </label>
        <TextField id="billing-ref" label="Account reference (optional)" value={ref ?? b.data?.account_ref ?? ''} onChange={(e) => setRef(e.target.value)} />
        <div><Button type="submit" disabled={!cur}>Save</Button></div>
        {msg && <p className={`notice ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">{msg.text}</p>}
      </form>
    </Card>
  );
}
