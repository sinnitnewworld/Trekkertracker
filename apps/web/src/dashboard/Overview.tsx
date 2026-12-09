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
import type { MapDto, PatrolDto } from '../shared/types';
import { LiveVideo } from '../shared/LiveVideo';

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
        <MetricCard span="third" label="On the trail" value={d ? d.people.on_trail + (d.people.staff_on_trail ?? 0) : '–'} loading={!d}
          caption={d ? `${d.people.staff_on_trail ? `Including ${d.people.staff_on_trail} staff · ` : ''}${d.people.checked_in} checked in, ${d.people.checked_out} out` : undefined} />
        <MetricCard span="third" label="Open alerts" value={d ? d.alerts.critical + d.alerts.warning + d.alerts.info : '–'} loading={!d}
          status={!d ? undefined : d.alerts.critical ? 'alert' : d.alerts.warning ? 'warning' : 'clear'}
          caption={d ? `${d.alerts.critical} critical, ${d.alerts.warning} warning` : undefined} />
        <MetricCard span="third" label="Open incidents" value={d?.incidents_open ?? '–'} loading={!d}
          status={!d ? undefined : d.incidents_open ? 'alert' : 'clear'} />

        {/* The control room on one screen: the map large, with the drone's live view and what needs attention beside
            it. On a tablet or phone the side column comes first, so alerts are seen before the map. */}
        <MapCard siteId={siteId} />

        <div className="tt-span-third stack control-side">
          <Card title="Needs attention" loading={!alerts.data}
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
                {open.length > 3 && (
                  <Button variant="secondary" onClick={() => go('alerts')}>{open.length - 3} more alert{open.length > 4 ? 's' : ''}</Button>
                )}
              </div>
            )}
          </Card>
          <LiveDroneCard siteId={siteId} go={go} />
        </div>

        <ZonesCard siteId={siteId} />
        <NoFlyCard siteId={siteId} />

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
    <Card span="wide" title="Map" loading={!m.data} className="control-map">
      {m.data && <StationMap siteId={siteId} map={m.data} height={600} />}
    </Card>
  );
}

/** The drone in the air right now: its live view with the AI boxes, battery and the zone it checks next. */
function LiveDroneCard({ siteId, go }: { siteId: string; go: (to: string) => void }) {
  const patrols = usePoll<PatrolDto[]>(siteUrl(siteId, '/patrols?active=true'), 4000);
  const list = patrols.data ?? [];
  const p = list[0];
  const live = p?.video_sources.find((v) => v.kind.startsWith('live') || v.kind === 'window');
  const b = p?.battery;
  return (
    <Card title={p ? `Live: ${p.drone.label}` : 'Drone'} loading={!patrols.data}
      actions={<Button variant="ghost" size="sm" onClick={() => go('drones')}>Drones</Button>}>
      {!p ? (
        <p className="muted">No drone in the air. Check-ins and GPS keep working without one.</p>
      ) : (
        <div className="stack">
          {live ? <LiveVideo siteId={siteId} source={live} /> : <p className="muted">No live video from this drone.</p>}
          <div className="row" style={{ flexWrap: 'wrap' }}>
            {p.pilot && <Badge tone="neutral">Pilot {p.pilot}</Badge>}
            {b && <Badge tone={b.return_now ? 'alert' : b.minutes_left < 8 ? 'warning' : 'neutral'} icon="battery">
              {b.return_now ? 'Return now' : `About ${Math.floor(b.minutes_left)} min battery`}</Badge>}
          </div>
          {list.length > 1 && <p className="muted text-small">{list.length - 1} more drone{list.length > 2 ? 's' : ''} in the air: see Drones.</p>}
        </div>
      )}
    </Card>
  );
}
