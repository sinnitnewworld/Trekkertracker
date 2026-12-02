# 7. Internal domain events

Server modules communicate through domain events (architecture doc 1 §1.3). Events are written in the same transaction as the change, through the outbox. They are delivered on the field station by `LISTEN/NOTIFY` plus polling, and they also feed the WebSocket messages ([03](03-realtime-api.md)) and sync ([05](05-sync-api.md)).

**Envelope:**
```json
{ "event_id": "uuidv7", "type": "safety.alert.upserted", "site_id": "…",
  "actor": { "kind": "user|device|system|partner|node", "id": "…" },
  "hlc": "…", "entity_id": "…", "data": { … } }
```

`actor.kind` matters: the `notification` module only accepts `safety.incident.*` events whose originating action has `actor.kind = user` (ADR-009). The `attention` module only addresses duty-roster staff (ADR-015).

| Module | Event | Key data | Consumers |
|---|---|---|---|
| site_config | `site_config.version_published` | version, routes changed | safety, aerial_ops, WS |
| booking | `booking.registration.upserted` | registration_id, counts | identity, WS |
| | `booking.registration.cancelled` | registration_id, after_checkin | identity, reconciliation |
| | `booking.provisional.created` | registration_id (D38) | reconciliation, billing |
| | `booking.provisional.matched` | provisional_id → booking_ref | billing, webhooks |
| | `booking.registration.imported` | registration_id, importer (D48) | identity, reconciliation |
| identity | `identity.trekker.created` | trekker_id, group_id | tracking, billing |
| | `identity.group.split` | parent, new group, trekker_ids (D29) | safety |
| | `identity.group.merged` | from, into | safety |
| | `identity.override.used` | registration_id, extras, supervisor (D28) | billing, audit |
| | `identity.credential.revoked` | credential_id | tracking |
| tracking | `tracking.rollcall.recorded` | camp, kind (in/out), group, present, missing (D54) | safety, WS, camp link |
| | `tracking.turn_back.recorded` | group, new group, reason, escort, exit (D51) | safety (expected presence, health alert), company view, WS |
| | `tracking.scan.recorded` | trekker, checkpoint, scanned_at | safety, billing, WS, webhooks |
| | `tracking.position.batch` | subject, fixes | safety, WS |
| | `tracking.device.silent` | device_id, last_seen | safety (lower GPS confidence), WS |
| aerial_ops | `aerial.patrol.started` / `.ended` | patrol_id, drone, mode | perception, WS |
| | `aerial.planner.instruction` | instruction | WS, `/ws/pilot` |
| | `aerial.noflight.changed` | active, reason (D34) | safety, WS |
| perception | `perception.observation.batch` | observation ids, zone ids | safety |
| | `perception.zone.checked` | zone_id, count, coverage | safety |
| | `perception.video.status` | source, state, latency | WS, health |
| safety | `safety.zone.status_changed` | zone, status, reason | aerial_ops (planner), WS |
| | `safety.group.overdue` | group, minutes | WS |
| | `safety.alert.upserted` | alert summary | attention, aerial_ops (boost), WS, jobs (evidence) |
| | `safety.alert.acknowledged` / `.dismissed` | alert_id, by, reason | attention, WS |
| | `safety.incident.opened` | incident_id, by user | notification, WS |
| | `safety.incident.company_notice` | incident_id, operator_account_id, booking_ref, group_code, zone (D46) | company view, webhooks |
| | `safety.incident.transitioned` | from, to, by | notification, WS |
| | `safety.trek.closed` | trek_id | billing, webhooks |
| | `safety.trek.close_blocked` | unresolved, open incidents (D31) | WS |
| attention | `attention.level_changed` | alert_id, level (D32) | WS |
| | `attention.page_sent` / `.page_acked` | page_id, staff user | WS, audit |
| notification | `notification.queued` / `.sent` / `.failed` | channel, status | WS |
| shifts | `shift.taken_over` | from, to, summary_hash (D33) | WS, audit |
| billing | `billing.count_finalised` | registration, billable count | webhooks, reports |
| platform | `platform.health.level_changed` | L0–L4, reasons | WS, heartbeat |
| | `platform.clock.offset_changed` | offset_s (D35) | safety (trek start gate), WS |
| sync | `sync.status_changed` | online, queued | WS |
| aerial_ops | `aerial.weather.blocked` | drone, limit exceeded (D57) | WS, planner |
| platform | `platform.weather.forecast_updated` | site, age, warnings | WS |
| safety | `safety.incident.handover_recorded` | incident, agency, channel (D59) | WS, audit |
| platform | `platform.controlpoint.heard` | control point, last heard (D55) | WS, base dashboard |
| platform | `platform.role.changed` | user, role, scope, by (D61) | audit, sync |
