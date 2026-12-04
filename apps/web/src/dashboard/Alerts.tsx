import { useEffect, useState } from 'react';
import { AlertCard, type AlertSummary, Button, Card, EmptyState, Icon } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { minutesSince, usePoll } from '../shared/hooks';
import type { AlertDto, IncidentDto } from '../shared/types';
import { RULE_LABEL } from '../shared/types';
import { Updated } from '../shared/Updated';

export function alertSummary(a: AlertDto): AlertSummary {
  const lm = a.location?.landmark;
  return {
    id: a.id,
    title: a.title || RULE_LABEL[a.rule] || a.rule,
    rule: RULE_LABEL[a.rule] ?? a.rule,
    zone: lm
      ? `${a.rule === 'A6' ? 'Last known: about' : 'About'} ${lm.distance_m} m ${lm.direction} of ${lm.label}`
      : 'No position yet',
    severity: a.severity,
    confidence: a.confidence,
    ageMin: minutesSince(a.first_seen),
    coords: a.location?.coords,
    status: a.status === 'acknowledged' ? 'acknowledged' : 'open',
  };
}

const REASONS = [
  { id: 'false_positive', label: 'Not a real problem (false alarm)' },
  { id: 'legitimate', label: 'Expected: the group is fine' },
  { id: 'duplicate', label: 'Same as another alert' },
  { id: 'other', label: 'Other reason' },
] as const;

function DismissForm({ onSubmit, onCancel }: { onSubmit: (reason: string, note: string) => Promise<void>; onCancel: () => void }) {
  const [reason, setReason] = useState<string>('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  return (
    <form className="stack" onSubmit={async (e) => { e.preventDefault(); setBusy(true); await onSubmit(reason, note); setBusy(false); }}>
      <fieldset className="stack">
        <legend className="field-label">Why are you dismissing this alert?</legend>
        {REASONS.map((r) => (
          <label key={r.id} className="check">
            <input type="radio" name="reason" value={r.id} checked={reason === r.id} onChange={() => setReason(r.id)} required />
            {r.label}
          </label>
        ))}
      </fieldset>
      <label className="field-label" htmlFor="dismiss-note">Note (optional)</label>
      <textarea id="dismiss-note" className="textarea" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="row">
        <Button type="submit" variant="primary" loading={busy} disabled={!reason}>Dismiss alert</Button>
        <Button variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

/** Runs an alert action; escalation opens the new incident. Shared by the Alerts page and the overview. */
export async function alertAction(siteId: string, a: AlertDto, path: string, go: (to: string) => void, json?: unknown) {
  const out = await api<unknown>(siteUrl(siteId, `/alerts/${a.id}/${path}`), { method: 'POST', json });
  if (path === 'escalate') go(`incidents/${(out as IncidentDto).id}`);
}

/** Rules whose alerts come from what the drone's model saw; operators can say whether it was right. */
const DRONE_RULES = new Set(['A1', 'A4', 'A8', 'A9', 'A10', 'A11']);
const fromDrone = (a: AlertDto) => DRONE_RULES.has(a.rule) || /from drone/i.test(a.title ?? '');

/** "Was the detection right?" Feeds the per-site accuracy table and the evaluation set (no personal data). */
function DetectionFeedback({ siteId, alertId }: { siteId: string; alertId: string }) {
  const [sent, setSent] = useState<string | null>(null);
  const [err, setErr] = useState(false);
  async function send(label: 'correct' | 'incorrect' | 'unsure') {
    setErr(false);
    try { await api(siteUrl(siteId, '/labels'), { method: 'POST', json: { alert_id: alertId, label } }); setSent(label); }
    catch { setErr(true); }
  }
  if (sent) return <p className="muted text-small" role="status">Thanks. Marked as {sent === 'correct' ? 'right' : sent === 'incorrect' ? 'wrong' : 'not sure'}.</p>;
  return (
    <div className="row feedback-row" role="group" aria-label="Was the drone detection right?">
      <span className="text-small muted">Was the drone right?</span>
      <Button size="sm" onClick={() => send('correct')}>Right</Button>
      <Button size="sm" onClick={() => send('incorrect')}>Wrong</Button>
      <Button size="sm" variant="ghost" onClick={() => send('unsure')}>Not sure</Button>
      {err && <span className="text-small is-error">Not saved. Try again.</span>}
    </div>
  );
}

/** E-ALT-1: from this many open alerts, a storm banner shows the count and what they are. */
const STORM = 5;
function stormSummary(alerts: AlertDto[]): string {
  const by = new Map<string, number>();
  alerts.forEach((a) => by.set(RULE_LABEL[a.rule] ?? a.title, (by.get(RULE_LABEL[a.rule] ?? a.title) ?? 0) + 1));
  const crit = alerts.filter((a) => a.severity === 'critical').length;
  return `${crit} critical. ${[...by.entries()].sort((x, y) => y[1] - x[1]).slice(0, 3).map(([k, n]) => `${n} × ${k.toLowerCase()}`).join(', ')}`;
}

export function AlertsPage({ siteId, onCount, go }: { siteId: string; onCount: (n: number) => void; go: (to: string) => void }) {
  const list = usePoll<AlertDto[]>(siteUrl(siteId, '/alerts'));
  const [dismissing, setDismissing] = useState<string | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const alerts = list.data ?? [];
  useEffect(() => onCount(alerts.length), [alerts.length, onCount]);

  async function act(a: AlertDto, path: string, json?: unknown, done?: string) {
    setMessage(null);
    try {
      await alertAction(siteId, a, path, go, json);
      if (path === 'escalate') return;
      if (done) setMessage({ ok: true, text: done });
      setDismissing(null);
      await list.reload();
    } catch (e) {
      setMessage({ ok: false, text: (e as ApiError).problem.title });
    }
  }

  async function decide(id: string, decision: 'approve' | 'refuse') {
    setMessage(null);
    try {
      await api(siteUrl(siteId, `/turn-backs/${id}/${decision}`), { method: 'POST' });
      setMessage({ ok: true, text: decision === 'approve' ? 'Turn back approved. Tell the guide by radio.' : 'Turn back refused. Tell the guide by radio to wait for an escort.' });
      await list.reload();
    } catch (e) {
      setMessage({ ok: false, text: (e as ApiError).problem.title });
    }
  }

  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Alerts</h1>
        <Updated at={list.updatedAt} error={list.error} />
      </div>
      {alerts.length >= STORM && (
        <div className="attention" role="status">
          <Icon name="alert" size={20} />
          <div>
            <p className="text-body-strong">{alerts.length} open alerts at once</p>
            <p className="text-small">{stormSummary(alerts)}. Most urgent first, then oldest. Nothing is dismissed by itself: call in the backup from the duty list if you need a second pair of hands.</p>
          </div>
        </div>
      )}
      {message && <p className={`notice ${message.ok ? 'is-ok' : 'is-error'}`} role="status">{message.text}</p>}
      {!list.data && <Card loading loadingHeight={160} />}
      {list.data && alerts.length === 0 && (
        <Card><EmptyState icon="check" title="No open alerts" text="Late groups, people off the trail and people in restricted areas show up here." /></Card>
      )}
      {alerts.map((a) => (
        <div key={a.id} className="stack">
          <AlertCard
            alert={alertSummary(a)}
            onAcknowledge={a.status === 'open' ? () => act(a, 'ack') : undefined}
            onDismiss={() => setDismissing(a.id)}
            onReinspect={() => act(a, 'reinspect', undefined, 'Asked for another drone look. The pilot sees it at the top of the patrol list.')}
            onEscalate={() => act(a, 'escalate')}
          />
          {fromDrone(a) && <DetectionFeedback siteId={siteId} alertId={a.id} />}
          {a.turn_back_id && (
            <Card title="Turn back without an escort">
              <div className="stack">
                <p>Approve only if the people turning back can safely reach the exit on their own.</p>
                <div className="row">
                  <Button variant="primary" onClick={() => decide(a.turn_back_id!, 'approve')}>Approve turn back</Button>
                  <Button onClick={() => decide(a.turn_back_id!, 'refuse')}>Refuse: they wait for an escort</Button>
                </div>
              </div>
            </Card>
          )}
          {dismissing === a.id && (
            <Card title="Dismiss alert">
              <DismissForm onCancel={() => setDismissing(null)}
                onSubmit={(reason, note) => act(a, 'dismiss', { reason, note: note || null }, 'Alert dismissed.')} />
            </Card>
          )}
        </div>
      ))}
    </div>
  );
}
