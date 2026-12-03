import { useState } from 'react';
import { Button, Card, EmptyState } from '@trekker-tracker/ui';
import { uuid } from '../shared/api';
import type { DayPack } from './types';

const ON_TREK = ['checked_in', 'on_trail', 'at_camp'];

/** Roll call at a camp on a multi-day trek: tick everyone present when the group arrives or leaves, and send it
 * as one batch. Anyone not ticked is not recorded, so the control room sees who is missing. Works offline. */
export function RollCallForm({ pack, add }: { pack: DayPack; add: (url: string, body: unknown, label: string) => void }) {
  const treks = pack.treks.filter((t) => t.status !== 'closed' && t.points.some((p) => p.kind === 'camp'));
  const [trekId, setTrekId] = useState(treks[0]?.id ?? '');
  const trek = treks.find((t) => t.id === trekId);
  const camps = trek?.points.filter((p) => p.kind === 'camp') ?? [];
  const [camp, setCamp] = useState('');
  const [kind, setKind] = useState<'camp_in' | 'camp_out'>('camp_in');
  const [groupId, setGroupId] = useState('');
  const [present, setPresent] = useState<string[]>([]);
  const [done, setDone] = useState<string | null>(null);
  const groups = pack.groups.filter((g) => g.trek_id === trekId);
  const members = pack.trekkers.filter((t) => t.group_id === groupId && ON_TREK.includes(t.status));
  const token = (id: string) => pack.credentials.find((c) => c.trekker_id === id)?.token;

  if (treks.length === 0) {
    return <Card><EmptyState icon="route" title="No multi-day treks today" text="Roll calls are for treks with overnight camps." /></Card>;
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const at = new Date().toISOString();
    const where = camps.find((c) => c.id === camp)?.label ?? 'camp';
    const group = groups.find((g) => g.id === groupId)?.code ?? '';
    const scans = members.filter((m) => present.includes(m.id)).map((m) => {
      const t = token(m.id);
      const who = t ? { credential_token: t, credential_kind: 'qr' } : { trekker_short_code: m.code, credential_kind: 'manual' };
      return { id: uuid(), ...who, kind, checkpoint_id: null, point_id: camp, scanned_at: at };
    });
    add('/checkpoint/batch', { scans }, `Roll call: ${group} ${kind === 'camp_in' ? 'arrived at' : 'left'} ${where} (${scans.length} of ${members.length})`);
    const missing = members.length - scans.length;
    setDone(`${group}: ${scans.length} of ${members.length} recorded${missing ? `. ${missing} missing: the control room will see who.` : '.'}`);
    setPresent([]);
  }

  const all = members.length > 0 && present.length === members.length;
  return (
    <form className="stack-lg" onSubmit={submit}>
      <Card title="Roll call at camp">
        <div className="stack">
          {treks.length > 1 && (
            <label className="field-label">Trek
              <select aria-label="Trek" className="select" value={trekId} onChange={(e) => { setTrekId(e.target.value); setCamp(''); setGroupId(''); setPresent([]); }}>
                {treks.map((t) => <option key={t.id} value={t.id}>{t.route}, {t.start_time}</option>)}
              </select>
            </label>
          )}
          <div className="segmented" role="radiogroup" aria-label="Arriving or leaving">
            <label className="check"><input type="radio" name="rc" checked={kind === 'camp_in'} onChange={() => setKind('camp_in')} /> Arriving</label>
            <label className="check"><input type="radio" name="rc" checked={kind === 'camp_out'} onChange={() => setKind('camp_out')} /> Leaving</label>
          </div>
          <label className="field-label">Camp
            <select aria-label="Camp" className="select" value={camp} onChange={(e) => setCamp(e.target.value)} required>
              <option value="">Choose the camp</option>
              {camps.map((c) => <option key={c.id} value={c.id}>{c.label ?? 'Camp'}</option>)}
            </select>
          </label>
          <label className="field-label">Group
            <select aria-label="Group" className="select" value={groupId} onChange={(e) => { setGroupId(e.target.value); setPresent([]); setDone(null); }} required>
              <option value="">Choose the group</option>
              {groups.map((g) => <option key={g.id} value={g.id}>{g.code}{g.company ? `, ${g.company}` : ''}</option>)}
            </select>
          </label>
          {groupId && (
            <fieldset className="stack">
              <legend className="field-label">Who is here? Include guides and porters.</legend>
              {members.length === 0 ? <p className="muted">No one from this group is on the trek in the day list. Refresh when connected.</p> : (
                <>
                  <label className="check"><input type="checkbox" checked={all} onChange={(e) => setPresent(e.target.checked ? members.map((m) => m.id) : [])} /> <strong>All present</strong></label>
                  {members.map((m) => (
                    <label key={m.id} className="check">
                      <input type="checkbox" checked={present.includes(m.id)} onChange={(e) => setPresent(e.target.checked ? [...present, m.id] : present.filter((x) => x !== m.id))} />
                      <span className="text-data">{m.code}</span>{m.role !== 'trekker' && <span className="muted"> ({m.role})</span>}
                    </label>
                  ))}
                </>
              )}
            </fieldset>
          )}
          {done && <p className="notice is-ok" role="status">{done}</p>}
          <Button type="submit" variant="primary" block disabled={!camp || !groupId || present.length === 0}>
            {present.length === 0 ? 'Tick who is here' : `Record ${present.length} of ${members.length} ${kind === 'camp_in' ? 'arrived' : 'leaving'}`}
          </Button>
          <p className="muted text-small">Saved on this phone and sent when there's a connection. At a camp kit, it reaches the base by radio or satellite.</p>
        </div>
      </Card>
    </form>
  );
}
