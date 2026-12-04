import { useEffect } from 'react';
import { Badge, Button, Card, DashboardGrid, EmptyState, MetricCard } from '@trekker-tracker/ui';
import { siteUrl } from '../shared/api';
import { usePoll } from '../shared/hooks';
import type { AlertDto, Overview } from '../shared/types';
import { Updated } from '../shared/Updated';
import { alertAction, alertSummary } from './Alerts';
import { AlertCard } from '@trekker-tracker/ui';
import { NoFlyCard, ZonesCard } from './Zones';
import { StationMap } from '../shared/StationMap';
import type { MapDto } from '../shared/types';

export function OverviewPage({ siteId, go, onCount }: { siteId: string; go: (to: string) => void; onCount: (n: number) => void }) {
  const ov = usePoll<Overview>(siteUrl(siteId, '/overview'));
  const alerts = usePoll<AlertDto[]>(siteUrl(siteId, '/alerts'));
  const d = ov.data;
  const open = alerts.data ?? [];
  useEffect(() => onCount(open.length), [open.length, onCount]);
  const treks = new Map(d?.treks.map((t) => [t.id, t]) ?? []);

  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Today{d ? `, ${new Date(d.date).toLocaleDateString(undefined, { day: 'numeric', month: 'long' })}` : ''}</h1>
        <Updated at={ov.updatedAt} error={ov.error} />
      </div>
      <DashboardGrid>
        <MetricCard span="third" label="On the trail" value={d?.people.on_trail ?? '–'} loading={!d}
          caption={d ? `${d.people.checked_in} checked in, ${d.people.checked_out} out` : undefined} />
        <MetricCard span="third" label="Open alerts" value={d ? d.alerts.critical + d.alerts.warning + d.alerts.info : '–'} loading={!d}
          status={!d ? undefined : d.alerts.critical ? 'alert' : d.alerts.warning ? 'warning' : 'clear'}
          caption={d ? `${d.alerts.critical} critical, ${d.alerts.warning} warning` : undefined} />
        <MetricCard span="third" label="Open incidents" value={d?.incidents_open ?? '–'} loading={!d}
          status={!d ? undefined : d.incidents_open ? 'alert' : 'clear'} />

        <Card span="wide" title="Needs attention" loading={!alerts.data}
          actions={<Button variant="ghost" size="sm" onClick={() => go('alerts')}>All alerts</Button>}>
          {open.length === 0 ? (
            <EmptyState icon="check" title="No open alerts" text="New alerts appear here within 10 seconds." />
          ) : (
            <div className="stack">
              {open.slice(0, 3).map((a) => (
                <AlertCard key={a.id} alert={alertSummary(a)}
                  onAcknowledge={() => void alertAction(siteId, a, 'ack', go).then(alerts.reload)}
                  onEscalate={() => void alertAction(siteId, a, 'escalate', go)}
                  onDismiss={() => go('alerts')} />
              ))}
              {open.length > 3 && <p className="muted">{open.length - 3} more on the Alerts page.</p>}
            </div>
          )}
        </Card>

        <NoFlyCard siteId={siteId} />

        <MapCard siteId={siteId} />

        <ZonesCard siteId={siteId} />

        <Card span="full" title="Groups today" loading={!d} flush>
          {d && d.groups.length === 0 ? (
            <EmptyState icon="users" title="No groups checked in yet" text="Groups appear here once a guide checks them in." />
          ) : (
            <div className="table-wrap" tabIndex={0}>
              <table className="table">
                <thead><tr><th>Group</th><th>Trek</th><th>Company</th><th className="num">On trail</th><th className="num">Out</th><th className="num">People</th><th /></tr></thead>
                <tbody>
                  {d?.groups.map((g) => (
                    <tr key={g.id}>
                      <td><strong>{g.code}</strong>{g.parent_group_id && <span className="muted"> (split)</span>}</td>
                      <td>{treks.get(g.trek_id)?.route ?? '–'} <span className="muted">{treks.get(g.trek_id)?.start_time}</span></td>
                      <td>{g.company ?? g.partner_label ?? <span className="muted">Walk-in</span>}</td>
                      <td className="num">{g.on_trail}</td>
                      <td className="num">{g.checked_out}</td>
                      <td className="num">{g.trekkers} + {g.staff} staff</td>
                      <td>
                        <div className="row">
                          {g.direction === 'return' && <Badge tone="warning" icon="footprints">Turning back</Badge>}
                          {g.minors_present && <Badge tone="neutral">Minors</Badge>}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </DashboardGrid>
    </div>
  );
}

function MapCard({ siteId }: { siteId: string }) {
  const m = usePoll<MapDto>(siteUrl(siteId, '/map'), 10000);
  return (
    <Card span="full" title="Map" loading={!m.data}>
      {m.data && <StationMap siteId={siteId} map={m.data} height={520} />}
    </Card>
  );
}
