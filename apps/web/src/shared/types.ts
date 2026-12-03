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
  people: { registered: number; checked_in: number; on_trail: number; checked_out: number };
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
  turn_back_health: 'Turning back: unwell or injured',
  turn_back_no_escort: 'Turning back without an escort',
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

export const NO_DRONE_REASON: Record<string, string> = { no_fly: 'no-fly set', weather: 'weather', night: 'night' };
