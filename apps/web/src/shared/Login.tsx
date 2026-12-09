import { useState } from 'react';
import { Button, Card, TextField } from '@trekker-tracker/ui';
import { ApiError, api } from './api';
import type { Me } from './types';
import { t } from './i18n';
import { LanguagePicker } from './Language';

/** `languages`: show the language switch (the phone screens). */
export function Login({ onDone, languages = false }: { onDone: (me: Me) => void; languages?: boolean }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [totp, setTotp] = useState('');
  // Username and password are enough (D76). The code box shows only if this station also asks for it at login.
  const [needCode, setNeedCode] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onDone(await api<Me>('/app/v1/session/login', { method: 'POST', json: { username, password, totp: needCode ? totp : null } }));
    } catch (err) {
      const { code, title } = (err as ApiError).problem;
      if (code === 'code_required') setNeedCode(true);
      setError(title);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="center-page">
      <form className="narrow stack-lg" onSubmit={submit}>
        <div className="stack">
          {languages && <LanguagePicker />}
          <h1 className="text-display">Trekker Tracker</h1>
          <p className="muted">{t('Log in to the control room.')}</p>
        </div>
        <Card>
          <div className="stack">
            <TextField id="username" label={t('Username')} autoComplete="username" value={username}
              onChange={(e) => setUsername(e.target.value)} required />
            <TextField id="password" label={t('Password')} type="password" autoComplete="current-password" value={password}
              onChange={(e) => setPassword(e.target.value)} required />
            {needCode && (
              <TextField id="totp" label={t('Code from your authenticator app')} inputMode="numeric" autoComplete="one-time-code"
                mono value={totp} onChange={(e) => setTotp(e.target.value.replace(/\D/g, ''))} maxLength={8} required />
            )}
            {error && <p className="notice is-error" role="alert">{error}</p>}
            <Button type="submit" variant="primary" loading={busy} block>{t('Log in')}</Button>
          </div>
        </Card>
        <p className="muted"><a href="/guides/">{t('Step-by-step guides (in English)')}</a></p>
      </form>
    </div>
  );
}
