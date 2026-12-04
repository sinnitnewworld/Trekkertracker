import { useState } from 'react';
import { Button, Card } from '@trekker-tracker/ui';
import { newWristbandCode, uuid } from '../shared/api';
import { CodeField } from './CodeField';
import type { DayPack } from './types';
import { t } from '../shared/i18n';

/** A lost or damaged wristband (E-ID-3): find the person by their code, give a new band; the old one stops working.
 * Saved on the phone and sent when there's a connection. */
export function ReplaceForm({ pack, add }: { pack: DayPack; add: (url: string, body: unknown, label: string) => void }) {
  const [code, setCode] = useState('');
  const [band, setBand] = useState('');
  const [done, setDone] = useState<string | null>(null);
  const norm = code.trim().toUpperCase();
  const known = pack.trekkers.find((t) => t.code.toUpperCase() === norm && t.status !== 'checked_out');
  function submit(e: React.FormEvent) {
    e.preventDefault();
    add('/credentials/replace', { id: uuid(), short_code: known?.code ?? norm, kind: 'qr', token: band }, t('New wristband for {code}', { code: known?.code ?? norm }));
    setDone(t('Saved: {code} has a new wristband. The old one stops working once this is sent.', { code: known?.code ?? norm }));
    setCode(''); setBand('');
  }
  return (
    <Card title={t('Replace a wristband')}>
      <form className="stack" onSubmit={submit}>
        {done && <p className="notice is-ok" role="status">{done}</p>}
        <p className="muted text-small">{t("For a band that's lost or won't scan. Ask the person for their code (printed on the band or the group's list), like T-12.")}</p>
        <CodeField id="replace-person" label={t("Person's code")} value={code} onChange={(v) => { setCode(v); setDone(null); }} />
        {norm && !known && <p className="notice" role="status">{t("Not on this phone's day list. It will still be sent; the station checks it.")}</p>}
        <CodeField id="replace-band" label={t('New wristband')} hint={t('Scan the new band, or use a new code and write it on the band')} value={band} onChange={setBand} />
        <div className="row wrap">
          <Button onClick={() => setBand(newWristbandCode())}>{t('Use a new code')}</Button>
          <Button type="submit" variant="primary" disabled={!norm || band.length < 16}>{t('Give the new wristband')}</Button>
        </div>
      </form>
    </Card>
  );
}
