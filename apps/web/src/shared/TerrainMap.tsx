import { useEffect, useRef } from 'react';
import maplibregl, { type LayerSpecification, type StyleSpecification } from 'maplibre-gl';
import mlcontour from 'maplibre-contour';
import { layers, namedFlavor } from '@protomaps/basemaps';
import 'maplibre-gl/dist/maplibre-gl.css';
import type { Feature, FeatureCollection, Geometry } from 'geojson';
import type { MapDto, MapPack } from './types';

type XY = [number, number];
type FC = FeatureCollection;

const ZONE_TONE: Record<string, string> = {
  alert: '--status-alert', warning: '--status-warning', stale: '--status-warning', clear: '--status-ok',
  unknown: '--border-strong', aerial_unavailable: '--status-neutral',
};

/** A ring of points `r` metres around a place, for "approximately here" circles. */
function circle([lon, lat]: XY, r: number, n = 40): XY[] {
  const k = 111_320, c = Math.cos((lat * Math.PI) / 180);
  return Array.from({ length: n + 1 }, (_, i) => {
    const a = (i / n) * 2 * Math.PI;
    return [lon + (r * Math.sin(a)) / (k * c), lat + (r * Math.cos(a)) / k] as XY;
  });
}

function overlays(map: MapDto, tone: (v: string) => string): Record<string, FC> {
  const f = (geometry: Geometry, properties: Record<string, unknown>): Feature => ({ type: 'Feature', geometry, properties });
  const fc = (features: Feature[]): FC => ({ type: 'FeatureCollection', features });
  return {
    zones: fc(map.zones.map((z) => f(z.geometry as Geometry, {
      colour: tone(ZONE_TONE[z.status ?? 'unknown']), checked: !!z.status && z.status !== 'unknown',
      title: `${z.label}: ${z.status ?? 'not checked yet'}${z.expected ? `, ${z.expected} expected` : ''}`,
    }))),
    areas: fc(map.areas.map((a) => f(a.geometry as Geometry, { kind: a.kind, title: `${a.label} (${a.kind})` }))),
    routes: fc(map.routes.map((r) => f(r.geometry as Geometry, { title: r.name }))),
    checkpoints: fc(map.checkpoints.map((c) => f({ type: 'Point', coordinates: [c.lon, c.lat] }, { title: c.label }))),
    points: fc(map.points.map((p) => f({ type: 'Point', coordinates: [p.lon, p.lat] }, { title: p.label }))),
    sightings: fc(map.observations.map((o) => f({ type: 'Point', coordinates: [o.lon, o.lat] }, {
      title: `Drone saw: ${o.class} ${Math.round(o.conf * 100)}%${o.geo_quality !== 'fine' ? ` (approximate, ±${Math.round(o.error_radius_m ?? 0)} m)` : ''}`,
    }))),
    rings: fc(map.observations.filter((o) => o.geo_quality !== 'fine' && o.error_radius_m)
      .map((o) => f({ type: 'Polygon', coordinates: [circle([o.lon, o.lat], o.error_radius_m!)] }, {}))),
    groups: fc(map.groups.map((g) => f({ type: 'Point', coordinates: [g.lon, g.lat] }, { title: `${g.code} GPS`, code: g.code }))),
    patrols: fc(map.patrols.map((t) => f({ type: 'Point', coordinates: [t.lon, t.lat] }, {
      scanning: t.status === 'scanning', title: t.status === 'scanning' ? 'Drone scanning here' : 'Next drone check point',
    }))),
  };
}

function bounds(map: MapDto): maplibregl.LngLatBounds | null {
  const b = new maplibregl.LngLatBounds();
  const walk = (c: unknown) => {
    if (Array.isArray(c) && typeof c[0] === 'number') b.extend(c as XY);
    else if (Array.isArray(c)) c.forEach(walk);
  };
  [...map.routes, ...map.zones, ...map.areas].forEach((x) => walk(x.geometry.coordinates));
  return b.isEmpty() ? null : b;
}

/** The detailed station map (D72): the site's own offline base map, hill shading and contour lines, all served by
 * the field station, with routes, zones, groups and sightings on top. Loaded only when the site has a map pack. */
export default function TerrainMap({ map, pack, height, onFail }: { map: MapDto; pack: MapPack; height: number; onFail: (why: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const view = useRef<maplibregl.Map | null>(null);
  const latest = useRef(map);
  latest.current = map;

  useEffect(() => {
    const el = box.current!;
    const css = getComputedStyle(el);
    const tone = (v: string) => css.getPropertyValue(v).trim() || '#888';
    const dark = css.getPropertyValue('color-scheme').includes('dark');
    const man = pack.manifest;
    const origin = window.location.origin;
    const base = `${origin}${pack.base}`;
    const [w, s, e, n] = man.bbox;
    const style: StyleSpecification = { version: 8, sources: {}, layers: [] };
    let dem: InstanceType<typeof mlcontour.DemSource> | null = null;
    if (man.has_basemap) {
      style.glyphs = `${base}/fonts/{fontstack}/{range}.pbf`;
      style.sprite = `${base}/sprites/${dark ? 'dark' : 'light'}`;
      style.sources.protomaps = { type: 'vector', tiles: [`${base}/tiles/basemap/{z}/{x}/{y}`], bounds: [w, s, e, n],
        minzoom: man.files.basemap!.minzoom, maxzoom: man.files.basemap!.maxzoom, attribution: '' };
      // No boundary lines: a trail map never needs them, and it keeps India's outer boundary off our screens.
      style.layers = (layers('protomaps', namedFlavor(dark ? 'dark' : 'light'), { lang: 'en' }) as LayerSpecification[])
        .filter((l) => !l.id.includes('boundar'));
    } else {
      style.layers = [{ id: 'background', type: 'background', paint: { 'background-color': tone('--map-ground') } }];
    }
    if (man.has_terrain) {
      const t = man.files.terrain!;
      dem = new mlcontour.DemSource({ url: `${base}/tiles/terrain/{z}/{x}/{y}`, encoding: 'terrarium', maxzoom: t.maxzoom, worker: false });
      dem.setupMaplibre(maplibregl);
      style.sources.terrain = { type: 'raster-dem', tiles: [dem.sharedDemProtocolUrl], encoding: 'terrarium', tileSize: 256,
        bounds: [w, s, e, n], minzoom: t.minzoom, maxzoom: t.maxzoom };
      style.sources.contours = { type: 'vector', maxzoom: 15, tiles: [dem.contourProtocolUrl({
        multiplier: 1, thresholds: { 11: [100, 500], 12: [50, 200], 13: [20, 100], 14: [20, 100], 15: [10, 50] },
        elevationKey: 'ele', levelKey: 'level', contourLayer: 'contours' })] };
      // Shading and contours go under roads, water names and labels.
      const at = style.layers.findIndex((l) => /^(water|roads|buildings|places|pois)/.test(l.id) && l.id !== 'water');
      const ink = tone('--ink-muted');
      const terrainLayers: LayerSpecification[] = [
        { id: 'hillshade', type: 'hillshade', source: 'terrain', paint: {
          'hillshade-exaggeration': 0.45, 'hillshade-shadow-color': dark ? '#000000' : '#5a6270',
          'hillshade-highlight-color': dark ? '#3a4150' : '#ffffff' } },
        { id: 'contours', type: 'line', source: 'contours', 'source-layer': 'contours',
          paint: { 'line-color': ink, 'line-opacity': ['match', ['get', 'level'], 1, 0.55, 0.3],
            'line-width': ['match', ['get', 'level'], 1, 1, 0.5] } },
      ];
      if (man.has_basemap) terrainLayers.push({ id: 'contour-labels', type: 'symbol', source: 'contours', 'source-layer': 'contours',
        filter: ['>', ['get', 'level'], 0], layout: { 'symbol-placement': 'line', 'text-size': 11, 'text-field': ['concat', ['number-format', ['get', 'ele'], {}], ' m'],
          'text-font': ['Noto Sans Regular'] }, paint: { 'text-color': ink, 'text-halo-color': tone('--surface'), 'text-halo-width': 1.5 } });
      style.layers.splice(at < 0 ? style.layers.length : at, 0, ...terrainLayers);
    }

    let m: maplibregl.Map;
    try {
      m = new maplibregl.Map({
        container: el, style, attributionControl: false, minZoom: man.has_basemap ? 9 : 8, maxZoom: 18,
        maxBounds: [[w - 0.02, s - 0.02], [e + 0.02, n + 0.02]], bounds: bounds(latest.current) ?? [[w, s], [e, n]],
        fitBoundsOptions: { padding: 32 }, dragRotate: false, pitchWithRotate: false, cooperativeGestures: false,
      });
    } catch (x) {
      onFail(`This screen can't draw the detailed map (${(x as Error).message}).`);
      return undefined;
    }
    m.touchZoomRotate.disableRotation();
    m.getCanvas().setAttribute('aria-label', 'Site map with terrain: trail, zones, groups and drone sightings. Use the arrow keys to move and + or - to zoom.');
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    m.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left');
    m.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: man.attribution }), 'bottom-right');
    m.on('error', (ev) => console.warn('map:', ev.error?.message));
    const init = () => {
      const data = overlays(latest.current, tone);
      for (const [id, fc] of Object.entries(data)) m.addSource(id, { type: 'geojson', data: fc });
      const ok = tone('--status-ok'), alert = tone('--status-alert'), warn = tone('--status-warning');
      const surface = tone('--surface'), ink = tone('--ink'), brand = tone('--brand');
      const add = (l: LayerSpecification) => m.addLayer(l);
      // Zones are narrow corridors along the trail: a thick outline makes their status colour a band, as on the plain map.
      add({ id: 'zones-fill', type: 'fill', source: 'zones', paint: { 'fill-color': ['get', 'colour'], 'fill-opacity': ['case', ['get', 'checked'], 0.4, 0.15] } });
      add({ id: 'zones-line', type: 'line', source: 'zones', layout: { 'line-join': 'round' }, paint: {
        'line-color': ['get', 'colour'], 'line-opacity': ['case', ['get', 'checked'], 0.85, 0.35],
        'line-width': ['interpolate', ['linear'], ['zoom'], 11, 7, 14, 5, 17, 3] } });
      add({ id: 'areas-fill', type: 'fill', source: 'areas', filter: ['==', ['get', 'kind'], 'restricted'], paint: { 'fill-color': alert, 'fill-opacity': 0.18 } });
      add({ id: 'areas-line', type: 'line', source: 'areas', paint: {
        'line-color': ['match', ['get', 'kind'], 'restricted', alert, 'hazard', warn, ok], 'line-width': 2,
        'line-dasharray': ['match', ['get', 'kind'], 'restricted', ['literal', [1, 0]], ['literal', [3, 2]]] } });
      add({ id: 'routes-casing', type: 'line', source: 'routes', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': surface, 'line-width': 7 } });
      add({ id: 'routes', type: 'line', source: 'routes', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': brand, 'line-width': 4 } });
      add({ id: 'rings', type: 'fill', source: 'rings', paint: { 'fill-color': warn, 'fill-opacity': 0.1, 'fill-outline-color': warn } });
      add({ id: 'points', type: 'circle', source: 'points', paint: { 'circle-radius': 7, 'circle-color': ink, 'circle-stroke-color': surface, 'circle-stroke-width': 2 } });
      add({ id: 'checkpoints', type: 'circle', source: 'checkpoints', paint: { 'circle-radius': 6, 'circle-color': surface, 'circle-stroke-color': ink, 'circle-stroke-width': 2.5 } });
      add({ id: 'sightings', type: 'circle', source: 'sightings', paint: { 'circle-radius': 5, 'circle-color': warn, 'circle-stroke-color': surface, 'circle-stroke-width': 1.5 } });
      add({ id: 'patrols', type: 'circle', source: 'patrols', paint: { 'circle-radius': 12, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-color': ink, 'circle-stroke-width': 2 } });
      add({ id: 'groups', type: 'circle', source: 'groups', paint: { 'circle-radius': 8, 'circle-color': brand, 'circle-stroke-color': surface, 'circle-stroke-width': 2 } });
      // What is under the pointer, in words.
      const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, className: 'map-tip' });
      const hoverable = ['groups', 'sightings', 'patrols', 'checkpoints', 'points', 'routes', 'areas-line', 'zones-fill'];
      m.on('mousemove', (ev) => {
        const hit = m.queryRenderedFeatures(ev.point, { layers: hoverable }).find((x) => x.properties?.title);
        m.getCanvas().style.cursor = hit ? 'pointer' : '';
        if (hit) popup.setLngLat(ev.lngLat).setText(String(hit.properties.title)).addTo(m); else popup.remove();
      });
      m.on('mouseout', () => popup.remove());
      el.dataset.ready = 'true';
      el.dataset.counts = `${latest.current.zones.length} zones, ${latest.current.observations.length} sightings`;
    };
    // Our shapes go on as soon as the style is ready, without waiting for every terrain tile.
    if (m.isStyleLoaded()) init(); else m.once('style.load', init);
    view.current = m;
    return () => { m.remove(); view.current = null; };
    // The map is made once per pack; new positions are pushed in below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pack.manifest.created_at]);

  useEffect(() => {
    const m = view.current;
    if (!m || !m.isStyleLoaded()) return;
    const css = getComputedStyle(box.current!);
    const data = overlays(map, (v) => css.getPropertyValue(v).trim() || '#888');
    for (const [id, fc] of Object.entries(data)) (m.getSource(id) as maplibregl.GeoJSONSource | undefined)?.setData(fc);
    box.current!.dataset.counts = `${map.zones.length} zones, ${map.observations.length} sightings`;
  }, [map]);

  return <div ref={box} className="terrain-map" style={{ height }} />;
}
