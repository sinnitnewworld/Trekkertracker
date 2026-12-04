import { Component, Suspense, lazy, useState, type ReactNode } from 'react';
import { siteUrl } from './api';
import { usePoll } from './hooks';
import { MapLegend, SiteMap } from './SiteMap';
import type { MapDto, MapPackInfo } from './types';

const TerrainMap = lazy(() => import('./TerrainMap'));

class Fallback extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

function canDraw(): boolean {
  try {
    const c = document.createElement('canvas');
    return !!(c.getContext('webgl2') || c.getContext('webgl'));
  } catch { return false; }
}

/** The station map. With the site's offline map pack (D72): base map, hill shading and contour lines. Without
 * one, or on a screen that can't draw it: the plain map drawn from the site's own geometry, which needs nothing. */
export function StationMap({ siteId, map, height = 360, packUrl, sampleNote, legend }: {
  siteId: string; map: MapDto; height?: number;
  /** A trail's pack instead of the site's own (D73). */
  packUrl?: string; sampleNote?: string;
  /** Replaces the station legend, e.g. for a trail preview. */
  legend?: ReactNode;
}) {
  const info = usePoll<MapPackInfo>(packUrl ?? siteUrl(siteId, '/map-pack'), 60000);
  const [failed, setFailed] = useState<string | null>(null);
  const man = info.data?.manifest;
  const plain = (note?: string) => (
    <>
      <SiteMap map={map} height={height} />
      {note && <p className="muted text-small">{note}</p>}
    </>
  );
  if (!man || !info.data?.base) return plain();
  if (failed || !canDraw()) return plain(failed ?? "This screen can't draw the detailed map, so the plain map is shown.");
  const fallback = plain("The detailed map didn't load, so the plain map is shown.");
  return (
    <figure className="sitemap">
      <Fallback fallback={fallback}>
        <Suspense fallback={<div className="terrain-map is-loading" style={{ height }} aria-busy="true" />}>
          <TerrainMap key={info.data.base} map={map} pack={{ manifest: man, base: info.data.base }} height={height} onFail={setFailed} />
        </Suspense>
      </Fallback>
      {man.sample && <p className="notice" role="note">{sampleNote ?? 'Sample terrain: made-up hills for the demo, not the real ground. Make the real map pack on the Map page.'}</p>}
      {legend ?? <MapLegend terrain={man.has_terrain} />}
    </figure>
  );
}
