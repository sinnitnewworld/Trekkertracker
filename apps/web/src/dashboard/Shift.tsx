import { useState } from 'react';
import { Badge, Button, Card, DashboardGrid } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, usePoll } from '../shared/hooks';
import type { Handover } from '../shared/types';
import { Updated } from '../shared/Updated';

/** Shift handover (T-EDGE-6): the incoming operator reviews what's open, then takes over. */
export function ShiftPage({ siteId }: { siteId: string }) {
  const s = usePoll<{ current: { operator: string; since: string } | null; handover: Handover }>(siteUrl(siteId, '/shift'), 15000);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const h = s.data?.handover;

  async function take() {
    setMsg(null);
    try {
      await api(siteUrl(siteId, '/shift/take'), { method: 'POST', json: { summary_hash: h!.hash } });
      setMsg({ ok: true, text: 'You are now the operator on shift.' });
    } catch (e) {
      setMsg({ ok: false, text: (e as ApiError).problem.title });
    }
    await s.reload();
  }

  const section = (title: string, rows: string[], empty: string) => (
    <Card span="half" title={`${title} (${rows.length})`}>
      {rows.length === 0 ? <p className="muted">{empty}</p> : <ul className="list">{rows.map((r, i) => <li key={i}>{r}</li>)}</ul>}
    </Card>
  );

  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Shift handover</h1>
        <Updated at={s.updatedAt} error={s.error} />
      </div>
      <p>{s.data?.current ? <>On shift: <strong>{s.data.current.operator}</strong> since {hhmm(s.data.current.since)}.</> : 'No one has taken a shift yet.'}</p>
      {h && (
        <DashboardGrid>
          {section('Open alerts', h.open_alerts.map((a) => `${a.title} (${a.severity}, ${a.status})`), 'None')}
          {section('Open incidents', h.open_incidents.map((i) => `${i.code}: ${i.status.replace('_', ' ')}`), 'None')}
          {section('Zones needing a check', h.stale_zones.map((z) => `${z.label}: ${z.reason === 'count_mismatch' ? 'fewer seen than expected' : 'check overdue'}`), 'None')}
          {section('Checkpoint phones not heard from in 30 min', h.devices_not_heard.map((d) => `${d.label}${d.last_seen_at ? `, last ${hhmm(d.last_seen_at)}` : ', never'}`), 'None')}
          {section('Messages not sent yet', h.messages_not_sent.map((m) => `SMS ${m.status}, ${m.attempts} tries`), 'None')}
          <Card span="half" title="Drone flying">{h.no_fly ? <Badge tone="neutral">No flying: {h.no_fly.reason.replace('_', ' ')}</Badge> : <Badge tone="ok" icon="check">Allowed</Badge>}</Card>
          <div className="tt-span-full"><HealthCard siteId={siteId} /></div>
        </DashboardGrid>
      )}
      {msg && <p className={`notice ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">{msg.text}</p>}
      {h && <div><Button variant="primary" onClick={take}>I have reviewed this: take over the shift</Button></div>}
    </div>
  );
}

const HEALTH: Record<string, { tone: 'ok' | 'warning' | 'alert'; icon: 'check' | 'warning' | 'failed'; word: string }> = {
  ok: { tone: 'ok', icon: 'check', word: 'Working' },
  warn: { tone: 'warning', icon: 'warning', word: 'Check' },
  fail: { tone: 'alert', icon: 'failed', word: 'Not working' },
};

/** Station health for the handover (T-OPS-4): background checks, disk, AI hardware, media server, drones, cloud. */
function HealthCard({ siteId }: { siteId: string }) {
  const st = usePoll<{ checks: { key: string; label: string; state: 'ok' | 'warn' | 'fail'; detail: string | null }[] }>(siteUrl(siteId, '/status'), 30000);
  return (
    <Card title="Station health" loading={!st.data}>
      <ul className="list">
        {st.data?.checks.map((c) => (
          <li key={c.key} className="row-between">
            <span><span className="text-body">{c.label}</span>{c.detail && <span className="muted text-small"> · {c.detail}</span>}</span>
            <Badge tone={HEALTH[c.state].tone} icon={HEALTH[c.state].icon}>{HEALTH[c.state].word}</Badge>
          </li>
        ))}
      </ul>
    </Card>
  );
}
