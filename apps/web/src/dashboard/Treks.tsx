import { useState } from 'react';
import { Badge, Button, Card, EmptyState, ReadinessChecklist } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import type { Overview, Readiness } from '../shared/types';
import { Updated } from '../shared/Updated';

interface Blocked { title: string; unresolved_trekkers?: { code: string; status: string }[]; open_incidents?: { code: string }[] }

export function TreksPage({ siteId }: { siteId: string }) {
  const ov = usePoll<Overview>(siteUrl(siteId, '/overview'));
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
      {!ov.data && <Card loading />}
      {ov.data?.treks.length === 0 && <Card><EmptyState icon="route" title="No treks today" text="Treks are scheduled by the site lead." /></Card>}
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
    </div>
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
  return (
    <div className="stack">
      <h3 className="text-heading">Ready to start?</h3>
      <ReadinessChecklist items={r.data.items.map((i) => ({ label: i.label, state: i.state, detail: i.detail ?? undefined }))} />
      <div className="row">
        <a className="tt-btn tt-btn--secondary text-body-strong" href={siteUrl(siteId, `/treks/${trekId}/paper-pack`)} target="_blank" rel="noreferrer">Print paper pack</a>
        {clockItem?.state !== 'ok' && <Button onClick={checkClock}>The station time matches my phone: confirm clock</Button>}
      </div>
      {clock && <p className="muted">{clock}</p>}
    </div>
  );
}
