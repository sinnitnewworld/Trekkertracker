import { useCallback, useState } from 'react';
import { Button, TextField } from '@trekker-tracker/ui';
import { Scanner, canScan } from '../shared/Scanner';

/** One wristband code: scan with the camera or type it. */
export function CodeField({ id, label, value, onChange, hint }: { id: string; label: string; value: string; onChange: (v: string) => void; hint?: string }) {
  const [scanning, setScanning] = useState(false);
  const onCode = useCallback((c: string) => { onChange(c); setScanning(false); }, [onChange]);
  return (
    <div className="stack">
      <div className="code-row">
        <TextField id={id} label={label} hint={hint} mono value={value} autoComplete="off" autoCapitalize="off"
          onChange={(e) => onChange(e.target.value.trim())} />
        {canScan() && <Button icon="crosshair" onClick={() => setScanning(!scanning)}>Scan</Button>}
      </div>
      {scanning && <Scanner onCode={onCode} onClose={() => setScanning(false)} />}
    </div>
  );
}

export function Counter({ id, label, value, onChange, min = 0, max = 500 }: { id: string; label: string; value: number; onChange: (n: number) => void; min?: number; max?: number }) {
  return (
    <div className="stack">
      <span className="field-label" id={`${id}-label`}>{label}</span>
      <div className="counter" role="group" aria-labelledby={`${id}-label`}>
        <Button aria-label={`Fewer: ${label}`} onClick={() => onChange(Math.max(min, value - 1))} disabled={value <= min}>−</Button>
        <output id={id} aria-live="polite">{value}</output>
        <Button aria-label={`More: ${label}`} onClick={() => onChange(Math.min(max, value + 1))} disabled={value >= max}>+</Button>
      </div>
    </div>
  );
}
