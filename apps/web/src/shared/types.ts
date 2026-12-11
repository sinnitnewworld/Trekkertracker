import { tx } from './i18n';
export interface Me {
  user_id: string;
  kind: string;
  roles: { role: string; scope_type: string; site_id: string | null; operator_account_id: string | null }[];
  permissions_platform: string[];
}
export interface SiteRef { id: string; name: string; timezone: string }
export interface Landmark { label: string; distance_m: number; direction: string }
export interface Location { lon: number; lat: number; coords: string; landmark?: Landmark }
export interface AlertDto {
  id: string; rule: string; title: string; severity: 'critical' | 'warning' | 'info';
  status: 'open' | 'acknowledged' | 'dismissed' | 'escalated'; group_ids: string[]; confidence: number | null;
  first_seen: string; last_seen: string; location: Location | null; version: number; turn_back_id?: string | null;
}
export interface GroupDto {
  id: string; code: string; trek_id: string; registration_id: string; booking_ref: string | null; company: string | null;
  partner_label: string | null; direction: 'outbound' | 'return'; expected_size: number; parent_group_id: string | null;
  trekkers: number; staff: number; on_trail: number; checked_out: number; minors_present: boolean;
}
export interface Overview {
  date: string;
  treks: { id: string; route: string; start_time: string; status: string; start_date: string; end_date: string }[];
  people: { registered: number; checked_in: number; on_trail: number; staff_on_trail?: number; checked_out: number };
  alerts: { critical: number; warning: number; info: number };
  incidents_open: number;
  groups: GroupDto[];
}
export interface IncidentListItem { id: string; code: string; status: string; title: string; severity: string; opened_at: string; version: number }
export interface IncidentDto {
  id: string; code: string; status: string; alert_id: string; outcome: string | null; version: number; opened_at: string;
  timeline: { from: string; to: string; at: string; by: string; note: string | null }[];
  notifications: { id: string; channel: string; status: string }[];
  handovers: { agency_id: string; channel: string; at: string }[];
}
export interface RadioScriptDto { incident_id: string; code: string; lines: string[]; coords: string | null }
export interface Contacts {
  roster: { id: string; name: string; duty: string; has_phone: boolean }[];
  agencies: { id: string; name: string; role: string; radio_channel: string | null; phone: string | null }[];
}

/** Plain-language names for alert rules (design system: "say what was seen"). */
export const RULE_LABEL: Record<string, string> = {
  A6: 'Late at a checkpoint',
  A2: 'Off the trail',
  A3: 'Not moving',
  'A2+A3': 'Off the trail and not moving',
  A7: 'Inside a restricted area',
  A1: 'Head count doesn\'t match',
  A4: 'Someone may have fallen',
  A5: 'Group spread out',
  A8: 'Dangerous animal near the trail',
  A9: 'Fire or smoke',
  A10: 'Trail may be blocked',
  A11: 'Crowding on the trail',
  turn_back_health: 'Turning back: unwell or injured',
  turn_back_no_escort: 'Turning back without an escort',
  person_marked: 'Person seen on a replay',
};

export interface AttentionItem { alert_id: string; severity: string; title: string; stage: 'sound' | 'banner' | 'paged'; unacknowledged_s: number; page_after_s: number }
export interface ZoneRow {
  zone_id: string; label: string; status: 'clear' | 'warning' | 'alert' | 'stale' | 'unknown' | 'aerial_unavailable';
  reason: string | null; expected: number; last_count: number | null; last_check_at: string | null;
  groups: { code: string; people: number; basis: string }[];
}
export interface NoFly { id: string; reason: 'no_fly' | 'weather' | 'night'; note: string | null; since: string; until: string | null }
export interface Handover {
  hash: string;
  open_alerts: { id: string; title: string; severity: string; status: string }[];
  open_incidents: { id: string; code: string; status: string }[];
  stale_zones: { id: string; label: string; status: string; reason: string | null }[];
  devices_not_heard: { id: string; label: string; last_seen_at: string | null }[];
  messages_not_sent: { id: string; status: string; attempts: number }[];
  no_fly: { reason: string } | null;
}
export interface Readiness { overall: 'ok' | 'warn' | 'fail'; items: { key: string; label: string; state: 'ok' | 'warn' | 'fail'; detail: string | null }[] }

/** Shown with t() on the phone screens. */
export const NO_DRONE_REASON: Record<string, string> = { no_fly: tx('no-fly set'), weather: tx('weather'), night: tx('night') };

// ---- drones and video (R1 step 7)
export interface DroneDto {
  id: string; label: string; model: string; tier: number; registration_ref: string | null;
  permission_valid_until: string | null; registration_valid: boolean; telemetry: string; placement: string;
  camera: string; max_flight_min: number; category: string; needs_observer_with_goggles: boolean;
  relay_mask: string; limits: { rain: string; max_wind_ms: number; min_temp_c: number; max_temp_c: number };
  limits_verified: boolean;
}
export interface Battery { minutes_left: number; minutes_needed: number; return_now: boolean; reason: string | null; cold: boolean }
export interface VideoSourceDto { id: string; kind: string; status: 'waiting' | 'live' | 'stalled' | 'ended'; latency_ms: number | null; fps: number | null; last_frame_at: string | null; capture_input: string | null }
export interface PatrolDto {
  id: string; drone: { id: string; label: string; model: string }; pilot: string | null; observer_name: string | null;
  mode: string; status: string; started_at: string; ended_at: string | null; battery_start_pct: number | null;
  conditions: { rain?: string; wind_ms?: number; temp_c?: number; source?: string } | null;
  video_sources: VideoSourceDto[]; battery: Battery | null;
}
export interface PatrolStart {
  patrol_id: string; video_source_id: string; warnings: string[]; approved_relay_apps: string[];
  stream_key?: string; short_rtmp_url?: string; rtmp_url?: string; rtmp_server?: string; rtmp_stream_key?: string; rtsp_url?: string;
  srt_url?: string; qr_svg?: string; capture_input?: string; start_command?: string;
}
export interface Instruction {
  instruction_id: string; zone_id: string; zone: string; target: [number, number]; alt_m: number; pitch_deg: number;
  scan_s: number; status: 'issued' | 'scanning' | 'done' | 'skipped'; scan_started_at: string | null;
  at_instructed_point: boolean | null; expected: { group_label: string; count: number }[]; expected_total: number;
  battery: Battery; kind?: 'scan' | 'search'; fly?: Fly | null;
  search?: { ring: number; radius_m: number; missing: number; previous_ring_seen: number | null;
    points: { compass: string; lon: number; lat: number }[]; last_known: LastKnown[] };
}
/** Bearing and distance from where the drone last was (its telemetry, else the last scan point, else the station). */
export interface Fly { bearing_deg: number; compass: string; distance_m: number }
export interface LastKnown { group_label: string; people: number; lon: number | null; lat: number | null; at: string | null; age_min: number | null; source: string | null; fly: Fly | null }
export interface ScanResult { zone: string; seen: number; expected: number; missing: number; coverage_fraction: number; groups: { group_label: string; count: number }[]; last_known: LastKnown[] }
export interface ScanDone {
  zone_check: { people_count: number } | null; note: string | null; result?: ScanResult | null; search?: Instruction | null;
  ring?: { ring: number; people_seen: number; missing: number }; stopped?: string | null;
}
export interface LeadDto {
  kind: 'alert' | 'observation'; id: string; type: 'fall' | 'apart'; title: string; at: string; lon: number | null; lat: number | null;
  confidence: number | null; evidence_id: string | null; fly: Fly | null;
}
export interface UploadDto { id: string; kind: string; filename: string; status: string; result: Record<string, unknown>; error: string | null; created_at?: string }
/** `confirmed`: seen in enough frames to count (a box seen once is shown as "checking" and never counted).
 *  `held`: a confirmed person the AI missed in this frame, drawn where they should be. Older stations send neither. */
export interface OverlayBox { bbox: [number, number, number, number]; class: string; conf: number; track_id: number; approximate: boolean; confirmed?: boolean; held?: boolean }
export interface OverlayFrame { type: 'overlay.frame'; video_source_id: string; frame_ts: string; latency_ms: number | null; boxes: OverlayBox[] }
export interface QueueRow { zone_id: string; label: string; priority: number; status: string; expected: number }
type Geo = { type: string; coordinates: unknown };
export interface MapDto {
  routes: { id: string; stable_id?: string; name: string; geometry: Geo }[];
  zones: { id: string; label: string; geometry: Geo; status: string | null; reason: string | null; expected: number }[];
  areas: { id: string; label: string; kind: string; geometry: Geo }[];
  points: { id: string; label: string; kind: string; lon: number; lat: number }[];
  checkpoints: { id: string; label: string; lon: number; lat: number }[];
  groups: { group_id: string; code: string; lon: number; lat: number; at: string; accuracy_m: number | null }[];
  observations: { id: string; class: string; conf: number; lon: number; lat: number; geo_quality: string; error_radius_m: number | null; placement: string | null; t: string }[];
  patrols: { patrol_id: string; lon: number; lat: number; status: string }[];
}

export interface MapPackManifest {
  key: string;
  created_at: string;
  bbox: [number, number, number, number];
  files: { basemap?: { tiles: number; minzoom: number; maxzoom: number }; terrain?: { tiles: number; minzoom: number; maxzoom: number } };
  sources: { layer: string; source: string; licence: string }[];
  attribution: string;
  sample: boolean;
  has_basemap: boolean;
  has_terrain: boolean;
  size_bytes: number;
}
export interface MapPackStatus { state: 'none' | 'requested' | 'building' | 'ready' | 'failed'; step?: string | null; error?: string | null; updated_at?: string }
export interface MapPackInfo { status: MapPackStatus; manifest: MapPackManifest | null; base: string | null }
export type MapPack = { manifest: MapPackManifest; base: string };
/** D80 review page. */
export interface SecondLookDto {
  id: string; patrol_id: string; instruction_id: string | null; reason: 'scan' | 'timed' | 'asked';
  status: 'queued' | 'running' | 'done' | 'failed' | 'no_footage'; from: string; to: string; created_at: string;
  finished_at: string | null; error: string | null; verdict: { kind: 'go_to' | 'recheck' | 'clear' | 'no_footage'; text: string } | null;
  people: number | null; people_live: number | null; expected: number | null;
  /** About how many different people the look tracked (D82); `people` (most seen together) drives the verdict. */
  people_tracked?: number | null;
  points: { lat: number | null; lon: number | null; confidence: number; evidence_id: string | null }[];
  frames: number | null; model: string | null; seconds_taken: number | null;
  /** Weak, unconfirmed sightings for a person to check on the replay (D81), in time order. */
  look_here: LookHereSpot[]; size: string | null;
  marks: { answer: 'person' | 'nobody'; spot: number | null; t: number; at: string; box: number[] | null; alert_id: string | null; evidence_id: string | null }[];
  second_opinion_s: number | null;
}
/** The drone's own recording uploaded after landing, searched in full detail (D81). */
export interface UploadedFootage {
  id: string; patrol_id: string; filename: string; status: 'uploading' | 'queued' | 'analysing' | 'done' | 'failed';
  created_at: string; from: string | null; to: string | null; size: string | null; frames: number | null;
  look_here: LookHereSpot[]; second_opinion_s: number | null; marks: SecondLookDto['marks'];
  /** D82: about how many different people the recording showed, and the most seen together. */
  people_tracked?: number | null; people_together?: number | null;
}
export interface LookHereSpot {
  t: number; at: string; box: [number, number, number, number]; kind: 'person' | 'lying'; conf: number;
  moving: boolean; movement: number | null; score: number; track_id: number | null;
  /** Slower models' scores on a close-up of the place; `agree`: one of them is fairly sure (D81). */
  opinions?: { model: string; conf: number }[]; agree?: boolean;
}
export interface ReviewItem {
  observation_id: string; class: string; confidence: number; at: string; patrol_id: string;
  source: 'live' | 'second look' | 'upload'; zone_id: string | null; evidence_id: string;
}
export interface ReviewQueue { items: ReviewItem[]; waiting: number }
export interface RecordingPiece { name: string; from: string; to: string; bytes: number }
