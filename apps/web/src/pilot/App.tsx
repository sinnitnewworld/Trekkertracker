import { useCallback, useEffect, useState } from 'react';
import { Badge, Button, Card, EmptyState, Skeleton, TextField } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, usePoll, useStored } from '../shared/hooks';
import { StatusBanner } from '../shared/StatusBanner';
import { Login } from '../shared/Login';
import type { DroneDto, Instruction, Me, NoFly, PatrolDto, PatrolStart, SiteRef, UploadDto } from '../shared/types';
import { NO_DRONE_REASON } from '../shared/types';
import { tusUpload } from '../shared/tus';
import { t, tx } from '../shared/i18n';
import { LanguagePicker } from '../shared/Language';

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
  if (me === null) return <Login languages onDone={() => void load()} />;
  if (!sites) return null;
  if (sites.length === 0) return <div className="center-page"><Card><EmptyState title={t('No site')} text={t('Ask the site lead for a pilot role.')} /></Card></div>;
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
          <h1 className="text-title">{t('Pilot')}</h1>
          <p className="muted">{site.name}</p>
        </div>
        <Button variant="ghost" onClick={onLogout}>{t('Log out')}</Button>
      </header>
      <LanguagePicker />
      <StatusBanner siteId={site.id} />
      {noFly.data?.active && (
        <div className="attention" role="alert">
          <strong>{t('No flying: {reason}.', { reason: NO_DRONE_REASON[noFly.data.active.reason] ? t(NO_DRONE_REASON[noFly.data.active.reason]) : noFly.data.active.reason })}</strong> {t('Land now and wait for the control room.')}
          {noFly.data.active.note ? ` ${noFly.data.active.note}` : ''}
        </div>
      )}
      {!started || ended ? (
        <>
          {ended && <p className="notice">{t('The patrol has ended.')}</p>}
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

  if (drones.data?.length === 0) return <Card><EmptyState icon="drone" title={t('No drones registered')} text={t('The site lead adds drones on the dashboard.')} /></Card>;
  return (
    <form onSubmit={submit} className="stack-lg">
      <Card title={t('Start a patrol')} loading={!drones.data}>
        <div className="stack">
          <label className="field-label">{t('Drone')}
            <select aria-label={t('Drone')} className="select" value={d?.id ?? ''} onChange={(e) => setDroneId(e.target.value)} required>
              <option value="" disabled>{t('Choose a drone')}</option>
              {drones.data?.map((x) => <option key={x.id} value={x.id}>{x.label} ({x.model})</option>)}
            </select>
          </label>
          {d && (
            <p className="muted text-small">
              {d.placement === 'instruction_anchored' ? t('No telemetry: sightings get an approximate position from the instruction.') : t('Telemetry from the .SRT file after landing gives exact positions.')}
              {' '}{t('Up to {n} min a battery.', { n: d.max_flight_min })}
              {!d.limits_verified && ` ${t('Weather limits are cautious defaults until checked against the manual.')}`}
            </p>
          )}
          <fieldset className="stack">
            <legend className="field-label">{t('Video to the station')}</legend>
            <label className="check"><input type="radio" name="video" checked={video === 'stream'} onChange={() => setVideo('stream')} /> {t('Stream from DJI Fly or a relay app')}</label>
            <label className="check"><input type="radio" name="video" checked={video === 'capture'} onChange={() => setVideo('capture')} /> {t('Capture card or window on the station')}</label>
          </fieldset>
          {video === 'capture' && (
            <TextField id="capture" label={t('Capture device')} hint={t('macOS HDMI capture card: avfoundation:0 (or :1). Linux: v4l2:/dev/video0.')} mono value={capture} onChange={(e) => setCapture(e.target.value)} />
          )}
          {d?.needs_observer_with_goggles && (
            <label className="check"><input type="checkbox" checked={goggles} onChange={(e) => setGoggles(e.target.checked)} /> {t('Flying with goggles')}</label>
          )}
          <TextField id="observer" label={goggles ? t('Visual observer (required with goggles)') : t('Visual observer (optional)')} value={observer} onChange={(e) => setObserver(e.target.value)} required={goggles} autoComplete="off" />
          <TextField id="battery" label={t('Battery level now (%)')} type="number" inputMode="numeric" min={1} max={100} value={battery} onChange={(e) => setBattery(e.target.value)} required />
        </div>
      </Card>
      {d && <FlightPlan siteId={siteId} droneId={d.id} battery={battery} temp={temp} />}
      <Card title={t('Weather now')}>
        <div className="stack">
          <Forecast siteId={siteId} droneId={d?.id} />
          <label className="field-label">{t('Rain')}
            <select aria-label={t('Rain')} className="select" value={rain} onChange={(e) => setRain(e.target.value)}>
              <option value="none">{t('None')}</option><option value="light">{t('Light')}</option><option value="heavy">{t('Heavy')}</option>
            </select>
          </label>
          <div className="grid-2">
            <TextField id="wind" label={t('Wind (m/s)')} type="number" inputMode="decimal" step="0.5" min={0} value={wind} onChange={(e) => setWind(e.target.value)} hint={t('Estimate. 8 m/s: small branches move constantly.')} />
            <TextField id="temp" label={t('Temperature (°C)')} type="number" inputMode="decimal" value={temp} onChange={(e) => setTemp(e.target.value)} />
          </div>
          <p className="muted text-small">{t('Leave wind and temperature blank to use the site forecast if it is less than an hour old. What you see on site comes first: if it looks worse than the forecast, enter it.')}</p>
        </div>
      </Card>
      {needsCert && !certOk && (
        <Card title={t('Your remote pilot certificate')}>
          <div className="stack">
            <p className="muted">{t('This drone is micro class: a valid certificate is needed to fly it.')}</p>
            <TextField id="rpc" label={t('Certificate number')} value={rpc} onChange={(e) => setRpc(e.target.value)} />
            <TextField id="rpcUntil" label={t('Valid until')} type="date" value={rpcUntil} onChange={(e) => setRpcUntil(e.target.value)} />
          </div>
        </Card>
      )}
      {error && (
        <div className="notice is-error" role="alert">
          <strong>{error.title}</strong>{error.detail && <><br />{error.detail}</>}
        </div>
      )}
      <Button type="submit" variant="primary" block loading={busy} className="btn-xl" disabled={!d}>{t('Start patrol')}</Button>
    </form>
  );
}

interface Wx {
  state: 'none' | 'fresh' | 'stale'; source_set_up: boolean; error: string | null; rain?: string; wind_ms?: number | null; gust_ms?: number | null;
  temp_c?: number | null; age_min?: number; credit?: string | null; hours?: { t: string; rain: string; wind_ms: number | null; temp_c: number | null; rain_chance: number | null }[];
  drones: { drone_id: string; label: string; problems: string[] | null }[];
}
const RAIN: Record<string, string> = { none: tx('No rain'), light: tx('Light rain'), heavy: tx('Heavy rain') };
const rainWord = (r: string) => (RAIN[r] ? t(RAIN[r]) : r);

/** The site forecast the station keeps (F-OPS-2): what it says now, the next hours, and whether this drone may fly. */
function Forecast({ siteId, droneId }: { siteId: string; droneId?: string }) {
  const wx = usePoll<Wx>(siteUrl(siteId, '/weather'), 60000);
  const [busy, setBusy] = useState(false);
  const w = wx.data;
  if (!w) return <Skeleton lines={2} />;
  async function refresh() { setBusy(true); try { await api(siteUrl(siteId, '/weather/refresh'), { method: 'POST' }); await wx.reload(); } finally { setBusy(false); } }
  if (w.state === 'none') {
    return <p className="muted text-small">{w.source_set_up ? (w.error ? t("No forecast yet (the station is offline or the weather service didn't answer). Enter what you see.") : t('No forecast yet. Enter what you see.')) : t('No forecast service is set up for this site. Enter what you see.')}</p>;
  }
  const mine = w.drones.find((x) => x.drone_id === droneId);
  const next = (w.hours ?? []).filter((h) => new Date(h.t) > new Date()).slice(0, 6);
  return (
    <div className="stack panel" aria-label={t('Forecast')}>
      <div className="row-between">
        <span className="row">
          <strong>{t('Forecast')}</strong>
          <Badge tone={w.state === 'fresh' ? 'ok' : 'warning'}>{w.state === 'fresh' ? t('{n} min old', { n: w.age_min ?? 0 }) : t('Old: {n} min', { n: w.age_min ?? 0 })}</Badge>
        </span>
        {w.source_set_up && <Button size="sm" variant="ghost" loading={busy} onClick={refresh}>{t('Refresh')}</Button>}
      </div>
      <dl className="kv">
        <dt>{t('Now')}</dt><dd>{rainWord(w.rain ?? 'none')} · {t('wind {n} m/s', { n: w.wind_ms ?? '–' })}{w.gust_ms != null ? `, ${t('gusts {n} m/s', { n: w.gust_ms })}` : ''} · {w.temp_c ?? '–'} °C</dd>
        {mine && <><dt>{mine.label}</dt><dd>{mine.problems === null ? '–' : mine.problems.length === 0 ? t('Within its limits') : <span className="is-error">{mine.problems.join('; ')}</span>}</dd></>}
      </dl>
      {next.length > 0 && (
        <div className="table-wrap" tabIndex={0}><table className="table">
          <caption className="text-small muted">{t('Next hours')}</caption>
          <thead><tr><th>{t('Time')}</th><th>{t('Rain')}</th><th className="num">{t('Wind m/s')}</th><th className="num">°C</th></tr></thead>
          <tbody>{next.map((h) => (
            <tr key={h.t}><td>{hhmm(h.t)}</td><td>{rainWord(h.rain)}{h.rain_chance != null ? ` (${h.rain_chance} %)` : ''}</td><td className="num">{h.wind_ms ?? '–'}</td><td className="num">{h.temp_c ?? '–'}</td></tr>
          ))}</tbody>
        </table></div>
      )}
      {w.state === 'stale' && <p className="text-small is-error">{t('Older than an hour: enter the wind and temperature yourself.')}</p>}
      {w.credit && <p className="muted text-small">{w.credit}</p>}
    </div>
  );
}

interface Plan { flight_min: number; safety_margin_min: number; cold: boolean; planned_min: number; spare_min: number; note: string | null; zones: { zone_id: string; label: string; minutes: number; reinspect: boolean }[] }

/** How many zones this battery covers, before take-off (F-DRN-7). */
function FlightPlan({ siteId, droneId, battery, temp }: { siteId: string; droneId: string; battery: string; temp: string }) {
  const pct = Number(battery);
  const ok = battery !== '' && pct >= 1 && pct <= 100;
  const plan = usePoll<Plan>(ok ? siteUrl(siteId, `/planner/flight-plan?drone_id=${droneId}&battery_pct=${pct}${temp ? `&temp_c=${Number(temp)}` : ''}`) : null, 60000);
  if (!ok) return null;
  const p = plan.data;
  return (
    <Card title={t('This flight')} loading={!p}>
      {p && (
        <div className="stack">
          <p>{t(p.cold ? 'About {n} min in the air, {m} min kept for the way back (less in the cold).' : 'About {n} min in the air, {m} min kept for the way back.', { n: Math.round(p.flight_min), m: Math.round(p.safety_margin_min) })}</p>
          {p.note ? <p className="notice is-error">{p.note}</p> : (
            <ol className="plan-list">
              {p.zones.map((z) => <li key={z.zone_id}><span>{z.label}{z.reinspect && <> <Badge tone="warning">{t('Look again')}</Badge></>}</span><span className="muted text-small">{t('{n} min', { n: z.minutes })}</span></li>)}
            </ol>
          )}
          <p className="muted text-small">{p.spare_min > 0 ? t("Estimate from the drone's rated flight time; about {n} min spare. The planner gives one zone at a time in the air.", { n: Math.round(p.spare_min) }) : t("Estimate from the drone's rated flight time. The planner gives one zone at a time in the air.")}</p>
        </div>
      )}
    </Card>
  );
}

function CopyField({ id, label, value }: { id: string; label: string; value: string }) {
  const [done, setDone] = useState(false);
  return (
    <div className="copy-field">
      <TextField id={id} label={label} value={value} readOnly mono onFocus={(e) => e.currentTarget.select()} />
      <Button onClick={async () => { try { await navigator.clipboard.writeText(value); setDone(true); setTimeout(() => setDone(false), 1500); } catch { /* select instead */ } }}>
        {done ? t('Copied') : t('Copy')}
      </Button>
    </div>
  );
}

function StreamSetup({ siteId, start: given, live }: { siteId: string; start: PatrolStart; live: boolean }) {
  const [open, setOpen] = useState(!live);
  useEffect(() => { if (live) setOpen(false); }, [live]);
  // A patrol started before short addresses existed: ask the station for this drone's short address.
  const [extra, setExtra] = useState<Partial<PatrolStart>>({});
  useEffect(() => {
    if (given.short_rtmp_url || given.capture_input || !given.patrol_id) return;
    api<Partial<PatrolStart>>(siteUrl(siteId, `/patrols/${given.patrol_id}/short-address`)).then(setExtra).catch(() => 0);
  }, [siteId, given.patrol_id, given.short_rtmp_url, given.capture_input]);
  const start = { ...given, ...extra };
  if (start.capture_input) {
    return (
      <Card title={t('Video')}>
        <p className="muted">{t("The video comes from the capture card or window on the field station. If “Video arriving” doesn't appear, ask the operator to start the capture on the station.")}</p>
      </Card>
    );
  }
  return (
    <Card title={t('Send the video to the station')} actions={live ? <Button variant="ghost" size="sm" onClick={() => setOpen(!open)}>{open ? t('Hide') : t('Show')}</Button> : undefined}>
      {!open ? <p className="muted">{t('Video is arriving.')}</p> : (
        <div className="stack">
          <div className="row" style={{ alignItems: 'flex-start', flexWrap: 'wrap' }}>
            {start.qr_svg && <img className="qr" src={start.qr_svg} alt={t('QR code with the RTMP address')} />}
            <ol className="stack text-small" style={{ flex: 1, minWidth: 220, margin: 0, paddingLeft: 18 }}>
              <li><strong>DJI Fly (Avata 360):</strong> {t('Transmission, Live Streaming Platforms, RTMP. Type the short address below.')}</li>
              <li><strong>Potensic Atom 2:</strong> {t('open an approved relay app on the phone with Potensic Eve and scan this QR code.')}</li>
              <li>{t('The short address stays the same for this drone on every flight, so you type it only once; DJI Fly remembers it. It works only while a patrol with this drone is running.')}</li>
            </ol>
          </div>
          {start.short_rtmp_url && <CopyField id="rtmpshort" label={t('Short address (type this once)')} value={start.short_rtmp_url} />}
          {start.rtmp_url && <CopyField id="rtmp" label={t('Long address (this patrol only)')} value={start.rtmp_url} />}
          {start.rtmp_server && <CopyField id="rtmps" label={t('Or: server')} value={start.rtmp_server} />}
          {start.rtmp_stream_key && <CopyField id="rtmpk" label={t('and stream key')} value={start.rtmp_stream_key} />}
          {start.srt_url && <CopyField id="srt" label={t('SRT address (relay apps that support SRT)')} value={start.srt_url} />}
          {start.approved_relay_apps.length > 0 && <p className="muted text-small">{t('Approved relay apps: {apps}.', { apps: start.approved_relay_apps.join(', ') })}</p>}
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
        <Badge tone="ok" icon="drone">{t('{drone} on patrol since {time}', { drone: patrol.drone.label, time: hhmm(patrol.started_at) })}</Badge>
        <Badge tone={live ? 'ok' : 'warning'}>{live ? t('Video arriving') : t('No video yet')}</Badge>
        {battery && <Badge tone={battery.return_now ? 'alert' : battery.minutes_left < 8 ? 'warning' : 'neutral'} icon="battery">{t('About {n} min battery', { n: Math.floor(battery.minutes_left) })}</Badge>}
      </div>
      {battery?.return_now && <div className="attention" role="alert"><strong>{battery.reason}</strong></div>}
      <StreamSetup siteId={siteId} start={start} live={live} />
      <InstructionCard siteId={siteId} ins={next.data?.instruction ?? null} loading={!next.data} onChange={() => { void next.reload(); reload(); }} />
      <BatteryUpdate siteId={siteId} patrolId={patrol.id} onDone={() => void next.reload()} />
      <Uploads siteId={siteId} patrolId={patrol.id} />
      {confirmEnd ? (
        <div className="stack">
          <p>{t('End the patrol? The stream address stops working.')}</p>
          <div className="row"><Button variant="primary" onClick={onEnd}>{t('End patrol')}</Button><Button onClick={() => setConfirmEnd(false)}>{t('Keep flying')}</Button></div>
        </div>
      ) : <Button block onClick={() => setConfirmEnd(true)}>{t('Landed: end patrol')}</Button>}
    </div>
  );
}

// Sent to the station in English (they appear in the record); shown in the screen's language.
const SKIP_REASONS = [tx('Battery low'), tx('Obstacle or no safe route'), tx('Wind or rain'), tx('People below (not safe to fly over)'), tx('Lost video')];

function InstructionCard({ siteId, ins, loading, onChange }: { siteId: string; ins: Instruction | null; loading: boolean; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [phase, setPhase] = useState<'idle' | 'coverage' | 'skip'>('idle');
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer); }, []);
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
  if (!ins) return <Card><EmptyState icon="check" title={t('No zone needs a check right now')} text={t("Every zone has a recent check, or drone checks aren't possible. This refreshes by itself.")} /></Card>;
  const left = ins.scan_started_at ? Math.max(0, ins.scan_s - Math.round((now - new Date(ins.scan_started_at).getTime()) / 1000)) : ins.scan_s;
  const [lon, lat] = ins.target;
  return (
    <section className="instruction" aria-live="polite">
      {result && <p className="notice is-ok">{result}</p>}
      <div className="row-between">
        <div>
          <p className="muted text-small">{ins.status === 'scanning' ? t('Scanning') : t('Next check')}</p>
          <p className="instruction-zone">{ins.zone}</p>
        </div>
        {ins.status === 'scanning' && <Badge tone="warning" icon="timer">{left > 0 ? t('{n} s left', { n: left }) : t('Time up')}</Badge>}
      </div>
      <dl className="facts">
        <div><dt>{t('Height')}</dt><dd>{Math.round(ins.alt_m)} m</dd></div>
        <div><dt>{t('Camera')}</dt><dd>{t('{n}° down', { n: Math.abs(Math.round(ins.pitch_deg)) })}</dd></div>
        <div><dt>{t('Scan for')}</dt><dd>{ins.scan_s} s</dd></div>
        <div><dt>{t('Expected')}</dt><dd>{ins.expected_total === 1 ? t('1 person') : t('{n} people', { n: ins.expected_total })}</dd></div>
      </dl>
      <p className="text-small">{t('Point:')} <span className="mono">{lat.toFixed(5)}, {lon.toFixed(5)}</span>
        {ins.expected.length > 0 && <> · {t('Groups:')} {ins.expected.map((g) => `${g.group_label} (${g.count})`).join(', ')}</>}
      </p>
      {error && <p className="notice is-error" role="alert">{error}</p>}
      {ins.status === 'issued' && phase === 'idle' && (
        <div className="stack">
          <Button variant="primary" block className="btn-xl" loading={busy} onClick={() => act('start', { at_instructed_point: true })}>{t('Start scan')}</Button>
          <div className="row">
            <Button block onClick={() => act('start', { at_instructed_point: false })}>{t("I'm elsewhere: scan here")}</Button>
            <Button block variant="ghost" onClick={() => setPhase('skip')}>{t('Skip zone')}</Button>
          </div>
        </div>
      )}
      {ins.status === 'scanning' && phase === 'idle' && (
        <div className="stack">
          {ins.at_instructed_point === false && <p className="notice">{t("You're not at the instructed point: sightings won't be counted for this zone. The operator can tag them.")}</p>}
          <Button variant="primary" block className="btn-xl" onClick={() => setPhase('coverage')}>{t('Scan done')}</Button>
          <Button variant="ghost" onClick={() => setPhase('skip')}>{t('Stop and skip')}</Button>
        </div>
      )}
      {phase === 'coverage' && (
        <div className="stack">
          <p className="field-label">{t('How much of {zone} did the camera see?', { zone: ins.zone })}</p>
          <div className="choice">
            {([['whole', tx('The whole zone')], ['most', tx('Most of it')], ['part', tx('Only part')]] as const).map(([v, l]) => (
              <Button key={v} className="btn-xl" loading={busy} onClick={() => act('done', { coverage: v }, (r) => r.zone_check
                ? t('{zone} checked: {n} seen, {m} expected.', { zone: ins.zone, n: r.zone_check.people_count, m: ins.expected_total }) : r.note)}>{t(l)}</Button>
            ))}
          </div>
          <Button variant="ghost" onClick={() => setPhase('idle')}>{t('Back')}</Button>
        </div>
      )}
      {phase === 'skip' && (
        <div className="stack">
          <p className="field-label">{t('Why skip {zone}?', { zone: ins.zone })}</p>
          <div className="choice">
            {SKIP_REASONS.map((r) => <Button key={r} loading={busy} onClick={() => act('skip', { reason: r }, () => t('{zone} skipped: {reason}.', { zone: ins.zone, reason: t(r) }))}>{t(r)}</Button>)}
          </div>
          <Button variant="ghost" onClick={() => setPhase('idle')}>{t('Back')}</Button>
        </div>
      )}
    </section>
  );
}

function BatteryUpdate({ siteId, patrolId, onDone }: { siteId: string; patrolId: string; onDone: () => void }) {
  const [pct, setPct] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  return (
    <Card title={t('Battery')}>
      <form className="copy-field" onSubmit={async (e) => {
        e.preventDefault();
        try {
          const r = await api<{ minutes_left: number }>(siteUrl(siteId, `/patrols/${patrolId}/battery`), { method: 'POST', json: { pct: Number(pct) } });
          setMsg(t('About {n} min of flying left.', { n: Math.floor(r.minutes_left) })); setPct(''); onDone();
        } catch (err) { setMsg((err as ApiError).problem.title); }
      }}>
        <TextField id="battery-now" label={t('New battery level (%), e.g. after a swap')} type="number" min={1} max={100} inputMode="numeric" value={pct} onChange={(e) => setPct(e.target.value)} required />
        <Button type="submit">{t('Update')}</Button>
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
  const STATUS: Record<string, string> = { uploading: tx('Uploading'), queued: tx('Waiting for analysis'), analysing: tx('Analysing'), done: tx('Done'), failed: tx('Failed') };
  return (
    <Card title={t('Upload footage after landing')}>
      <div className="stack">
        <p className="muted text-small">{t('Add the video and its .SRT file together (same name). The .SRT gives exact positions for what the drone saw.')}</p>
        <input type="file" multiple accept="video/*,image/*,.srt,.SRT,.osv,.OSV" aria-label={t('Choose footage files')} onChange={(e) => void send(e.target.files)} />
        {Object.entries(progress).filter(([, v]) => v < 1).map(([name, v]) => (
          <div key={name} className="stack"><span className="text-small">{name}</span><div className="progress"><span style={{ width: `${Math.round(v * 100)}%` }} /></div></div>
        ))}
        {error && <p className="notice is-error">{error}</p>}
        {list.data && list.data.length > 0 && (
          <ul className="list">
            {list.data.map((u) => (
              <li key={u.id} className="row-between">
                <span className="text-small">{u.filename}</span>
                <span className="text-small">{STATUS[u.status] ? t(STATUS[u.status]) : u.status}{u.status === 'done' && typeof u.result.replaced === 'number' ? `: ${t('{n} sightings re-placed', { n: u.result.replaced })}` : ''}
                  {u.status === 'done' && typeof u.result.observations === 'number' ? `: ${t('{n} sightings', { n: u.result.observations })}` : ''}{u.error ? `: ${u.error}` : ''}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}
