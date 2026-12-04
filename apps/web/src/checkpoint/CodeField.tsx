import { useCallback, useState } from 'react';
import { Button, TextField } from '@trekker-tracker/ui';
import { Scanner, canScan } from '../shared/Scanner';
import { canTap, readTag } from './nfc';
import { t } from '../shared/i18n';

/** One wristband code: scan with the camera, tap an NFC tag (Android Chrome), or type it. */
export function CodeField({ id, label, value, onChange, hint }: { id: string; label: string; value: string; onChange: (v: string) => void; hint?: string }) {
  const [scanning, setScanning] = useState(false);
  const onCode = useCallback((c: string) => { onChange(c); setScanning(false); }, [onChange]);
  const [tapping, setTapping] = useState<AbortController | null>(null);
  const [tapMsg, setTapMsg] = useState<string | null>(null);
  async function tap() {
    if (tapping) { tapping.abort(); setTapping(null); setTapMsg(null); return; }
    const ac = new AbortController();
    setTapping(ac); setTapMsg(t('Hold the wristband against the back of the phone.'));
    try { onChange(await readTag(ac.signal)); setTapMsg(null); }
    catch (e) { if (!ac.signal.aborted) setTapMsg((e as Error).name === 'NotAllowedError' ? t('NFC is not allowed. Allow it in the browser settings, or type the code.') : t("Couldn't read the tag. Try again or type the code.")); }
    finally { ac.abort(); setTapping(null); }
  }
  return (
    <div className="stack">
      <div className="code-row">
        <TextField id={id} label={label} hint={hint} mono value={value} autoComplete="off" autoCapitalize="off"
          onChange={(e) => onChange(e.target.value.trim())} />
        {canScan() && <Button icon="crosshair" onClick={() => setScanning(!scanning)}>{t('Scan')}</Button>}
        {canTap() && <Button icon="radio" onClick={tap} aria-pressed={!!tapping}>{tapping ? t('Stop') : t('Tap')}</Button>}
      </div>
      {tapMsg && <p className="muted text-small" role="status">{tapMsg}</p>}
      {scanning && <Scanner onCode={onCode} onClose={() => setScanning(false)} />}
    </div>
  );
}

export function Counter({ id, label, value, onChange, min = 0, max = 500 }: { id: string; label: string; value: number; onChange: (n: number) => void; min?: number; max?: number }) {
  return (
    <div className="stack">
      <span className="field-label" id={`${id}-label`}>{label}</span>
      <div className="counter" role="group" aria-labelledby={`${id}-label`}>
        <Button aria-label={t('Fewer: {label}', { label })} onClick={() => onChange(Math.max(min, value - 1))} disabled={value <= min}>−</Button>
        <output id={id} aria-live="polite">{value}</output>
        <Button aria-label={t('More: {label}', { label })} onClick={() => onChange(Math.min(max, value + 1))} disabled={value >= max}>+</Button>
      </div>
    </div>
  );
}
