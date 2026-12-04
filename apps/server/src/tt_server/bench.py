"""Hardware benchmark (T-OPS-3, informs O3): how fast each model analyses video on this machine.

    uv run tt-admin benchmark --video clip.mp4 [--detector test-marker | <model id>] [--fps 5] [--batch 4]

Reports analysed frames per second and the time per frame from arrival to result (p50 / p95). The p95 is the part of
the detection-to-alert budget (T-ALT-2, ≤ 5 s) spent in analysis; rules add milliseconds on top.
"""
import json
import time

from .config import get_settings
from .perception.detector import get_detector, local_providers
from .perception.frames import file_frames


def run(video: str, detector: str, fps: float, batch: int, limit: int) -> dict:
    s = get_settings()
    det = get_detector(detector, s.model_registry, s.model_dir)
    lat: list[float] = []
    pending = []
    n = 0
    t0 = time.perf_counter()
    for _, f in file_frames(video, fps, time.time()):
        f.arrived = time.perf_counter()
        pending.append(f)
        if len(pending) >= batch:
            det.infer(pending)
            done = time.perf_counter()
            lat += [done - x.arrived for x in pending]
            n += len(pending)
            pending = []
        if limit and n >= limit:
            break
    if pending:
        det.infer(pending)
        done = time.perf_counter()
        lat += [done - x.arrived for x in pending]
        n += len(pending)
    wall = time.perf_counter() - t0
    lat.sort()
    pct = lambda q: round(lat[min(len(lat) - 1, int(q * len(lat)))] * 1000, 1) if lat else None  # noqa: E731
    providers = None
    try:
        import onnxruntime as ort  # noqa: PLC0415

        providers = local_providers(ort)
    except ImportError:
        pass
    return {"detector": det.model_id, "model_version": det.model_version, "frames": n,
            "analysed_fps": round(n / wall, 2) if wall else None, "latency_ms_p50": pct(0.5),
            "latency_ms_p95": pct(0.95), "batch": batch, "sample_fps": fps,
            "size": f"{s.analysis_width}x{s.analysis_height}", "onnx_providers": providers,
            "note": "Decoding time is included in the wall clock; latency is from frame arrival to result."}


def main(video: str, detector: str, fps: float, batch: int, limit: int) -> None:
    print(json.dumps(run(video, detector, fps, batch, limit), indent=2))
