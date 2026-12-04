# 7. Operations architecture

---

## 7.1 Environments and release flow

```mermaid
flowchart LR
  DEV["Developer"] --> CI["CI<br/>unit · contract · integration ·<br/>offline e2e · arch tests ·<br/>security scans"]
  CI --> STG["staging cloud<br/>+ field simulator"]
  STG --> PRD["prod cloud"]
  PRD -- "signed field bundle" --> FS1["Field station A"]
  PRD -- "signed field bundle" --> FS2["Field station B"]
```

| Rule | Detail |
|---|---|
| Cloud first | Cloud is released first and accepts N-1 field schema (doc 2 §2.6.5) |
| Field updates | Signed bundle (container images + migrations + models), pulled through sync or carried on USB. **Applied only when no trek is active** (TRD T-OPS-2). |
| Rollback | The field station keeps the previous bundle. Database migrations are expand-only until every station has updated, so rolling back the app is safe. |
| Release cadence | Field updates are batched (e.g. weekly at most) and never in the middle of a busy season without a reason |

---

## 7.2 Field station provisioning

> **As built (ADR-030):** steps 1–2 are `deploy/field-station/install.sh` (see its README): it checks for disk encryption, installs Docker from Ubuntu's packages, builds the station image from the copied source (a signed bundle comes with T-OPS-2), sets up HTTPS with the station's own certificate authority, start at boot and a daily local backup. **Since ADR-031** the same station also installs on a Mac (`install-mac.sh`) or Windows (`install-windows.ps1`) with Docker Desktop, and on Debian or other Linux, and downloads the person-detection model (`trekker-station model install`). Step 3 (enrolment from the cloud) uses the existing one-time code and token; the client certificate is still to do (T-SEC-3).

1. Install Linux, macOS or Windows with full-disk encryption (LUKS, FileVault or BitLocker) on any standard laptop or desktop (ADR-031).
2. Run the installer: it installs Docker and drivers, detects GPU/TensorRT, and pulls the bundle.
3. **Enrol** with a one-time code from the cloud admin. The station receives its node certificate, `site_id`, config, offline pack, models and staff credentials.
4. Run the benchmark (TRD T-OPS-3) and the pre-trek readiness check.
5. Enrol Checkpoint App devices and wearable gateways from the dashboard.

---

## 7.3 Observability

```mermaid
flowchart LR
  subgraph Field
    M1["metrics (Prometheus format)"]
    L1["JSON logs"]
    H1["health page"]
  end
  subgraph Cloud
    M2["metrics store"]
    L2["log store"]
    AL["on-call alerts<br/>(our team)"]
    FLEET["Fleet view:<br/>all field stations"]
  end
  M1 -- "summaries via sync" --> M2
  L1 -- "errors via sync" --> L2
  H1 -- "heartbeat via sync" --> FLEET
  M2 --> AL
```

**Key signals**

| Signal | Why |
|---|---|
| Degradation level per site (doc 3 §3.2) | One-line view of site health |
| Detection → alert latency p95 | TRD T-ALT-2 (≤ 5 s) |
| Overlay lag, analysed fps per stream | TRD T-UI-4, O3 |
| Stale zones count | Patrol coverage (PRD §15: ≥ 90 % confirmed in interval) |
| Outbox depth and oldest unsent age | Sync health |
| SMS queued / failed | D16 channel health |
| Disk use, GPU temperature, clock offset | Hardware health |
| Alerts per hour, dismissal rate by reason | False-positive tracking (PRD §15) |

**Privacy of telemetry:** metrics and logs contain no frames, fixes or free-text notes (TRD T-PRV-4).

The **cloud fleet view** shows each site's last heartbeat, level, versions and sync lag. It is for our service team (D15), not customers.

---

## 7.4 Backup and disaster recovery

| Asset | Backup | RPO | RTO |
|---|---|---|---|
| Cloud Postgres | Managed PITR + daily snapshot, kept 30 days | ≤ 5 min | ≤ 4 h |
| Cloud object storage | Versioning + lifecycle rules | ≤ 1 h | ≤ 4 h |
| Field station data | **The cloud is the backup** (sync). Unsynced data is at risk only while offline. | = time since last sync | Replacement station: ≤ 1 h from enrolment |
| Field station config | Pulled from cloud on enrolment | 0 | Minutes |

**Field station replacement drill (E-HW-3):** enrol the spare → pull config, registrations, current trek state → resume. Pre-staged spares at each site are recommended.

---

## 7.5 Scaling

| Dimension | How it scales |
|---|---|
| Sites (D14) | Each site is independent at the edge. The cloud scales horizontally (stateless API, partitioned tables keyed by `site_id`). Planning: ≥ 10 sites in Phase 1 without changes (TRD §14). |
| Trekkers per site | Hundreds per day fit easily in Postgres. Pilgrimage peaks (thousands) affect crowd counting (E-AI-3) more than storage. |
| Drones per site | One vision process per stream; the GPU is the limit (O3). |
| Booking API traffic | Stateless; WAF + rate limiting; horizontal |
| Future central monitoring (Phase 2) | Read-only cross-site views from the cloud. A separate analytics store if needed (doc 2 §2.10). |

---

## 7.6 Runbooks (to write before the pilot)

| Runbook | Linked edge cases |
|---|---|
| Pre-trek readiness | E-NET-5, E-GEO-4, E-AI-5, E-SYN-3 |
| L4 manual operation | §3.2 L4 |
| Uplink down for a long time | E-NET-1, E-NET-3 |
| Power and UPS | E-PWR-1/2 |
| Replace field station | E-HW-3 |
| Lost checkpoint device | E-ID-5 |
| Alert storm | E-ALT-1 |
| Shift handover | E-ALT-7 |
| Footage request from authority | E-REG-1 |
| Data deletion request | E-REG-2 |
| Partner API key leak | E-BK-5 |
| Camp kit setup and pre-trek data load | T-MD-6, E-MD-6 |
| Camp not heard from | E-MD-1 |
| Weather hold and stage shift | E-MD-4, T-WX-1 |
| Turn back without escort | E-TB-1 |
