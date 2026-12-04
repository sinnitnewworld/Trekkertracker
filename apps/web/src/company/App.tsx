import { useCallback, useEffect, useState } from 'react';
import { Badge, Button, Card, EmptyState, Icon, Skeleton } from '@trekker-tracker/ui';
import { api } from '../shared/api';
import { hhmm, usePoll } from '../shared/hooks';
import { ImportCard } from '../shared/ImportCard';
import { Login } from '../shared/Login';
import { when } from '../shared/when';
import type { Me } from '../shared/types';

interface Group {
  id: string; code: string; partner_label: string | null; trekkers: number; staff: number; on_trail: number;
  checked_out: number; progress_pct: number; zone: string | null; last_checkpoint: { label: string; at: string } | null;
  overdue: boolean; overdue_since: string | null; early_exits: number;
}
interface Booking {
  registration_id: string; booking_ref: string; trek_id: string; status: string; cancellation: string | null;
  participant_count: number; checked_in: number; staff: number; checked_out: number; groups: Group[]; as_of: string | null;
}
interface Notice {
  incident_code: string; booking_ref: string; group_code: string; zone: string | null; status: string; opened_at: string;
  possible_involvement: boolean;
}

const STATUS: Record<string, string> = {
  booked: 'Booked', checked_in: 'Checked in', on_trail: 'On the trail', at_camp: 'At camp', checked_out: 'Finished',
  cancelled: 'Cancelled',
};
const NOTICE: Record<string, string> = {
  open: 'Opened', team_notified: 'Ground team told', en_route: 'Team on the way', on_scene: 'Team with the group',
  resolved: 'Resolved', false_alarm: 'False alarm',
};

/** Company view (T-SITE-6): a booking company's own bookings and groups today, and incident notices for its groups. */
export function CompanyApp() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const load = useCallback(async () => {
    try { setMe(await api<Me>('/app/v1/session/me')); } catch { setMe(null); }
  }, []);
  useEffect(() => void load(), [load]);
  if (me === undefined) return <div className="center-page"><div className="narrow"><Skeleton lines={4} /></div></div>;
  if (me === null) return <Login onDone={() => void load()} />;
  return <Company onLogout={async () => { await api('/app/v1/session/logout', { method: 'POST' }).catch(() => 0); setMe(null); }} />;
}

function Company({ onLogout }: { onLogout: () => void }) {
  const [day, setDay] = useState(() => new Date().toISOString().slice(0, 10));
  const who = usePoll<{ accounts: { id: string; name: string }[]; sites: { id: string; name: string }[] }>('/app/v1/company/me', 600000);
  const [importSite, setImportSite] = useState('');
  const site = importSite || (who.data?.sites.length === 1 ? who.data.sites[0].id : '');
  const regs = usePoll<Booking[]>(`/app/v1/company/registrations?date=${day}`, 30000);
  const notices = usePoll<Notice[]>('/app/v1/company/incidents', 30000);
  if (who.error?.problem.status === 403) {
    return <div className="center-page"><Card><EmptyState title="Not a company login" text="This page is for booking companies. Staff use the dashboard." action={<Button onClick={onLogout}>Log out</Button>} /></Card></div>;
  }
  const asOf = regs.data?.[0]?.as_of;
  const active = notices.data?.filter((n) => !['resolved', 'false_alarm'].includes(n.status)) ?? [];
  return (
    <div className="page-wide">
      <header className="row-between">
        <div>
          <h1 className="text-title">{who.data?.accounts.map((a) => a.name).join(', ') || 'Your bookings'}</h1>
          <p className="muted">Your bookings and groups. Only your company's groups are shown.</p>
        </div>
        <div className="row">
          <label className="field-label">Day<input className="select" type="date" value={day} onChange={(e) => setDay(e.target.value)} /></label>
          <Button variant="ghost" onClick={onLogout}>Log out</Button>
        </div>
      </header>

      {active.map((n) => (
        <div key={`${n.incident_code}-${n.group_code}`} className="attention" role="alert">
          <Icon name="siren" /> <strong>{n.possible_involvement ? 'Possible involvement: ' : ''}Incident {n.incident_code} · {n.group_code} ({n.booking_ref})</strong>
          {n.zone ? ` in ${n.zone}` : ''}. {NOTICE[n.status] ?? n.status} at {hhmm(n.opened_at)}. The site's control room is handling it; they will call your contact if needed.
        </div>
      ))}

      <Card title="Bookings" actions={asOf ? <span className="muted text-small">As of {hhmm(asOf)}</span> : undefined} flush loading={!regs.data}>
        {regs.data && regs.data.length === 0 ? (
          <EmptyState title="No bookings on this day" text="Bookings you send through the booking API appear here." />
        ) : (
          <div className="table-wrap" tabIndex={0}>
            <table className="table">
              <thead><tr><th>Booking</th><th>Status</th><th className="num">Booked</th><th className="num">Checked in</th><th className="num">Staff</th><th className="num">Finished</th></tr></thead>
              <tbody>
                {regs.data?.map((r) => (
                  <BookingRows key={r.registration_id} r={r} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <ImportCard title="Upload bookings (CSV)" ready={!!site}
        intro="If you don't use the booking API, upload your bookings here in our template. Each row gets the same checks as the API. Check the file first: nothing changes until you press Import. Don't put names, phone numbers or ID numbers in the file."
        url={(dry) => `/app/v1/company/imports/bookings?site_id=${site}&dry_run=${dry}`}>
        {(who.data?.sites.length ?? 0) > 1 && (
          <label className="field-label">Site
            <select className="select" aria-label="Site" value={importSite} onChange={(e) => setImportSite(e.target.value)}>
              <option value="">Choose the site</option>
              {who.data?.sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
        )}
      </ImportCard>

      <Card title="Incident notices (last 30 days)" flush>
        {notices.data && notices.data.length === 0 ? (
          <EmptyState icon="check" title="None" text="You are told here and by webhook only after the site's operator escalates an incident involving your group." />
        ) : (
          <div className="table-wrap" tabIndex={0}>
            <table className="table">
              <thead><tr><th>Incident</th><th>Booking</th><th>Group</th><th>Zone</th><th>Status</th><th>Opened</th></tr></thead>
              <tbody>
                {notices.data?.map((n) => (
                  <tr key={`${n.incident_code}-${n.group_code}`}>
                    <td>{n.incident_code}{n.possible_involvement && <> <Badge tone="warning">Possible</Badge></>}</td>
                    <td>{n.booking_ref}</td><td>{n.group_code}</td><td>{n.zone ?? '–'}</td>
                    <td>{NOTICE[n.status] ?? n.status}</td><td className="nowrap">{when(n.opened_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="muted text-small">Position is where the group is expected on the route, from checkpoint scans and the group leader's phone. No photos or video of your trekkers are shared here.</p>
    </div>
  );
}

function BookingRows({ r }: { r: Booking }) {
  return (
    <>
      <tr>
        <td><strong>{r.booking_ref}</strong></td>
        <td>
          <Badge tone={r.status === 'cancelled' ? 'neutral' : r.status === 'checked_out' ? 'ok' : 'neutral'}>{STATUS[r.status] ?? r.status}</Badge>
          {r.cancellation === 'pending_reconciliation' && <> <Badge tone="warning">Cancelled after check-in: site will confirm</Badge></>}
        </td>
        <td className="num">{r.participant_count}</td><td className="num">{r.checked_in}</td>
        <td className="num">{r.staff}</td><td className="num">{r.checked_out}</td>
      </tr>
      {r.groups.map((g) => (
        <tr key={g.id} className="sub-row">
          <td colSpan={6}>
            <div className="row-between">
              <span className="row"><strong>{g.code}</strong>{g.partner_label && <span className="muted">({g.partner_label})</span>}
                <span className="muted">{g.trekkers} trekkers + {g.staff} staff</span></span>
              <span className="row">
                {g.overdue ? <Badge tone="warning" icon="timer">Late since {hhmm(g.overdue_since)}</Badge> : g.on_trail > 0 ? <Badge tone="ok" icon="check">On time</Badge> : null}
                {g.early_exits > 0 && <Badge tone="neutral">{g.early_exits} turned back</Badge>}
              </span>
            </div>
            <div className="row" style={{ marginTop: 8 }}>
              <div className="progress" style={{ flex: 1 }} role="progressbar" aria-label={`${g.code} progress`} aria-valuenow={g.progress_pct} aria-valuemin={0} aria-valuemax={100}><span style={{ width: `${g.progress_pct}%` }} /></div>
              <span className="text-small muted">{g.progress_pct}% · {g.zone ?? 'not started'}{g.last_checkpoint ? ` · last scan ${g.last_checkpoint.label} ${hhmm(g.last_checkpoint.at)}` : ''}</span>
            </div>
          </td>
        </tr>
      ))}
    </>
  );
}
