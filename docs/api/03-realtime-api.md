# 3. Realtime API (WebSocket)

Two WebSocket endpoints on the field station. Both use JSON text frames with a standard envelope:

```json
{ "type": "alert.upsert", "seq": 18234, "ts": "2026-12-02T10:58:03.120Z", "data": { … } }
```

- `seq` increases per connection stream and comes from the server's event cursor.
- On reconnect, the client sends `{"type":"resume","after_seq":18234}`. The server replays missed durable messages, or replies `{"type":"resync_required"}` if the gap is too old. The client then reloads state over REST.
- Ping/pong every 15 s. The client reconnects with backoff (TRD T-UI-2).

---

## 3.1 `/ws/app` — dashboard and replica

**Auth:** session cookie (dashboard) or device token (replica, read-only).
**Subscribe:** `{"type":"subscribe","channels":["map","zones","alerts","incidents","drones","sync","attention","overlay:<video_source_id>"]}`

| Type | Durable? | Data | Source flow |
|---|---|---|---|
| `observation.batch` | ✅ | `[{id, class, conf, geom, geo_quality, zone_id, t}]` | DF-10 |
| `overlay.frame` | ❌ lossy | `{video_source_id, frame_ts, boxes:[{bbox, class, conf, track_id}]}` | DF-10 |
| `position.batch` | ✅ | `[{subject, geom, accuracy_m, t}]` | DF-07/08 |
| `scan.batch` | ✅ | `[{trekker_short_code, checkpoint_id, t}]` | DF-06 |
| `zone.status` | ✅ | `{zone_id, status, reason, people_seen, expected, last_check}` | DF-12 |
| `group.presence` | ✅ | `{group_id, expected_segment, last_seen, overdue_min}` | DF-12 |
| `alert.upsert` | ✅ | Alert summary (status, severity, rule, geom, confidence, evidence ids) | DF-12/13 |
| `incident.transition` | ✅ | `{incident_id, from, to, by, at}` | DF-13 |
| `notification.status` | ✅ | `{notification_id, channel, status}` | DF-13 |
| `attention.level` | ✅ | `{alert_id, level: 0..3}`: 1 sound, 2 loud + banner, 3 backup paged | DF-14 |
| `drone.status` | ✅ | `{drone_id, patrol_id, mode, battery, position, footprint}` | DF-09/10 |
| `planner.instruction` | ✅ | Instruction (see App API §2.7) | DF-09 |
| `video.status` | ✅ | `{video_source_id, state: live|stalled|ended, latency_ms, fps}` | E-VID-1/2 |
| `sync.status` | ✅ | `{online, queued, oldest_unsent_s}` | DF-16 |
| `health.level` | ✅ | `{level: L0..L4, reasons[]}` | doc 3 §3.2 |
| `noflight.state` | ✅ | `{active, reason, until}` | D34 |
| `shift.changed` | ✅ | `{operator_user_id, at}` | D33 |
| `config.published` | ✅ | `{version}` | DF-01 |
| `turnback.recorded` | ✅ | `{group_code, new_group_code, count, reason_class: info|health, exit}` | DF-27 |
| `turnback.approval_requested` | ✅ | `{turn_back_id, group_code, count}` (no escort, D51) | DF-27 |
| `rollcall.recorded` | ✅ | `{camp, group_code, present, missing}` | DF-27 |
| `controlpoint.status` | ✅ | `{control_point_id, kind: base|camp, last_heard, groups_present, open_alerts}` | DF-26 |
| `weather.update` | ✅ | `{forecast_age_min, warnings[], drone_limits_exceeded: bool}` | DF-28 |

Company and authority views don't use the WebSocket; they read their REST endpoints (App API §2.17, §2.18), which keeps the scope rules in one place.

The replica gets only the channels it is allowed (`zones`, `alerts`, `incidents`, `map`, `sync`, `health`), and never `overlay`.

---

## 3.2 `/ws/pilot` — Pilot web page (and Pilot Companion in Phase 2)

**Auth:** session (pilot web page, or operator on the dashboard); device token for the Pilot Companion in Phase 2. The test drones send no `telemetry` messages; instead the pilot web page (or the operator) sends `scan.start` `{instruction_id, at_instructed_point: true|false}` (T-TD-3, T-TD-10). **Query:** `?patrol_id=`.

| Direction | Type | Data |
|---|---|---|
| → server | `telemetry` | `{t, lat, lon, alt_rel, alt_abs, yaw, gimbal_pitch, gimbal_yaw, battery, sats}` at ≥ 5 Hz (TRD T-DRN-4) |
| → server | `instruction.ack` | `{instruction_id, action: start|done|skip, reason?}` |
| → server | `mission.ack` | `{mission_id, approved: bool}` |
| ← client | `planner.instruction` | `{instruction_id, zone_id, target:[lon,lat], alt_m, pitch_deg, scan_s, expected:[{group_label, count}]}` |
| ← client | `mission` | `{mission_id, waypoints:[…], requires_pilot_approval: true}` (P1) |
| ← client | `battery.advice` | `{return_now: bool, reason}` (TRD T-PAT-4) |
| ← client | `noflight.state` | as above. The pilot is told to land. |
| ← client | `overlay.frame` | Same as the dashboard, for the pilot's own stream |

Telemetry is stored as `telemetry_sample` and used for georeferencing (DF-10).
