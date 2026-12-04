import { useState } from 'react';
import { Badge, Button, Card, DashboardGrid, EmptyState, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, usePoll } from '../shared/hooks';
import { LiveVideo } from '../shared/LiveVideo';
import type { DroneDto, Instruction, PatrolDto, QueueRow } from '../shared/types';
import { Updated } from '../shared/Updated';

const STATUS_LABEL: Record<string, string> = {
  alert: 'Alert', warning: 'Fewer seen', stale: 'Check overdue', clear: 'Clear', unknown: 'Not checked yet',
  aerial_unavailable: 'No drone check',
};

/** Drones page: live patrols with video and AI boxes, the planner's queue, and the site's drones. */
export function DronesPage({ siteId, canEdit }: { siteId: string; canEdit: boolean }) {
  const patrols = usePoll<PatrolDto[]>(siteUrl(siteId, '/patrols?active=true'), 4000);
  const queue = usePoll<QueueRow[]>(siteUrl(siteId, '/planner/queue'), 15000);
  const drones = usePoll<DroneDto[]>(siteUrl(siteId, '/drones'), 60000);
  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Drones</h1>
        <Updated at={patrols.updatedAt} error={patrols.error} />
      </div>
      <DashboardGrid>
        {patrols.data && patrols.data.length === 0 && (
          <Card span="full" title="Live patrols">
            <EmptyState icon="drone" title="No drone in the air" text="Pilots start a patrol on the pilot page (/pilot.html). GPS and checkpoint checks continue without drones." />
          </Card>
        )}
        {patrols.data?.map((p) => <PatrolCard key={p.id} siteId={siteId} patrol={p} />)}
        <Card span="third" title="Next zones to check" loading={!queue.data} flush>
          {queue.data && queue.data.length === 0 ? <EmptyState icon="check" title="Nothing to check" text="No zone can be checked by drone right now." /> : (
            <div className="table-wrap" tabIndex={0}>
              <table className="table">
                <thead><tr><th>Zone</th><th>Status</th><th className="num">Expected</th></tr></thead>
                <tbody>
                  {queue.data?.slice(0, 8).map((z) => (
                    <tr key={z.zone_id}><td>{z.label}</td><td>{STATUS_LABEL[z.status] ?? z.status}</td><td className="num">{z.expected}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <Card span="wide" title="Drones at this site" loading={!drones.data} flush>
          {drones.data && drones.data.length === 0 ? <EmptyState icon="drone" title="No drones yet" text={canEdit ? 'Add one below.' : 'The site lead adds drones.'} /> : (
            <div className="table-wrap" tabIndex={0}>
              <table className="table">
                <thead><tr><th>Drone</th><th>Positions</th><th>Registration</th><th>Weather limits</th></tr></thead>
                <tbody>
                  {drones.data?.map((d) => (
                    <tr key={d.id}>
                      <td><strong>{d.label}</strong><br /><span className="muted text-small">{d.model}, up to {d.max_flight_min} min</span></td>
                      <td>{d.placement === 'georeferenced' ? 'Exact after .SRT upload' : 'Approximate'}</td>
                      <td>{d.category === 'nano' ? <span className="muted">Not needed (nano)</span>
                        : d.registration_valid ? <Badge tone="ok">{d.registration_ref}</Badge> : <Badge tone="alert">Missing or expired</Badge>}</td>
                      <td className="text-small">Wind ≤ {d.limits.max_wind_ms} m/s, {d.limits.min_temp_c}–{d.limits.max_temp_c} °C, {d.limits.rain === 'none' ? 'no rain' : 'light rain'}
                        {!d.limits_verified && <><br /><span className="muted">Cautious defaults: copy from the manual</span></>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        {canEdit && <AddDrone siteId={siteId} onDone={drones.reload} />}
      </DashboardGrid>
    </div>
  );
}

function PatrolCard({ siteId, patrol }: { siteId: string; patrol: PatrolDto }) {
  const live = patrol.video_sources.find((v) => v.kind.startsWith('live') || v.kind === 'window');
  const next = usePoll<{ instruction: Instruction | null }>(siteUrl(siteId, `/planner/next?patrol_id=${patrol.id}`), 5000);
  const ins = next.data?.instruction;
  const [error, setError] = useState<string | null>(null);
  const b = patrol.battery;
  return (
    <Card span="wide" title={`${patrol.drone.label} · ${patrol.pilot ?? 'pilot'}`}
      actions={<span className="muted text-small">since {hhmm(patrol.started_at)}{patrol.observer_name ? ` · observer ${patrol.observer_name}` : ''}</span>}>
      <div className="stack">
        {live ? <LiveVideo siteId={siteId} source={live} /> : <p className="muted">No live video source.</p>}
        {live?.kind === 'window' && live.status !== 'live' && (
          <p className="notice">Video comes from <code>{live.capture_input}</code> on this station. Start it with:{' '}
            <code className="mono">tt-vision capture --source {live.id}</code></p>
        )}
        <div className="row" style={{ flexWrap: 'wrap' }}>
          {b && <Badge tone={b.return_now ? 'alert' : b.minutes_left < 8 ? 'warning' : 'neutral'} icon="battery">About {Math.floor(b.minutes_left)} min battery{b.cold ? ' (cold)' : ''}</Badge>}
          {patrol.conditions?.wind_ms != null && <Badge tone="neutral">Wind {patrol.conditions.wind_ms} m/s, {patrol.conditions.temp_c} °C</Badge>}
        </div>
        {ins ? (
          <div className="row-between" style={{ flexWrap: 'wrap' }}>
            <p><strong>{ins.status === 'scanning' ? 'Scanning' : 'Next'}: {ins.zone}</strong>, {Math.round(ins.alt_m)} m, {ins.expected_total} expected</p>
            {ins.status === 'issued' && (
              <Button variant="primary" onClick={async () => {
                setError(null);
                try { await api(siteUrl(siteId, `/planner/instructions/${ins.instruction_id}/start`), { method: 'POST', json: { at_instructed_point: true } }); void next.reload(); }
                catch (e) { setError((e as ApiError).problem.title); }
              }}>Start scan for the pilot</Button>
            )}
          </div>
        ) : next.data && <p className="muted">No zone to check right now.</p>}
        {error && <p className="notice is-error">{error}</p>}
      </div>
    </Card>
  );
}

function AddDrone({ siteId, onDone }: { siteId: string; onDone: () => void }) {
  const models = usePoll<{ models: string[] }>(siteUrl(siteId, '/drone-models'), 600000);
  const [label, setLabel] = useState('');
  const [model, setModel] = useState('Potensic Atom 2');
  const [uin, setUin] = useState('');
  const [until, setUntil] = useState('');
  const [error, setError] = useState<string | null>(null);
  return (
    <Card span="third" title="Add a drone">
      <form className="stack" onSubmit={async (e) => {
        e.preventDefault(); setError(null);
        try {
          await api(siteUrl(siteId, '/drones'), { method: 'POST', json: { label, model, registration_ref: uin || null, permission_valid_until: until ? new Date(until).toISOString() : null } });
          setLabel(''); setUin(''); setUntil(''); onDone();
        } catch (err) { setError((err as ApiError).problem.title); }
      }}>
        <TextField id="drone-label" label="Name" value={label} onChange={(e) => setLabel(e.target.value)} required />
        <label className="field-label">Model
          <select aria-label="Model" className="select" value={model} onChange={(e) => setModel(e.target.value)}>
            {(models.data?.models ?? ['Potensic Atom 2', 'DJI Avata 360']).map((m) => <option key={m}>{m}</option>)}
          </select>
        </label>
        <TextField id="drone-uin" label="Registration (UIN), micro class and above" value={uin} onChange={(e) => setUin(e.target.value)} />
        <TextField id="drone-until" label="Registration valid until" type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
        {error && <p className="notice is-error">{error}</p>}
        <Button type="submit">Add drone</Button>
      </form>
    </Card>
  );
}
