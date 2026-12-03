import { useState } from 'react';
import { Button, Card, EmptyState, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl, uuid } from '../shared/api';
import type { DayPack } from './types';

const ON_TRAIL = ['checked_in', 'on_trail', 'at_camp'];

/** A group splits on the trail (faster and slower walkers), or two parts of one booking join up again. */
export function SplitMergeForm({ siteId, pack, onDone }: { siteId: string; pack: DayPack; onDone: () => void }) {
  const [mode, setMode] = useState<'split' | 'merge'>('split');
  const [groupId, setGroupId] = useState('');
  const [movers, setMovers] = useState<string[]>([]);
  const [reason, setReason] = useState('');
  const [into, setInto] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const groups = pack.groups.filter((g) => g.on_trail + g.trekkers > 0);
  const group = pack.groups.find((g) => g.id === groupId);
  const members = pack.trekkers.filter((t) => t.group_id === groupId && ON_TRAIL.includes(t.status));
  const partners = group ? pack.groups.filter((g) => g.id !== group.id && g.trek_id === group.trek_id
    && g.registration_id === group.registration_id) : [];

  if (groups.length === 0) return <Card><EmptyState icon="users" title="No groups on the trail" /></Card>;

  function reset(m: 'split' | 'merge') { setMode(m); setMovers([]); setInto(''); setResult(null); }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setResult(null);
    try {
      if (mode === 'split') {
        const r = await api<{ code: string; people: number }>(siteUrl(siteId, `/groups/${groupId}/split`), {
          method: 'POST', json: { id: uuid(), trekker_ids: movers, reason },
        });
        setResult({ ok: true, text: `${r.people} ${r.people === 1 ? 'person is' : 'people are'} now group ${r.code}.` });
        setMovers([]); setReason('');
      } else {
        const target = pack.groups.find((g) => g.id === into);
        await api(siteUrl(siteId, `/groups/${groupId}/merge`), { method: 'POST', json: { into_group_id: into } });
        setResult({ ok: true, text: `${group?.code} has joined ${target?.code}.` });
        setGroupId(''); setInto('');
      }
      onDone();
    } catch (err) {
      const p = (err as ApiError).problem;
      setResult({ ok: false, text: p.status === 0 ? 'No connection. Try again when connected, or radio the control room.' : p.title });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack-lg" onSubmit={submit}>
      <Card title={mode === 'split' ? 'Split a group' : 'Join two groups'}>
        <div className="stack">
          <div className="segmented" role="radiogroup" aria-label="What is happening">
            <label className="check"><input type="radio" name="sm" checked={mode === 'split'} onChange={() => reset('split')} /> Group is splitting</label>
            <label className="check"><input type="radio" name="sm" checked={mode === 'merge'} onChange={() => reset('merge')} /> Groups are joining</label>
          </div>
          <label className="field-label">Group
            <select aria-label="Group" className="select" value={groupId} onChange={(e) => { setGroupId(e.target.value); setMovers([]); setInto(''); }} required>
              <option value="">Choose the group</option>
              {groups.map((g) => <option key={g.id} value={g.id}>{g.code}{g.company ? `, ${g.company}` : ''}</option>)}
            </select>
          </label>
          {mode === 'split' && groupId && (
            <>
              <fieldset className="stack">
                <legend className="field-label">Who is going in the new group?</legend>
                {members.length === 0 && <p className="muted">No one from this group is on the trail in the day list. Refresh when connected.</p>}
                {members.map((m) => (
                  <label key={m.id} className="check">
                    <input type="checkbox" checked={movers.includes(m.id)} onChange={(e) => setMovers(e.target.checked ? [...movers, m.id] : movers.filter((x) => x !== m.id))} />
                    <span className="text-data">{m.code}</span>{m.role !== 'trekker' && <span className="muted"> ({m.role})</span>}
                  </label>
                ))}
              </fieldset>
              {movers.length > 0 && movers.length >= members.length && <p className="notice" role="status">Leave at least one person in {group?.code}.</p>}
              <TextField id="split-reason" label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: slower walkers going at their own pace" />
            </>
          )}
          {mode === 'merge' && groupId && (
            partners.length === 0
              ? <p className="muted">Only groups from the same booking on the same trek can join. There are none for {group?.code}.</p>
              : (
                <label className="field-label">Joining
                  <select aria-label="Joining" className="select" value={into} onChange={(e) => setInto(e.target.value)} required>
                    <option value="">Choose the group they join</option>
                    {partners.map((g) => <option key={g.id} value={g.id}>{g.code}</option>)}
                  </select>
                </label>
              )
          )}
          {result && <p className={`notice ${result.ok ? 'is-ok' : ''}`} role="status">{result.text}</p>}
          {mode === 'split'
            ? <Button type="submit" variant="primary" block loading={busy} disabled={!groupId || movers.length === 0 || movers.length >= members.length || reason.trim().length < 3}>
                {movers.length === 0 ? 'Choose who is splitting off' : `Split off ${movers.length} ${movers.length === 1 ? 'person' : 'people'}`}
              </Button>
            : <Button type="submit" variant="primary" block loading={busy} disabled={!groupId || !into}>Join groups</Button>}
        </div>
      </Card>
    </form>
  );
}
