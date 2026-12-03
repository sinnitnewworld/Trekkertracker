import { useEffect, useState } from 'react';
import { Badge, Button, Card, EmptyState, Icon, TextField } from '@trekker-tracker/ui';
import { api, siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import { errorText } from '../shared/StepUp';
import type { SiteRef } from '../shared/types';
import { when } from '../shared/when';
import type { Glass } from './Setup';

/** Shown to everyone at the site while support has access, and to the site lead while a request waits. */
export function BreakGlassBanner({ siteId, isLead, go }: { siteId: string; isLead: boolean; go: (to: string) => void }) {
  const list = usePoll<Glass[]>(siteUrl(siteId, '/break-glass'), 30000);
  const { reload } = list;
  useEffect(() => {
    const on = () => void reload();
    window.addEventListener('tt:break-glass', on);
    return () => window.removeEventListener('tt:break-glass', on);
  }, [reload]);
  const active = (list.data ?? []).filter((g) => g.status === 'active');
  const pending = (list.data ?? []).filter((g) => g.status === 'pending');
  if (active.length === 0 && (!isLead || pending.length === 0)) return null;
  return (
    <div className="stack">
      {active.map((g) => (
        <div key={g.id} className="tt-banner tt-banner--warning" role="status">
          <Icon name="eye" size={20} />
          <div className="text-body"><strong>Support access is on.</strong> {g.user} can see this site (read only) until {when(g.ends_at!)}. Every page they open is logged. Reason: {g.reason}</div>
          {isLead && <Button size="sm" onClick={() => go('setup')}>Manage</Button>}
        </div>
      ))}
      {isLead && pending.length > 0 && (
        <div className="tt-banner tt-banner--neutral" role="status">
          <Icon name="help" size={20} />
          <div className="text-body"><strong>{pending[0].user} asks for support access</strong> for {pending[0].hours} h{pending.length > 1 ? ` (and ${pending.length - 1} more)` : ''}.</div>
          <Button size="sm" variant="primary" onClick={() => go('setup')}>Review</Button>
        </div>
      )}
    </div>
  );
}

interface Mine extends Glass { site: string | null; site_id: string }

/** A support engineer has no access to site data. This page asks a site lead for time-limited, read-only access. */
export function SupportPage({ sites, onOpen }: { sites: SiteRef[]; onOpen: (siteId: string) => void }) {
  const mine = usePoll<Mine[]>('/app/v1/break-glass/mine', 30000);
  const [site, setSite] = useState('');
  const [reason, setReason] = useState('');
  const [hours, setHours] = useState(2);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  async function ask(e: React.FormEvent) {
    e.preventDefault(); setMsg(null);
    try {
      await api(siteUrl(site, '/break-glass'), { method: 'POST', json: { reason, hours } });
      setMsg({ ok: true, text: 'Sent. The site lead will see your request on their dashboard.' }); setReason(''); await mine.reload();
    } catch (x) { setMsg({ ok: false, text: errorText(x) ?? 'Not sent' }); }
  }
  async function end(g: Mine) {
    try { await api(siteUrl(g.site_id, `/break-glass/${g.id}/end`), { method: 'POST' }); await mine.reload(); }
    catch (x) { setMsg({ ok: false, text: errorText(x) ?? 'Failed' }); }
  }
  return (
    <div className="stack-lg narrow-wide">
      <h1 className="text-title">Support access</h1>
      <Card title="Ask for access to a site">
        <form className="stack" onSubmit={ask}>
          <p className="muted text-small">You can't see trekker data, alerts or video. If you need to, ask the site lead here. Access is read only, for at most 4 hours, shown to everyone at the site, and every page you open is logged.</p>
          <label className="field-label">Site
            <select className="select" aria-label="Site" value={site} onChange={(e) => setSite(e.target.value)} required>
              <option value="">Choose a site</option>
              {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <TextField id="bg-reason" label="Why you need access" value={reason} onChange={(e) => setReason(e.target.value)} hint="At least 10 characters. The site lead reads this." required minLength={10} maxLength={500} />
          <label className="field-label">For how long
            <select className="select" aria-label="For how long" value={hours} onChange={(e) => setHours(Number(e.target.value))}>
              {[1, 2, 3, 4].map((h) => <option key={h} value={h}>{h} hour{h > 1 ? 's' : ''}</option>)}
            </select>
          </label>
          <div><Button type="submit" variant="primary" disabled={!site || reason.trim().length < 10}>Send request</Button></div>
          {msg && <p className={`notice ${msg.ok ? 'is-ok' : 'is-error'}`} role="status">{msg.text}</p>}
        </form>
      </Card>
      <Card title="Your requests" loading={!mine.data}>
        {mine.data && (mine.data.length === 0 ? <EmptyState title="No requests yet" text="Requests you send show here." /> : (
          <ul className="list">
            {mine.data.map((g) => (
              <li key={g.id}>
                <span className="stack" style={{ gap: 2 }}>
                  <span className="row"><strong>{g.site}</strong>
                    <Badge tone={g.status === 'active' ? 'warning' : g.status === 'pending' ? 'brand' : 'neutral'}>
                      {g.status === 'active' ? `Open until ${when(g.ends_at!)}` : g.status === 'pending' ? 'Waiting for the site lead' : g.status === 'refused' ? 'Refused' : 'Ended'}
                    </Badge></span>
                  <span className="muted text-small">{g.reason}</span>
                </span>
                {g.status === 'active' && (
                  <span className="row"><Button size="sm" variant="primary" onClick={() => onOpen(g.site_id)}>Open site</Button><Button size="sm" onClick={() => end(g)}>End now</Button></span>
                )}
              </li>
            ))}
          </ul>
        ))}
      </Card>
    </div>
  );
}
