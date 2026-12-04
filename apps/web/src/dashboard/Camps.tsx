import { useState } from 'react';
import { Badge, Button, Card, EmptyState, TextField } from '@trekker-tracker/ui';
import type { Tone } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import type { Overview } from '../shared/types';
import { Updated } from '../shared/Updated';
import { when } from '../shared/when';

interface GroupRef { group_id: string; code: string; people?: number; arrive_from?: string; arrive_to?: string }
interface ControlPoint {
  id: string; kind: 'base' | 'camp'; label: string; camp: string | null; zones: string[]; report_interval_s: number;
  last_heard_at: string | null; last_heard_via: string | null; state: 'ok' | 'never' | 'no_update'; enrolled: boolean;
  groups_present: GroupRef[]; groups_walking: GroupRef[]; groups_expected: GroupRef[]; open_alerts: number; open_incidents: number;
}
interface StageProgress {
  seq: number; from: string | null; to: string | null; depart_from: string | null; depart_to: string | null;
  arrive_from: string; arrive_to: string; shift_reason: string | null; people: number; left: number; arrived: number;
  state: 'done' | 'at_camp' | 'walking' | 'waiting' | 'late' | 'ended';
}
interface Stages { trek_id: string; stages: { seq: number }[]; groups: { group_id: string; code: string; stages: StageProgress[] }[] }
interface LinkMsg { id: string; direction: 'in' | 'out'; channel: string; kind: string; priority: number; from: string; summary: string; text: string | null; hops: number; size_bytes: number; created_at: string; sent_at: string | null; last_error: string | null }

const STATE: Record<StageProgress['state'], { label: string; tone: Tone }> = {
  done: { label: 'Arrived', tone: 'ok' },
  at_camp: { label: 'At camp', tone: 'ok' },
  walking: { label: 'Walking', tone: 'brand' },
  waiting: { label: 'Not left yet', tone: 'neutral' },
  late: { label: 'Late', tone: 'alert' },
  ended: { label: 'Left the trek', tone: 'neutral' },
};
const VIA: Record<string, string> = { sync: 'network', lora: 'radio', satellite: 'satellite' };

function ago(iso: string): string {
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return 'just now';
  if (m < 90) return `${m} min ago`;
  if (m < 48 * 60) return `${Math.round(m / 60)} h ago`;
  return `${Math.round(m / 1440)} days ago`;
}

/** Multi-day treks: who is at which camp, each camp kit's last report, itineraries with roll calls, weather holds,
 * and messages from camps by radio or satellite (T-MD-1…10). */
export function CampsPage({ siteId, canShift }: { siteId: string; canShift: boolean }) {
  const cps = usePoll<ControlPoint[]>(siteUrl(siteId, '/control-points'), 30000);
  const ov = usePoll<Overview>(siteUrl(siteId, '/overview'), 60000);
  const multi = (ov.data?.treks ?? []).filter((t) => t.end_date !== t.start_date && t.status !== 'closed');
  const camps = (cps.data ?? []).filter((c) => c.kind === 'camp');

  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Camps and multi-day treks</h1>
        <Updated at={cps.updatedAt} error={cps.error} />
      </div>
      {!cps.data && <Card loading />}
      {cps.data && camps.length === 0 && (
        <Card><EmptyState icon="radio" title="No camp kits set up" text="A camp kit is a small station at an overnight camp that keeps working with no link to the base. The site lead sets them up before multi-day treks." /></Card>
      )}
      {camps.length > 0 && <div className="grid-cards">{(cps.data ?? []).map((c) => <ControlPointCard key={c.id} cp={c} />)}</div>}
      {multi.map((t) => <Itinerary key={t.id} siteId={siteId} trekId={t.id} title={`${t.route}, ${t.start_date} to ${t.end_date}`} canShift={canShift} />)}
      {ov.data && multi.length === 0 && <Card><EmptyState icon="route" title="No multi-day treks running" text="Treks with overnight camps show their day-by-day plan here." /></Card>}
      <Messages siteId={siteId} />
    </div>
  );
}

function ControlPointCard({ cp }: { cp: ControlPoint }) {
  const badge = cp.kind === 'base' ? <Badge tone="neutral" icon="dashboard">Base station</Badge>
    : cp.state === 'never' ? <Badge tone="neutral" icon="offline">{cp.enrolled ? 'Not heard yet' : 'Not set up'}</Badge>
      : cp.state === 'no_update' ? <Badge tone="warning" icon="stale">No update</Badge>
        : <Badge tone="ok" icon="check">Reporting</Badge>;
  const list = (gs: GroupRef[]) => gs.map((g) => `${g.code}${g.people ? ` (${g.people})` : ''}`).join(', ');
  return (
    <Card title={cp.label} actions={badge}>
      <dl className="kv">
        {cp.kind === 'camp' && <><dt>Last heard</dt><dd>{cp.last_heard_at ? `${ago(cp.last_heard_at)} by ${VIA[cp.last_heard_via ?? ''] ?? cp.last_heard_via}` : 'Never'}</dd></>}
        {cp.kind === 'camp' && <><dt>Reports every</dt><dd>{Math.round(cp.report_interval_s / 60)} min</dd></>}
        <dt>Zones</dt><dd>{cp.zones.length ? cp.zones.join(', ') : cp.kind === 'base' ? 'All others' : 'None'}</dd>
        <dt>At camp</dt><dd>{cp.groups_present.length ? list(cp.groups_present) : 'No one'}</dd>
        <dt>Walking</dt><dd>{cp.groups_walking.length ? list(cp.groups_walking) : 'No one'}</dd>
        {cp.kind === 'camp' && <><dt>Expected</dt><dd>{cp.groups_expected.length ? cp.groups_expected.map((g) => `${g.code} by ${when(g.arrive_to!)}`).join(', ') : 'No one'}</dd></>}
        <dt>Open</dt><dd>{cp.open_alerts} alerts, {cp.open_incidents} incidents</dd>
      </dl>
      {cp.state === 'no_update' && <p className="notice" role="status">Nothing from this camp for longer than its report interval. The camp keeps running on its own; check the radio or satellite messenger.</p>}
    </Card>
  );
}

function Itinerary({ siteId, trekId, title, canShift }: { siteId: string; trekId: string; title: string; canShift: boolean }) {
  const st = usePoll<Stages>(siteUrl(siteId, `/treks/${trekId}/stages`), 30000);
  const [open, setOpen] = useState(false);
  if (!st.data) return <Card loading title={title} />;
  if (st.data.stages.length === 0) {
    return <Card title={title}><p className="muted">No day-by-day plan yet. The site lead adds the stages between camps.</p></Card>;
  }
  return (
    <Card title={title} actions={canShift && !open ? <Button size="sm" onClick={() => setOpen(true)}>Weather hold</Button> : undefined}>
      <div className="stack">
        {open && <ShiftForm siteId={siteId} data={st.data} onDone={() => { setOpen(false); void st.reload(); }} onCancel={() => setOpen(false)} />}
        {st.data.groups.length === 0 && <p className="muted">No groups checked in yet.</p>}
        {st.data.groups.map((g) => (
          <div key={g.group_id} className="table-wrap" tabIndex={0}>
            <table className="table">
              <caption className="text-body-strong">{g.code}</caption>
              <thead><tr><th>Stage</th><th className="hide-phone">Leave</th><th className="hide-phone">Arrive by</th><th>Roll call</th><th>State</th></tr></thead>
              <tbody>
                {g.stages.map((s) => (
                  <tr key={s.seq}>
                    <td className="stage-cell">{s.seq}. {s.from} to {s.to}
                      <div className="show-phone muted text-small">Arrive by {when(s.arrive_to)}</div>
                      {s.shift_reason && <div className="muted text-small">Moved: {s.shift_reason}</div>}</td>
                    <td className="hide-phone nowrap">{s.depart_from ? `${when(s.depart_from)}` : '—'}</td>
                    <td className="hide-phone nowrap">{when(s.arrive_to)}</td>
                    <td className="nowrap">{s.arrived} of {s.people}</td>
                    <td><Badge tone={STATE[s.state].tone}>{STATE[s.state].label}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </div>
    </Card>
  );
}

function ShiftForm({ siteId, data, onDone, onCancel }: { siteId: string; data: Stages; onDone: () => void; onCancel: () => void }) {
  const [seq, setSeq] = useState(String(data.stages[0]?.seq ?? 1));
  const [hours, setHours] = useState('2');
  const [groups, setGroups] = useState<string[]>([]);
  const [reason, setReason] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      await api(siteUrl(siteId, `/treks/${data.trek_id}/stages/${seq}/shift`), {
        method: 'POST', json: { minutes: Math.round(Number(hours) * 60), reason, group_ids: groups.length ? groups : null },
      });
      onDone();
    } catch (x) {
      setErr((x as ApiError).problem.title);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="stack panel" onSubmit={submit} aria-label="Weather hold">
      <p className="muted text-small">Moves this stage and every later one. Overdue alerts follow the new times. Use a negative number to move stages earlier.</p>
      <div className="row">
        <label className="field-label">From stage
          <select aria-label="From stage" className="select" value={seq} onChange={(e) => setSeq(e.target.value)}>
            {data.stages.map((s) => <option key={s.seq} value={s.seq}>{s.seq}</option>)}
          </select>
        </label>
        <TextField id="shift-hours" label="Hours" type="number" step="0.5" min="-24" max="72" value={hours} onChange={(e) => setHours(e.target.value)} />
      </div>
      <fieldset className="row">
        <legend className="field-label">Groups (none ticked means all)</legend>
        {data.groups.map((g) => (
          <label key={g.group_id} className="check"><input type="checkbox" checked={groups.includes(g.group_id)} onChange={(e) => setGroups(e.target.checked ? [...groups, g.group_id] : groups.filter((x) => x !== g.group_id))} /> {g.code}</label>
        ))}
      </fieldset>
      <TextField id="shift-reason" label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: storm at the pass, holding at Camp 1" />
      {err && <p className="notice is-error" role="alert">{err}</p>}
      <div className="row">
        <Button type="submit" variant="primary" loading={busy} disabled={reason.trim().length < 3 || !Number(hours)}>Move stages</Button>
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

function Messages({ siteId }: { siteId: string }) {
  const msgs = usePoll<LinkMsg[]>(siteUrl(siteId, '/links/messages?limit=30'), 30000);
  const [text, setText] = useState('');
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  async function paste(e: React.FormEvent) {
    e.preventDefault();
    try {
      const r = await api<{ duplicate?: boolean; summary?: string }>(siteUrl(siteId, '/links/inbound'), { method: 'POST', json: { text: text.trim() } });
      setNote({ ok: true, text: r.duplicate ? 'Already received.' : `Added: ${r.summary}` });
      setText('');
      await msgs.reload();
    } catch (x) {
      const p = (x as ApiError).problem;
      setNote({ ok: false, text: String(p.detail ?? p.title) });
    }
  }
  return (
    <Card title="Messages from camps">
      <div className="stack">
        {msgs.data && msgs.data.length === 0 && <p className="muted">No radio or satellite messages yet. Camps on the network sync directly and don't need them.</p>}
        {msgs.data && msgs.data.length > 0 && (
          <ul className="list">
            {msgs.data.map((m) => (
              <li key={m.id}>
                <span><strong>{m.from}</strong> <span className="muted">by {m.channel === 'lora' ? 'radio' : m.channel}{m.direction === 'out' ? (m.sent_at ? ', sent' : ', waiting to send') : ''}</span><br />{m.summary}</span>
                <span className="muted nowrap">{when(m.created_at)}</span>
              </li>
            ))}
          </ul>
        )}
        <form className="stack" onSubmit={paste}>
          <TextField id="sat-text" label="Paste a satellite text from a camp" mono value={text} onChange={(e) => setText(e.target.value)} placeholder="TT1 S camp-1a2b3c 031400Z G2 P14 C14 A0 I0" hint="If the messenger delivers to a phone rather than to this system, paste the text here." />
          {note && <p className={`notice ${note.ok ? 'is-ok' : 'is-error'}`} role="status">{note.text}</p>}
          <div><Button type="submit" disabled={text.trim().length < 6}>Add message</Button></div>
        </form>
      </div>
    </Card>
  );
}
