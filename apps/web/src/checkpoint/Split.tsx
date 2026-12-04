import { useState } from 'react';
import { Button, Card, EmptyState, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl, uuid } from '../shared/api';
import type { DayPack } from './types';
import { roleWord } from './types';
import { t } from '../shared/i18n';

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

  if (groups.length === 0) return <Card><EmptyState icon="users" title={t('No groups on the trail')} /></Card>;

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
        setResult({ ok: true, text: r.people === 1 ? t('1 person is now group {code}.', { code: r.code }) : t('{n} people are now group {code}.', { n: r.people, code: r.code }) });
        setMovers([]); setReason('');
      } else {
        const target = pack.groups.find((g) => g.id === into);
        await api(siteUrl(siteId, `/groups/${groupId}/merge`), { method: 'POST', json: { into_group_id: into } });
        setResult({ ok: true, text: t('{group} has joined {target}.', { group: group?.code ?? '', target: target?.code ?? '' }) });
        setGroupId(''); setInto('');
      }
      onDone();
    } catch (err) {
      const p = (err as ApiError).problem;
      setResult({ ok: false, text: p.status === 0 ? t('No connection. Try again when connected, or radio the control room.') : p.title });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack-lg" onSubmit={submit}>
      <Card title={mode === 'split' ? t('Split a group') : t('Join two groups')}>
        <div className="stack">
          <div className="segmented" role="radiogroup" aria-label={t('What is happening')}>
            <label className="check"><input type="radio" name="sm" checked={mode === 'split'} onChange={() => reset('split')} /> {t('Group is splitting')}</label>
            <label className="check"><input type="radio" name="sm" checked={mode === 'merge'} onChange={() => reset('merge')} /> {t('Groups are joining')}</label>
          </div>
          <label className="field-label">{t('Group')}
            <select aria-label={t('Group')} className="select" value={groupId} onChange={(e) => { setGroupId(e.target.value); setMovers([]); setInto(''); }} required>
              <option value="">{t('Choose the group')}</option>
              {groups.map((g) => <option key={g.id} value={g.id}>{g.code}{g.company ? `, ${g.company}` : ''}</option>)}
            </select>
          </label>
          {mode === 'split' && groupId && (
            <>
              <fieldset className="stack">
                <legend className="field-label">{t('Who is going in the new group?')}</legend>
                {members.length === 0 && <p className="muted">{t('No one from this group is on the trail in the day list. Refresh when connected.')}</p>}
                {members.map((m) => (
                  <label key={m.id} className="check">
                    <input type="checkbox" checked={movers.includes(m.id)} onChange={(e) => setMovers(e.target.checked ? [...movers, m.id] : movers.filter((x) => x !== m.id))} />
                    <span className="text-data">{m.code}</span>{m.role !== 'trekker' && <span className="muted"> ({roleWord(m.role)})</span>}
                  </label>
                ))}
              </fieldset>
              {movers.length > 0 && movers.length >= members.length && <p className="notice" role="status">{t('Leave at least one person in {group}.', { group: group?.code ?? '' })}</p>}
              <TextField id="split-reason" label={t('Reason')} value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t('For example: slower walkers going at their own pace')} />
            </>
          )}
          {mode === 'merge' && groupId && (
            partners.length === 0
              ? <p className="muted">{t('Only groups from the same booking on the same trek can join. There are none for {group}.', { group: group?.code ?? '' })}</p>
              : (
                <label className="field-label">{t('Joining')}
                  <select aria-label={t('Joining')} className="select" value={into} onChange={(e) => setInto(e.target.value)} required>
                    <option value="">{t('Choose the group they join')}</option>
                    {partners.map((g) => <option key={g.id} value={g.id}>{g.code}</option>)}
                  </select>
                </label>
              )
          )}
          {result && <p className={`notice ${result.ok ? 'is-ok' : ''}`} role="status">{result.text}</p>}
          {mode === 'split'
            ? <Button type="submit" variant="primary" block loading={busy} disabled={!groupId || movers.length === 0 || movers.length >= members.length || reason.trim().length < 3}>
                {movers.length === 0 ? t('Choose who is splitting off') : movers.length === 1 ? t('Split off 1 person') : t('Split off {n} people', { n: movers.length })}
              </Button>
            : <Button type="submit" variant="primary" block loading={busy} disabled={!groupId || !into}>{t('Join groups')}</Button>}
        </div>
      </Card>
    </form>
  );
}
