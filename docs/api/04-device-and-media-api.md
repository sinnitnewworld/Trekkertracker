# 4. Device ingest and media ingest

## 4.1 Device ingest (wearables, D25) — DF-08

The wearable device is not chosen yet (O2), so every device enters through an **adapter** (TRD §10.3).

### HTTP
| Method | Path | Perm | Purpose |
|---|---|---|---|
| POST | `/api/v1/devices/{adapter_id}/readings` | `device_gateway` | Raw vendor payload (any content type). The adapter parses it into `DeviceReading`s. |
| GET | `/api/v1/devices/{adapter_id}/health` | `device_gateway` | Gateway check |

Available on the field station and in the cloud (for vendor clouds that push over the internet).

**Generic JSON adapter (`generic-json`) body:**
```json
{
  "readings": [
    { "external_id": "TAG-00451", "t": "2026-12-02T10:58:00Z",
      "lat": 13.2123, "lon": 75.2551, "accuracy_m": 8,
      "battery_pct": 71, "extra": { "rssi": -71 } }
  ]
}
```
Response: `{ "accepted": 1, "unbound": 0, "rejected": [] }`. Readings from unbound devices are kept for 24 h, then discarded (TRD T-DEV-2).

### MQTT (field station)
| Topic | Direction | Payload |
|---|---|---|
| `tt/{site_id}/dev/{adapter_id}/{external_id}/up` | gateway → station | Raw vendor payload |
| `tt/{site_id}/dev/{adapter_id}/{external_id}/down` | station → gateway | Optional downlink (e.g. config), adapter-defined |
| `tt/{site_id}/gw/{gateway_id}/status` | gateway → station | `{online, battery, devices_seen}` (retained) |

- Broker auth: username/password per gateway, TLS with the site's local CA. ACLs limit each gateway to its own `tt/{site_id}/…` topics.
- QoS 1. Readings are deduplicated by `(external_id, t)`.

### Binding
Devices are bound at check-in through the App API (`/checkin/batch` → `device_bindings[]`) and unbound at check-out. Readings become `position_fix` rows for the bound trekker or group.

---

## 4.2 Media ingest — DF-10, DF-11

### Live (RTMP / RTSP)
| Item | Value |
|---|---|
| URL | `rtmp://<field-station>/live/{stream_key}`, `rtsp://<field-station>:8554/live/{stream_key}` or `srt://<field-station>:8890?streamid=publish:live/{stream_key}`; also shown as a QR code on the dashboard |
| Window capture | The field station can use a local window (a mirrored drone feed) as a patrol's video source |
| Crop mask | Applied per drone app (`relay_mask`, e.g. Potensic Eve, DJI Fly) before analysis |
| Key | Issued per patrol by `POST /app/v1/patrols`, revoked at patrol end (doc 4 security) |
| Short address | `rtmp://<field-station>/live/{drone stream code}` (`short_rtmp_url`): 8 easy-to-type characters, fixed per drone, so the pilot types it into the drone app once and reuses it every flight. The code is the key; the station accepts it only while that drone has an active patrol. The long per-patrol address keeps working |
| Codecs | H.264 / H.265 video; audio ignored |
| Thermal | A second stream key per patrol with `has_thermal=true` |
| Playback | Dashboard gets WebRTC (WHEP) from MediaMTX: `https://<field>/media/{video_source_id}/whep`, session-authorised |
| Recording | 60 s segments to the ring buffer (doc 2 §2.4.3) |

**Pilot setup with the test drones (doc 12):**
- **DJI Avata 360:** in DJI Fly, Transmission → Live Streaming Platforms → RTMP, then paste the patrol's RTMP URL. Streams the flying view only (TQ4, V1).
- **Potensic Atom 2:** start an **approved relay app** on the phone running the Potensic Eve app and point it at the patrol's stream address (scan the QR code on the dashboard). RTMP or SRT. Backup: mirror the phone to the field station laptop, which captures the window directly (TQ4, V2).
- **Start scan** is pressed on the pilot web page or by the operator (T-TD-3).
- Any drone: the upload path always works.

### Upload (periodic)
- `POST /app/v1/uploads` using the **tus** resumable protocol, so large files survive a flaky LAN.
- Metadata: `patrol_id`, `kind` (`video|video_360_osv|image|srt|flight_log`), `captured_at` (optional; read from the file if missing).
- Sidecar matching: an `.SRT` with the same base name as a video is attached as its telemetry (TRD T-DRN-3).
- Status through `GET /app/v1/uploads/{id}` and WS `video.status`.

## 4.3 As built (QA pass, December 2026)

- HTTP ingest and the `generic-json` adapter are built (`/api/v1/devices/generic-json/readings`, `/health`). Gateways
  authenticate with a token from Setup → Checkpoint phones and tracker gateways (kind `gateway`), sent as
  `Authorization: Bearer <token>`. Up to 1 MB and 1000 readings per request. Readings more than 5 minutes ahead or
  2 days old are rejected. Duplicates by `(external_id, t)` are dropped.
- Unbound readings are kept 24 h in `tracking.unbound_reading` on the station only (never synced), then deleted by the
  worker.
- **MQTT is not built.** It needs the broker and the gateway chosen in O2; the HTTP path covers the generic adapter
  until then. A vendor adapter is one parse function added to `ADAPTERS` in `api/devices.py`.
