import { useEffect, useMemo, useState } from 'react';
import { Badge, Button, Card, EmptyState, TextField } from '@trekker-tracker/ui';
import { ApiError, api, newWristbandCode, siteUrl, uuid } from '../shared/api';
import { CodeField, Counter } from './CodeField';
import type { DayPack } from './types';
import { t } from '../shared/i18n';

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
    ...Array.from({ length: trekkers }, (_, i) => ({ role: 'trekker' as Role, label: t('Trekker {n}', { n: i + 1 }) })),
    ...Array.from({ length: guides }, (_, i) => ({ role: 'guide' as Role, label: t('Guide {n}', { n: i + 1 }) })),
    ...Array.from({ length: porters }, (_, i) => ({ role: 'porter' as Role, label: t('Porter or cook {n}', { n: i + 1 }) })),
  ], [trekkers, guides, porters]);
  useEffect(() => setCodes((c) => people.map((_, i) => c[i] ?? '')), [people]);

  const allowed = isNew ? booked : reg?.participant_count ?? 0;
  const extra = Math.max(0, trekkers - allowed);
  const dupes = codes.filter((c, i) => c && codes.indexOf(c) !== i);
  const missing = codes.filter((c) => !c).length;
  const ready = trek && booking && entry && missing === 0 && dupes.length === 0 && (!minors || consent || !isNew) && (extra === 0 || sup.token);

  if (openTreks.length === 0) return <Card><EmptyState icon="route" title={t('No open treks today')} /></Card>;
  if (done) {
    return (
      <Card>
        <div className="stack">
          <p className="notice is-ok" role="status">{done}</p>
          <Button variant="primary" block onClick={() => { setDone(null); setBooking(''); setCodes([]); setTracker(''); setLabel(''); setSup({ username: '', pin: '', token: '', error: '' }); }}>{t('Check in another group')}</Button>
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
      setSup({ ...sup, pin: '', error: p.status === 0 ? t('Needs a connection to check the supervisor PIN.') : p.title });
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
    }, t('Check-in {ref}, {trekkers} trekkers + {staff} staff', { ref: reg?.booking_ref ?? (booking === WALK_IN ? t('walk-in') : t('provisional')), trekkers, staff: guides + porters }));
    setDone(t("Saved: {trekkers} trekkers and {staff} staff. The group code appears under Recent once it's sent.", { trekkers, staff: guides + porters }));
  }

  return (
    <form className="stack-lg" onSubmit={submit}>
      <Card title={t('Group')}>
        <div className="stack">
          {openTreks.length > 1 && (
            <label className="field-label">{t('Trek')}
              <select aria-label={t('Trek')} className="select" value={trekId} onChange={(e) => { setTrekId(e.target.value); setBooking(''); }}>
                {openTreks.map((t) => <option key={t.id} value={t.id}>{t.route}, {t.start_time}</option>)}
              </select>
            </label>
          )}
          <label className="field-label">{t('Booking')}
            <select aria-label={t('Booking')} className="select" value={booking} onChange={(e) => setBooking(e.target.value)} required>
              <option value="">{t('Choose the booking')}</option>
              {bookings.map((r) => (
                <option key={r.id} value={r.id}>{r.booking_ref ?? t('No reference')}{r.company ? `, ${r.company}` : ''}, {t('{n} people', { n: r.participant_count })}{r.provisional ? ` (${t('provisional')})` : ''}</option>
              ))}
              <option value={WALK_IN}>{t('Walk-in: no booking')}</option>
              <option value={PROVISIONAL}>{t('Booked, but not on this list yet')}</option>
            </select>
          </label>
          {booking === PROVISIONAL && <p className="notice">{t('The group can start. The booking is matched later and billed only once matched.')}</p>}
          {isNew && (
            <>
              <Counter id="booked" label={t('People paid for')} value={booked} min={1} onChange={(n) => { setBooked(n); setTrekkers(n); }} />
              <label className="check"><input type="checkbox" checked={minors} onChange={(e) => setMinors(e.target.checked)} /> {t('Under-18s in this group')}</label>
              {minors && <label className="check"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> {t("A parent or guardian's consent has been seen")}</label>}
            </>
          )}
          {!isNew && reg?.minors_present && <Badge tone="neutral">{t('Under-18s in this group (consent given at booking)')}</Badge>}
          <TextField id="label" label={t("Company's own group name (optional)")} value={label} maxLength={32} onChange={(e) => setLabel(e.target.value)} />
          <label className="field-label">{t('Entry point')}
            <select aria-label={t('Entry point')} className="select" value={entry} onChange={(e) => setEntry(e.target.value)} required>
              <option value="">{t('Choose the entry point')}</option>
              {entries.map((p) => <option key={p.id} value={p.id}>{p.label ?? t('Entry')}</option>)}
            </select>
          </label>
        </div>
      </Card>

      {booking && (
        <Card title={t('Who is here')}>
          <div className="stack">
            <Counter id="trekkers" label={t('Trekkers')} value={trekkers} min={1} onChange={setTrekkers} />
            <Counter id="guides" label={t('Guides')} value={guides} onChange={setGuides} />
            <Counter id="porters" label={t('Porters and cooks')} value={porters} onChange={setPorters} />
            <p className="muted text-small">{t("Staff are tracked like everyone else but aren't billed. No names or phone numbers are recorded.")}</p>
            {extra > 0 && (
              <div className="notice stack" role="alert">
                <p>{extra === 1 ? t('1 more trekker than booked. A supervisor must approve.') : t('{n} more trekkers than booked. A supervisor must approve.', { n: extra })}</p>
                {sup.token ? <Badge tone="ok" icon="check">{t('Supervisor approved')}</Badge> : (
                  <>
                    <TextField id="sup-user" label={t('Supervisor name')} value={sup.username} onChange={(e) => setSup({ ...sup, username: e.target.value })} />
                    <TextField id="sup-pin" label={t('Supervisor PIN')} type="password" inputMode="numeric" value={sup.pin} onChange={(e) => setSup({ ...sup, pin: e.target.value.replace(/\D/g, '') })} />
                    {sup.error && <p className="notice is-error">{sup.error}</p>}
                    <Button onClick={supervisor} disabled={!sup.username || !sup.pin}>{t('Approve')}</Button>
                  </>
                )}
              </div>
            )}
          </div>
        </Card>
      )}

      {booking && (
        <Card title={t('Wristbands')} actions={<Button size="sm" onClick={() => setCodes(codes.map((c) => c || newWristbandCode()))}>{t('Fill empty with new codes')}</Button>}>
          <div className="stack">
            <p className="muted text-small">{t('Scan each wristband. For blank wristbands, use new codes and write or print them on the band.')}</p>
            {people.map((p, i) => (
              <CodeField key={i} id={`code-${i}`} label={p.label} value={codes[i] ?? ''}
                onChange={(v) => setCodes(codes.map((c, j) => (j === i ? v : c)))} />
            ))}
            {dupes.length > 0 && <p className="notice is-error">{t('The same wristband is used twice.')}</p>}
          </div>
        </Card>
      )}

      {booking && (
        <Card title={t('GPS tracker (if the group carries one)')}>
          <CodeField id="tracker-device" label={t('Tracker device id')} hint={t('Scan the code on the tracker, or type its id. Leave empty if none.')} value={tracker} onChange={setTracker} />
        </Card>
      )}

      {booking && (
        <Button type="submit" variant="primary" block disabled={!ready}>
          {t('Check in {n} people', { n: trekkers + guides + porters })}
        </Button>
      )}
    </form>
  );
}
