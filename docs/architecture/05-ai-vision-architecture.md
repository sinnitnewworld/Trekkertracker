# 5. AI / vision architecture

---

## 5.1 Pipeline

```mermaid
flowchart LR
  SRC["Video source<br/>RTMP · RTSP · SDK · upload"] --> DEC["Decode<br/>(HW where available)"]
  TEL["Telemetry<br/>SDK · SRT · log · none"] --> SYNC["Time alignment"]
  DEC --> SAMP["Sampler<br/>default 5 fps live,<br/>drop if behind"]
  SAMP --> SYNC
  SYNC --> PRE["Pre-process<br/>resize, tile if small objects"]
  PRE --> DET["Detector(s)<br/>person · person-thermal ·<br/>wildlife · fire-smoke"]
  DET --> TRK["Tracker<br/>per source"]
  TRK --> POS["Posture (P1)<br/>on person crops"]
  TRK --> GEO["Georeferencer<br/>ray → DEM, error radius"]
  POS --> GEO
  GEO --> OUT["Observations<br/>(≤1 Hz per track to DB)"]
  GEO --> OVL["Overlay messages<br/>(every frame, lossy)"]
  SAMP --> CHG["Change detection (P1)<br/>vs zone reference images"]
  CHG --> OUT
  OUT --> RULES["Rules worker<br/>A1–A12"]
```

### Design points
| Point | Decision | Reason |
|---|---|---|
| One process per stream | Bulkhead | A bad stream can't stall others (doc 3) |
| Shared GPU | ONNX Runtime sessions loaded once per process. Batch size adapts to load | Works on GPU laptop, edge box and CPU (O3) |
| Small objects | Optional **tiled inference** (split frame into overlapping tiles) when altitude is high | People at 40–60 m altitude are small in a 1080p frame |
| Thermal | Separate source and model, fused at the observation level (same zone and time) | D6: thermal is optional |
| Georeferencing in the vision worker | Pixel → ground needs the exact frame's telemetry | Keeps rules simple: they only see ground points |
| Overlay vs record | Two outputs (doc 1 §1.4.1) | Latency vs durability |

---

### Test drones (doc 12)
- **Atom 2 and Avata live:** no telemetry, so detections are placed at the instructed patrol point with a wide error radius (T-TD-3).
- **Avata 360 uploads:** `.SRT` telemetry gives exact placement; 360° recordings are cut into virtual perspective views and analysed after landing (T-TD-5, ADR-023).
- **Lens profiles** per drone; Avata single-lens footage is wide-angle and undistorted before georeferencing (T-TD-6).

## 5.2 Model registry and lifecycle

```mermaid
flowchart LR
  TRAIN["Model selection / training<br/>(outside the product)"] --> PKG["Package<br/>ONNX + manifest + licence"]
  PKG --> EVAL["Evaluation harness<br/>(TRD T-AI-7)"]
  EVAL -- "meets targets" --> SIGN["Sign"]
  SIGN --> REG["Cloud model registry<br/>(object storage)"]
  REG -- "sync pull (between treks)" --> FIELD["Field station<br/>model store"]
  FIELD --> ACT["Activate at next trek start"]
  ACT -. "operator labels (T-AI-6)" .-> DATA["Evaluation set"]
  DATA --> EVAL
```

**Manifest:**
```json
{
  "model_id": "person-rgb", "version": "2026.12.0",
  "file": "person-rgb-2026.12.0.onnx", "sha256": "…",
  "modality": "rgb", "input": [1, 3, 960, 960],
  "classes": ["person"], "licence": "Apache-2.0",
  "min_recall_daylight": 0.90, "eval_report": "eval/person-rgb-2026.12.0.json",
  "signature": "…"
}
```

| Rule | Detail |
|---|---|
| Activation only between treks | A model never changes during a running trek. The trek records the model versions it used. |
| Rollback | The previous version stays on disk. One action reverts. |
| Licence gate | Release builds fail unless every active model's licence is on the approved list: Apache-2.0, MIT, BSD (D39, TRD T-AI-2). Training data licences are checked too. |
| Per-hardware results | Eval reports include fps and latency for each hardware profile (input to O3) |

---

## 5.3 Evaluation architecture

| Element | Detail |
|---|---|
| Dataset | Labelled clips from the pilot site (O1), filmed with **both test drones** (Atom 2; Avata 360 single-lens and 360°): day, dusk, night (thermal), open trail, tree cover, crowds. Stored as C2 data with its own retention class (doc 4 §4.5). |
| Metrics | Precision and recall per class. Count error per zone check. Georeferencing error against ground markers (T-GEO-4). Detection → alert latency. |
| Gate | Person recall ≥ 90 % in daylight on open trail (PRD §15) before a model is approved for the pilot |
| Threshold tuning | Per-site rule thresholds set from the evaluation's precision/recall curve, recorded in `alert_rule_config` with the eval report id |
| Regression | Every new model version runs on the full set. Any per-class recall drop over 2 points blocks release. |

---

## 5.4 Georeferencing model

```mermaid
flowchart LR
  PX["Pixel (u,v)<br/>bottom-centre of box"] --> RAY["Camera ray<br/>intrinsics K"]
  RAY --> ROT["Rotate by<br/>gimbal pitch/yaw + aircraft yaw"]
  ROT --> WORLD["World ray from<br/>drone position + altitude"]
  WORLD --> DEM["Intersect DEM<br/>(fallback: flat at take-off alt)"]
  DEM --> PT["Ground point + error radius"]
```

The error radius combines GPS error, altitude error, angle uncertainty times range, and DEM resolution. With missing angles, the nadir assumption sets a large radius (`coarse`). This radius is what keeps off-route and restricted-area alerts honest (TRD T-GEO-3).

---

## 5.5 Compute profiles (input to O3)

| Profile | Expected live capability | Fallback |
|---|---|---|
| GPU laptop (NVIDIA) | 1–2 RGB streams at ≥ 5 fps + thermal | — |
| Edge AI box | 1 RGB stream at ≥ 5 fps (TensorRT) | Lower input size |
| CPU-only laptop | Live at low fps (measured, no target) | Lean on periodic analysis of uploads |

These are planning expectations only. The benchmark command (TRD T-OPS-3) produces the real numbers.
