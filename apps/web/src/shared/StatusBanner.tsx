import { SystemBanner, type DegradationLevel } from '@trekker-tracker/ui';
import { siteUrl } from './api';
import { usePoll } from './hooks';
import { t } from './i18n';

interface Status {
  level: DegradationLevel;
  reasons: string[];
  sync: { online: boolean; queued: number; oldest_s: number | null; configured: boolean } | null;
  server_time: string;
}

/** The one line at the top of every operator screen: what still works right now (T-OPS-4, levels L0–L4).
 * If the station can't be reached at all, this device says so itself and points to the paper pack. */
export function StatusBanner({ siteId }: { siteId: string }) {
  const { data, error, updatedAt } = usePoll<Status>(siteUrl(siteId, '/status'), 20000);
  if (error && error.problem.status === 0) {
    const at = updatedAt ? ` ${t('Last reached at {time}.', { time: updatedAt.toTimeString().slice(0, 5) })}` : '';
    return <SystemBanner level="L4" reasons={[`${t("This screen can't reach the field station.")}${at}`]} />;
  }
  if (!data) return null;
  const reasons = [...data.reasons];
  // This device's clock: times on screen and scan times depend on it (E-OPS clock drift).
  const drift = (Date.now() - new Date(data.server_time).getTime()) / 1000;
  if (Math.abs(drift) > 90) reasons.push(t(drift > 0 ? "This device's clock is {n} min ahead" : "This device's clock is {n} min behind", { n: Math.round(Math.abs(drift) / 60) }));
  const sync = data.sync?.configured ? { online: data.sync.online, queued: data.sync.queued, oldestMin: data.sync.oldest_s != null ? Math.round(data.sync.oldest_s / 60) : undefined } : undefined;
  return <SystemBanner level={data.level} reasons={reasons} sync={sync} />;
}
