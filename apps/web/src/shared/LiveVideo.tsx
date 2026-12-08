import { useEffect, useRef, useState } from 'react';
import { Badge } from '@trekker-tracker/ui';
import { siteUrl } from './api';
import type { OverlayBox, OverlayFrame, VideoSourceDto } from './types';

/** Plays a patrol's live video over WebRTC (WHEP through the station) and draws the AI boxes on top. The boxes come
 *  over a WebSocket; when the picture can't play (e.g. on a slow link) the boxes still show on a dark panel. */
export function LiveVideo({ siteId, source, picture = true, compact = false, emptyText, countLabel }: {
  siteId: string; source: VideoSourceDto;
  /** false: boxes only, no video (saves the phone's data and the Wi-Fi). */
  picture?: boolean;
  /** For the pilot page: no badge row or note (the page shows its own, translated). */
  compact?: boolean; emptyText?: string; countLabel?: (n: number) => string;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [playing, setPlaying] = useState(false);
  const [last, setLast] = useState<OverlayFrame | null>(null);
  const [wsOk, setWsOk] = useState(false);

  useEffect(() => {
    if (!picture || !source.kind.startsWith('live') || source.status !== 'live') return;
    let pc: RTCPeerConnection | null = null;
    let cancelled = false;
    (async () => {
      try {
        pc = new RTCPeerConnection();
        pc.addTransceiver('video', { direction: 'recvonly' });
        pc.ontrack = (e) => { if (video.current) { video.current.srcObject = e.streams[0]; setPlaying(true); } };
        await pc.setLocalDescription(await pc.createOffer());
        await new Promise<void>((res) => {
          if (pc!.iceGatheringState === 'complete') return res();
          const t = setTimeout(res, 1500);
          pc!.onicegatheringstatechange = () => { if (pc!.iceGatheringState === 'complete') { clearTimeout(t); res(); } };
        });
        const r = await fetch(siteUrl(siteId, `/video-sources/${source.id}/whep`), {
          method: 'POST', body: pc.localDescription!.sdp, headers: { 'Content-Type': 'application/sdp' }, credentials: 'same-origin',
        });
        if (!r.ok || cancelled) return;
        await pc.setRemoteDescription({ type: 'answer', sdp: await r.text() });
      } catch { /* no picture: the boxes still draw */ }
    })();
    return () => { cancelled = true; pc?.close(); setPlaying(false); };
  }, [siteId, source.id, source.kind, source.status, picture]);

  useEffect(() => {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    let ws: WebSocket | null = null;
    let retry: number | undefined;
    const open = () => {
      ws = new WebSocket(`${proto}://${location.host}${siteUrl(siteId, `/video-sources/${source.id}/overlay`)}`);
      ws.onopen = () => setWsOk(true);
      ws.onmessage = (e) => setLast(JSON.parse(e.data));
      ws.onclose = () => { setWsOk(false); retry = window.setTimeout(open, 3000); };
    };
    open();
    return () => { window.clearTimeout(retry); if (ws) { ws.onclose = null; ws.close(); } };
  }, [siteId, source.id]);

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const rect = c.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    c.width = Math.round(rect.width * dpr);
    c.height = Math.round(rect.height * dpr);
    const g = c.getContext('2d');
    if (!g) return;
    g.clearRect(0, 0, c.width, c.height);
    if (!last) return;
    const stale = Date.now() - new Date(last.frame_ts).getTime() > 3000;
    if (stale) return;
    g.lineWidth = 2 * dpr;
    g.font = `${12 * dpr}px system-ui, sans-serif`;
    for (const b of last.boxes) {
      const [x1, y1, x2, y2] = [b.bbox[0] * c.width, b.bbox[1] * c.height, b.bbox[2] * c.width, b.bbox[3] * c.height];
      const sure = isSure(b);
      // Counted: solid yellow (red for a hazard). Checking (seen once so far): thin white, never counted.
      g.strokeStyle = !sure ? 'rgba(255,255,255,0.75)' : b.class === 'person' ? '#ffd400' : '#ff4d4d';
      g.lineWidth = (sure ? 2 : 1) * dpr;
      g.globalAlpha = b.held ? 0.6 : 1;
      g.setLineDash(b.approximate ? [6 * dpr, 4 * dpr] : []);
      g.strokeRect(x1, y1, x2 - x1, y2 - y1);
      g.globalAlpha = 1;
      const label = !sure ? 'checking' : b.held ? `${b.class}, hidden` : `${b.class} ${Math.round(b.conf * 100)}%`;
      const w = g.measureText(label).width + 8 * dpr;
      g.fillStyle = 'rgba(0,0,0,0.7)';
      g.fillRect(x1, Math.max(0, y1 - 18 * dpr), w, 18 * dpr);
      g.fillStyle = '#fff';
      g.fillText(label, x1 + 4 * dpr, Math.max(13 * dpr, y1 - 5 * dpr));
    }
  }, [last]);

  // Only people the AI has confirmed (seen in two frames or more) are counted; one track is one person.
  const people = last ? new Set(last.boxes.filter((b) => b.class === 'person' && isSure(b)).map((b) => b.track_id)).size : 0;
  const checking = last ? last.boxes.filter((b) => !isSure(b)).length : 0;
  return (
    <div className="stack">
      <div className="live">
        <video ref={video} autoPlay muted playsInline aria-label="Live drone video" className={playing ? '' : 'is-hidden'} />
        {!playing && (
          <div className="live-empty">
            {compact ? emptyText : source.status === 'live' ? 'Picture not playing here; AI boxes still shown' : source.status === 'stalled'
              ? 'Video stopped arriving' : 'Waiting for the drone video'}
          </div>
        )}
        <canvas ref={canvas} aria-hidden="true" />
        {compact && last && countLabel && <span className="live-count">{countLabel(people)}</span>}
      </div>
      {!compact && <>
      <div className="row" style={{ flexWrap: 'wrap' }}>
        <Badge tone={source.status === 'live' ? 'ok' : source.status === 'stalled' ? 'alert' : 'neutral'} icon="drone">
          {source.status === 'live' ? 'Live' : source.status === 'stalled' ? 'Stalled' : source.status === 'ended' ? 'Ended' : 'Waiting'}
        </Badge>
        {source.latency_ms != null && source.status === 'live' && <Badge tone={source.latency_ms > 1000 ? 'warning' : 'neutral'}>AI {source.latency_ms} ms behind</Badge>}
        {last && <Badge tone="neutral">{people} {people === 1 ? 'person' : 'people'} in view</Badge>}
        {last && checking > 0 && <Badge tone="neutral">AI checking {checking} more</Badge>}
        {!wsOk && <Badge tone="warning">Boxes reconnecting</Badge>}
      </div>
      <p className="muted text-small">Yellow boxes are counted: the AI saw them in two frames or more. Thin white boxes
        are still being checked and are not counted. Dashed boxes have an approximate map position (no telemetry from this drone).</p>
      </>}
    </div>
  );
}

/** A box the station has confirmed. Older stations don't say, and everything they sent was counted. */
function isSure(b: OverlayBox): boolean {
  return b.confirmed !== false;
}
