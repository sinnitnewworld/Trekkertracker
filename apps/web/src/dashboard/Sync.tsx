import { Badge } from '@trekker-tracker/ui';
import { usePoll } from '../shared/hooks';
import { when } from '../shared/when';

interface SyncStatus {
  role: 'field' | 'cloud' | 'camp';
  state?: 'online' | 'offline' | 'not_set_up';
  queued?: number;
  oldest_unsent_s?: number | null;
  files_waiting?: number;
  parked?: number;
  last_ok_at?: string | null;
  last_error?: string | null;
  nodes?: { node: string; last_seen_at: string | null; heartbeat: { queued?: number } | null }[];
}

function age(s: number): string {
  if (s < 90) return `${Math.max(1, Math.round(s / 60))} min`;
  if (s < 5400) return `${Math.round(s / 60)} min`;
  if (s < 172800) return `${Math.round(s / 3600)} h`;
  return `${Math.round(s / 86400)} days`;
}

/** Cloud sync state in the top bar (T-SYNC-8): online, offline with what's waiting, or not set up. */
export function SyncStatusChip({ siteId }: { siteId: string }) {
  const { data } = usePoll<SyncStatus>(`/app/v1/sites/${siteId}/sync`, 20000);
  if (!data || data.role === 'cloud') return null;
  const waiting = (data.queued ?? 0) + (data.files_waiting ?? 0);
  const title = [
    data.last_ok_at ? `Last synced ${when(data.last_ok_at)}` : 'Not synced yet',
    data.files_waiting ? `${data.files_waiting} evidence files waiting` : '',
    data.parked ? `${data.parked} records need review` : '',
    data.last_error ? `Last problem: ${data.last_error}` : '',
  ].filter(Boolean).join('\n');
  if (data.state === 'not_set_up') {
    return <span title="This field station has no cloud link configured. Everything works on site."><Badge tone="neutral" icon="offline">Cloud link not set up</Badge></span>;
  }
  if (data.state === 'online' && waiting === 0) {
    return <span title={title}><Badge tone="ok" icon="sync">Cloud: up to date</Badge></span>;
  }
  const oldest = data.oldest_unsent_s != null ? ` · oldest ${age(data.oldest_unsent_s)}` : '';
  return (
    <span title={title}>
      <Badge tone={data.state === 'online' ? 'neutral' : 'warning'} icon={data.state === 'online' ? 'sync' : 'offline'}>
        {data.state === 'online' ? 'Syncing' : 'Cloud offline'} · {waiting} waiting{oldest}
      </Badge>
    </span>
  );
}
