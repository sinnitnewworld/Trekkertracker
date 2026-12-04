import { useState } from 'react';
import { Badge, Button, Card, DashboardGrid, EmptyState, IncidentTimeline, RadioScript, type TimelineStep } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, usePoll } from '../shared/hooks';
import type { Contacts, IncidentDto, IncidentListItem, RadioScriptDto } from '../shared/types';
import { Updated } from '../shared/Updated';

const STEPS = ['open', 'team_notified', 'en_route', 'on_scene'] as const;
const STEP_LABEL: Record<string, string> = {
  open: 'Incident opened', team_notified: 'Team told', en_route: 'Team on the way', on_scene: 'Team with the group',
  resolved: 'Resolved', false_alarm: 'False alarm',
};
const CLOSED = ['resolved', 'false_alarm'];

function StatusBadge({ status }: { status: string }) {
  if (CLOSED.includes(status)) return <Badge tone="ok" icon="check">{STEP_LABEL[status]}</Badge>;
  return <Badge tone="alert" icon="siren" solid={status === 'open'}>{STEP_LABEL[status] ?? status}</Badge>;
}

export function IncidentsPage({ siteId, go }: { siteId: string; go: (to: string) => void }) {
  const list = usePoll<IncidentListItem[]>(siteUrl(siteId, '/incidents'));
  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Incidents</h1>
        <Updated at={list.updatedAt} error={list.error} />
      </div>
      <Card flush loading={!list.data}>
        {list.data?.length === 0 ? (
          <EmptyState icon="check" title="No incidents" text="An incident starts when an operator escalates an alert." />
        ) : (
          <div className="table-wrap" tabIndex={0}>
            <table className="table">
              <thead><tr><th>Incident</th><th>What happened</th><th>Status</th><th>Opened</th><th /></tr></thead>
              <tbody>
                {list.data?.map((i) => (
                  <tr key={i.id}>
                    <td><strong>{i.code}</strong></td>
                    <td>{i.title}</td>
                    <td><StatusBadge status={i.status} /></td>
                    <td>{hhmm(i.opened_at)}</td>
                    <td><Button size="sm" onClick={() => go(`incidents/${i.id}`)}>Open</Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

export function IncidentPage({ siteId, incidentId, go }: { siteId: string; incidentId: string; go: (to: string) => void }) {
  const base = siteUrl(siteId, `/incidents/${incidentId}`);
  const inc = usePoll<IncidentDto>(base);
  const script = usePoll<RadioScriptDto>(`${base}/radio-script`, 60000);
  const contacts = usePoll<Contacts>(siteUrl(siteId, '/contacts'), 60000);
  const overdue = usePoll<{ incident_id: string; last_error: string | null }[]>(siteUrl(siteId, '/notifications/overdue'), 30000);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [sms, setSms] = useState<string[]>([]);
  const [agency, setAgency] = useState('');
  const [channel, setChannel] = useState('radio');

  const i = inc.data;
  async function post(path: string, json: unknown, done: string, headers?: HeadersInit) {
    setBusy(true);
    setMessage(null);
    try {
      await api(`${base}${path}`, { method: 'POST', json, headers });
      setMessage({ ok: true, text: done });
      setNote('');
      await inc.reload();
    } catch (e) {
      setMessage({ ok: false, text: (e as ApiError).problem.title });
      await inc.reload();
    } finally {
      setBusy(false);
    }
  }
  const move = (to: string, outcome?: string) =>
    post('/transitions', { to, note: note || null, outcome: outcome ?? null }, `Marked: ${STEP_LABEL[to]}.`, { 'If-Match': `"${i!.version}"` });

  if (!i) return <div className="stack-lg"><Updated at={inc.updatedAt} error={inc.error} /><Card loading loadingHeight={240} /></div>;

  const closed = CLOSED.includes(i.status);
  const reached = (s: string) => i.timeline.find((t) => t.to === s);
  const steps: TimelineStep[] = [...STEPS, 'closed'].map((s, idx) => {
    if (s === 'closed') {
      return closed
        ? { label: STEP_LABEL[i.status], at: hhmm(reached(i.status)?.at ?? null), note: reached(i.status)?.note ?? undefined, state: 'done' }
        : { label: 'Resolved', state: 'pending' };
    }
    const t = s === 'open' ? { at: i.opened_at, note: null } : reached(s);
    const current = !closed && i.status === s;
    const done = closed || STEPS.indexOf(i.status as (typeof STEPS)[number]) > idx;
    return { label: STEP_LABEL[s], at: t ? hhmm(t.at) : undefined, note: t?.note ?? undefined, state: current ? 'current' : done ? 'done' : 'pending' };
  });
  const nextIdx = STEPS.indexOf(i.status as (typeof STEPS)[number]) + 1;
  const next = !closed && nextIdx > 0 && nextIdx < STEPS.length ? STEPS[nextIdx] : null;
  const readOut = i.notifications.some((n) => n.channel === 'radio_script');

  return (
    <div className="stack-lg">
      <div className="row-between">
        <div className="row">
          <Button variant="ghost" size="sm" onClick={() => go('incidents')}>All incidents</Button>
          <h1 className="text-title">{i.code}</h1>
          <StatusBadge status={i.status} />
        </div>
        <div className="row">
          <Button size="sm" onClick={() => go(`incidents/${incidentId}/briefing`)}>Full-screen briefing</Button>
          <Updated at={inc.updatedAt} error={inc.error} />
        </div>
      </div>
      {overdue.data && overdue.data.filter((n) => n.incident_id === incidentId).length > 0 && (
        <p className="notice is-error" role="alert">SMS not sent yet after 10 minutes{overdue.data.find((n) => n.incident_id === incidentId)?.last_error ? ` (${overdue.data.find((n) => n.incident_id === incidentId)?.last_error})` : ''}. Use the radio, or send it from a phone with signal.</p>
      )}
      {message && <p className={`notice ${message.ok ? 'is-ok' : 'is-error'}`} role="status">{message.text}</p>}
      <DashboardGrid>
        {script.data ? (
          <RadioScript className="tt-span-wide" incidentId={script.data.code} lines={script.data.lines} coords={script.data.coords ?? 'No position yet'}
            readOut={readOut} onReadOut={readOut || closed ? undefined : () => post('/radio-script/read-out', undefined, 'Marked as read out. The team has been told.')} />
        ) : <Card span="wide" title="Radio script" loading />}
        <Card span="third" title="Progress">
          <IncidentTimeline steps={steps} />
        </Card>
        {!closed && (
          <Card span="half" title="Next step">
            <div className="stack">
              <label className="field-label" htmlFor="inc-note">Note (needed when going back a step)</label>
              <textarea id="inc-note" className="textarea" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="row">
                {next && <Button variant="primary" loading={busy} onClick={() => move(next)}>Mark: {STEP_LABEL[next]}</Button>}
                <Button loading={busy} onClick={() => move('resolved', 'resolved')}>Resolved</Button>
                <Button loading={busy} onClick={() => move('resolved', 'evacuated')}>Evacuated</Button>
                <Button variant="ghost" loading={busy} onClick={() => move('false_alarm')}>False alarm</Button>
              </div>
            </div>
          </Card>
        )}
        <Card span="half" title="Tell people" loading={!contacts.data}>
          {contacts.data && (
            <div className="stack-lg">
              <form className="stack" onSubmit={(e) => { e.preventDefault(); void post('/notifications/sms', { roster_ids: sms }, `SMS queued for ${sms.length} people. It goes out whenever there is signal.`).then(() => setSms([])); }}>
                <span className="field-label">SMS the radio script to staff on duty</span>
                {contacts.data.roster.length === 0 && <p className="muted">No one is on the duty roster.</p>}
                {contacts.data.roster.map((r) => (
                  <label key={r.id} className="check">
                    <input type="checkbox" disabled={!r.has_phone} checked={sms.includes(r.id)}
                      onChange={(e) => setSms(e.target.checked ? [...sms, r.id] : sms.filter((x) => x !== r.id))} />
                    {r.name} <span className="muted">({r.duty}{r.has_phone ? '' : ', no phone'})</span>
                  </label>
                ))}
                <div><Button type="submit" disabled={sms.length === 0} loading={busy}>Queue SMS</Button></div>
              </form>
              {i.notifications.some((n) => n.channel === 'sms' && n.status === 'queued') && (
                <div className="notice stack" role="status">
                  <p>{i.notifications.filter((n) => n.channel === 'sms' && n.status === 'queued').length} SMS waiting for signal. Escalated by mistake? Cancel them; messages already sent can't be recalled.</p>
                  <div><Button loading={busy} onClick={async () => { for (const n of i.notifications.filter((x) => x.channel === 'sms' && x.status === 'queued')) await post(`/notifications/${n.id}/cancel`, undefined, 'Waiting SMS cancelled.'); }}>Cancel waiting SMS</Button></div>
                </div>
              )}
              <form className="stack" onSubmit={(e) => { e.preventDefault(); void post('/handovers', { agency_id: agency, channel }, 'Handover recorded.'); }}>
                <span className="field-label">Hand over to an outside agency</span>
                {contacts.data.agencies.length === 0 ? <p className="muted">No agencies in this site's contacts.</p> : (
                  <>
                    <select className="select" aria-label="Agency" value={agency} onChange={(e) => setAgency(e.target.value)} required>
                      <option value="">Choose an agency</option>
                      {contacts.data.agencies.map((a) => (
                        <option key={a.id} value={a.id}>{a.name}{a.radio_channel ? `, radio ${a.radio_channel}` : ''}{a.phone ? `, ${a.phone}` : ''}</option>
                      ))}
                    </select>
                    <select className="select" aria-label="How" value={channel} onChange={(e) => setChannel(e.target.value)}>
                      <option value="radio">By radio</option><option value="phone">By phone</option>
                      <option value="sms">By SMS</option><option value="in_person">In person</option>
                    </select>
                    <div><Button type="submit" disabled={!agency} loading={busy}>Record handover</Button></div>
                  </>
                )}
                {i.handovers.map((h, n) => {
                  const a = contacts.data!.agencies.find((x) => x.id === h.agency_id);
                  return <p key={n} className="muted">Handed to {a?.name ?? 'agency'} by {h.channel.replace('_', ' ')} at {hhmm(h.at)}</p>;
                })}
              </form>
            </div>
          )}
        </Card>
      </DashboardGrid>
    </div>
  );
}

/** On-site briefing (TRD §9.4): the radio script full screen, for a team at the control point. */
export function BriefingPage({ siteId, incidentId, go }: { siteId: string; incidentId: string; go: (to: string) => void }) {
  const script = usePoll<RadioScriptDto>(siteUrl(siteId, `/incidents/${incidentId}/radio-script`), 30000);
  return (
    <div className="briefing">
      <div className="row-between no-print">
        <Button onClick={() => go(`incidents/${incidentId}`)}>Back to the incident</Button>
        <Button onClick={() => window.print()}>Print</Button>
      </div>
      {!script.data ? <Card loading /> : (
        <>
          <h1 className="text-display">{script.data.code}</h1>
          {script.data.lines.map((l, i) => <p key={i} className="big">{l}</p>)}
          <div><p className="muted">Location</p><p className="coords">{script.data.coords ?? 'No position yet'}</p></div>
        </>
      )}
    </div>
  );
}
