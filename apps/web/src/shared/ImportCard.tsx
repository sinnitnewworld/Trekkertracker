import { useState } from 'react';
import { Badge, Button, Card } from '@trekker-tracker/ui';
import { api } from './api';
import { errorText, useStepUp } from './StepUp';

interface Result { line: number; booking_ref: string; result: 'created' | 'updated' | 'failed'; errors: { field: string | null; message: string }[] }
interface Report { dry_run: boolean; created: number; updated: number; failed: number; rows: number; ignored_columns: string[]; results: Result[] }

const RESULT: Record<Result['result'], { label: string; tone: 'ok' | 'neutral' | 'alert' }> = {
  created: { label: 'New', tone: 'ok' }, updated: { label: 'Update', tone: 'neutral' }, failed: { label: 'Problem', tone: 'alert' },
};

/** Upload a bookings file: check it first (nothing changes), then import the rows that passed. */
export function ImportCard({ title, intro, url, ready = true, children, template = true }: {
  title: string; intro: string; url: (dryRun: boolean) => string; ready?: boolean; children?: React.ReactNode; template?: boolean;
}) {
  const [file, setFile] = useState<{ name: string; text: string } | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const { run, prompt } = useStepUp();

  async function send(dryRun: boolean) {
    if (!file) return;
    setBusy(true); setMsg(null);
    try {
      const r = await run(() => api<Report>(url(dryRun), { method: 'POST', body: file.text, headers: { 'Content-Type': 'text/csv' } }));
      setReport(r);
      if (!dryRun) {
        setMsg({ ok: true, text: `Imported: ${r.created} new, ${r.updated} updated${r.failed ? `, ${r.failed} with problems not imported` : ''}.` });
        setFile(null);
      }
    } catch (e) {
      const t = errorText(e);
      if (t) setMsg({ ok: false, text: t });
    } finally {
      setBusy(false);
    }
  }

  const good = report ? report.created + report.updated : 0;
  return (
    <Card title={title}>
      <div className="stack">
        <p className="muted text-small">{intro}</p>
        {children}
        <label className="field-label">File (CSV)
          <input type="file" accept=".csv,text/csv" aria-label="Bookings file" onChange={async (e) => {
            const f = e.target.files?.[0];
            setReport(null); setMsg(null);
            setFile(f ? { name: f.name, text: await f.text() } : null);
          }} />
        </label>
        <div className="row">
          <Button onClick={() => send(true)} loading={busy && !report} disabled={!file || !ready}>Check file</Button>
          {report?.dry_run && good > 0 && (
            <Button variant="primary" onClick={() => send(false)} loading={busy}>Import {good} {good === 1 ? 'booking' : 'bookings'}</Button>
          )}
          {template && <a className="tt-btn tt-btn--ghost text-body-strong" href="/app/v1/imports/bookings-template.csv">Download template</a>}
        </div>
        {prompt}
        {report && (
          <div className="stack">
            <p role="status">{report.dry_run ? 'Checked, nothing changed yet: ' : 'Result: '}
              <strong>{report.created}</strong> new, <strong>{report.updated}</strong> updated, <strong>{report.failed}</strong> with problems.</p>
            {report.ignored_columns.length > 0 && (
              <p className="muted text-small">Not read and not stored: {report.ignored_columns.join(', ')}.</p>
            )}
            <div className="table-wrap" tabIndex={0}><table className="table">
              <thead><tr><th className="num">Line</th><th>Booking</th><th>Result</th><th>Problem</th></tr></thead>
              <tbody>{report.results.map((r) => (
                <tr key={r.line}><td className="num">{r.line}</td><td>{r.booking_ref || '–'}</td>
                  <td><Badge tone={RESULT[r.result].tone}>{RESULT[r.result].label}</Badge></td>
                  <td>{r.errors.map((x) => x.message).join('; ')}</td></tr>
              ))}</tbody>
            </table></div>
          </div>
        )}
        {msg && <p className={`notice ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">{msg.text}</p>}
      </div>
    </Card>
  );
}
