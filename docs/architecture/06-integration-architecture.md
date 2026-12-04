# 6. Integration architecture

Every outside dependency is reached through an **adapter** behind a stable internal interface (principle P8). Adapters are the only code that knows about a vendor.

```mermaid
flowchart LR
  subgraph Core["Trekker Tracker core"]
    BKI["Booking intake"]
    VSI["VideoSource / Telemetry"]
    DCI["DroneControl (P1)"]
    FLI["DroneFleetConnector (P2)"]
    DVI["DeviceAdapter"]
    NPI["NotificationProvider"]
    MPI["MapPackSource"]
    MDI["Detector"]
    OSI["ObjectStore"]
  end
  BKI --- A1["REST booking API (D22)<br/>CSV fallback (P1)"]
  VSI --- A2["RTMP/RTSP/SRT (MediaMTX)<br/>relay apps, window capture<br/>Upload + SRT, OSV 360"]
  DCI --- A3["DJI Mobile SDK v5 (Android, Phase 2)"]
  FLI --- A4["DJI Cloud API / FlightHub<br/>Skydio (P2)"]
  DVI --- A5["tracker-app · generic-json<br/>vendor adapter (O2)"]
  NPI --- A6["India SMS provider (TQ1)<br/>Web push"]
  MPI --- A7["Protomaps OSM build + Copernicus DEM (D72)"]
  MDI --- A8["ONNX models (O4)"]
  OSI --- A9["Cloud object storage (TQ3)"]
```

---

## 6.1 Booking API (inbound, D22)

| Aspect | Design |
|---|---|
| Style | REST/JSON, OpenAPI 3.1 published to partners |
| Auth | Bearer API key per operator account; scopes `registrations:write`, `registrations:read` |
| Idempotency | `Idempotency-Key` header required on writes; responses stored 7 days |
| Validation | Closed schema; PII screen; `422` with a field-level error list |
| Versioning | URL major version (`/api/v1`). Additive changes only within a version. A new major version is supported alongside the old one for ≥ 6 months. |
| Outbound callbacks | Optional webhooks for status changes, signed with HMAC-SHA256 (`X-TT-Signature`), retried with backoff for 24 h |
| Partner sandbox | A `staging` environment with test keys and a fake site |
| Endpoints | TRD §10.1 |

**Webhook payload** carries only `booking_ref`, `status`, `checked_in_count`, `checked_out_count` and a timestamp, never anything about individuals.

---

## 6.2 Drone integrations

| Tier | Adapter | Data in | Control out |
|---|---|---|---|
| 1 | RTMP/RTSP/SRT via MediaMTX from DJI Fly or **off-the-shelf relay apps**; window capture of a mirrored feed; crop mask per drone app; file upload. Test drone: **Potensic Atom 2** | Video (+ instruction-anchored pose) | — |
| 2 | + SRT sidecar parser, flight-log parsers, in-stream metadata, `.OSV` 360° converter (TQ8). Test drone: **DJI Avata 360** | Video + telemetry (uploads) | — |
| 3 (Phase 2, D64) | **Pilot Companion** (Kotlin, DJI MSDK v5) | Video (RTSP/RTMP push), telemetry WebSocket ≥ 5 Hz, battery | Waypoint missions (pilot approves each upload), gimbal |
| 4 (P1) | Same as 2/3, with a second (thermal) source | + thermal video | — |
| 5 (P2) | `DroneFleetConnector`: DJI Cloud API / FlightHub, Skydio | Fleet status, video, telemetry | Scheduled missions, dock control |

**Pilot Companion ↔ field station contract (Phase 2, D64).** In Phase 1, the **pilot web page** uses the same `/ws/pilot` channel for instructions and Start scan, without telemetry:
```
WS  wss://<field>/ws/pilot?patrol={id}         (device token)
 → {"type":"telemetry","t":…,"lat":…,"lon":…,"alt_rel":…,"yaw":…,"gimbal_pitch":…,"battery":…}
 ← {"type":"instruction","zone_id":…,"target":[lat,lon],"alt_m":40,"pitch":-60,"scan_s":30}
 ← {"type":"mission","waypoints":[…],"requires_pilot_approval":true}
 → {"type":"mission_ack","approved":true|false}
RTMP rtmp://<field>/live/<patrol-stream-key>
```

---

## 6.3 Device integrations (D25, O2)

```mermaid
flowchart LR
  W1["Vendor device<br/>(BLE / cellular / LoRa)"] --> G["Vendor gateway<br/>or cloud"]
  G -- "MQTT / HTTP" --> DG["Device gateway"]
  TA["Tracker App"] -- "HTTP batch" --> DG
  DG --> AD{"Adapter<br/>by adapter_id"}
  AD --> RD["DeviceReading"]
  RD --> PF["position_fix<br/>(bound subject)"]
```

- MQTT topic layout: `tt/{site_id}/dev/{adapter_id}/{external_id}/up`.
- HTTP: `POST /api/v1/devices/{adapter_id}/readings` (batch).
- Adding a vendor means writing **one adapter** (parse + optional downlink) plus a test fixture. Nothing else in the system changes.

---

## 6.4 Notification providers (D16, TQ1)

```python
class NotificationProvider(Protocol):
    channel: Literal["sms", "push"]
    def send(self, to: str, body: str, ref: str) -> ProviderResult: ...
    def status(self, provider_msg_id: str) -> DeliveryStatus: ...
```

- Sending from India needs a DLT-registered sender and templates, so message **templates** (not free text) are configured per site to match registered ones.
- The radio script and on-site briefing are **built-in channels** that need no provider.
- If both the field station and the cloud could send the same SMS, a single `notification.id` is shared between them. The sender claims it with a lease, so the message is never sent twice.

---

## 6.4b Weather (D57, TQ6)

```python
class WeatherProvider(Protocol):
    def forecast(self, bbox: tuple[float, float, float, float], hours: int) -> list[ForecastPoint]: ...
```
The cloud calls the provider hourly per site and syncs forecasts down. Field stations and camp kits never call it directly, so they keep working offline with the last forecast and its age.

## 6.4c Camp links (D56, TQ7)

```python
class CampLink(Protocol):
    kind: Literal["lora", "satellite"]
    max_payload_bytes: int
    def send(self, msg: CompactMessage) -> SendResult: ...   # priority-queued by the caller
    def receive(self) -> list[CompactMessage]: ...
```
LoRa radios and the satellite messenger are adapters behind this interface. Message types and priorities: [doc 10 §10.5](10-multi-day-and-turn-back.md#105-links-between-camps-and-the-base).

## 6.5 Maps and terrain (D72, TQ5 closed)

- The **offline pack builder** runs on the field station while it is online. It reads the Protomaps OpenStreetMap daily build (`build.protomaps.com`) by HTTP range requests, so only the site's tiles are downloaded, and fetches Copernicus GLO-30 elevation tiles (`copernicus-dem-30m.s3.amazonaws.com`) and label fonts and icons (`raw.githubusercontent.com/protomaps/basemaps-assets`). The base map URL can be set to a local file for stations that get the build some other way.
- A new pack replaces the old one only when complete. Packs are recorded with a SHA-256; signing comes with signed updates (T-OPS-2).
- Credits shown on every map: "© OpenStreetMap contributors" and the Copernicus WorldDEM-30 line.
- **Trail packs (D73):** the same builder makes one pack per trail in the trail list, cut around the trail's published points plus 5 km (`tt-admin map-pack --trail <id>`). The trail list itself is not an integration: it ships with the software (ADR-029), and nothing calls organisers' websites.

---

## 6.6 Integration testing

| Integration | Test approach |
|---|---|
| Booking API | Contract tests from OpenAPI; property-based fuzzing; PII screen corpus |
| RTMP / upload | Recorded clips + SRT files in `data/samples` replayed by FFmpeg in CI |
| Relay apps | Recorded relay streams in CI (with Eve and DJI Fly screens) to test crop masks; on-device tests of candidate apps with the Atom 2 and Avata 360 (V1, V2) |
| Avata 360 uploads | Sample `.SRT` and `.OSV` files from the test drone (V4, V5) |
| Devices | Fixture messages per adapter |
| SMS | Fake provider in CI; provider sandbox in staging |
