import { useState } from 'react';
import { Button, Card, TextField } from '@trekker-tracker/ui';
import { ApiError, api } from './api';
import type { Me } from './types';

export function Login({ onDone }: { onDone: (me: Me) => void }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [totp, setTotp] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onDone(await api<Me>('/app/v1/session/login', { method: 'POST', json: { username, password, totp } }));
    } catch (err) {
      setError((err as ApiError).problem.title);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="center-page">
      <form className="narrow stack-lg" onSubmit={submit}>
        <div className="stack">
          <h1 className="text-display">Trekker Tracker</h1>
          <p className="muted">Log in to the control room.</p>
        </div>
        <Card>
          <div className="stack">
            <TextField id="username" label="Username" autoComplete="username" value={username}
              onChange={(e) => setUsername(e.target.value)} required />
            <TextField id="password" label="Password" type="password" autoComplete="current-password" value={password}
              onChange={(e) => setPassword(e.target.value)} required />
            <TextField id="totp" label="Code from your authenticator app" inputMode="numeric" autoComplete="one-time-code"
              mono value={totp} onChange={(e) => setTotp(e.target.value.replace(/\D/g, ''))} maxLength={8} required />
            {error && <p className="notice is-error" role="alert">{error}</p>}
            <Button type="submit" variant="primary" loading={busy} block>Log in</Button>
          </div>
        </Card>
      </form>
    </div>
  );
}
