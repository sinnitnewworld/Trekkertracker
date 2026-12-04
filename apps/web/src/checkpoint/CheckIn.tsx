import { useEffect, useMemo, useState } from 'react';
import { Badge, Button, Card, EmptyState, TextField } from '@trekker-tracker/ui';
import { ApiError, api, newWristbandCode, siteUrl, uuid } from '../shared/api';
import { CodeField, Counter } from './CodeField';
import type { DayPack } from './types';

type Role = 'trekker' | 'guide' | 'porter';
const WALK_IN = 'walk-in';
const PROVISIONAL = 'provisional';

export function CheckInForm({ siteId, pack, add }: { siteId: string; pack: DayPack; add: (url: string, body: unknown, label: string) => void }) {
  const openTreks = pack.treks.filter((t) => t.status !== 'closed');
  const [trekId, setTrekId] = useState(openTreks[0]?.id ?? '');
  const trek = pack.treks.find((t) => t.id === trekId);
  const checkedRegs = new Set(pack.groups.map((g) => g.registration_id));
  const bookings = trek?.registrations.filter((r) => !checkedRegs.has(r.id) && r.status !== 'cancelled') ?? [];
  const [booking, setBooking] = useState('');
  const reg = bookings.find((r) => r.id === booking);
  const isNew = booking === WALK_IN || booking === PROVISIONAL;

  const [booked, setBooked] = useState(1);
  const [minors, setMinors] = useState(false);
  const [consent, setConsent] = useState(false);
  const [trekkers, setTrekkers] = useState(1);
  const [guides, setGuides] = useState(1);
  const [porters, setPorters] = useState(0);
  const [label, setLabel] = useState('');
  const entries = trek?.points.filter((p) => p.kind === 'entry') ?? [];
  const [entry, setEntry] = useState('');
  const [codes, setCodes] = useState<string[]>([]);
  const [tracker, setTracker] = useState('');
  const [sup, setSup] = useState({ username: '', pin: '', token: '', error: '' });
  const [done, setDone] = useState<string | null>(null);

  useEffect(() => { if (reg) { setTrekkers(reg.participant_count); setMinors(reg.minors_present); } }, [reg]);
  useEffect(() => { if (entries.length === 1) setEntry(entries[0].id); }, [entries.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const people: { role: Role; label: string }[] = useMemo(() => [
    ...Array.from({ length: trekkers }, (_, i) => ({ role: 'trekker' as Role, label: `Trekker ${i + 1}` })),
    ...Array.from({ length: guides }, (_, i) => ({ role: 'guide' as Role, label: `Guide ${i + 1}` })),
    ...Array.from({ length: porters }, (_, i) => ({ role: 'porter' as Role, label: `Porter or cook ${i + 1}` })),
  ], [trekkers, guides, porters]);
  useEffect(() => setCodes((c) => people.map((_, i) => c[i] ?? '')), [people]);

  const allowed = isNew ? booked : reg?.participant_count ?? 0;
  const extra = Math.max(0, trekkers - allowed);
  const dupes = codes.filter((c, i) => c && codes.indexOf(c) !== i);
  const missing = codes.filter((c) => !c).length;
  const ready = trek && booking && entry && missing === 0 && dupes.length === 0 && (!minors || consent || !isNew) && (extra === 0 || sup.token);

  if (openTreks.length === 0) return <Card><EmptyState icon="route" title="No open treks today" /></Card>;
  if (done) {
    return (
      <Card>
        <div className="stack">
          <p className="notice is-ok" role="status">{done}</p>
          <Button variant="primary" block onClick={() => { setDone(null); setBooking(''); setCodes([]); setTracker(''); setLabel(''); setSup({ username: '', pin: '', token: '', error: '' }); }}>Check in another group</Button>
        </div>
      </Card>
    );
  }

  async function supervisor() {
    try {
      const r = await api<{ override_token: string }>(siteUrl(siteId, '/session/supervisor-check'), { method: 'POST', json: { username: sup.username, pin: sup.pin } });
      setSup({ ...sup, pin: '', token: r.override_token, error: '' });
    } catch (e) {
      const p = (e as ApiError).problem;
      setSup({ ...sup, pin: '', error: p.status === 0 ? 'Needs a connection to check the supervisor PIN.' : p.title });
    }
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!ready || !trek) return;
    const regId = isNew ? uuid() : booking;
    const newReg = { id: regId, trek_id: trek.id, participant_count: booked, minors_present: minors, guardian_consent_confirmed: minors && consent };
    const groupId = uuid();
    const now = new Date().toISOString();
    const ids = people.map(() => uuid());
    add('/checkin/batch', {
      onsite_registrations: booking === WALK_IN ? [newReg] : [],
      provisional_registrations: booking === PROVISIONAL ? [newReg] : [],
      groups: [{ id: groupId, registration_id: regId, size: trekkers, partner_label: label || null }],
      trekkers: people.map((p, i) => ({ id: ids[i], group_id: groupId, role: p.role })),
      credentials: codes.map((c, i) => ({ id: uuid(), trekker_id: ids[i], kind: 'qr', token: c })),
      scans: ids.map((id) => ({ id: uuid(), trekker_id: id, point_id: entry, credential_kind: 'qr', scanned_at: now })),
      device_bindings: tracker.trim() ? [{ id: uuid(), external_id: tracker.trim(), group_id: groupId }] : [],
      override_token: sup.token || null,
    }, `Check-in ${reg?.booking_ref ?? (booking === WALK_IN ? 'walk-in' : 'provisional')}, ${trekkers} trekkers + ${guides + porters} staff`);
    setDone(`Saved: ${trekkers} trekkers and ${guides + porters} staff. The group code appears under Recent once it's sent.`);
  }

  return (
    <form className="stack-lg" onSubmit={submit}>
      <Card title="Group">
        <div className="stack">
          {openTreks.length > 1 && (
            <label className="field-label">Trek
              <select aria-label="Trek" className="select" value={trekId} onChange={(e) => { setTrekId(e.target.value); setBooking(''); }}>
                {openTreks.map((t) => <option key={t.id} value={t.id}>{t.route}, {t.start_time}</option>)}
              </select>
            </label>
          )}
          <label className="field-label">Booking
            <select aria-label="Booking" className="select" value={booking} onChange={(e) => setBooking(e.target.value)} required>
              <option value="">Choose the booking</option>
              {bookings.map((r) => (
                <option key={r.id} value={r.id}>{r.booking_ref ?? 'No reference'}{r.company ? `, ${r.company}` : ''}, {r.participant_count} people{r.provisional ? ' (provisional)' : ''}</option>
              ))}
              <option value={WALK_IN}>Walk-in: no booking</option>
              <option value={PROVISIONAL}>Booked, but not on this list yet</option>
            </select>
          </label>
          {booking === PROVISIONAL && <p className="notice">The group can start. The booking is matched later and billed only once matched.</p>}
          {isNew && (
            <>
              <Counter id="booked" label="People paid for" value={booked} min={1} onChange={(n) => { setBooked(n); setTrekkers(n); }} />
              <label className="check"><input type="checkbox" checked={minors} onChange={(e) => setMinors(e.target.checked)} /> Under-18s in this group</label>
              {minors && <label className="check"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> A parent or guardian's consent has been seen</label>}
            </>
          )}
          {!isNew && reg?.minors_present && <Badge tone="neutral">Under-18s in this group (consent given at booking)</Badge>}
          <TextField id="label" label="Company's own group name (optional)" value={label} maxLength={32} onChange={(e) => setLabel(e.target.value)} />
          <label className="field-label">Entry point
            <select aria-label="Entry point" className="select" value={entry} onChange={(e) => setEntry(e.target.value)} required>
              <option value="">Choose the entry point</option>
              {entries.map((p) => <option key={p.id} value={p.id}>{p.label ?? 'Entry'}</option>)}
            </select>
          </label>
        </div>
      </Card>

      {booking && (
        <Card title="Who is here">
          <div className="stack">
            <Counter id="trekkers" label="Trekkers" value={trekkers} min={1} onChange={setTrekkers} />
            <Counter id="guides" label="Guides" value={guides} onChange={setGuides} />
            <Counter id="porters" label="Porters and cooks" value={porters} onChange={setPorters} />
            <p className="muted text-small">Staff are tracked like everyone else but aren't billed. No names or phone numbers are recorded.</p>
            {extra > 0 && (
              <div className="notice stack" role="alert">
                <p>{extra} more {extra === 1 ? 'trekker' : 'trekkers'} than booked. A supervisor must approve.</p>
                {sup.token ? <Badge tone="ok" icon="check">Supervisor approved</Badge> : (
                  <>
                    <TextField id="sup-user" label="Supervisor name" value={sup.username} onChange={(e) => setSup({ ...sup, username: e.target.value })} />
                    <TextField id="sup-pin" label="Supervisor PIN" type="password" inputMode="numeric" value={sup.pin} onChange={(e) => setSup({ ...sup, pin: e.target.value.replace(/\D/g, '') })} />
                    {sup.error && <p className="notice is-error">{sup.error}</p>}
                    <Button onClick={supervisor} disabled={!sup.username || !sup.pin}>Approve</Button>
                  </>
                )}
              </div>
            )}
          </div>
        </Card>
      )}

      {booking && (
        <Card title="Wristbands" actions={<Button size="sm" onClick={() => setCodes(codes.map((c) => c || newWristbandCode()))}>Fill empty with new codes</Button>}>
          <div className="stack">
            <p className="muted text-small">Scan each wristband. For blank wristbands, use new codes and write or print them on the band.</p>
            {people.map((p, i) => (
              <CodeField key={i} id={`code-${i}`} label={p.label} value={codes[i] ?? ''}
                onChange={(v) => setCodes(codes.map((c, j) => (j === i ? v : c)))} />
            ))}
            {dupes.length > 0 && <p className="notice is-error">The same wristband is used twice.</p>}
          </div>
        </Card>
      )}

      {booking && (
        <Card title="GPS tracker (if the group carries one)">
          <CodeField id="tracker-device" label="Tracker device id" hint="Scan the code on the tracker, or type its id. Leave empty if none." value={tracker} onChange={setTracker} />
        </Card>
      )}

      {booking && (
        <Button type="submit" variant="primary" block disabled={!ready}>
          Check in {trekkers + guides + porters} people
        </Button>
      )}
    </form>
  );
}
