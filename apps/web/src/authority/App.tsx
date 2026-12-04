import { useCallback, useEffect, useState } from 'react';
import { Badge, Button, Card, EmptyState, MetricCard, Skeleton } from '@trekker-tracker/ui';
import { api, siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import { ExportsCard } from '../shared/Exports';
import { Login } from '../shared/Login';
import { when } from '../shared/when';
import type { Me, SiteRef } from '../shared/types';

interface Overview {
  date: string; people_on_trail: number; zones: { zone: string; people: number }[]; treks_running: number;
  open_incidents: number; no_fly: { active: boolean; reason: string | null }; note: string;
}
interface Inc { id: string; code: string; status: string; outcome: string | null; opened_at: string; resolved_at: string | null; what: string; zone: string | null }
interface Ev { kind: string; what: string; zone: string | null; first_seen: string; status: string }
interface Rep { days: { date: string; checked_in: number; checked_out: number; incidents: number; hazard_events: number }[]; totals: Record<string, number> }

const STATUS: Record<string, string> = {
  open: 'Opened', team_notified: 'Ground team told', en_route: 'Team on the way', on_scene: 'Team on scene',
  resolved: 'Resolved', false_alarm: 'False alarm', closed: 'Closed', evacuated: 'Evacuated',
};

/** Authority view (T-ROLE-7, D61): counts, escalated incidents, hazards; evidence only through an export request. */
export function AuthorityApp() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [sites, setSites] = useState<SiteRef[] | null>(null);
  const load = useCallback(async () => {
    try { setMe(await api<Me>('/app/v1/session/me')); setSites(await api<SiteRef[]>('/app/v1/session/sites')); }
    catch { setMe(null); }
  }, []);
  useEffect(() => void load(), [load]);
  if (me === undefined) return <div className="center-page"><div className="narrow"><Skeleton lines={4} /></div></div>;
  if (me === null) return <Login onDone={() => void load()} />;
  if (!sites || sites.length === 0) return <div className="center-page"><Card><EmptyState title="No site" text="Ask the site lead for an authority role." /></Card></div>;
  const approver = me.roles.some((r) => r.role === 'authority_approver');
  return <Authority site={sites[0]} me={me} approver={approver} onLogout={async () => { await api('/app/v1/session/logout', { method: 'POST' }).catch(() => 0); setMe(null); }} />;
}

function Authority({ site, approver, onLogout }: { site: SiteRef; me: Me; approver: boolean; onLogout: () => void }) {
  const ov = usePoll<Overview>(siteUrl(site.id, '/authority/overview'), 30000);
  const incs = usePoll<Inc[]>(siteUrl(site.id, '/authority/incidents'), 30000);
  const evs = usePoll<Ev[]>(siteUrl(site.id, '/authority/events'), 60000);
  const to = new Date().toISOString().slice(0, 10);
  const from = new Date(Date.now() - 6 * 86400000).toISOString().slice(0, 10);
  const rep = usePoll<Rep>(siteUrl(site.id, `/authority/reports?from=${from}&to=${to}`), 300000);
  const d = ov.data;
  return (
    <div className="page-wide">
      <header className="row-between">
        <div>
          <h1 className="text-title">{site.name}</h1>
          <p className="muted">Authority view · counts and confirmed incidents only</p>
        </div>
        <Button variant="ghost" onClick={onLogout}>Log out</Button>
      </header>
      <div className="metrics">
        <MetricCard label="People on the trail" value={d?.people_on_trail ?? '–'} loading={!d} />
        <MetricCard label="Open incidents" value={d?.open_incidents ?? '–'} loading={!d} status={d ? (d.open_incidents ? 'alert' : 'clear') : undefined} />
        <MetricCard label="Treks running" value={d?.treks_running ?? '–'} loading={!d} />
        <MetricCard label="Drone flying" value={d ? (d.no_fly.active ? 'Stopped' : 'Allowed') : '–'} loading={!d} caption={d?.no_fly.active ? `Reason: ${d.no_fly.reason}` : undefined} />
      </div>
      <Card title="People by zone" flush loading={!d}>
        <div className="table-wrap" tabIndex={0}>
          <table className="table"><thead><tr><th>Zone</th><th className="num">People</th></tr></thead>
            <tbody>{d?.zones.map((z) => <tr key={z.zone}><td>{z.zone}</td><td className="num">{z.people}</td></tr>)}</tbody></table>
        </div>
        {d && <p className="muted text-small" style={{ padding: '8px 16px' }}>{d.note}</p>}
      </Card>
      <Card title="Incidents (last 30 days)" flush>
        {incs.data?.length === 0 ? <EmptyState icon="check" title="No incidents" /> : (
          <div className="table-wrap" tabIndex={0}><table className="table">
            <thead><tr><th>Incident</th><th>What</th><th className="hide-phone">Zone</th><th>Status</th><th>Opened</th></tr></thead>
            <tbody>{incs.data?.map((i) => <tr key={i.code}><td className="nowrap">{i.code}</td><td>{i.what}</td><td className="hide-phone">{i.zone ?? '–'}</td>
              <td><Badge tone={i.resolved_at ? 'ok' : 'alert'}>{STATUS[i.status] ?? i.status}</Badge></td><td className="nowrap">{when(i.opened_at)}</td></tr>)}</tbody>
          </table></div>
        )}
      </Card>
      <Card title="Hazards, wildlife and restricted areas (7 days)" flush>
        {evs.data?.length === 0 ? <EmptyState icon="check" title="Nothing reported" /> : (
          <div className="table-wrap" tabIndex={0}><table className="table">
            <thead><tr><th>Kind</th><th>What</th><th className="hide-phone">Zone</th><th>Seen</th></tr></thead>
            <tbody>{evs.data?.map((e, i) => <tr key={i}><td>{e.kind}</td><td>{e.what}</td><td className="hide-phone">{e.zone ?? '–'}</td><td className="nowrap">{when(e.first_seen)}</td></tr>)}</tbody>
          </table></div>
        )}
      </Card>
      <Card title="Last 7 days: people checked in and out" flush loading={!rep.data}>
        <div className="table-wrap" tabIndex={0}><table className="table">
          <thead><tr><th>Day</th><th className="num">In</th><th className="num">Out</th><th className="num">Incidents</th><th className="num hide-phone">Hazards</th></tr></thead>
          <tbody>{rep.data?.days.map((x) => <tr key={x.date}><td className="nowrap">{new Date(`${x.date}T12:00:00`).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })}</td><td className="num">{x.checked_in}</td><td className="num">{x.checked_out}</td><td className="num">{x.incidents}</td><td className="num hide-phone">{x.hazard_events}</td></tr>)}</tbody>
        </table></div>
      </Card>
      <ExportsCard siteId={site.id} incidents={incs.data ?? []} can={{ request: true, approve: approver, execute: false }} />
    </div>
  );
}
