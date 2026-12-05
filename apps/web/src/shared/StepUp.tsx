import { useRef, useState } from 'react';
import { Button, TextField } from '@trekker-tracker/ui';
import { ApiError, api } from './api';

/** Settings changes, exports and approvals need a fresh authenticator code (T-ROLE-4). `run(fn)` tries the action;
 * if the server asks for a fresh code, the prompt appears, and the action runs again once the code is accepted.
 * The prompt is a form: render it outside any other form (a form inside a form is ignored by the browser). */
export function useStepUp() {
  const [asking, setAsking] = useState(false);
  const [code, setCode] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ fn: () => Promise<unknown>; resolve: (v: unknown) => void; reject: (e: unknown) => void } | null>(null);

  async function run<T>(fn: () => Promise<T>): Promise<T> {
    try {
      return await fn();
    } catch (e) {
      if ((e as ApiError).problem?.code !== 'step_up_required') throw e;
      setAsking(true); setCode(''); setErr(null);
      return new Promise<T>((resolve, reject) => { pending.current = { fn, resolve: resolve as (v: unknown) => void, reject }; });
    }
  }

  async function confirm(e: React.FormEvent) {
    e.preventDefault();
    if (!pending.current) return;
    setBusy(true); setErr(null);
    try {
      await api('/app/v1/session/stepup', { method: 'POST', json: { totp: code } });
    } catch {
      setErr("That code didn't work. Check the time on your phone and try the newest code.");
      setBusy(false);
      return;
    }
    const p = pending.current;
    pending.current = null;
    setAsking(false); setBusy(false);
    try { p.resolve(await p.fn()); } catch (x) { p.reject(x); }
  }

  function cancel() {
    pending.current?.reject(new ApiError({ status: 0, code: 'cancelled', title: 'Cancelled' }));
    pending.current = null;
    setAsking(false);
  }

  const prompt = asking ? (
    <form className="stack panel" onSubmit={confirm} aria-label="Confirm it's you">
      <p className="text-body-strong">Confirm it's you</p>
      <p className="muted text-small">This change needs a fresh code from your authenticator app.</p>
      <TextField id="stepup-code" label="Code from your authenticator app" inputMode="numeric" autoComplete="one-time-code" mono
        value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} error={err ?? undefined} />
      <div className="row">
        <Button type="submit" variant="primary" loading={busy} disabled={code.length !== 6}>Confirm</Button>
        <Button variant="ghost" onClick={cancel}>Cancel</Button>
      </div>
    </form>
  ) : null;

  return { run, prompt };
}

/** Plain words for an error, quiet when the person cancelled. */
export function errorText(e: unknown): string | null {
  const p = (e as ApiError).problem;
  if (!p || p.code === 'cancelled') return null;
  const first = p.errors?.[0]?.message;
  return first ? `${p.title}: ${first}` : String(p.detail ?? p.title);
}
