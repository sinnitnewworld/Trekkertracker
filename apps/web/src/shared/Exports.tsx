import { useState } from 'react';
import { Badge, Button, Card, EmptyState, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from './api';
import { usePoll } from './hooks';

export interface ExportDto {
  id: string; status: 'requested' | 'approved' | 'refused' | 'executed'; incident: string | null;
  from_at: string | null; to_at: string | null; reason: string; recipient: string; requested_by: string | null;
  requested_at: string; decided_by: string | null; decision_note: string | null; executed_at: string | null;
  files: number; package_sha256: string | null;
}

const TONE = { requested: 'warning', approved: 'neutral', refused: 'neutral', executed: 'ok' } as const;
const LABEL = { requested: 'Waiting for approval', approved: 'Approved: waiting for compliance', refused: 'Refused', executed: 'Ready' };

/** Evidence export requests (T-ROLE-8): ask, approve or refuse, execute, download. Buttons follow the caller's role;
 *  the server checks every step again. */
export function ExportsCard({ siteId, incidents, can }: {
  siteId: string; incidents: { id: string; code: string }[];
  can: { request: boolean; approve: boolean; execute: boolean };
}) {
  const list = usePoll<ExportDto[]>(siteUrl(siteId, '/exports'), 30000);
  const [incident, setIncident] = useState('');
  const [reason, setReason] = useState('');
  const [recipient, setRecipient] = useState('');
  const [note, setNote] = useState('');
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function act(fn: () => Promise<unknown>, ok: string) {
    setMsg(null);
    try { await fn(); setMsg({ ok: true, text: ok }); void list.reload(); }
    catch (e) {
      const p = (e as ApiError).problem;
      setMsg({ ok: false, text: p.code === 'step_up_required' ? 'For your safety, log out and in again (fresh code) before export actions.' : `${p.title}${p.detail ? `: ${p.detail}` : ''}` });
    }
  }

  return (
    <Card title="Evidence exports">
      <div className="stack">
        <p className="muted">Photos from drone checks leave the system only through an export: someone asks, a site lead or authority approver approves, and our compliance officer prepares it with a checksum for every file. Every step is logged.</p>
        {can.request && (
          <form className="stack" onSubmit={(e) => { e.preventDefault(); void act(() => api(siteUrl(siteId, '/exports'), { method: 'POST', json: { incident_id: incident, reason, recipient } }), 'Request sent for approval.'); }}>
            <label className="field-label">Incident
              <select className="select" value={incident} onChange={(e) => setIncident(e.target.value)} required aria-label="Incident">
                <option value="">Choose an incident</option>
                {incidents.map((i) => <option key={i.id} value={i.id}>{i.code}</option>)}
              </select>
            </label>
            <TextField id="export-reason" label="Why it is needed" value={reason} onChange={(e) => setReason(e.target.value)} hint="At least 10 characters, e.g. the inquiry it is for" required />
            <TextField id="export-recipient" label="Who receives it" value={recipient} onChange={(e) => setRecipient(e.target.value)} hint="Office and case number" required />
            <div><Button type="submit" variant="primary" disabled={!incident}>Request export</Button></div>
          </form>
        )}
        {msg && <p className={`notice ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">{msg.text}</p>}
        {list.data && list.data.length === 0 && <EmptyState title="No export requests" />}
        <ul className="list">
          {list.data?.map((x) => (
            <li key={x.id}>
              <div className="stack" style={{ gap: 4 }}>
                <span className="row"><strong>{x.incident ?? 'Time range'}</strong><Badge tone={TONE[x.status]}>{LABEL[x.status]}</Badge></span>
                <span className="text-small muted">For {x.recipient} · asked by {x.requested_by ?? '–'} · {x.reason}</span>
                {x.decision_note && <span className="text-small">Note: {x.decision_note}</span>}
                {x.package_sha256 && <span className="text-small mono">{x.files} files · SHA-256 {x.package_sha256}</span>}
              </div>
              <div className="row">
                {can.approve && x.status === 'requested' && (
                  <>
                    <input className="select" placeholder="Note (needed to refuse)" aria-label="Decision note" value={note} onChange={(e) => setNote(e.target.value)} />
                    <Button onClick={() => act(() => api(siteUrl(siteId, `/exports/${x.id}/approve`), { method: 'POST', json: { note: note || null } }), 'Approved.')}>Approve</Button>
                    <Button variant="ghost" onClick={() => act(() => api(siteUrl(siteId, `/exports/${x.id}/refuse`), { method: 'POST', json: { note } }), 'Refused.')}>Refuse</Button>
                  </>
                )}
                {can.execute && x.status === 'approved' && <Button variant="primary" onClick={() => act(() => api(siteUrl(siteId, `/exports/${x.id}/execute`), { method: 'POST' }), 'Package ready.')}>Prepare package</Button>}
                {can.execute && x.status === 'executed' && <a className="tt-btn tt-btn--secondary" href={siteUrl(siteId, `/exports/${x.id}/package`)}>Download</a>}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}
