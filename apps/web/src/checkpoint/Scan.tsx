import { useState } from 'react';
import { Button, Card, EmptyState } from '@trekker-tracker/ui';
import { uuid } from '../shared/api';
import { hhmm } from '../shared/hooks';
import { CodeField } from './CodeField';
import type { DayPack } from './types';

type Kind = 'checkpoint' | 'camp_in' | 'camp_out';
const PERSON_CODE = /^T-\d+$/i;

/** Scans on the trail (checkpoints and camps) and check-out at an exit. Works offline: scans wait in the outbox. */
export function ScanForm({ pack, add, mode }: { pack: DayPack; add: (url: string, body: unknown, label: string) => void; mode: 'trail' | 'checkout' }) {
  const treks = pack.treks.filter((t) => t.status !== 'closed');
  const [trekId, setTrekId] = useState(treks[0]?.id ?? '');
  const trek = pack.treks.find((t) => t.id === trekId);
  const [kind, setKind] = useState<Kind>('checkpoint');
  const [place, setPlace] = useState('');
  const [code, setCode] = useState('');
  const [recent, setRecent] = useState<{ code: string; at: string }[]>([]);

  const places = !trek ? [] : mode === 'checkout'
    ? trek.points.filter((p) => p.kind === 'exit').map((p) => ({ id: p.id, label: p.label ?? 'Exit' }))
    : kind === 'checkpoint'
      ? trek.checkpoints.map((c) => ({ id: c.id, label: `${c.seq}. ${c.label}` }))
      : trek.points.filter((p) => p.kind === 'camp').map((p) => ({ id: p.id, label: p.label ?? 'Camp' }));

  const placeLabel = mode === 'checkout' ? 'Exit point' : kind === 'checkpoint' ? 'Checkpoint' : 'Camp';
  if (treks.length === 0) return <Card><EmptyState icon="route" title="No open treks today" /></Card>;

  function record(e?: React.FormEvent) {
    e?.preventDefault();
    if (!code || !place) return;
    const who = PERSON_CODE.test(code) ? { trekker_short_code: code.toUpperCase(), credential_kind: 'manual' } : { credential_token: code, credential_kind: 'qr' };
    const at = new Date().toISOString();
    const placeLabel = places.find((p) => p.id === place)?.label ?? '';
    if (mode === 'checkout') {
      add('/checkin/checkout/batch', { scans: [{ id: uuid(), ...who, point_id: place, scanned_at: at }] }, `Check-out at ${placeLabel}`);
    } else {
      add('/checkpoint/batch', { scans: [{ id: uuid(), ...who, kind, checkpoint_id: kind === 'checkpoint' ? place : null, point_id: kind === 'checkpoint' ? null : place, scanned_at: at }] },
        `${kind === 'checkpoint' ? 'Scan at' : kind === 'camp_in' ? 'Arrived at' : 'Left'} ${placeLabel}`);
    }
    setRecent([{ code: code.length > 12 ? `…${code.slice(-6)}` : code, at }, ...recent].slice(0, 20));
    setCode('');
  }

  return (
    <form className="stack-lg" onSubmit={record}>
      <Card title={mode === 'checkout' ? 'Check out' : 'Scan on the trail'}>
        <div className="stack">
          {treks.length > 1 && (
            <label className="field-label">Trek
              <select aria-label="Trek" className="select" value={trekId} onChange={(e) => { setTrekId(e.target.value); setPlace(''); }}>
                {treks.map((t) => <option key={t.id} value={t.id}>{t.route}, {t.start_time}</option>)}
              </select>
            </label>
          )}
          {mode === 'trail' && (
            <label className="field-label">What is this scan?
              <select aria-label="What is this scan?" className="select" value={kind} onChange={(e) => { setKind(e.target.value as Kind); setPlace(''); }}>
                <option value="checkpoint">Passing a checkpoint</option>
                <option value="camp_in">Arriving at camp (roll call)</option>
                <option value="camp_out">Leaving camp</option>
              </select>
            </label>
          )}
          <label className="field-label">{placeLabel}
            <select aria-label={placeLabel} className="select" value={place} onChange={(e) => setPlace(e.target.value)} required>
              <option value="">Choose</option>
              {places.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
            </select>
          </label>
          {places.length === 0 && <p className="notice">This trek's map has none set up. Ask the site lead.</p>}
          <CodeField id="scan-code" label="Wristband or person code" hint="Scan the wristband, or type a code like T-12" value={code} onChange={setCode} />
          <Button type="submit" variant="primary" block disabled={!code || !place}>{mode === 'checkout' ? 'Check out this person' : 'Record scan'}</Button>
          {mode === 'checkout' && <p className="muted text-small">Checking out ends the wristband and stops the group's location sharing once everyone is out.</p>}
        </div>
      </Card>
      {recent.length > 0 && (
        <Card title={`This session: ${recent.length}`}>
          <ul className="list">{recent.map((r, i) => <li key={i}><span className="text-data">{r.code}</span><span className="muted">{hhmm(r.at)}</span></li>)}</ul>
        </Card>
      )}
    </form>
  );
}
