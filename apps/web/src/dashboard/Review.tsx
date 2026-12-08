import { useEffect, useState } from 'react';
import { Badge, Button, Card, DashboardGrid, EmptyState } from '@trekker-tracker/ui';
import { ApiError, api, siteUrl } from '../shared/api';
import { hhmm, usePoll } from '../shared/hooks';
import type { PatrolDto, RecordingPiece, ReviewQueue, SecondLookDto } from '../shared/types';
import { Updated } from '../shared/Updated';

const VERDICT: Record<string, { tone: 'ok' | 'warning' | 'alert' | 'neutral'; label: string }> = {
  go_to: { tone: 'alert', label: 'Go there' },
  recheck: { tone: 'warning', label: 'Check again' },
  clear: { tone: 'ok', label: 'Can move on' },
  no_footage: { tone: 'neutral', label: 'No recording' },
};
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
              <Looks siteId={siteId} patrol={patrol} />
              <Findings siteId={siteId} patrolId={patrol.id} canAnswer={canAnswer} />
              <Recordings siteId={siteId} patrolId={patrol.id} />
            </DashboardGrid>
          )}
        </>
      )}
    </div>
  );
}

function Looks({ siteId, patrol }: { siteId: string; patrol: PatrolDto }) {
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
          {looks.data?.map((l) => <LookRow key={l.id} look={l} />)}
        </ul>
      )}
    </Card>
  );
}

function LookRow({ look }: { look: SecondLookDto }) {
  const v = look.verdict ? VERDICT[look.verdict.kind] : null;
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
          {look.people ?? 0} people (live view {look.people_live ?? 0}){look.expected != null ? `, ${look.expected} expected` : ''}.
          {' '}{look.frames ?? 0} frames in {look.seconds_taken ?? '?'} s
        </div>
      )}
    </li>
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
