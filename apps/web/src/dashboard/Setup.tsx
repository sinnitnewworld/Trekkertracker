import { useEffect, useState } from 'react';
import { Badge, Button, Card, DashboardGrid, EmptyState, TextField } from '@trekker-tracker/ui';
import { api, siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import { ImportCard } from '../shared/ImportCard';
import { errorText, useStepUp } from '../shared/StepUp';
import { RULE_LABEL, type ZoneRow } from '../shared/types';
import { when } from '../shared/when';

interface Company { id: string; name: string }
export interface Glass { id: string; user: string | null; reason: string; hours: number; status: 'pending' | 'active' | 'refused' | 'ended'; asked_at: string | null; starts_at: string | null; ends_at: string | null; decided_by: string | null }
interface Mapping { operator_account_id: string; columns: Record<string, string>; date_format: string; defaults: Record<string, string> }
interface Labels { total: number; by_model_and_class: { model: string; class: string; correct: number; incorrect: number; unsure: number; precision: number | null }[] }
type Msg = { ok: boolean; text: string } | null;

const Note = ({ m }: { m: Msg }) => (m ? <p className={`notice ${m.ok ? 'is-ok' : 'is-error'}`} role="status">{m.text}</p> : null);
const nice = (s: string) => s.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

/** Site lead's setup: support access, duty roster, checkpoint phones, outside agencies, booking imports, permit portal, wildlife, zone pictures, detection feedback. */
export function SetupPage({ siteId }: { siteId: string }) {
  const companies = usePoll<Company[]>(siteUrl(siteId, '/companies'), 600000);
  const [company, setCompany] = useState('');
  return (
    <div className="stack-lg">
      <h1 className="text-title">Site setup</h1>
      <DashboardGrid>
        <div className="tt-span-full"><SupportAccessCard siteId={siteId} /></div>
        <div className="tt-span-half">
          <ImportCard title="Import bookings (CSV)" ready={!!company}
            intro="For a company that doesn't use the booking API yet: upload their bookings in our template, on their behalf. Check the file first; nothing changes until you import."
            url={(dry) => siteUrl(siteId, `/imports/bookings?operator_account_id=${company}&dry_run=${dry}`)}>
            <label className="field-label">Company
              <select className="select" aria-label="Company" value={company} onChange={(e) => setCompany(e.target.value)}>
                <option value="">Choose the company</option>
                {companies.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </label>
          </ImportCard>
        </div>
        <div className="tt-span-half"><PermitCard siteId={siteId} companies={companies.data ?? []} /></div>
        <div className="tt-span-half"><WildlifeCard siteId={siteId} /></div>
        <div className="tt-span-half"><FeedbackCard siteId={siteId} /></div>
        <div className="tt-span-full"><ZonePicturesCard siteId={siteId} /></div>
        <div className="tt-span-half"><RosterCard siteId={siteId} /></div>
        <div className="tt-span-half"><DevicesCard siteId={siteId} /></div>
        <div className="tt-span-full"><AgenciesCard siteId={siteId} /></div>
      </DashboardGrid>
    </div>
  );
}

/** Break-glass (T-ROLE-10): what support asked for, approve or refuse, and end access early. */
export function SupportAccessCard({ siteId, canDecide = true }: { siteId: string; canDecide?: boolean }) {
  const list = usePoll<Glass[]>(siteUrl(siteId, '/break-glass'), 30000);
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function act(g: Glass, what: 'approve' | 'refuse' | 'end') {
    setMsg(null);
    try {
      await run(() => api(siteUrl(siteId, `/break-glass/${g.id}/${what}`), { method: 'POST' }));
      setMsg({ ok: true, text: what === 'approve' ? `Approved: ${g.user} has read-only access for ${g.hours} h.` : what === 'refuse' ? 'Refused.' : 'Access ended.' });
      await list.reload();
      window.dispatchEvent(new Event('tt:break-glass'));  // the banner refreshes now, not on its next poll
    } catch (e) { const t = errorText(e); if (t) setMsg({ ok: false, text: t }); }
  }
  const rows = list.data ?? [];
  return (
    <Card title="Support access (break-glass)">
      <div className="stack">
        <p className="muted text-small">Our support engineers can't see trekker data, alerts or video. If they need to, they ask here, for at most 4 hours. Access is read-only, shown to everyone at the site while it lasts, and every page they open is in the audit log.</p>
        {list.data && rows.length === 0 && <p className="muted">No requests.</p>}
        {rows.length > 0 && (
          <ul className="list">
            {rows.slice(0, 8).map((g) => (
              <li key={g.id}>
                <span className="stack" style={{ gap: 2 }}>
                  <span className="row"><strong>{g.user}</strong>
                    <Badge tone={g.status === 'active' ? 'warning' : g.status === 'pending' ? 'brand' : 'neutral'}>
                      {g.status === 'active' ? `Active until ${when(g.ends_at!)}` : g.status === 'pending' ? `Asks for ${g.hours} h` : nice(g.status)}
                    </Badge></span>
                  <span className="muted text-small">{g.reason}{g.decided_by ? ` · decided by ${g.decided_by}` : ''}</span>
                </span>
                {canDecide && g.status === 'pending' && (
                  <span className="row"><Button size="sm" variant="primary" onClick={() => act(g, 'approve')}>Approve</Button><Button size="sm" onClick={() => act(g, 'refuse')}>Refuse</Button></span>
                )}
                {canDecide && g.status === 'active' && <Button size="sm" onClick={() => act(g, 'end')}>End now</Button>}
              </li>
            ))}
          </ul>
        )}
        {prompt}
        <Note m={msg} />
      </div>
    </Card>
  );
}

const DATE_FORMATS = [['%d/%m/%Y', '31/12/2026'], ['%d-%m-%Y', '31-12-2026'], ['%Y-%m-%d', '2026-12-31'], ['%m/%d/%Y', '12/31/2026']] as const;

function PermitCard({ siteId, companies }: { siteId: string; companies: Company[] }) {
  const saved = usePoll<{ mapping: Mapping | null }>(siteUrl(siteId, '/imports/permit-mapping'), 600000);
  const [m, setM] = useState<Mapping | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const [editing, setEditing] = useState(false);
  const { run, prompt } = useStepUp();
  useEffect(() => { if (saved.data && !m) setM(saved.data.mapping ?? { operator_account_id: '', columns: {}, date_format: '%d/%m/%Y', defaults: { start_time: '07:00' } }); }, [saved.data, m]);
  if (!m) return <Card title="Permit portal export" loading />;
  const col = (k: string) => m.columns[k] ?? '';
  const setCol = (k: string, v: string) => setM({ ...m, columns: { ...m.columns, [k]: v } });
  const has = !!saved.data?.mapping;
  async function save(e: React.FormEvent) {
    e.preventDefault(); setMsg(null);
    try {
      const columns = Object.fromEntries(Object.entries(m!.columns).filter(([, v]) => v.trim()));
      await run(() => api(siteUrl(siteId, '/imports/permit-mapping'), { method: 'PUT', json: { ...m, columns } }));
      setMsg({ ok: true, text: 'Saved. Upload the portal export below.' }); setEditing(false); await saved.reload();
    } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  return (
    <ImportCard title="Permit portal export" template={false} ready={has}
      url={(dry) => siteUrl(siteId, `/imports/permits?dry_run=${dry}`)}
      intro="If visitors get permits on a government portal, upload the portal's export as it is. Say once which of its columns hold what; every other column (names, phone numbers, ID numbers) is dropped unread.">
      {(!has || editing) ? (
        <form className="stack panel" onSubmit={save} aria-label="Portal columns">
          <label className="field-label">Bookings belong to
            <select className="select" aria-label="Bookings belong to" value={m.operator_account_id} onChange={(e) => setM({ ...m, operator_account_id: e.target.value })} required>
              <option value="">Choose an account</option>
              {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>
          <TextField id="pm-ref" label="Column with the permit number" value={col('booking_ref')} onChange={(e) => setCol('booking_ref', e.target.value)} placeholder="Permit No" required />
          <TextField id="pm-date" label="Column with the date of the visit" value={col('trek_date')} onChange={(e) => setCol('trek_date', e.target.value)} placeholder="Date of Visit" required />
          <label className="field-label">Dates look like
            <select className="select" aria-label="Dates look like" value={m.date_format} onChange={(e) => setM({ ...m, date_format: e.target.value })}>
              {DATE_FORMATS.map(([f, ex]) => <option key={f} value={f}>{ex}</option>)}
            </select>
          </label>
          <TextField id="pm-people" label="Column with the number of people" value={col('participant_count')} onChange={(e) => setCol('participant_count', e.target.value)} placeholder="No. of Persons" required />
          <TextField id="pm-route" label="Column with the trek name" value={col('route')} onChange={(e) => setCol('route', e.target.value)} placeholder="Trek" required />
          <TextField id="pm-time" label="Start time (if the portal has none)" value={m.defaults.start_time ?? ''} onChange={(e) => setM({ ...m, defaults: { ...m.defaults, start_time: e.target.value } })} placeholder="07:00" />
          <div className="row"><Button type="submit" variant="primary">Save columns</Button>{has && <Button variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>}</div>
        </form>
      ) : (
        <p className="row"><span className="muted text-small">Reads: {Object.entries(m.columns).map(([k, v]) => `${v} → ${nice(k)}`).join(' · ')}</span><Button size="sm" variant="ghost" onClick={() => setEditing(true)}>Change</Button></p>
      )}
      {prompt}
      <Note m={msg} />
    </ImportCard>
  );
}

function WildlifeCard({ siteId }: { siteId: string }) {
  const w = usePoll<{ animals: string[]; is_default: boolean }>(siteUrl(siteId, '/wildlife'), 600000);
  const [list, setList] = useState<string[] | null>(null);
  const [add, setAdd] = useState('');
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  const cur = list ?? w.data?.animals ?? [];
  async function save() {
    setMsg(null);
    try { await run(() => api(siteUrl(siteId, '/wildlife'), { method: 'PUT', json: { animals: cur } })); setMsg({ ok: true, text: 'Saved.' }); setList(null); await w.reload(); }
    catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  return (
    <Card title="Dangerous wildlife" loading={!w.data}>
      <div className="stack">
        <p className="muted text-small">The drone alerts only for these animals, and only within 300 m of the trail. Every other animal is ignored.{w.data?.is_default ? ' This is the starting list: change it to the animals of your area.' : ''}</p>
        <ul className="chips" aria-label="Animals that raise an alert">
          {cur.map((a) => (
            <li key={a} className="chip">{nice(a)}<button type="button" aria-label={`Remove ${nice(a)}`} onClick={() => setList(cur.filter((x) => x !== a))}>×</button></li>
          ))}
        </ul>
        <form className="code-row" onSubmit={(e) => { e.preventDefault(); const v = add.trim().toLowerCase().replace(/\s+/g, '_'); if (v && !cur.includes(v)) setList([...cur, v]); setAdd(''); }}>
          <TextField id="wild-add" label="Add an animal" value={add} onChange={(e) => setAdd(e.target.value)} placeholder="e.g. sloth bear" />
          <Button type="submit">Add</Button>
        </form>
        <div><Button variant="primary" disabled={list === null || cur.length === 0} onClick={save}>Save list</Button></div>
        <p className="muted text-small">Detecting animals needs an animal detection model on the field station; none is installed yet.</p>
        {prompt}
        <Note m={msg} />
      </div>
    </Card>
  );
}

function FeedbackCard({ siteId }: { siteId: string }) {
  const l = usePoll<Labels>(siteUrl(siteId, '/labels'), 120000);
  return (
    <Card title="Detection feedback" loading={!l.data}
      actions={<a className="tt-btn tt-btn--ghost text-body-strong" href={siteUrl(siteId, '/labels?format=csv')}>Download CSV</a>}>
      {l.data && (
        <div className="stack">
          <p className="muted text-small">When operators mark drone detections right or wrong, it shows how well each model does here. The CSV is the evaluation set for checking a new model before it is used (no personal data in it).</p>
          {l.data.total === 0 ? <EmptyState title="No feedback yet" text="Use Right or Wrong on drone alerts." /> : (
            <div className="table-wrap" tabIndex={0}><table className="table">
              <thead><tr><th className="hide-phone">Model</th><th>Detected</th><th className="num">Right</th><th className="num">Wrong</th><th className="num">Right&nbsp;share</th></tr></thead>
              <tbody>{l.data.by_model_and_class.map((r) => (
                <tr key={`${r.model}-${r.class}`}><td className="hide-phone">{r.model === 'unknown' ? 'Not recorded' : r.model}</td><td>{RULE_LABEL[r.class] ?? nice(r.class)}</td><td className="num">{r.correct}</td><td className="num">{r.incorrect}</td>
                  <td className="num">{r.precision == null ? '–' : `${Math.round(r.precision * 100)} %`}</td></tr>
              ))}</tbody>
            </table></div>
          )}
        </div>
      )}
    </Card>
  );
}

function ZonePicturesCard({ siteId }: { siteId: string }) {
  const zones = usePoll<ZoneRow[]>(siteUrl(siteId, '/zones'), 600000);
  const counts = usePoll<Record<string, number>>(siteUrl(siteId, '/zones/references/count'), 600000);
  const [zone, setZone] = useState('');
  const refs = usePoll<{ id: string; evidence_id: string; note: string | null; added_at: string }[]>(zone ? siteUrl(siteId, `/zones/${zone}/references`) : null, 600000);
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState('');
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function upload(e: React.FormEvent) {
    e.preventDefault(); if (!file) return; setMsg(null);
    try {
      const body = await file.arrayBuffer();
      await run(() => api(siteUrl(siteId, `/zones/${zone}/references?note=${encodeURIComponent(note)}`), { method: 'POST', body, headers: { 'Content-Type': file.type || 'application/octet-stream' } }));
      setMsg({ ok: true, text: 'Picture saved.' }); setFile(null); setNote(''); await Promise.all([refs.reload(), counts.reload()]);
    } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  async function retire(id: string) {
    try { await run(() => api(siteUrl(siteId, `/zones/${zone}/references/${id}`), { method: 'DELETE' })); await Promise.all([refs.reload(), counts.reload()]); }
    catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  return (
    <Card title="Zone reference pictures">
      <div className="stack">
        <p className="muted text-small">A picture of each zone on a normal day, from the drone's usual spot. When the trail may be blocked (landslide, fallen tree), compare it with the live view. They are kept until you retire them.</p>
        <label className="field-label">Zone
          <select className="select" aria-label="Zone" value={zone} onChange={(e) => setZone(e.target.value)}>
            <option value="">Choose a zone</option>
            {zones.data?.map((z) => <option key={z.zone_id} value={z.zone_id}>{z.label} ({counts.data?.[z.zone_id] ?? 0})</option>)}
          </select>
        </label>
        {zone && (
          <>
            {refs.data && refs.data.length > 0 && (
              <div className="thumbs">
                {refs.data.map((r) => (
                  <figure key={r.id} className="thumb">
                    <img src={siteUrl(siteId, `/evidence/${r.evidence_id}`)} alt={r.note ?? 'Zone reference picture'} loading="lazy" />
                    <figcaption className="row-between"><span className="text-small">{r.note ?? when(r.added_at)}</span><Button size="sm" variant="ghost" onClick={() => retire(r.id)}>Retire</Button></figcaption>
                  </figure>
                ))}
              </div>
            )}
            <form className="stack" onSubmit={upload}>
              <label className="field-label">Picture (JPEG or PNG)
                <input type="file" accept="image/jpeg,image/png" aria-label="Picture" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </label>
              <TextField id="ref-note" label="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. dry season, path clear" />
              <div><Button type="submit" disabled={!file}>Add picture</Button></div>
            </form>
          </>
        )}
        {prompt}
        <Note m={msg} />
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ people on duty, phones, outside agencies

interface Duty { id: string; user_id: string; name: string; duty: string; phone: string | null; since: string }
const DUTY: Record<string, string> = { ground_team: 'Ground team', backup: 'Backup (paged for missed alerts)', pilot: 'Pilot', control_room: 'Control room' };

/** Who is on duty now (D32: the backup is paged when an alert isn't acknowledged in time). */
function RosterCard({ siteId }: { siteId: string }) {
  const roster = usePoll<{ on_duty: Duty[]; staff: { id: string; name: string }[] }>(siteUrl(siteId, '/roster'), 60000);
  const [user, setUser] = useState('');
  const [duty, setDuty] = useState('ground_team');
  const [phone, setPhone] = useState('');
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function act(fn: () => Promise<unknown>, ok: string | null) {
    setMsg(null);
    try { await run(fn); if (ok) setMsg({ ok: true, text: ok }); await roster.reload(); } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  return (
    <Card title="On duty now" loading={!roster.data}>
      <div className="stack">
        {roster.data?.on_duty.length === 0 && <p className="muted">No one is on the duty list. Unacknowledged alerts can't page a backup until someone is.</p>}
        <ul className="list">
          {roster.data?.on_duty.map((d) => (
            <li key={d.id} className="row-between">
              <span><strong>{d.name}</strong> <span className="muted text-small">{DUTY[d.duty] ?? nice(d.duty)}{d.phone ? ` · ${d.phone}` : ''} · since {when(d.since)}</span></span>
              <Button size="sm" variant="ghost" onClick={() => act(() => api(siteUrl(siteId, `/roster/${d.id}/end`), { method: 'POST' }), null)}>Off duty</Button>
            </li>
          ))}
        </ul>
        <form className="stack panel" aria-label="Put someone on duty" onSubmit={(e) => { e.preventDefault(); void act(() => api(siteUrl(siteId, '/roster'), { method: 'POST', json: { user_id: user, duty, phone: phone || null } }), 'On duty.'); }}>
          <div className="grid-2">
            <label className="field-label">Person
              <select className="select" aria-label="Person" value={user} onChange={(e) => setUser(e.target.value)} required>
                <option value="">Choose</option>
                {roster.data?.staff.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
            <label className="field-label">Duty
              <select className="select" aria-label="Duty" value={duty} onChange={(e) => setDuty(e.target.value)}>
                {Object.entries(DUTY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
          </div>
          <TextField id="duty-phone" label="Phone for SMS (optional)" type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 98450 00000" />
          <div><Button type="submit" disabled={!user}>Put on duty</Button></div>
        </form>
        {prompt}
        <Note m={msg} />
      </div>
    </Card>
  );
}

interface Device { id: string; kind: string; label: string; created_at: string; last_seen_at: string | null; revoked_at: string | null }

/** Checkpoint phones (T-EDGE-6). A lost phone is revoked here and can't log anyone in (E-ID-5). */
function DevicesCard({ siteId }: { siteId: string }) {
  const list = usePoll<Device[]>(siteUrl(siteId, '/devices'), 60000);
  const [label, setLabel] = useState('');
  const [kind, setKind] = useState<'checkpoint' | 'gateway'>('checkpoint');
  const [token, setToken] = useState<{ label: string; token: string; kind: string; qr_image?: string; setup_link?: string } | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function act<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setMsg(null);
    try { const r = await run(fn); await list.reload(); return r; } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); return undefined; }
  }
  return (
    <Card title="Checkpoint phones and tracker gateways" loading={!list.data}>
      <div className="stack">
        {token && (
          <div className="stack panel once" role="region" aria-label="Phone setup code">
            <p className="text-body-strong">Setup code for {token.label}</p>
            <p className="text-small">{token.kind === 'gateway' ? "Put it in the gateway's settings as: Authorization: Bearer <code>, posting to /api/v1/devices/generic-json/readings." : token.qr_image ? "Scan this QR code with the phone's camera and open the link: the phone is set up. Or type the code on the phone's Checkpoint page." : "Enter it once on the phone's Checkpoint page."} Shown only now.</p>
            {token.qr_image && <img className="qr" src={token.qr_image} alt={`Setup QR code for ${token.label}`} width={220} height={220} />}
            <p className="big-code text-data break">{token.token}</p>
            <div><Button onClick={() => setToken(null)}>Done</Button></div>
          </div>
        )}
        {list.data?.length === 0 && <p className="muted">No phones set up yet.</p>}
        <ul className="list">
          {list.data?.map((d) => (
            <li key={d.id} className="row-between">
              <span><strong>{d.label}</strong> <span className="muted text-small">{d.kind === 'replica' ? 'Read-only copy' : d.kind === 'gateway' ? 'Tracker gateway' : 'Checkpoint'} · {d.revoked_at ? `revoked ${when(d.revoked_at)}` : d.last_seen_at ? `last seen ${when(d.last_seen_at)}` : 'not used yet'}</span></span>
              {d.revoked_at ? <Badge tone="neutral">Revoked</Badge> : <Button size="sm" variant="ghost" onClick={() => act(() => api(siteUrl(siteId, `/devices/${d.id}/revoke`), { method: 'POST' }))}>Revoke (lost or broken)</Button>}
            </li>
          ))}
        </ul>
        <form className="code-row" onSubmit={async (e) => { e.preventDefault(); const r = await act(() => api<Device & { token: string; qr_image?: string; setup_link?: string }>(siteUrl(siteId, '/devices'), { method: 'POST', json: { kind, label } })); if (r) { setToken({ label: r.label, token: r.token, kind, qr_image: r.qr_image, setup_link: r.setup_link }); setLabel(''); } }}>
          <label className="field-label">Kind
            <select className="select" aria-label="Kind of device" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
              <option value="checkpoint">Checkpoint phone</option><option value="gateway">GPS tracker gateway</option>
            </select>
          </label>
          <TextField id="device-label" label="Name" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Gate phone 2" />
          <Button type="submit" disabled={label.trim().length < 2}>Set up</Button>
        </form>
        {prompt}
        <Note m={msg} />
      </div>
    </Card>
  );
}

interface Agency { id: string; name: string; role: string; radio_channel: string | null; phone: string | null; notes: string | null }
const AGENCY: Record<string, string> = { forest: 'Forest department', police: 'Police', fire: 'Fire service', medical: 'Medical', rescue: 'Rescue', other: 'Other' };
const newId = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now().toString(16)}-0000-4000-8000-${Math.random().toString(16).slice(2, 14).padEnd(12, '0')}`);

/** Outside agencies incidents are handed over to (D59), with their radio channel and phone. */
function AgenciesCard({ siteId }: { siteId: string }) {
  const list = usePoll<Agency[]>(siteUrl(siteId, '/agencies'), 300000);
  const blank = { id: '', name: '', role: 'forest', radio_channel: '', phone: '', notes: '' };
  const [f, setF] = useState(blank);
  const [msg, setMsg] = useState<Msg>(null);
  const { run, prompt } = useStepUp();
  async function act(fn: () => Promise<unknown>, ok: string) {
    setMsg(null);
    try { await run(fn); setMsg({ ok: true, text: ok }); setF(blank); await list.reload(); } catch (x) { const t = errorText(x); if (t) setMsg({ ok: false, text: t }); }
  }
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <Card title="Outside agencies" loading={!list.data}>
      <div className="stack">
        <p className="muted text-small">Who takes over an incident we can't handle ourselves. Shown on the incident page when handing over.</p>
        <div className="table-wrap" tabIndex={0}><table className="table">
          <thead><tr><th>Agency</th><th>Kind</th><th>Radio</th><th>Phone</th><th>Action</th></tr></thead>
          <tbody>
            {list.data?.length === 0 && <tr><td colSpan={5} className="muted">None yet</td></tr>}
            {list.data?.map((a) => (
              <tr key={a.id}><td>{a.name}{a.notes ? <div className="muted text-small">{a.notes}</div> : null}</td><td>{AGENCY[a.role] ?? nice(a.role)}</td><td>{a.radio_channel ?? '—'}</td><td className="nowrap">{a.phone ?? '—'}</td>
                <td className="nowrap"><Button size="sm" variant="ghost" onClick={() => setF({ id: a.id, name: a.name, role: a.role, radio_channel: a.radio_channel ?? '', phone: a.phone ?? '', notes: a.notes ?? '' })}>Edit</Button>
                  <Button size="sm" variant="ghost" onClick={() => act(() => api(siteUrl(siteId, `/agencies/${a.id}`), { method: 'DELETE' }), 'Removed.')}>Remove</Button></td></tr>
            ))}
          </tbody>
        </table></div>
        <form className="stack panel" aria-label={f.id ? 'Change agency' : 'Add an agency'} onSubmit={(e) => { e.preventDefault(); void act(() => api(siteUrl(siteId, `/agencies/${f.id || newId()}`), { method: 'PUT', json: { name: f.name, role: f.role, radio_channel: f.radio_channel || null, phone: f.phone || null, notes: f.notes || null } }), 'Saved.'); }}>
          <div className="grid-2">
            <TextField id="ag-name" label="Name" value={f.name} onChange={set('name')} placeholder="e.g. Subramanya range office" required minLength={2} />
            <label className="field-label">Kind
              <select className="select" aria-label="Kind of agency" value={f.role} onChange={set('role')}>
                {Object.entries(AGENCY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            <TextField id="ag-radio" label="Radio channel" value={f.radio_channel} onChange={set('radio_channel')} placeholder="e.g. Ch 4" />
            <TextField id="ag-phone" label="Phone" type="tel" value={f.phone} onChange={set('phone')} placeholder="+91 8257 000000" />
          </div>
          <TextField id="ag-notes" label="Notes (optional)" value={f.notes} onChange={set('notes')} />
          <div className="row"><Button type="submit" disabled={f.name.trim().length < 2}>{f.id ? 'Save changes' : 'Add agency'}</Button>{f.id && <Button variant="ghost" onClick={() => setF(blank)}>Cancel</Button>}</div>
        </form>
        {prompt}
        <Note m={msg} />
      </div>
    </Card>
  );
}
