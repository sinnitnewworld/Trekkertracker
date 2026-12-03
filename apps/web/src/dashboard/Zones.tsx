import { useState } from 'react';
import { Badge, Button, Card, EmptyState, ZoneStrip } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, minutesSince, usePoll } from '../shared/hooks';
import type { NoFly, ZoneRow } from '../shared/types';
import { NO_DRONE_REASON } from '../shared/types';

/** Zone strip: one cell per zone with its status, expected people and last drone count. */
export function ZonesCard({ siteId }: { siteId: string }) {
  const { data } = usePoll<ZoneRow[]>(siteUrl(siteId, '/zones'));
  const [selected, setSelected] = useState<string | undefined>();
  const z = data?.find((x) => x.zone_id === selected);
  return (
    <Card span="full" title="Zones" loading={!data}>
      {data?.length === 0 ? <EmptyState icon="map" title="No published map" /> : data && (
        <div className="stack">
          <ZoneStrip selectedId={selected} onSelect={setSelected}
            zones={data.map((x) => ({ id: x.zone_id, label: x.label, status: x.status, expected: x.expected, seen: x.last_count ?? undefined }))} />
          {z ? (
            <div className="stack">
              <p><strong>{z.label}</strong>: {z.expected} {z.expected === 1 ? 'person' : 'people'} expected now
                {z.groups.length > 0 && ` (${z.groups.map((g) => `${g.code}: ${g.people}`).join(', ')})`}.</p>
              <p className="muted">
                {z.status === 'aerial_unavailable' ? `No drone check: ${NO_DRONE_REASON[z.reason ?? ''] ?? z.reason}.`
                  : z.last_check_at ? `Last drone check ${hhmm(z.last_check_at)} (${minutesSince(z.last_check_at)} min ago): ${z.last_count} seen.`
                    : 'Not checked by drone yet.'}
                {z.reason === 'count_mismatch' && ' Fewer seen than expected: the pilot checks this zone again next.'}
              </p>
              {z.groups.some((g) => g.basis === 'plan') && <p className="muted text-small">Groups without recent GPS or scans are placed from the trek plan.</p>}
            </div>
          ) : <p className="muted text-small">Select a zone for details.</p>}
        </div>
      )}
    </Card>
  );
}

const REASONS = [['no_fly', 'Not allowed to fly'], ['weather', 'Weather'], ['night', 'Night']] as const;

/** Drone flying on or off for the whole site (no-fly flag, T-EDGE-7). GPS and scan checks always continue. */
export function NoFlyCard({ siteId }: { siteId: string }) {
  const { data, reload } = usePoll<{ active: NoFly | null }>(siteUrl(siteId, '/no-fly'), 30000);
  const [reason, setReason] = useState('weather');
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);
  const f = data?.active;
  async function post(path: string, json?: unknown) {
    setError(null);
    try { await api(siteUrl(siteId, path), { method: 'POST', json }); setNote(''); await reload(); }
    catch (e) { setError((e as ApiError).problem.title); }
  }
  return (
    <Card span="third" title="Drone flying" loading={!data}>
      {data && (
        <div className="stack">
          {f ? (
            <>
              <Badge tone="neutral" icon="drone">No flying: {NO_DRONE_REASON[f.reason]}</Badge>
              <p className="muted">Since {hhmm(f.since)}{f.until ? `, until ${hhmm(f.until)}` : ''}{f.note ? `. ${f.note}` : ''}. GPS and scan checks continue.</p>
              <Button onClick={() => post('/no-fly/end')}>Allow flying again</Button>
            </>
          ) : (
            <>
              <Badge tone="ok" icon="check">Flying allowed</Badge>
              <label className="field-label">Stop flying because
                <select aria-label="Stop flying because" className="select" value={reason} onChange={(e) => setReason(e.target.value)}>
                  {REASONS.map(([id, l]) => <option key={id} value={id}>{l}</option>)}
                </select>
              </label>
              <label className="field-label" htmlFor="nofly-note">Note (optional)</label>
              <input id="nofly-note" className="select" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
              <Button onClick={() => post('/no-fly', { reason, note: note || null })}>Set no-fly</Button>
            </>
          )}
          {error && <p className="notice is-error">{error}</p>}
        </div>
      )}
    </Card>
  );
}
