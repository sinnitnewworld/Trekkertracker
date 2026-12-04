import { Icon } from '@trekker-tracker/ui';
import type { ApiError } from './api';
import { hhmm } from './hooks';
import { t } from './i18n';

/** Honest freshness line: when the screen last loaded, and whether the latest refresh failed. */
export function Updated({ at, error }: { at: Date | null; error: ApiError | null }) {
  if (error && error.problem.status === 0) {
    return (
      <p className="notice is-error" role="status">
        <Icon name="offline" /> {t("Can't reach the field station. Showing what was loaded at {time}.", { time: hhmm(at) })}
      </p>
    );
  }
  if (error) return <p className="notice is-error" role="status">{error.problem.title}</p>;
  return <p className="muted text-small" role="status">{at ? t('Updated {time}', { time: hhmm(at) }) : t('Loading…')}</p>;
}
