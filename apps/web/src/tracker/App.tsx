import { useCallback, useEffect, useRef, useState } from 'react';
import { Badge, Button, Card, Icon } from '@trekker-tracker/ui';
import { ApiError, api, uuid } from '../shared/api';
import { hhmm, useStored } from '../shared/hooks';
import { CodeField } from '../checkpoint/CodeField';
import { t } from '../shared/i18n';
import { LanguagePicker } from '../shared/Language';

interface Fix { id: string; t: string; lon: number; lat: number; accuracy_m: number | null; battery_pct: number | null }
const BUFFER = 'tt.trk.buffer';
const MAX_BUFFER = 2000; // about 16 hours at one fix every 30 s

function readBuffer(): Fix[] {
  try { return JSON.parse(localStorage.getItem(BUFFER) ?? '[]'); } catch { return []; }
}
function writeBuffer(f: Fix[]) {
  try { localStorage.setItem(BUFFER, JSON.stringify(f.slice(-MAX_BUFFER))); } catch { /* memory only */ }
}

/**
 * Tracker App for group leaders (T-TRK-1). Anonymous: a wristband code starts sharing the group's location.
 * Sharing stops when the leader stops it or when the whole group checks out.
 */
export function TrackerApp() {
  const [token, setToken] = useStored<string | null>('tt.trk.session', null);
  const [interval, setIntervalS] = useStored<number>('tt.trk.interval', 30);
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [stopped, setStopped] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [lastFix, setLastFix] = useState<Fix | null>(null);
  const [lastSent, setLastSent] = useState<string | null>(null);
  const [waiting, setWaiting] = useState(readBuffer().length);
  const [geoError, setGeoError] = useState<string | null>(null);
  const sending = useRef(false);

  const send = useCallback(async () => {
    if (!token || sending.current) return;
    const buf = readBuffer();
    if (buf.length === 0) return;
    sending.current = true;
    try {
      for (let i = 0; i < buf.length; i += 500) {
        await api('/app/v1/tracker/fixes', { method: 'POST', json: { fixes: buf.slice(i, i + 500) }, headers: { Authorization: `Bearer ${token}` } });
      }
      const sentIds = new Set(buf.map((f) => f.id));
      writeBuffer(readBuffer().filter((f) => !sentIds.has(f.id)));
      setLastSent(new Date().toISOString());
    } catch (e) {
      const p = (e as ApiError).problem;
      if (p.status === 401) {
        setToken(null);
        writeBuffer([]);
        setStopped(p.title);
      }
    } finally {
      sending.current = false;
      setWaiting(readBuffer().length);
    }
  }, [token, setToken]);

  // Take a position every `interval` seconds while sharing; keep the screen awake where the browser allows.
  useEffect(() => {
    if (!token) return;
    let lock: { release(): Promise<void> } | null = null;
    const nav = navigator as Navigator & { wakeLock?: { request(t: 'screen'): Promise<{ release(): Promise<void> }> }; getBattery?: () => Promise<{ level: number }> };
    nav.wakeLock?.request('screen').then((l) => { lock = l; }).catch(() => undefined);
    const take = () => navigator.geolocation.getCurrentPosition(async (pos) => {
      const battery = await nav.getBattery?.().then((b) => Math.round(b.level * 100)).catch(() => null);
      const fix: Fix = { id: uuid(), t: new Date(pos.timestamp).toISOString(), lon: pos.coords.longitude, lat: pos.coords.latitude, accuracy_m: Math.round(pos.coords.accuracy), battery_pct: battery ?? null };
      writeBuffer([...readBuffer(), fix]);
      setLastFix(fix);
      setGeoError(null);
      setWaiting(readBuffer().length);
      void send();
    }, (err) => setGeoError(err.code === err.PERMISSION_DENIED ? t('Location is blocked. Allow location for this page in your browser settings.') : t("Can't get a location right now. Trying again.")),
    { enableHighAccuracy: true, timeout: 20000, maximumAge: 10000 });
    take();
    const timer = window.setInterval(take, interval * 1000);
    const online = () => void send();
    window.addEventListener('online', online);
    return () => { window.clearInterval(timer); window.removeEventListener('online', online); void lock?.release().catch(() => undefined); };
  }, [token, interval, send]);

  async function start(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null); setStopped(null);
    try {
      const r = await api<{ session_token: string; interval_s: number }>('/app/v1/tracker/sessions', { method: 'POST', json: { credential_token: code } });
      setIntervalS(r.interval_s);
      setToken(r.session_token);
      setCode('');
    } catch (err) {
      const p = (err as ApiError).problem;
      setError(p.status === 0 ? t('No connection. Starting needs signal once; after that it keeps working offline.') : p.title);
    } finally {
      setBusy(false);
    }
  }

  async function stop() {
    setBusy(true);
    await send();
    await api('/app/v1/tracker/sessions/current', { method: 'DELETE', headers: { Authorization: `Bearer ${token}` } }).catch(() => undefined);
    setToken(null);
    writeBuffer([]);
    setStopped(t('You stopped sharing.'));
    setBusy(false);
  }

  const insecure = typeof window !== 'undefined' && !window.isSecureContext;
  if (!token) {
    return (
      <div className="mobile-page">
        <div className="stack">
          <LanguagePicker />
          <h1 className="text-title">{t("Share your group's location")}</h1>
          <p className="muted">{t("For group leaders. Your phone sends the group's position to the control room every 30 seconds while you trek. No name, number or account is needed.")}</p>
        </div>
        {stopped && <p className="notice" role="status">{stopped}</p>}
        {insecure && <p className="notice is-error" role="alert">{t('This page must be opened over https:// for the phone to share its location.')}</p>}
        <Card>
          <form className="stack" onSubmit={start}>
            <CodeField id="wristband" label={t('Your wristband code')} hint={t('Scan your wristband, or type the code printed on it')} value={code} onChange={setCode} />
            {error && <p className="notice is-error" role="alert">{error}</p>}
            <Button type="submit" variant="primary" block loading={busy} disabled={!code}>{t('Start sharing')}</Button>
          </form>
        </Card>
      </div>
    );
  }

  return (
    <div className="mobile-page">
      <div className="row-between">
        <h1 className="text-title">{t('Sharing location')}</h1>
        <Badge tone="ok" icon="check" solid>{t('On')}</Badge>
      </div>
      {geoError && <p className="notice is-error" role="alert">{geoError}</p>}
      <Card>
        <ul className="list">
          <li><span>{t('Last position')}</span><span className="text-data">{lastFix ? `${lastFix.lat.toFixed(5)}, ${lastFix.lon.toFixed(5)} (±${lastFix.accuracy_m} m)` : t('Waiting for GPS…')}</span></li>
          <li><span>{t('Last sent')}</span><span>{lastSent ? hhmm(lastSent) : t('Not yet')}</span></li>
          <li>
            <span>{t('Waiting to send')}</span>
            <span>{waiting === 0 ? <Badge tone="ok">{t('None')}</Badge> : <Badge tone="warning" icon="offline">{t('{n} saved on this phone', { n: waiting })}</Badge>}</span>
          </li>
        </ul>
      </Card>
      <p className="notice"><Icon name="info" /> {t('Keep this page open and the phone charged. Phones may pause location for web pages when the screen locks. Positions saved without signal are sent when signal returns.')}</p>
      <Button variant="secondary" block loading={busy} onClick={stop}>{t('Stop sharing')}</Button>
      <p className="muted text-small">{t('Sharing stops by itself when your whole group checks out.')}</p>
    </div>
  );
}
