import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Badge, Button, Card, EmptyState, Icon, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, useStored } from '../shared/hooks';
import { Outbox, type OutboxItem, useOutbox } from '../shared/outbox';
import type { Me, SiteRef } from '../shared/types';
import { CheckInForm } from './CheckIn';
import { ScanForm } from './Scan';
import { RollCallForm } from './RollCall';
import { TurnBackForm } from './TurnBack';
import { SplitMergeForm } from './Split';
import { ReplaceForm } from './Replace';
import type { DayPack, Notice } from './types';
import { REJECT } from './types';

type Result = { error?: { title: string }; rejected?: { id: string; code: string }[]; merged?: string[]; assigned_group_codes?: Record<string, string> };

function describe(item: OutboxItem, r: Result): Notice {
  const base = { id: item.id, at: new Date().toISOString() };
  if (r.error) return { ...base, ok: false, text: `${item.label}: ${r.error.title}` };
  if (r.rejected?.length) {
    const why = [...new Set(r.rejected.map((x) => REJECT[x.code] ?? x.code))].join('; ');
    return { ...base, ok: false, text: `${item.label}: ${r.rejected.length} not accepted (${why})` };
  }
  const codes = Object.values(r.assigned_group_codes ?? {});
  const merged = r.merged?.length ? ` (${r.merged.length} repeat scan merged)` : '';
  return { ...base, ok: true, text: `${item.label}: done${codes.length ? `, group ${codes.join(', ')}` : ''}${merged}` };
}

function Setup({ onSave }: { onSave: (token: string) => void }) {
  const [token, setToken] = useState('');
  return (
    <div className="center-page">
      <form className="narrow stack-lg" onSubmit={(e) => { e.preventDefault(); onSave(token.trim()); }}>
        <div className="stack">
          <h1 className="text-title">Set up this phone</h1>
          <p className="muted">Ask the site lead for this phone's device code. You only do this once.</p>
        </div>
        <Card>
          <div className="stack">
            <TextField id="device" label="Device code" mono value={token} onChange={(e) => setToken(e.target.value)} required autoComplete="off" />
            <Button type="submit" variant="primary" block>Save</Button>
          </div>
        </Card>
      </form>
    </div>
  );
}

function PinLogin({ device, onDone, onReset }: { device: string; onDone: () => void; onReset: () => void }) {
  const [username, setUsername] = useStored('tt.cp.lastGuide', '');
  const [pin, setPin] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <div className="center-page">
      <form className="narrow stack-lg" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true); setError(null);
        try { await api<Me>('/app/v1/session/pin', { method: 'POST', json: { device_token: device, username, pin } }); onDone(); }
        catch (err) { setError((err as ApiError).problem.title); setPin(''); }
        finally { setBusy(false); }
      }}>
        <div className="stack">
          <h1 className="text-title">Checkpoint</h1>
          <p className="muted">Log in with your guide name and PIN.</p>
        </div>
        <Card>
          <div className="stack">
            <TextField id="guide" label="Guide name" value={username} onChange={(e) => setUsername(e.target.value)} required autoComplete="username" />
            <TextField id="pin" label="PIN" type="password" inputMode="numeric" mono value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} required autoComplete="off" />
            {error && <p className="notice is-error" role="alert">{error}</p>}
            <Button type="submit" variant="primary" loading={busy} block>Log in</Button>
          </div>
        </Card>
        <Button variant="ghost" onClick={onReset}>This isn't the right device code</Button>
      </form>
    </div>
  );
}

const TABS = [
  { id: 'checkin', label: 'Check in' },
  { id: 'scan', label: 'Scan' },
  { id: 'rollcall', label: 'Roll call' },
  { id: 'checkout', label: 'Check out' },
  { id: 'turnback', label: 'Turn back' },
  { id: 'split', label: 'Split or join' },
  { id: 'replace', label: 'New wristband' },
] as const;

export function CheckpointApp() {
  const [device, setDevice] = useStored<string | null>('tt.cp.device', null);
  const [state, setState] = useState<'loading' | 'login' | 'in'>('loading');
  const [sites, setSites] = useState<SiteRef[]>([]);
  const [siteId, setSiteId] = useStored<string | null>('tt.cp.site', null);
  const [pack, setPack] = useStored<DayPack | null>('tt.cp.pack', null);
  const [packError, setPackError] = useState<string | null>(null);
  const [notices, setNotices] = useStored<Notice[]>('tt.cp.notices', []);
  const [tab, setTab] = useStored<string>('tt.cp.tab', 'checkin');

  const loadPackRef = useRef<() => Promise<void>>();
  const box = useMemo(() => new Outbox('tt.cp.outbox', (item, r) => {
    setNotices([describe(item, r as Result), ...readNotices()].slice(0, 30));
    void loadPackRef.current?.();
  }), []); // eslint-disable-line react-hooks/exhaustive-deps
  const queued = useOutbox(box);

  const check = useCallback(async () => {
    try {
      await api<Me>('/app/v1/session/me');
      setSites(await api<SiteRef[]>('/app/v1/session/sites'));
      setState('in');
    } catch (e) {
      // Offline with a cached day pack: keep working; items wait in the outbox.
      setState((e as ApiError).problem.status === 0 && readPack() ? 'in' : 'login');
    }
  }, []);
  useEffect(() => void check(), [check]);

  const site = sites.find((s) => s.id === siteId) ?? (sites.length === 1 ? sites[0] : undefined);
  const activeSite = site?.id ?? siteId;
  const loadPack = useCallback(async () => {
    if (!activeSite) return;
    try {
      setPack(await api<DayPack>(siteUrl(activeSite, '/checkin/day-pack')));
      setPackError(null);
    } catch (e) {
      setPackError((e as ApiError).problem.title);
    }
  }, [activeSite, setPack]);
  loadPackRef.current = loadPack;
  useEffect(() => {
    if (state !== 'in') return;
    void loadPack();
    const t = window.setInterval(loadPack, 120000);
    return () => window.clearInterval(t);
  }, [state, loadPack]);

  if (!device) return <Setup onSave={setDevice} />;
  if (state === 'loading') return null;
  if (state === 'login') return <PinLogin device={device} onDone={check} onReset={() => setDevice(null)} />;
  if (!activeSite) {
    return (
      <div className="mobile-page">
        <h1 className="text-title">Choose a site</h1>
        {sites.length === 0 ? <EmptyState title="No sites" text="You don't have check-in access at any site." />
          : sites.map((s) => <Button key={s.id} block onClick={() => setSiteId(s.id)}>{s.name}</Button>)}
      </div>
    );
  }

  const logout = async () => {
    await api('/app/v1/session/logout', { method: 'POST' }).catch(() => undefined);
    setState('login');
  };
  const add = (url: string, body: unknown, label: string) => box.add({ url: siteUrl(activeSite, url), body, label });

  return (
    <div className="mobile-page">
      <header className="row-between">
        <div>
          <h1 className="text-heading">{site?.name ?? 'Checkpoint'}</h1>
          <p className="muted text-small">
            {pack ? `Day list loaded ${hhmm(pack.generated_at)}` : 'Day list not loaded'}
            {packError && ` · ${packError}`}
          </p>
        </div>
        <Button variant="ghost" size="sm" onClick={logout}>Log out</Button>
      </header>

      <div className="sticky-bar" role="status">
        {queued.length === 0 ? (
          <Badge tone="ok" icon="check">Everything sent</Badge>
        ) : (
          <div className="row-between">
            <Badge tone="warning" icon="sync">{queued.length} waiting to send</Badge>
            <Button size="sm" onClick={() => void box.flush()}>Send now</Button>
          </div>
        )}
        {queued[0]?.lastError && <p className="muted text-small"><Icon name="offline" /> {queued[0].lastError}. Saved on this phone; it sends when there's a connection.</p>}
      </div>

      <nav className="tabs" aria-label="Checkpoint tasks">
        {TABS.map((t) => (
          <button key={t.id} className={`tab${tab === t.id ? ' is-active' : ''}`} aria-current={tab === t.id ? 'page' : undefined} onClick={() => setTab(t.id)}>{t.label}</button>
        ))}
      </nav>

      {!pack ? (
        <Card><EmptyState icon="offline" title="Day list not loaded" text="Connect once to load today's treks and bookings. After that this phone works offline." action={<Button onClick={loadPack}>Try again</Button>} /></Card>
      ) : (
        <>
          {tab === 'checkin' && <CheckInForm siteId={activeSite} pack={pack} add={add} />}
          {tab === 'scan' && <ScanForm pack={pack} add={add} mode="trail" />}
          {tab === 'rollcall' && <RollCallForm pack={pack} add={add} />}
          {tab === 'checkout' && <ScanForm pack={pack} add={add} mode="checkout" />}
          {tab === 'turnback' && <TurnBackForm siteId={activeSite} pack={pack} onDone={loadPack} />}
          {tab === 'split' && <SplitMergeForm siteId={activeSite} pack={pack} onDone={loadPack} />}
          {tab === 'replace' && <ReplaceForm pack={pack} add={add} />}
        </>
      )}

      {notices.length > 0 && (
        <Card title="Recent" actions={<Button variant="ghost" size="sm" onClick={() => setNotices([])}>Clear</Button>}>
          <ul className="list">
            {notices.slice(0, 10).map((n) => (
              <li key={n.id}>
                <span><Icon name={n.ok ? 'check' : 'warning'} /> {n.text}</span>
                <span className="muted text-small">{hhmm(n.at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

function readNotices(): Notice[] {
  try { return JSON.parse(localStorage.getItem('tt.cp.notices') ?? '[]'); } catch { return []; }
}
function readPack(): DayPack | null {
  try { return JSON.parse(localStorage.getItem('tt.cp.pack') ?? 'null'); } catch { return null; }
}
