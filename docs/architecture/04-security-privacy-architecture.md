# 4. Security & privacy architecture

---

## 4.1 Trust zones

```mermaid
flowchart TB
  subgraph Z0["Z0 Internet (untrusted)"]
    BP["Booking platforms"]
    PHN["Trekker phones on mobile data"]
  end
  subgraph Z1["Z1 Cloud edge"]
    WAF["Load balancer + WAF"]
  end
  subgraph Z2["Z2 Cloud core"]
    CAPI["Cloud API"]
    CDB[("Postgres")]
    COB[("Object storage")]
  end
  subgraph Z3["Z3 Field LAN (semi-trusted)"]
    PWA["Enrolled PWAs"]
    PIL["Pilot phone"]
    GW["Wearable gateway"]
  end
  subgraph Z4["Z4 Field station host (trusted)"]
    FAPI["Field API"]
    FDB[("Postgres, evidence")]
  end
  BP -- "API key, TLS" --> WAF --> CAPI
  PHN -- "session token, TLS" --> WAF
  CAPI --> CDB
  CAPI --> COB
  PWA -- "device token, TLS (local CA)" --> FAPI
  PIL -- "per-stream RTMP key" --> FAPI
  GW -- "MQTT user + TLS" --> FAPI
  FAPI --> FDB
  FAPI -- "mTLS node certificate" --> WAF
```

| Boundary | Control |
|---|---|
| Z0 → Z1 | TLS 1.2+, WAF, rate limiting per API key / IP |
| Z1 → Z2 | Private network; only the API is exposed |
| Z3 → Z4 | WPA2/3 Wi-Fi + TLS using the site's local CA + per-device tokens. **The LAN is not trusted just because you're on it.** |
| Z4 → Z1 | Mutual TLS with a per-field-station certificate. The cloud scopes everything to that station's `site_id`. |

---

## 4.2 Identities and authentication

| Actor | Credential | Issued by | Revocation |
|---|---|---|---|
| Staff user (any of our roles, doc 11) | Password (Argon2id) + TOTP | Cloud admin | Disable user. Field station gets the update on next sync, or immediately via a local admin. |
| Staff on field station while offline | Cached credential verifier synced from cloud (no plaintext) | Sync | Next sync; local admin can lock |
| Field station node | Client certificate (mTLS) + node id | Enrolment with a one-time code | Certificate revocation list in cloud |
| Checkpoint App device | Device token bound to site + device id | Field station enrolment (QR on dashboard) | Revoke in dashboard; lost-device flow (E-ID-5) |
| Tracker App session | Short-lived session token from scanning the group QR | Field station or cloud | Expires at check-out |
| Wearable gateway | MQTT credentials per gateway | Field station | Rotate in dashboard |
| Booking partner | API key (hashed at rest, shown once) | Cloud admin | Revoke key |
| Company user (D45) | Password + TOTP, `company` role scoped to one operator account | Cloud admin | Disable user. Access checked in the data layer: only that account's registrations, groups and incident notices. |
| Authority user (D61) | Password + TOTP, `authority_viewer` / `authority_approver` scoped to one site | Platform admin | Disable user |
| Guide on a shared Checkpoint phone | Device token + personal 6-digit PIN | Platform admin / site lead | Disable user; 5 wrong PINs lock the guide on that device |
| Pilot stream | Per-stream RTMP key | Patrol start | Expires at patrol end |

**Authorisation:** scoped roles as defined in [doc 11](11-roles-and-permissions.md) (D61). Every endpoint still passes through a `require(permission)` check backed by a permission table, so Phase 2 roles (pilot, forest dept, rescue, trekking company) only need data changes, not code changes (TRD T-SEC-2). Site scoping is enforced in the data access layer: a query without `site_id` in scope fails.

---

## 4.3 Keys and secrets

| Secret | Stored | Rotation |
|---|---|---|
| Field station disk key | Full-disk encryption (LUKS), unlocked at boot (TPM or passphrase; decided with O3 hardware) | On re-provisioning |
| Local CA private key | Field station, root-only file | Yearly, or on compromise |
| Node mTLS certificate | Field station | 90 days, automatic over sync |
| Cloud database / object store credentials | Cloud secret manager | 90 days |
| SMS provider key | Cloud secret manager; field notifier receives a scoped token | Provider policy |
| Model signing / update signing key | Offline, held by our team | Yearly |

Updates and models are **signed**. The field station refuses unsigned or wrongly signed packages (see doc 7).

---

## 4.4 Threat model (STRIDE summary)

| Threat | Example | Mitigation |
|---|---|---|
| **Spoofing** | Fake checkpoint device sending scans | Device enrolment + tokens. Scans from unknown devices rejected. |
| | Fake booking partner | API keys, scoped per operator account |
| | Someone pushes a fake drone stream | Per-patrol stream keys. The stream is linked to a patrol, so an unknown stream is ignored. |
| **Tampering** | Altering incident history after the fact | Append-only tables + hash-chained audit (TRD T-SEC-6). Chain verified during sync. |
| | Altered evidence | Content addressing (sha256) checked at upload and export |
| **Repudiation** | "I didn't dismiss that alert" | Every action recorded with user, time and reason in the audit log |
| **Information disclosure** | Stolen field laptop | Full-disk encryption. No trekker personal data on it in any case. |
| | Evidence leaking through logs | Logs contain no frames or fixes (TRD T-PRV-4) |
| **Denial of service** | API flooding | WAF + per-key rate limits |
| | Rogue device on the LAN flooding MQTT | Per-gateway credentials, broker rate limits, LAN isolation for guest devices |
| **Elevation of privilege** | Automated job sending notifications | Architecture test (doc 1, §1.3): only user-originated incidents reach `notification` |
| | Cross-site data access | Site scope enforced in the data layer and by node certificate |

---

## 4.5 Privacy by design

| Measure | Where |
|---|---|
| **No personal data accepted** | Closed booking schema + PII screen (TRD T-REG-1/2) |
| **No place to store it** | Schema test (T-PRV-1) |
| **No biometric processing** | No face detection, crops or re-ID embeddings (T-AI-8); `track_id` never linked to a trekker (doc 2 §2.8) |
| **Random credentials** | 128-bit tokens; revoked at check-out |
| **Least data out of the site** | Raw video stays on site by default (doc 2 §2.3) |
| **Retention enforced automatically** | Partition drops + object lifecycle rules + daily job (T-PRV-3), with parameters per customer (D23) |
| **Transparency** | Tracker App shows "sharing location" and a stop button (TRD T-TRK-1). Signage and briefings at the site about drone monitoring (operational, not software). |
| **Purpose limitation** | Data used only for safety monitoring, billing counts and service improvement (evaluation sets from operator-labelled evidence). Recorded in the record of processing (T-PRV-5). |
| **Evaluation data** | Frames kept for model evaluation (T-AI-6) follow `routine_evidence_days` unless the customer agrees a longer period in writing. They are stored separately with their own retention class. |

**DPDP Act 2023 posture:** Trekker Tracker is designed so it holds no directly identifying trekker data. Aerial imagery can still show identifiable people, so it is treated as personal data: purpose-limited, retention-bound and access-controlled. Legal review before the pilot is recommended. This document is not legal advice.

---

## 4.6 Secure development

- Dependency and container image scanning in CI (TRD T-SEC-7).
- Secrets never committed; CI checks for them.
- OpenAPI contract for the booking API, fuzz-tested with schemathesis-style tests.
- Each release has a software bill of materials, which also lists model licences (feeds T-AI-2 / O4).
