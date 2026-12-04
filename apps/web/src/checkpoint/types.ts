import { t, tx } from '../shared/i18n';

export interface PackPoint { id: string; kind: string; label: string | null }
export interface PackTrek {
  id: string; route: string; start_time: string; status: string; points: PackPoint[];
  checkpoints: { id: string; seq: number; label: string }[];
  registrations: { id: string; booking_ref: string | null; company: string | null; participant_count: number; minors_present: boolean; status: string; provisional: boolean }[];
}
export interface PackGroup { id: string; code: string; trek_id: string; registration_id: string; company: string | null; partner_label: string | null; direction: string; trekkers: number; staff: number; on_trail: number; checked_out: number }
export interface DayPack {
  date: string; generated_at: string; treks: PackTrek[]; groups: PackGroup[];
  trekkers: { id: string; group_id: string; code: string; role: string; status: string }[];
  credentials: { trekker_id: string; token: string; kind: string }[];
}
export interface Notice { id: string; ok: boolean; text: string; at: string }

/** Plain words for the reasons the server can turn a scan or check-in down. Shown with t(). */
export const REJECT: Record<string, string> = {
  override_required: tx('more people than booked: needs a supervisor PIN'),
  consent_required: tx('minors in the group: guardian consent must be confirmed'),
  not_your_group: tx("not your company's group"),
  token_in_use: tx('wristband code already used by someone else'),
  unknown_credential: tx('wristband not recognised'),
  credential_expired: tx('wristband already checked out'),
  unknown_trekker: tx('person not recognised'),
  not_an_entry_point: tx('not an entry point'),
  not_an_exit_point: tx('not an exit point'),
  unknown_checkpoint: tx('checkpoint not recognised'),
  not_a_camp: tx('not a camp'),
  unknown_registration: tx('booking not recognised'),
  unknown_group: tx('group not recognised'),
  unknown_trek: tx('trek not recognised'),
  no_identifier: tx('no wristband or person code'),
};

/** A person's role on the trail, in the screen's language. */
const ROLES: Record<string, string> = { trekker: tx('trekker'), guide: tx('guide'), porter: tx('porter'), cook: tx('cook'), handler: tx('handler') };
export const roleWord = (role: string) => (ROLES[role] ? t(ROLES[role]) : role);
