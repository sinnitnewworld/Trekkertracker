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
import { t, tx } from '../shared/i18n';
import { LanguagePicker } from '../shared/Language';
import { REJECT } from './types';

type Result = { error?: { title: string }; rejected?: { id: string; code: string }[]; merged?: string[]; assigned_group_codes?: Record<string, string> };

function describe(item: OutboxItem, r: Result): Notice {
  const base = { id: item.id, at: new Date().toISOString() };
  if (r.error) return { ...base, ok: false, text: `${item.label}: ${r.error.title}` };
  if (r.rejected?.length) {
    const why = [...new Set(r.rejected.map((x) => (REJECT[x.code] ? t(REJECT[x.code]) : x.code)))].join('; ');
    return { ...base, ok: false, text: `${item.label}: ${t('{n} not accepted ({why})', { n: r.rejected.length, why })}` };
  }
  const codes = Object.values(r.assigned_group_codes ?? {});
  const merged = r.merged?.length ? ` ${t('({n} repeat scan merged)', { n: r.merged.length })}` : '';
  return { ...base, ok: true, text: `${item.label}: ${codes.length ? t('done, group {codes}', { codes: codes.join(', ') }) : t('done')}${merged}` };
}

/** The device code from a setup link (`…/checkpoint.html#device=<code>`, D75), or the text as typed. */
export function deviceCodeFrom(text: string): string {
  const m = /#device=([A-Za-z0-9_-]+)/.exec(text);
  return (m ? m[1] : text).trim();
}

/** A setup QR code opened by the phone's camera: keep the code, then take it out of the address bar and history. */
function takeSetupLink(): string | null {
  if (!location.hash.startsWith('#device=')) return null;
  const code = deviceCodeFrom(location.hash);
  history.replaceState(null, '', location.pathname + location.search);
  return code || null;
}

function Setup({ onSave }: { onSave: (token: string) => void }) {
  const [token, setToken] = useState('');
  return (
    <div className="center-page">
      <form className="narrow stack-lg" onSubmit={(e) => { e.preventDefault(); onSave(deviceCodeFrom(token)); }}>
        <div className="stack">
          <LanguagePicker />
          <h1 className="text-title">{t('Set up this phone')}</h1>
          <p className="muted">{t('Easiest: scan the setup QR code from the site lead with this phone\'s camera.')}</p>
          <p className="muted">{t("Ask the site lead for this phone's device code. You only do this once.")}</p>
        </div>
        <Card>
          <div className="stack">
            <TextField id="device" label={t('Device code')} mono value={token} onChange={(e) => setToken(e.target.value)} required autoComplete="off" />
            <Button type="submit" variant="primary" block>{t('Save')}</Button>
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
          <LanguagePicker />
          <h1 className="text-title">{t('Checkpoint')}</h1>
          <p className="muted">{t('Log in with your guide name and PIN.')}</p>
        </div>
        <Card>
          <div className="stack">
            <TextField id="guide" label={t('Guide name')} value={username} onChange={(e) => setUsername(e.target.value)} required autoComplete="username" />
            <TextField id="pin" label={t('PIN')} type="password" inputMode="numeric" mono value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} required autoComplete="off" />
            {error && <p className="notice is-error" role="alert">{error}</p>}
            <Button type="submit" variant="primary" loading={busy} block>{t('Log in')}</Button>
          </div>
        </Card>
        <Button variant="ghost" onClick={onReset}>{t("This isn't the right device code")}</Button>
      </form>
    </div>
  );
}

const TABS = [
  { id: 'checkin', label: tx('Check in') },
  { id: 'scan', label: tx('Scan') },
  { id: 'rollcall', label: tx('Roll call') },
  { id: 'checkout', label: tx('Check out') },
  { id: 'turnback', label: tx('Turn back') },
  { id: 'split', label: tx('Split or join') },
  { id: 'replace', label: tx('New wristband') },
] as const;

export function CheckpointApp() {
  const [device, setDevice] = useStored<string | null>('tt.cp.device', null);
  useEffect(() => { const code = takeSetupLink(); if (code) setDevice(code); }, []); // eslint-disable-line react-hooks/exhaustive-deps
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
    const timer = window.setInterval(loadPack, 120000);
    return () => window.clearInterval(timer);
  }, [state, loadPack]);

  if (!device) return <Setup onSave={setDevice} />;
  if (state === 'loading') return null;
  if (state === 'login') return <PinLogin device={device} onDone={check} onReset={() => setDevice(null)} />;
  if (!activeSite) {
    return (
      <div className="mobile-page">
        <h1 className="text-title">{t('Choose a site')}</h1>
        {sites.length === 0 ? <EmptyState title={t('No sites')} text={t("You don't have check-in access at any site.")} />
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
          <h1 className="text-heading">{site?.name ?? t('Checkpoint')}</h1>
          <p className="muted text-small">
            {pack ? t('Day list loaded {time}', { time: hhmm(pack.generated_at) }) : t('Day list not loaded')}
            {packError && ` · ${packError}`}
          </p>
        </div>
        <Button variant="ghost" size="sm" onClick={logout}>{t('Log out')}</Button>
      </header>
      <LanguagePicker />

      <div className="sticky-bar" role="status">
        {queued.length === 0 ? (
          <Badge tone="ok" icon="check">{t('Everything sent')}</Badge>
        ) : (
          <div className="row-between">
            <Badge tone="warning" icon="sync">{t('{n} waiting to send', { n: queued.length })}</Badge>
            <Button size="sm" onClick={() => void box.flush()}>{t('Send now')}</Button>
          </div>
        )}
        {queued[0]?.lastError && <p className="muted text-small"><Icon name="offline" /> {queued[0].lastError}. {t("Saved on this phone; it sends when there's a connection.")}</p>}
      </div>

      <nav className="tabs" aria-label={t('Checkpoint tasks')}>
        {TABS.map((x) => (
          <button key={x.id} className={`tab${tab === x.id ? ' is-active' : ''}`} aria-current={tab === x.id ? 'page' : undefined} onClick={() => setTab(x.id)}>{t(x.label)}</button>
        ))}
      </nav>

      {!pack ? (
        <Card><EmptyState icon="offline" title={t('Day list not loaded')} text={t("Connect once to load today's treks and bookings. After that this phone works offline.")} action={<Button onClick={loadPack}>{t('Try again')}</Button>} /></Card>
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
        <Card title={t('Recent')} actions={<Button variant="ghost" size="sm" onClick={() => setNotices([])}>{t('Clear')}</Button>}>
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
