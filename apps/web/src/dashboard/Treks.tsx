import { useState } from 'react';
import { Badge, Button, Card, EmptyState } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import type { Overview } from '../shared/types';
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
