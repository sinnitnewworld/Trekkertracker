import { useEffect, useRef, useState } from 'react';
import { Badge, Button, Card, DashboardGrid, EmptyState } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, usePoll } from '../shared/hooks';
import type { LookHereSpot, PatrolDto, RecordingPiece, ReviewQueue, SecondLookDto, UploadedFootage } from '../shared/types';

type Mark = SecondLookDto['marks'][number];
import { Updated } from '../shared/Updated';

const VERDICT: Record<string, { tone: 'ok' | 'warning' | 'alert' | 'neutral'; label: string }> = {
  go_to: { tone: 'alert', label: 'Go there' },
  recheck: { tone: 'warning', label: 'Check again' },
  clear: { tone: 'ok', label: 'Can move on' },
  no_footage: { tone: 'neutral', label: 'No recording' },
};
const MODEL_NAME: Record<string, string> = { 'dfine-s': 'light model', 'dfine-m': 'medium model', 'gdino-tiny': 'heavy model' };
const REASON: Record<string, string> = { scan: 'after a zone scan', timed: 'every few minutes', asked: 'asked for' };

/** Review page (D80): the second look's verdicts, the recorded video, and the AI's findings for a person to confirm.
 *  For the people watching the drone video, not the pilot: the pilot flies. */
export function ReviewPage({ siteId, canAnswer }: { siteId: string; canAnswer: boolean }) {
  const patrols = usePoll<PatrolDto[]>(siteUrl(siteId, '/patrols'), 15000);
  const [patrolId, setPatrolId] = useState<string | null>(null);
  useEffect(() => {
    if (!patrolId && patrols.data?.length) setPatrolId(patrols.data[0].id);
  }, [patrols.data, patrolId]);
  const patrol = patrols.data?.find((p) => p.id === patrolId) ?? null;
  const [replay, setReplay] = useState<{ kind: 'look' | 'upload'; id: string } | null>(null);
  useEffect(() => setReplay(null), [patrolId]);

  return (
    <div className="stack-lg">
      <div className="row-between">
        <h1 className="text-title">Review</h1>
        <Updated at={patrols.updatedAt} error={patrols.error} />
      </div>
      <p className="muted">A second look at the video just flown, the recordings, and what the AI found for you to
        confirm. Your answers correct the counts and teach the next model. The pilot does not see this page.</p>
      {patrols.data && patrols.data.length === 0 ? (
        <Card><EmptyState icon="drone" title="No patrols yet" text="Patrols appear here once a pilot has flown one." /></Card>
      ) : (
        <>
          <label className="row">
            <span>Patrol</span>
            <select value={patrolId ?? ''} onChange={(e) => setPatrolId(e.target.value)} aria-label="Patrol">
              {patrols.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.drone.label}, {new Date(p.started_at).toLocaleDateString('en-GB')} {hhmm(p.started_at)}
                  {p.status === 'active' ? ' (flying now)' : ''}
                </option>
              ))}
            </select>
          </label>
          {patrol && (
            <DashboardGrid>
              <Looks siteId={siteId} patrol={patrol} onReplay={(id) => setReplay({ kind: 'look', id })} />
              <Uploaded siteId={siteId} patrolId={patrol.id} onReplay={(id) => setReplay({ kind: 'upload', id })} />
              {replay?.kind === 'look' && (
                <LookReplay key={replay.id} siteId={siteId} patrolId={patrol.id} lookId={replay.id} canAnswer={canAnswer}
                  onClose={() => setReplay(null)} />
              )}
              {replay?.kind === 'upload' && (
                <UploadReplay key={replay.id} siteId={siteId} patrolId={patrol.id} uploadId={replay.id} canAnswer={canAnswer}
                  onClose={() => setReplay(null)} />
              )}
              <Findings siteId={siteId} patrolId={patrol.id} canAnswer={canAnswer} />
              <Recordings siteId={siteId} patrolId={patrol.id} />
            </DashboardGrid>
          )}
        </>
      )}
    </div>
  );
}

function Looks({ siteId, patrol, onReplay }: { siteId: string; patrol: PatrolDto; onReplay: (id: string) => void }) {
  const looks = usePoll<SecondLookDto[]>(siteUrl(siteId, `/second-looks?patrol_id=${patrol.id}&limit=20`), 8000);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const again = async () => {
    setBusy(true);
    setMsg(null);
    try {
      await api(siteUrl(siteId, `/patrols/${patrol.id}/second-looks`), { method: 'POST', json: { minutes: 3 } });
      setMsg('Queued. The verdict appears here in a minute or two.');
      void looks.reload();
    } catch (e) {
      setMsg((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card span="half" title="Second look" loading={!looks.data}
      actions={<Button size="sm" variant="secondary" disabled={busy} onClick={again}>Look again at the last 3 min</Button>}>
      {msg && <p className="text-small" role="status">{msg}</p>}
      {looks.data && looks.data.length === 0 ? (
        <EmptyState icon="eye" title="No second look yet"
          text="The station looks again, slower and more carefully, after each zone scan and every few minutes of flight." />
      ) : (
        <ul className="stack" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
          {looks.data?.map((l) => <LookRow key={l.id} look={l} onReplay={onReplay} />)}
        </ul>
      )}
    </Card>
  );
}

/** D82: people, not sightings. "About": joining one person's sightings across a video is an estimate; the most
 *  seen together is the safe number, the one headcounts use. */
export function peopleSummary(tracked: number | null | undefined, together: number): string {
  if (tracked == null) return `${together} ${together === 1 ? 'person' : 'people'} seen together`;
  if (tracked === 0) return 'No one tracked';
  const first = tracked === 1 ? 'About 1 person tracked' : `About ${tracked} different people tracked`;
  return together > 1 ? `${first}, at least ${together} seen together` : first;
}

function LookRow({ look, onReplay }: { look: SecondLookDto; onReplay: (id: string) => void }) {
  const v = look.verdict ? VERDICT[look.verdict.kind] : null;
  const spots = look.look_here?.length ?? 0;
  const open = spots - new Set((look.marks ?? []).map((m) => m.spot)).size;
  return (
    <li className="stack" style={{ gap: 4 }}>
      <div className="row">
        {look.status === 'done' || look.status === 'no_footage' ? (
          v && <Badge tone={v.tone} solid={look.verdict?.kind === 'go_to'}>{v.label}</Badge>
        ) : look.status === 'failed' ? <Badge tone="alert">Failed</Badge> : <Badge tone="neutral">{look.status === 'running' ? 'Looking…' : 'Waiting'}</Badge>}
        <span className="text-small muted">{hhmm(look.from)}–{hhmm(look.to)}, {REASON[look.reason] ?? look.reason}</span>
      </div>
      {look.verdict && <div>{look.verdict.text}</div>}
      {look.status === 'failed' && <div className="text-small">{look.error ?? 'The second look failed. Rely on the live view.'}</div>}
      {look.status === 'done' && (
        <div className="text-small muted">
          {peopleSummary(look.people_tracked, look.people ?? 0)} (live view {look.people_live ?? 0}){look.expected != null ? `, ${look.expected} expected` : ''}.
          {' '}{look.frames ?? 0} frames in {look.seconds_taken ?? '?'} s{look.size ? ` at ${look.size}` : ''}
        </div>
      )}
      {look.status === 'done' && spots > 0 && (
        <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
          <span className="text-small">
            <strong>{spots} {spots === 1 ? 'place' : 'places'} to look at</strong>
            {open < spots ? ` (${Math.max(open, 0)} not looked at yet)` : ''}: the AI was not sure.
          </span>
          <Button size="sm" variant="secondary" onClick={() => onReplay(look.id)}>Replay and look</Button>
        </div>
      )}
    </li>
  );
}

function Uploaded({ siteId, patrolId, onReplay }: { siteId: string; patrolId: string; onReplay: (id: string) => void }) {
  const list = usePoll<UploadedFootage[]>(siteUrl(siteId, `/patrols/${patrolId}/uploaded-footage`), 20000);
  return (
    <Card span="half" title="The drone's own recordings" loading={!list.data && !list.error}>
      {list.data && list.data.length === 0 ? (
        <EmptyState icon="drone" title="Nothing uploaded yet"
          text="After landing, the pilot uploads the drone's own recording (pilot page). It has far more detail than the live view, so the station searches it again and lists places to look at here." />
      ) : (
        <ul className="stack" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
          {list.data?.map((u) => {
            const n = u.look_here.length;
            const open = n - new Set(u.marks.map((m) => m.spot)).size;
            return (
              <li key={u.id} className="stack" style={{ gap: 4 }}>
                <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
                  <strong>{u.filename}</strong>
                  <span className="text-small muted">
                    {u.from ? `${hhmm(u.from)}–${hhmm(u.to)}` : hhmm(u.created_at)}{u.size ? `, searched at ${u.size}` : ''}
                  </span>
                </div>
                {u.status === 'done' && u.people_tracked != null && (
                  <div className="text-small">{peopleSummary(u.people_tracked, u.people_together ?? 0)}.</div>
                )}
                {u.status === 'done' ? (
                  <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
                    <span className="text-small">
                      {n === 0 ? 'Nothing uncertain found.' : <><strong>{n} {n === 1 ? 'place' : 'places'} to look at</strong>
                        {open < n ? ` (${Math.max(open, 0)} not looked at yet)` : ''}</>}
                    </span>
                    {u.from && <Button size="sm" variant="secondary" onClick={() => onReplay(u.id)}>Replay and look</Button>}
                  </div>
                ) : u.status === 'failed' ? <Badge tone="alert">Could not be analysed</Badge>
                  : <Badge tone="neutral">{u.status === 'analysing' ? 'Being searched…' : 'Waiting'}</Badge>}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function Findings({ siteId, patrolId, canAnswer }: { siteId: string; patrolId: string; canAnswer: boolean }) {
  const queue = usePoll<ReviewQueue>(canAnswer ? siteUrl(siteId, `/review/queue?patrol_id=${patrolId}&limit=24`) : null, 10000);
  const [done, setDone] = useState<Set<string>>(new Set());
  const [err, setErr] = useState<string | null>(null);
  if (!canAnswer) {
    return (
      <Card span="half" title="Check what the AI found">
        <EmptyState icon="eye" title="Operators and site leads answer these" text="Ask your site lead if you should be checking findings." />
      </Card>
    );
  }
  const answer = async (id: string, label: 'correct' | 'incorrect' | 'unsure') => {
    setErr(null);
    try {
      await api(siteUrl(siteId, '/labels'), { method: 'POST', json: { observation_id: id, label } });
      setDone((s) => new Set(s).add(id));
      void queue.reload();
    } catch (e) {
      setErr((e as ApiError).message);
    }
  };
  const items = queue.data?.items.filter((i) => !done.has(i.observation_id)) ?? [];
  return (
    <Card span="half" title={`Check what the AI found${queue.data ? ` (${queue.data.waiting})` : ''}`} loading={!queue.data}>
      {err && <p className="text-small" role="alert">{err}</p>}
      {queue.data && items.length === 0 ? (
        <EmptyState icon="check" title="Nothing waiting" text="Every finding from the last 24 hours has an answer." />
      ) : (
        <div className="review-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 12 }}>
          {items.map((i) => (
            <figure key={i.observation_id} className="stack" style={{ margin: 0, gap: 6 }}>
              <img src={siteUrl(siteId, `/observations/${i.observation_id}/crop`)} alt={`AI finding: ${i.class}`}
                style={{ width: '100%', borderRadius: 6, background: '#000' }} loading="lazy" />
              <figcaption className="text-small">
                {i.class === 'person' ? 'Person?' : <strong>Possible fall or lying person?</strong>}{' '}
                <span className="muted">{hhmm(i.at)}, {i.source}, sure {Math.round(i.confidence * 100)}%</span>
              </figcaption>
              <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
                <Button size="sm" onClick={() => answer(i.observation_id, 'correct')}>{i.class === 'person' ? 'Person' : 'Yes'}</Button>
                <Button size="sm" variant="secondary" onClick={() => answer(i.observation_id, 'incorrect')}>{i.class === 'person' ? 'Not a person' : 'No'}</Button>
                <Button size="sm" variant="ghost" onClick={() => answer(i.observation_id, 'unsure')}>Can't tell</Button>
              </div>
            </figure>
          ))}
        </div>
      )}
      <p className="text-small muted">"Not a person" removes it from the zone count straight away. Nothing retrains
        by itself: a site lead exports the answers and tests a new model first.</p>
    </Card>
  );
}

function Recordings({ siteId, patrolId }: { siteId: string; patrolId: string }) {
  const pieces = usePoll<RecordingPiece[]>(siteUrl(siteId, `/patrols/${patrolId}/recordings`), 30000);
  const [playing, setPlaying] = useState<string | null>(null);
  useEffect(() => setPlaying(null), [patrolId]);
  return (
    <Card span="full" title="Recorded video" loading={!pieces.data && !pieces.error}>
      {pieces.error?.problem.status === 403 ? <p className="muted">Your role cannot watch recorded video.</p>
        : pieces.data && pieces.data.length === 0 ? (
          <EmptyState icon="drone" title="Nothing recorded" text="Only live video is recorded, in one-minute pieces. Pieces are deleted after the site's video retention period." />
        ) : (
          <div className="stack">
            {playing && (
              <video key={playing} src={siteUrl(siteId, `/patrols/${patrolId}/recordings/${playing}`)} controls autoPlay
                style={{ width: '100%', maxHeight: 480, background: '#000', borderRadius: 6 }} />
            )}
            <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
              {pieces.data?.map((p) => (
                <Button key={p.name} size="sm" variant={playing === p.name ? 'primary' : 'secondary'} onClick={() => setPlaying(p.name)}>
                  {hhmm(p.from)}
                </Button>
              ))}
            </div>
            <p className="text-small muted">Each button is one minute of video, by start time. Watching is logged.</p>
          </div>
        )}
    </Card>
  );
}

/** Search replay (D81): the recording, slowed down, with the places the AI was not sure about. A person looks and
 *  answers; "Person here" raises an alert. People see what a model misses: small, half-hidden, under trees. */
/** What the replay plays: a second look over the station's one-minute pieces, or one uploaded recording. */
interface ReplaySource {
  title: string; spots: LookHereSpot[]; marks: Mark[]; pieces: { name: string; url: string; from: string; to: string }[];
  markUrl: string; ready: boolean; reload: () => void;
}

function LookReplay({ siteId, patrolId, lookId, canAnswer, onClose }:
  { siteId: string; patrolId: string; lookId: string; canAnswer: boolean; onClose: () => void }) {
  const looks = usePoll<SecondLookDto[]>(siteUrl(siteId, `/second-looks?patrol_id=${patrolId}&limit=20`), 15000);
  const pieces = usePoll<RecordingPiece[]>(siteUrl(siteId, `/patrols/${patrolId}/recordings`), 60000);
  const look = looks.data?.find((l) => l.id === lookId) ?? null;
  return <SearchReplay canAnswer={canAnswer} onClose={onClose} source={{
    title: look ? `Look for people: ${hhmm(look.from)}–${hhmm(look.to)}` : 'Look for people',
    spots: look?.look_here ?? [], marks: look?.marks ?? [], ready: !!look && !!pieces.data,
    pieces: (pieces.data ?? []).map((p) => ({ ...p, url: siteUrl(siteId, `/patrols/${patrolId}/recordings/${p.name}`) })),
    markUrl: siteUrl(siteId, `/second-looks/${lookId}/marks`), reload: () => void looks.reload(),
  }} />;
}

function UploadReplay({ siteId, patrolId, uploadId, canAnswer, onClose }:
  { siteId: string; patrolId: string; uploadId: string; canAnswer: boolean; onClose: () => void }) {
  const list = usePoll<UploadedFootage[]>(siteUrl(siteId, `/patrols/${patrolId}/uploaded-footage`), 15000);
  const up = list.data?.find((u) => u.id === uploadId) ?? null;
  return <SearchReplay canAnswer={canAnswer} onClose={onClose} source={{
    title: up ? `Look for people: ${up.filename}` : 'Look for people',
    spots: up?.look_here ?? [], marks: up?.marks ?? [], ready: !!up,
    pieces: up?.from && up.to ? [{ name: up.id, url: siteUrl(siteId, `/uploads/${up.id}/video`), from: up.from,
      to: new Date(Date.parse(up.to) + 1000).toISOString() }] : [],
    markUrl: siteUrl(siteId, `/uploads/${uploadId}/marks`), reload: () => void list.reload(),
  }} />;
}

function SearchReplay({ source, canAnswer, onClose }: { source: ReplaySource; canAnswer: boolean; onClose: () => void }) {
  type Piece = ReplaySource['pieces'][number];
  const video = useRef<HTMLVideoElement>(null);
  const [at, setAt] = useState<{ piece: Piece; offset: number; spot: number | null; play: boolean } | null>(null);
  const [cantPlay, setCantPlay] = useState(false);
  const [now, setNow] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Drawing a box around the person before "Person here" is saved: [x1, y1, x2, y2] as fractions of the picture.
  const [draw, setDraw] = useState<{ box: number[] | null } | null>(null);
  const frame = useRef<HTMLDivElement>(null);
  const dragFrom = useRef<[number, number] | null>(null);
  const fracAt = (e: React.PointerEvent): [number, number] => {
    const r = frame.current!.getBoundingClientRect();
    return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
  };

  const pieceAt = (t: number) => source.pieces.find((p) => Date.parse(p.from) / 1000 <= t && t < Date.parse(p.to) / 1000) ?? null;
  const go = (t: number, spot: number | null, play: boolean) => {
    const piece = pieceAt(t);
    if (!piece) { setMsg('That part of the recording is gone (deleted after the retention period?).'); return; }
    setMsg(null);
    setDraw(null);
    setCantPlay(false);
    setAt({ piece, offset: Math.max(0, t - Date.parse(piece.from) / 1000), spot, play });
  };
  // Seek once the piece is loaded (or straight away when it already is); half speed for looking.
  useEffect(() => {
    const v = video.current;
    if (!v || !at) return;
    const seek = () => {
      v.playbackRate = 0.5;
      v.currentTime = at.offset;
      if (at.play) void v.play().catch(() => undefined); else v.pause();
    };
    if (v.readyState >= 1) seek(); else v.addEventListener('loadedmetadata', seek, { once: true });
  }, [at]);

  const atSpot = () => {
    const spot = at?.spot != null ? source.spots[at.spot] ?? null : null;
    return spot && at && Math.abs(Date.parse(at.piece.from) / 1000 + now - spot.t) < 1.5 ? spot : null;
  };
  const startPerson = () => {
    video.current?.pause();
    setMsg(null);
    setDraw({ box: atSpot()?.box ?? null }); // at a place: its box to start with; drag to draw your own
  };
  const mark = async (answer: 'person' | 'nobody', box: number[] | null) => {
    if (!at) return;
    const spot = atSpot();
    const t = spot ? spot.t : Date.parse(at.piece.from) / 1000 + now;
    setBusy(true);
    try {
      await api(source.markUrl, { method: 'POST',
        json: { answer, spot: at.spot, t, box: answer === 'person' ? box : spot?.box ?? null } });
      setDraw(null);
      setMsg(answer === 'person'
        ? `Marked: an alert is raised for the operators. Send someone or fly there.${box ? ' The box is kept to teach the next model.' : ''}`
        : 'Marked: nobody there.');
      source.reload();
    } catch (e) {
      setMsg((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const spots = source.spots;
  // Places another model agrees on first, then the strongest; each keeps its own number for marking.
  const order = spots.map((sp, i) => ({ sp, i }))
    .sort((a, b) => Number(!!b.sp.agree) - Number(!!a.sp.agree) || b.sp.score - a.sp.score);
  const answered = new Map(source.marks.filter((m) => m.spot != null).map((m) => [m.spot as number, m.answer]));
  const shown: LookHereSpot | null = at?.spot != null ? spots[at.spot] ?? null : null;
  const showBox = shown && Math.abs(Date.parse(at!.piece.from) / 1000 + now - shown.t) < 1.5;
  return (
    <Card span="full" title={source.title}
      loading={!source.ready} actions={<Button size="sm" variant="ghost" onClick={onClose}>Close</Button>}>
      <p className="text-small muted">The places below are where the AI saw something like a person but could not be sure. Places a slower model also
        thinks are people come first.
        The video plays at half speed: look at the marked place, then a few seconds around it. People notice what the
        AI misses, so also watch the rest of the picture.</p>
      {msg && <p className="text-small" role="status">{msg}</p>}
      <div className="stack">
        <div ref={frame} style={{ position: 'relative', maxWidth: 960, background: '#000', borderRadius: 6 }}>
          {at ? (
            <video ref={video} key={at.piece.name} src={at.piece.url} onError={() => setCantPlay(true)}
              controls muted playsInline onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)}
              onSeeked={(e) => setNow(e.currentTarget.currentTime)}
              aria-label="Recorded video, half speed" style={{ width: '100%', display: 'block', borderRadius: 6 }} />
          ) : (
            <div className="text-small" style={{ color: '#fff', padding: 24 }}>Choose a place below to start.</div>
          )}
          {at && shown && showBox && (
            <div aria-hidden="true" data-testid="look-here-box" style={{
              position: 'absolute', pointerEvents: 'none', border: '3px solid #ffb020', borderRadius: 4,
              boxShadow: '0 0 0 2px #000',
              left: `calc(${shown.box[0] * 100}% - 12px)`, top: `calc(${shown.box[1] * 100}% - 12px)`,
              width: `calc(${(shown.box[2] - shown.box[0]) * 100}% + 24px)`, height: `calc(${(shown.box[3] - shown.box[1]) * 100}% + 24px)`,
            }} />
          )}
          {at && draw && (
            <div data-testid="draw-box-area" aria-hidden="true"
              style={{ position: 'absolute', inset: 0, cursor: 'crosshair', touchAction: 'none' }}
              onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); dragFrom.current = fracAt(e); }}
              onPointerMove={(e) => {
                if (!dragFrom.current) return;
                const [x0, y0] = dragFrom.current; const [x1, y1] = fracAt(e);
                if (Math.abs(x1 - x0) < 0.005 && Math.abs(y1 - y0) < 0.005) return;
                setDraw({ box: [Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)] });
              }}
              onPointerUp={() => { dragFrom.current = null; }}>
              {draw.box && (
                <div data-testid="drawn-box" style={{ position: 'absolute', border: '3px solid #ff3d7f', boxShadow: '0 0 0 2px #000',
                  left: `${draw.box[0] * 100}%`, top: `${draw.box[1] * 100}%`,
                  width: `${(draw.box[2] - draw.box[0]) * 100}%`, height: `${(draw.box[3] - draw.box[1]) * 100}%` }} />
              )}
            </div>
          )}
        </div>
        {at && canAnswer && !draw && (
          <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
            <Button size="sm" disabled={busy} onClick={startPerson}>Person here</Button>
            {at.spot != null && <Button size="sm" variant="secondary" disabled={busy} onClick={() => mark('nobody', null)}>Nobody there</Button>}
            <span className="text-small muted">"Person here" marks this moment of the video and alerts the operators.</span>
          </div>
        )}
        {at && canAnswer && draw && (
          <div className="stack" style={{ gap: 6 }}>
            <p className="text-small" role="status" style={{ margin: 0 }}>
              <strong>Drag a box around the person</strong> on the picture{draw.box ? ' (or keep the box shown)' : ''}.
              The box teaches the next model what it missed.
            </p>
            <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
              <Button size="sm" disabled={busy || !draw.box} onClick={() => mark('person', draw.box)}>Save: person here</Button>
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => mark('person', null)}>Save without a box</Button>
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => setDraw(null)}>Cancel</Button>
            </div>
          </div>
        )}
        <ol className="stack" style={{ paddingLeft: 20, margin: 0 }}>
          {order.map(({ sp, i }) => (
            <li key={`${sp.t}-${i}`}>
              <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
                <span>{new Date(sp.t * 1000).toLocaleTimeString('en-GB')}</span>
                <span>{sp.kind === 'lying' ? 'Maybe someone lying down' : 'Maybe a person'}</span>
                <span className="text-small muted">AI sure {Math.round(sp.conf * 100)}%</span>
                {sp.moving && <Badge tone="warning">Moving</Badge>}
                {sp.agree && <Badge tone="alert">Another model agrees</Badge>}
                {(sp.opinions ?? []).length > 0 && (
                  <span className="text-small muted">
                    {sp.opinions!.map((o) => `${MODEL_NAME[o.model] ?? o.model} ${Math.round(o.conf * 100)}%`).join(', ')}
                  </span>
                )}
                {answered.get(i) === 'person' && <Badge tone="alert" solid>Person marked</Badge>}
                {answered.get(i) === 'nobody' && <Badge tone="neutral">Nobody there</Badge>}
                <Button size="sm" variant={at?.spot === i ? 'primary' : 'secondary'} onClick={() => go(sp.t, i, false)}>Show</Button>
                <Button size="sm" variant="ghost" onClick={() => go(sp.t - 3, i, true)}>Play slowly from here</Button>
              </div>
            </li>
          ))}
        </ol>
        {cantPlay && (
          <p className="text-small" role="alert">This browser can't play this video. Drone recordings are often H.265
            (HEVC): open this page in Safari on the Mac, or set the drone to record H.264.</p>
        )}
        {source.ready && spots.length === 0 && <p className="muted">Nothing uncertain in this footage.</p>}
        {spots.length > 0 && spots.every((sp) => sp.opinions === undefined) && (
          <p className="text-small muted" role="status">Slower models are checking these places (a few minutes on a laptop). Start looking now.</p>
        )}
      </div>
    </Card>
  );
}
