import { useEffect, useRef, useState } from 'react';
import { Button, Icon } from '@trekker-tracker/ui';
import { siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import type { AttentionItem } from '../shared/types';

/** Two-tone alert sound. Browsers only allow sound after the person has clicked on the page once. */
function useBeep() {
  const ctx = useRef<AudioContext | null>(null);
  const [allowed, setAllowed] = useState(false);
  useEffect(() => {
    const unlock = () => {
      try {
        ctx.current ??= new AudioContext();
        void ctx.current.resume().then(() => setAllowed(ctx.current?.state === 'running'));
      } catch { /* no audio */ }
    };
    window.addEventListener('pointerdown', unlock);
    window.addEventListener('keydown', unlock);
    return () => { window.removeEventListener('pointerdown', unlock); window.removeEventListener('keydown', unlock); };
  }, []);
  const beep = (loud: boolean) => {
    const c = ctx.current;
    if (!c || c.state !== 'running') return;
    [0, 0.25].forEach((delay, i) => {
      const o = c.createOscillator();
      const g = c.createGain();
      o.frequency.value = i ? 660 : 880;
      g.gain.value = loud ? 0.4 : 0.12;
      o.connect(g).connect(c.destination);
      o.start(c.currentTime + delay);
      o.stop(c.currentTime + delay + 0.18);
    });
  };
  return { beep, allowed };
}

/**
 * Attention escalation (T-EDGE-5): a sound when an alert opens, a louder sound and a full-width banner after a
 * minute, and a note once the backup has been paged. Acknowledging the alert stops all of it.
 */
export function AttentionBanner({ siteId, go }: { siteId: string; go: (to: string) => void }) {
  const { data } = usePoll<AttentionItem[]>(siteUrl(siteId, '/attention'), 2000); // 2 s: part of the 5 s detection-to-operator budget (T-ALT-2)
  const { beep, allowed } = useBeep();
  const items = data ?? [];
  const urgent = items.filter((i) => i.stage !== 'sound');
  const key = items.map((i) => `${i.alert_id}:${i.stage}`).join(',');
  useEffect(() => {
    if (items.length) beep(urgent.length > 0);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!items.length) return null;
  return (
    <div className="attention" role="alert">
      <div className="row-between">
        <span>
          <Icon name="siren" size={20} />{' '}
          <strong>{items.length} {items.length === 1 ? 'alert is' : 'alerts are'} not acknowledged</strong>
          {urgent.some((i) => i.stage === 'paged') ? ': the backup has been paged.' : urgent.length ? '. The backup is paged at 3 minutes.' : '.'}
        </span>
        <Button variant="secondary" size="sm" onClick={() => go('alerts')}>Go to alerts</Button>
      </div>
      {/* Same line either way, so turning sound on never moves the page under the person's click. */}
      <p className="text-small">{allowed ? 'Alert sounds are on.' : 'Click anywhere on the page once to turn on alert sounds.'}</p>
    </div>
  );
}

/** For staff on the duty roster: shows a page sent to them as backup. */
export function MyPages({ siteId, go }: { siteId: string; go: (to: string) => void }) {
  const { data } = usePoll<{ id: string; text: string }[]>(siteUrl(siteId, '/attention/mine'), 10000);
  if (!data?.length) return null;
  return (
    <div className="attention" role="alert">
      <div className="row-between">
        <strong><Icon name="bell" size={20} /> You were paged: {data[0].text}</strong>
        <Button variant="secondary" size="sm" onClick={() => go('alerts')}>Open alerts</Button>
      </div>
    </div>
  );
}
