import { useState } from 'react';
import { Badge, Button, Card, EmptyState } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl, uuid } from '../shared/api';
import type { DayPack } from './types';
import { roleWord } from './types';
import { t, tx } from '../shared/i18n';

const REASONS = [
  ['tired', tx('Tired')], ['unwell', tx('Unwell')], ['injured', tx('Injured')], ['weather', tx('Weather')], ['personal', tx('Personal reason')], ['other', tx('Other')],
] as const;
const STAFF = new Set(['guide', 'porter', 'cook', 'handler']);

/** Part of a group turns back (D51). Needs a connection: the operator may have to approve. */
export function TurnBackForm({ siteId, pack, onDone }: { siteId: string; pack: DayPack; onDone: () => void }) {
  const groups = pack.groups.filter((g) => g.direction === 'outbound' && g.on_trail + g.trekkers > 0);
  const [groupId, setGroupId] = useState('');
  const members = pack.trekkers.filter((t) => t.group_id === groupId && ['checked_in', 'on_trail', 'at_camp'].includes(t.status));
  const [movers, setMovers] = useState<string[]>([]);
  const [escort, setEscort] = useState('');
  const [reason, setReason] = useState('');
  const [exit, setExit] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const trek = pack.treks.find((t) => t.id === pack.groups.find((g) => g.id === groupId)?.trek_id);
  const exits = trek?.points.filter((p) => p.kind === 'exit') ?? [];
  const staff = members.filter((m) => STAFF.has(m.role));

  if (groups.length === 0) return <Card><EmptyState icon="users" title={t('No groups on the trail')} /></Card>;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setResult(null);
    try {
      const r = await api<{ new_group_code: string; approval: string; warnings: string[] }>(siteUrl(siteId, `/groups/${groupId}/turn-back`), {
        method: 'POST',
        json: { id: uuid(), trekker_ids: movers, reason, escort_trekker_id: escort || null, exit_point_id: exit || null },
      });
      const parts = [t('Turning back as group {code}.', { code: r.new_group_code })];
      if (r.approval === 'pending') parts.push(t('No escort: the control room must approve before they leave.'));
      if (r.warnings.includes('main_group_has_no_guide')) parts.push(t('Warning: the main group now has no guide.'));
      if (reason === 'unwell' || reason === 'injured') parts.push(t('The control room has been alerted.'));
      setResult({ ok: r.approval !== 'pending', text: parts.join(' ') });
      setMovers([]); setEscort(''); setReason('');
      onDone();
    } catch (err) {
      const p = (err as ApiError).problem;
      setResult({ ok: false, text: p.status === 0 ? t('No connection. Radio the control room to report the turn back.') : p.title });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack-lg" onSubmit={submit}>
      <Card title={t('Turn back')}>
        <div className="stack">
          <label className="field-label">{t('Group')}
            <select aria-label={t('Group')} className="select" value={groupId} onChange={(e) => { setGroupId(e.target.value); setMovers([]); setEscort(''); }} required>
              <option value="">{t('Choose the group')}</option>
              {groups.map((g) => <option key={g.id} value={g.id}>{g.code}{g.company ? `, ${g.company}` : ''}</option>)}
            </select>
          </label>
          {groupId && (
            <fieldset className="stack">
              <legend className="field-label">{t('Who is turning back?')}</legend>
              {members.length === 0 && <p className="muted">{t('No one from this group is on the trail in the day list. Refresh when connected.')}</p>}
              {members.filter((m) => !STAFF.has(m.role)).map((m) => (
                <label key={m.id} className="check">
                  <input type="checkbox" checked={movers.includes(m.id)} onChange={(e) => setMovers(e.target.checked ? [...movers, m.id] : movers.filter((x) => x !== m.id))} />
                  <span className="text-data">{m.code}</span>
                </label>
              ))}
            </fieldset>
          )}
          {movers.length > 0 && (
            <>
              <label className="field-label">{t('Escort (a guide or staff member going with them)')}
                <select aria-label={t('Escort (a guide or staff member going with them)')} className="select" value={escort} onChange={(e) => setEscort(e.target.value)}>
                  <option value="">{t('No escort')}</option>
                  {staff.map((s) => <option key={s.id} value={s.id}>{s.code} ({roleWord(s.role)})</option>)}
                </select>
              </label>
              {!escort && <Badge tone="warning" icon="warning">{t('Without an escort the control room must approve')}</Badge>}
              <label className="field-label">{t('Reason')}
                <select aria-label={t('Reason')} className="select" value={reason} onChange={(e) => setReason(e.target.value)} required>
                  <option value="">{t('Choose')}</option>
                  {REASONS.map(([id, l]) => <option key={id} value={id}>{t(l)}</option>)}
                </select>
              </label>
              {exits.length > 0 && (
                <label className="field-label">{t('Leaving by')}
                  <select aria-label={t('Leaving by')} className="select" value={exit} onChange={(e) => setExit(e.target.value)}>
                    <option value="">{t('Same way they came in')}</option>
                    {exits.map((p) => <option key={p.id} value={p.id}>{p.label ?? t('Exit')}</option>)}
                  </select>
                </label>
              )}
            </>
          )}
          {result && <p className={`notice ${result.ok ? 'is-ok' : ''}`} role="status">{result.text}</p>}
          <Button type="submit" variant="primary" block loading={busy} disabled={!groupId || movers.length === 0 || !reason}>
            {movers.length === 0 ? t('Turn back') : movers.length === 1 ? t('Turn back 1 person') : t('Turn back {n} people', { n: movers.length })}
          </Button>
        </div>
      </Card>
    </form>
  );
}
