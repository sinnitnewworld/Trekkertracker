import { useCallback, useEffect, useState } from 'react';
import { Badge, Button, Card, EmptyState, Skeleton, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, usePoll, useStored } from '../shared/hooks';
import { Login } from '../shared/Login';
import type { DroneDto, Instruction, Me, NoFly, PatrolDto, PatrolStart, SiteRef, UploadDto } from '../shared/types';
import { NO_DRONE_REASON } from '../shared/types';
import { tusUpload } from '../shared/tus';

/** Pilot web page (T-TD-10): start a patrol, follow the next instruction, press Start scan, upload footage.
 *  Works on a phone, tablet or laptop over the site Wi-Fi. */
export function PilotApp() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [sites, setSites] = useState<SiteRef[] | null>(null);
  const load = useCallback(async () => {
    try {
      setMe(await api<Me>('/app/v1/session/me'));
      setSites(await api<SiteRef[]>('/app/v1/session/sites'));
    } catch { setMe(null); }
  }, []);
  useEffect(() => void load(), [load]);
  if (me === undefined) return <div className="center-page"><div className="narrow"><Skeleton lines={4} /></div></div>;
  if (me === null) return <Login onDone={() => void load()} />;
  if (!sites) return null;
  if (sites.length === 0) return <div className="center-page"><Card><EmptyState title="No site" text="Ask the site lead for a pilot role." /></Card></div>;
  return <Pilot site={sites[0]} onLogout={async () => { await api('/app/v1/session/logout', { method: 'POST' }).catch(() => 0); setMe(null); }} />;
}

function Pilot({ site, onLogout }: { site: SiteRef; onLogout: () => void }) {
  const [started, setStarted] = useStored<PatrolStart | null>(`tt.pilot.${site.id}`, null);
  const patrols = usePoll<PatrolDto[]>(siteUrl(site.id, '/patrols?active=true'), 5000);
  const noFly = usePoll<{ active: NoFly | null }>(siteUrl(site.id, '/no-fly'), 10000);
  const mine = patrols.data?.find((p) => p.id === started?.patrol_id);
  const ended = patrols.data && started && !mine;

  return (
    <div className="mobile-page stack-lg">
      <header className="row-between">
        <div>
          <h1 className="text-title">Pilot</h1>
          <p className="muted">{site.name}</p>
        </div>
        <Button variant="ghost" onClick={onLogout}>Log out</Button>
      </header>
      {noFly.data?.active && (
        <div className="attention" role="alert">
          <strong>No flying: {NO_DRONE_REASON[noFly.data.active.reason]}.</strong> Land now and wait for the control room.
          {noFly.data.active.note ? ` ${noFly.data.active.note}` : ''}
        </div>
      )}
      {!started || ended ? (
        <>
          {ended && <p className="notice">The patrol has ended.</p>}
          <StartPatrol siteId={site.id} onStarted={(s) => { setStarted(s); void patrols.reload(); }} />
        </>
      ) : !mine ? <Skeleton lines={5} /> : (
        <Flying siteId={site.id} start={started} patrol={mine} reload={patrols.reload}
          onEnd={async () => {
            await api(siteUrl(site.id, `/patrols/${mine.id}/end`), { method: 'POST' }).catch(() => 0);
            setStarted(null); void patrols.reload();
          }} />
      )}
    </div>
  );
}

function StartPatrol({ siteId, onStarted }: { siteId: string; onStarted: (s: PatrolStart) => void }) {
  const drones = usePoll<DroneDto[]>(siteUrl(siteId, '/drones'), 60000);
  const pilot = usePoll<{ name: string; rpc_ref: string | null; valid_until: string | null }>(siteUrl(siteId, '/pilots/me'), 60000);
  const [droneId, setDroneId] = useState('');
  const [video, setVideo] = useState<'stream' | 'capture'>('stream');
  const [capture, setCapture] = useState('avfoundation:0');
  const [observer, setObserver] = useState('');
  const [goggles, setGoggles] = useState(false);
  const [battery, setBattery] = useState('');
  const [rain, setRain] = useState('none');
  const [wind, setWind] = useState('');
  const [temp, setTemp] = useState('');
  const [rpc, setRpc] = useState('');
  const [rpcUntil, setRpcUntil] = useState('');
  const [error, setError] = useState<{ title: string; detail?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const d = drones.data?.find((x) => x.id === droneId) ?? (drones.data?.length === 1 ? drones.data[0] : undefined);
  const needsCert = d && d.category !== 'nano';
  const certOk = pilot.data?.rpc_ref && pilot.data.valid_until && new Date(pilot.data.valid_until) > new Date();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!d) return;
    setBusy(true); setError(null);
    try {
      if (needsCert && !certOk && rpc) {
        await api(siteUrl(siteId, '/pilots/me'), { method: 'PUT', json: { rpc_ref: rpc, valid_until: rpcUntil ? new Date(rpcUntil).toISOString() : null } });
      }
      const s = await api<PatrolStart>(siteUrl(siteId, '/patrols'), { method: 'POST', json: {
        drone_id: d.id, mode: 'assisted', observer_name: observer || null, goggles,
        battery_pct: battery ? Number(battery) : null, video, capture_input: video === 'capture' ? capture : null,
        conditions: wind && temp ? { rain, wind_ms: Number(wind), temp_c: Number(temp) } : null,
      } });
      onStarted(s);
    } catch (err) {
      const p = (err as ApiError).problem;
      setError({ title: p.title, detail: typeof p.detail === 'string' ? p.detail : undefined });
    } finally { setBusy(false); }
  }

  if (drones.data?.length === 0) return <Card><EmptyState icon="drone" title="No drones registered" text="The site lead adds drones on the dashboard." /></Card>;
  return (
    <form onSubmit={submit} className="stack-lg">
      <Card title="Start a patrol" loading={!drones.data}>
        <div className="stack">
          <label className="field-label">Drone
            <select aria-label="Drone" className="select" value={d?.id ?? ''} onChange={(e) => setDroneId(e.target.value)} required>
              <option value="" disabled>Choose a drone</option>
              {drones.data?.map((x) => <option key={x.id} value={x.id}>{x.label} ({x.model})</option>)}
            </select>
          </label>
          {d && (
            <p className="muted text-small">
              {d.placement === 'instruction_anchored' ? 'No telemetry: sightings get an approximate position from the instruction.' : 'Telemetry from the .SRT file after landing gives exact positions.'}
              {' '}Up to {d.max_flight_min} min a battery.
              {!d.limits_verified && ' Weather limits are cautious defaults until checked against the manual.'}
            </p>
          )}
          <fieldset className="stack">
            <legend className="field-label">Video to the station</legend>
            <label className="check"><input type="radio" name="video" checked={video === 'stream'} onChange={() => setVideo('stream')} /> Stream from DJI Fly or a relay app</label>
            <label className="check"><input type="radio" name="video" checked={video === 'capture'} onChange={() => setVideo('capture')} /> Capture card or window on the station</label>
          </fieldset>
          {video === 'capture' && (
            <TextField id="capture" label="Capture device" hint="macOS HDMI capture card: avfoundation:0 (or :1). Linux: v4l2:/dev/video0." mono value={capture} onChange={(e) => setCapture(e.target.value)} />
          )}
          {d?.needs_observer_with_goggles && (
            <label className="check"><input type="checkbox" checked={goggles} onChange={(e) => setGoggles(e.target.checked)} /> Flying with goggles</label>
          )}
          <TextField id="observer" label={goggles ? 'Visual observer (required with goggles)' : 'Visual observer (optional)'} value={observer} onChange={(e) => setObserver(e.target.value)} required={goggles} autoComplete="off" />
          <TextField id="battery" label="Battery level now (%)" type="number" inputMode="numeric" min={1} max={100} value={battery} onChange={(e) => setBattery(e.target.value)} required />
        </div>
      </Card>
      <Card title="Weather now">
        <div className="stack">
          <label className="field-label">Rain
            <select aria-label="Rain" className="select" value={rain} onChange={(e) => setRain(e.target.value)}>
              <option value="none">None</option><option value="light">Light</option><option value="heavy">Heavy</option>
            </select>
          </label>
          <div className="grid-2">
            <TextField id="wind" label="Wind (m/s)" type="number" inputMode="decimal" step="0.5" min={0} value={wind} onChange={(e) => setWind(e.target.value)} hint="Estimate. 8 m/s: small branches move constantly." />
            <TextField id="temp" label="Temperature (°C)" type="number" inputMode="decimal" value={temp} onChange={(e) => setTemp(e.target.value)} />
          </div>
          <p className="muted text-small">Leave blank to use the site forecast if it is less than an hour old.</p>
        </div>
      </Card>
      {needsCert && !certOk && (
        <Card title="Your remote pilot certificate">
          <div className="stack">
            <p className="muted">This drone is micro class: a valid certificate is needed to fly it.</p>
            <TextField id="rpc" label="Certificate number" value={rpc} onChange={(e) => setRpc(e.target.value)} />
            <TextField id="rpcUntil" label="Valid until" type="date" value={rpcUntil} onChange={(e) => setRpcUntil(e.target.value)} />
          </div>
        </Card>
      )}
      {error && (
        <div className="notice is-error" role="alert">
          <strong>{error.title}</strong>{error.detail && <><br />{error.detail}</>}
        </div>
      )}
      <Button type="submit" variant="primary" block loading={busy} className="btn-xl" disabled={!d}>Start patrol</Button>
    </form>
  );
}

function CopyField({ id, label, value }: { id: string; label: string; value: string }) {
  const [done, setDone] = useState(false);
  return (
    <div className="copy-field">
      <TextField id={id} label={label} value={value} readOnly mono onFocus={(e) => e.currentTarget.select()} />
      <Button onClick={async () => { try { await navigator.clipboard.writeText(value); setDone(true); setTimeout(() => setDone(false), 1500); } catch { /* select instead */ } }}>
        {done ? 'Copied' : 'Copy'}
      </Button>
    </div>
  );
}

function StreamSetup({ start, live }: { start: PatrolStart; live: boolean }) {
  const [open, setOpen] = useState(!live);
  useEffect(() => { if (live) setOpen(false); }, [live]);
  if (start.capture_input) {
    return (
      <Card title="Video">
        <p className="muted">The video comes from the capture card or window on the field station. If “Video arriving” doesn't appear, ask the operator to start the capture on the station.</p>
      </Card>
    );
  }
  return (
    <Card title="Send the video to the station" actions={live ? <Button variant="ghost" size="sm" onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Show'}</Button> : undefined}>
      {!open ? <p className="muted">Video is arriving.</p> : (
        <div className="stack">
          <div className="row" style={{ alignItems: 'flex-start', flexWrap: 'wrap' }}>
            {start.qr_svg && <img className="qr" src={start.qr_svg} alt="QR code with the RTMP address" />}
            <ol className="stack text-small" style={{ flex: 1, minWidth: 220, margin: 0, paddingLeft: 18 }}>
              <li><strong>DJI Fly (Avata 360):</strong> Transmission, Live Streaming Platforms, RTMP. Paste the RTMP address.</li>
              <li><strong>Potensic Atom 2:</strong> open an approved relay app on the phone with Potensic Eve and scan this QR code.</li>
              <li>The address works only for this patrol.</li>
            </ol>
          </div>
          {start.rtmp_url && <CopyField id="rtmp" label="RTMP address" value={start.rtmp_url} />}
          {start.rtmp_server && <CopyField id="rtmps" label="Or: server" value={start.rtmp_server} />}
          {start.rtmp_stream_key && <CopyField id="rtmpk" label="and stream key" value={start.rtmp_stream_key} />}
          {start.srt_url && <CopyField id="srt" label="SRT address (relay apps that support SRT)" value={start.srt_url} />}
          {start.approved_relay_apps.length > 0 && <p className="muted text-small">Approved relay apps: {start.approved_relay_apps.join(', ')}.</p>}
        </div>
      )}
    </Card>
  );
}

function Flying({ siteId, start, patrol, reload, onEnd }: { siteId: string; start: PatrolStart; patrol: PatrolDto; reload: () => void; onEnd: () => void }) {
  const next = usePoll<{ instruction: Instruction | null; battery: PatrolDto['battery'] }>(siteUrl(siteId, `/planner/next?patrol_id=${patrol.id}`), 5000);
  const live = patrol.video_sources.some((v) => v.status === 'live');
  const battery = next.data?.instruction?.battery ?? next.data?.battery ?? patrol.battery;
  const [confirmEnd, setConfirmEnd] = useState(false);
  return (
    <div className="stack-lg">
      {start.warnings.map((w) => <p key={w} className="notice">{w}</p>)}
      <div className="row" style={{ flexWrap: 'wrap' }}>
        <Badge tone="ok" icon="drone">{patrol.drone.label} on patrol since {hhmm(patrol.started_at)}</Badge>
        <Badge tone={live ? 'ok' : 'warning'}>{live ? 'Video arriving' : 'No video yet'}</Badge>
        {battery && <Badge tone={battery.return_now ? 'alert' : battery.minutes_left < 8 ? 'warning' : 'neutral'} icon="battery">About {Math.floor(battery.minutes_left)} min battery</Badge>}
      </div>
      {battery?.return_now && <div className="attention" role="alert"><strong>{battery.reason}</strong></div>}
      <StreamSetup start={start} live={live} />
      <InstructionCard siteId={siteId} ins={next.data?.instruction ?? null} loading={!next.data} onChange={() => { void next.reload(); reload(); }} />
      <BatteryUpdate siteId={siteId} patrolId={patrol.id} onDone={() => void next.reload()} />
      <Uploads siteId={siteId} patrolId={patrol.id} />
      {confirmEnd ? (
        <div className="stack">
          <p>End the patrol? The stream address stops working.</p>
          <div className="row"><Button variant="danger" onClick={onEnd}>End patrol</Button><Button onClick={() => setConfirmEnd(false)}>Keep flying</Button></div>
        </div>
      ) : <Button block onClick={() => setConfirmEnd(true)}>Landed: end patrol</Button>}
    </div>
  );
}

const SKIP_REASONS = ['Battery low', 'Obstacle or no safe route', 'Wind or rain', 'People below (not safe to fly over)', 'Lost video'];

function InstructionCard({ siteId, ins, loading, onChange }: { siteId: string; ins: Instruction | null; loading: boolean; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [phase, setPhase] = useState<'idle' | 'coverage' | 'skip'>('idle');
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  useEffect(() => { setPhase('idle'); }, [ins?.instruction_id]);

  async function act(path: string, json: unknown, msg?: (r: any) => string) {
    if (!ins) return;
    setBusy(true); setError(null);
    try {
      const r = await api(siteUrl(siteId, `/planner/instructions/${ins.instruction_id}/${path}`), { method: 'POST', json });
      if (msg) setResult(msg(r));
      setPhase('idle');
      onChange();
    } catch (e) { setError((e as ApiError).problem.title); } finally { setBusy(false); }
  }
  if (loading) return <Card><Skeleton lines={5} /></Card>;
  if (!ins) return <Card><EmptyState icon="check" title="No zone needs a check right now" text="Every zone has a recent check, or drone checks aren't possible. This refreshes by itself." /></Card>;
  const left = ins.scan_started_at ? Math.max(0, ins.scan_s - Math.round((now - new Date(ins.scan_started_at).getTime()) / 1000)) : ins.scan_s;
  const [lon, lat] = ins.target;
  return (
    <section className="instruction" aria-live="polite">
      {result && <p className="notice is-ok">{result}</p>}
      <div className="row-between">
        <div>
          <p className="muted text-small">{ins.status === 'scanning' ? 'Scanning' : 'Next check'}</p>
          <p className="instruction-zone">{ins.zone}</p>
        </div>
        {ins.status === 'scanning' && <Badge tone="warning" icon="timer">{left > 0 ? `${left} s left` : 'Time up'}</Badge>}
      </div>
      <dl className="facts">
        <div><dt>Height</dt><dd>{Math.round(ins.alt_m)} m</dd></div>
        <div><dt>Camera</dt><dd>{Math.abs(Math.round(ins.pitch_deg))}° down</dd></div>
        <div><dt>Scan for</dt><dd>{ins.scan_s} s</dd></div>
        <div><dt>Expected</dt><dd>{ins.expected_total} {ins.expected_total === 1 ? 'person' : 'people'}</dd></div>
      </dl>
      <p className="text-small">Point: <span className="mono">{lat.toFixed(5)}, {lon.toFixed(5)}</span>
        {ins.expected.length > 0 && <> · Groups: {ins.expected.map((g) => `${g.group_label} (${g.count})`).join(', ')}</>}
      </p>
      {error && <p className="notice is-error" role="alert">{error}</p>}
      {ins.status === 'issued' && phase === 'idle' && (
        <div className="stack">
          <Button variant="primary" block className="btn-xl" loading={busy} onClick={() => act('start', { at_instructed_point: true })}>Start scan</Button>
          <div className="row">
            <Button block onClick={() => act('start', { at_instructed_point: false })}>I'm elsewhere: scan here</Button>
            <Button block variant="ghost" onClick={() => setPhase('skip')}>Skip zone</Button>
          </div>
        </div>
      )}
      {ins.status === 'scanning' && phase === 'idle' && (
        <div className="stack">
          {ins.at_instructed_point === false && <p className="notice">You're not at the instructed point: sightings won't be counted for this zone. The operator can tag them.</p>}
          <Button variant="primary" block className="btn-xl" onClick={() => setPhase('coverage')}>Scan done</Button>
          <Button variant="ghost" onClick={() => setPhase('skip')}>Stop and skip</Button>
        </div>
      )}
      {phase === 'coverage' && (
        <div className="stack">
          <p className="field-label">How much of {ins.zone} did the camera see?</p>
          <div className="choice">
            {([['whole', 'The whole zone'], ['most', 'Most of it'], ['part', 'Only part']] as const).map(([v, l]) => (
              <Button key={v} className="btn-xl" loading={busy} onClick={() => act('done', { coverage: v }, (r) => r.zone_check
                ? `${ins.zone} checked: ${r.zone_check.people_count} seen, ${ins.expected_total} expected.` : r.note)}>{l}</Button>
            ))}
          </div>
          <Button variant="ghost" onClick={() => setPhase('idle')}>Back</Button>
        </div>
      )}
      {phase === 'skip' && (
        <div className="stack">
          <p className="field-label">Why skip {ins.zone}?</p>
          <div className="choice">
            {SKIP_REASONS.map((r) => <Button key={r} loading={busy} onClick={() => act('skip', { reason: r }, () => `${ins.zone} skipped: ${r.toLowerCase()}.`)}>{r}</Button>)}
          </div>
          <Button variant="ghost" onClick={() => setPhase('idle')}>Back</Button>
        </div>
      )}
    </section>
  );
}

function BatteryUpdate({ siteId, patrolId, onDone }: { siteId: string; patrolId: string; onDone: () => void }) {
  const [pct, setPct] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  return (
    <Card title="Battery">
      <form className="copy-field" onSubmit={async (e) => {
        e.preventDefault();
        try {
          const r = await api<{ minutes_left: number }>(siteUrl(siteId, `/patrols/${patrolId}/battery`), { method: 'POST', json: { pct: Number(pct) } });
          setMsg(`About ${Math.floor(r.minutes_left)} min of flying left.`); setPct(''); onDone();
        } catch (err) { setMsg((err as ApiError).problem.title); }
      }}>
        <TextField id="battery-now" label="New battery level (%), e.g. after a swap" type="number" min={1} max={100} inputMode="numeric" value={pct} onChange={(e) => setPct(e.target.value)} required />
        <Button type="submit">Update</Button>
      </form>
      {msg && <p className="muted text-small">{msg}</p>}
    </Card>
  );
}

function Uploads({ siteId, patrolId }: { siteId: string; patrolId: string }) {
  const list = usePoll<UploadDto[]>(siteUrl(siteId, `/uploads?patrol_id=${patrolId}`), 5000);
  const [progress, setProgress] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);
  async function send(files: FileList | null) {
    if (!files) return;
    setError(null);
    // Sidecar .SRT files first, so each video finds its telemetry.
    const ordered = [...files].sort((a, b) => Number(!a.name.toLowerCase().endsWith('.srt')) - Number(!b.name.toLowerCase().endsWith('.srt')));
    for (const f of ordered) {
      try {
        await tusUpload(siteUrl(siteId, '/uploads'), f, { patrol_id: patrolId }, (s, t) => setProgress((p) => ({ ...p, [f.name]: s / t })));
      } catch (e) { setError(`${f.name}: ${(e as Error).message}`); }
    }
    void list.reload();
  }
  const STATUS: Record<string, string> = { uploading: 'Uploading', queued: 'Waiting for analysis', analysing: 'Analysing', done: 'Done', failed: 'Failed' };
  return (
    <Card title="Upload footage after landing">
      <div className="stack">
        <p className="muted text-small">Add the video and its .SRT file together (same name). The .SRT gives exact positions for what the drone saw.</p>
        <input type="file" multiple accept="video/*,image/*,.srt,.SRT,.osv,.OSV" aria-label="Choose footage files" onChange={(e) => void send(e.target.files)} />
        {Object.entries(progress).filter(([, v]) => v < 1).map(([name, v]) => (
          <div key={name} className="stack"><span className="text-small">{name}</span><div className="progress"><span style={{ width: `${Math.round(v * 100)}%` }} /></div></div>
        ))}
        {error && <p className="notice is-error">{error}</p>}
        {list.data && list.data.length > 0 && (
          <ul className="list">
            {list.data.map((u) => (
              <li key={u.id} className="row-between">
                <span className="text-small">{u.filename}</span>
                <span className="text-small">{STATUS[u.status] ?? u.status}{u.status === 'done' && typeof u.result.replaced === 'number' ? `: ${u.result.replaced} sightings re-placed` : ''}
                  {u.status === 'done' && typeof u.result.observations === 'number' ? `: ${u.result.observations} sightings` : ''}{u.error ? `: ${u.error}` : ''}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}
