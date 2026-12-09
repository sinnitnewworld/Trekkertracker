"""Detection models the station can install (D74, D78, T-AI-1/T-AI-2), pinned by revision and checksum.

    tt-admin model list
    tt-admin model install [dfine-s | dfine-m | gdino-tiny] [--dir <folder>]

`gdino-tiny` is the fall model (a person lying on the ground, D78): set TT_HAZARD_DETECTOR=gdino-tiny to run it beside the
person model on one frame every 10 seconds.

The station needs internet once to download a model (from Hugging Face). The file is checked against the checksum
below before it is registered; a different file is refused. Licences are on the approved list (D39). These are the
off-the-shelf versions trained on everyday photos (COCO, with Objects365 pre-training). Those datasets' terms for
commercial use are still to be confirmed (D74), so they are for the pilot; the release model is one trained on our
own drone footage (D39), installed through the same registry.
"""
import hashlib
import json
import pathlib
import urllib.request
from dataclasses import asdict, dataclass

from .detector import APPROVED_LICENCES, ModelError


@dataclass(frozen=True)
class CatalogueModel:
    id: str
    title: str
    revision: str
    url: str
    sha256: str
    size_mb: int
    licence: str
    source: str
    input_size: int = 640
    tiles: tuple[int, int] = (3, 2)
    note: str = ""
    format: str = "detr"
    # Hazard model only: the phrase and minimum score for each class, and the vocabulary file it needs.
    prompts: tuple[tuple[str, str, float], ...] = ()
    vocab: tuple[str, str] | None = None  # (url, sha256)


GDINO_REV = "ff690b0a8050566c290287545bd059350f3e9096"


def _hf(repo: str, rev: str) -> str:
    return f"https://huggingface.co/{repo}/resolve/{rev}/onnx/model.onnx"


CATALOGUE: dict[str, CatalogueModel] = {m.id: m for m in [
    CatalogueModel(
        id="dfine-s", title="D-FINE small (COCO, Objects365 pre-training)",
        revision="f69c4ca98cba7ca58aa15b3d4600867808fecf1b",
        url=_hf("onnx-community/dfine_s_obj2coco-ONNX", "f69c4ca98cba7ca58aa15b3d4600867808fecf1b"),
        sha256="b9e2e76610053aeeac3b2f1f685d8f9a1182a93a338f624b6c8cb7fb390cb532", size_mb=42,
        licence="Apache-2.0",
        source="D-FINE (Apache-2.0), ustc-community/dfine-small-obj2coco, ONNX export by onnx-community",
        note="Default. About 1 analysed frame a second on a laptop processor with 6 tiles"),
    CatalogueModel(
        id="dfine-m", title="D-FINE medium (COCO, Objects365 pre-training)",
        revision="a2e1133c83887da7d5a000a025594b9d69fef5c2",
        url=_hf("onnx-community/dfine_m_obj2coco-ONNX", "a2e1133c83887da7d5a000a025594b9d69fef5c2"),
        sha256="347f2faba93248c2e7500c9e604317fb391706c58a04802dd908573376dc1323", size_mb=79,
        licence="Apache-2.0",
        source="D-FINE (Apache-2.0), ustc-community/dfine-medium-obj2coco, ONNX export by onnx-community",
        note="Finds a few more people; about 1.6x slower than small. For a GPU or a fast desktop"),
    CatalogueModel(
        id="gdino-tiny", title="Grounding DINO tiny: a person lying on the ground (falls)",
        revision=GDINO_REV,
        url=f"https://huggingface.co/onnx-community/grounding-dino-tiny-ONNX/resolve/{GDINO_REV}/onnx/model.onnx",
        sha256="267c8b00d269dc2dda0d8592812d3027abd5fb59f1cabf8e3d56f8fdf07f68ec", size_mb=686,
        licence="Apache-2.0", input_size=800, tiles=(1, 1), format="grounding",
        source="Grounding DINO (Apache-2.0), IDEA-Research/grounding-dino-tiny, ONNX export by onnx-community",
        prompts=(("person_lying", "person lying on the ground", 0.5),),
        vocab=(f"https://huggingface.co/onnx-community/grounding-dino-tiny-ONNX/resolve/{GDINO_REV}/vocab.txt",
               "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3"),
        note="Fall check, not a person counter. About 5 s per look on 4 cores, so it looks every 10 s. Smoke was "
             "tested and left out: too many false alarms (docs/qa/detection-check-2.md)"),
]}
DEFAULT = "dfine-s"


def _download(url: str, dest: pathlib.Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "trekker-station"})
    with urllib.request.urlopen(req, timeout=60) as r, dest.open("wb") as f:  # noqa: S310 (fixed https URL)
        while chunk := r.read(1 << 20):
            f.write(chunk)


def _sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _fetch(model_id: str, url: str, sha256: str, final: pathlib.Path) -> None:
    if final.exists() and _sha256(final) == sha256:
        return
    part = final.with_suffix(".part")
    try:
        _download(url, part)
        if _sha256(part) != sha256:
            raise ModelError(f"{model_id}: the downloaded file's checksum does not match; not installed")
        part.replace(final)
    finally:
        part.unlink(missing_ok=True)


def install(model_id: str, folder: str | pathlib.Path) -> pathlib.Path:
    """Download, check and register one catalogue model in `folder`/registry.json. Returns the registry path."""
    m = CATALOGUE.get(model_id)
    if m is None:
        raise ModelError(f"Unknown model {model_id}; choose one of {', '.join(CATALOGUE)}")
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{m.id}-{m.revision[:8]}.onnx"
    _fetch(m.id, m.url, m.sha256, final)
    reg_path = folder / "registry.json"
    reg = json.loads(reg_path.read_text()) if reg_path.exists() else {"models": []}
    entry = {"id": m.id, "version": m.revision[:8], "file": final.name, "input_size": m.input_size,
             "classes": ["person"], "class_index": {"person": 0}, "licence": m.licence, "sha256": m.sha256,
             "format": m.format, "tiles": list(m.tiles), "overlap": 0.2, "source": m.source}
    if m.format == "grounding":
        vocab = folder / f"{m.id}-{m.revision[:8]}-vocab.txt"
        _fetch(m.id, m.vocab[0], m.vocab[1], vocab)
        entry.update(classes=[c for c, _, _ in m.prompts], class_index=None, extra={
            "vocab": vocab.name, "vocab_sha256": m.vocab[1], "prompts": {c: [p, th] for c, p, th in m.prompts}})
    reg["models"] = [x for x in reg["models"] if x.get("id") != m.id] + [entry]
    reg_path.write_text(json.dumps(reg, indent=2) + "\n")
    return reg_path


def add_local(file: str | pathlib.Path, model_id: str, folder: str | pathlib.Path, *, licence: str,
              source: str, tiles: tuple[int, int] = (3, 2)) -> pathlib.Path:
    """Register a person model trained elsewhere (tools/training): an ONNX file with inputs `pixel_values`
    (1×3×640×640, 0..1) and outputs `logits` and `pred_boxes`, person at class 0. Copies it into `folder`,
    checks it loads and has those outputs, and adds it to registry.json. It is not switched on."""
    src = pathlib.Path(file)
    if not src.is_file():
        raise ModelError(f"No such file: {src}")
    if model_id in CATALOGUE:
        raise ModelError(f"{model_id} is a catalogue model; give the trained model its own name")
    if not model_id.replace("-", "").replace("_", "").isalnum():
        raise ModelError("Model names use letters, numbers, - and _ only")
    if licence not in APPROVED_LICENCES:
        raise ModelError(f"Licence {licence} is not on the approved list ({', '.join(sorted(APPROVED_LICENCES))})")
    import onnxruntime as ort  # noqa: PLC0415
    try:
        sess = ort.InferenceSession(str(src), providers=["CPUExecutionProvider"])
    except Exception as e:  # noqa: BLE001 (any load failure means "not a usable model")
        raise ModelError(f"The file does not load as an ONNX model: {e}") from e
    outs = {o.name for o in sess.get_outputs()}
    if not {"logits", "pred_boxes"} <= outs:
        raise ModelError(f"The model's outputs are {sorted(outs)}; expected logits and pred_boxes")
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    sha = _sha256(src)
    final = folder / f"{model_id}-{sha[:8]}.onnx"
    if src.resolve() != final.resolve():
        part = final.with_suffix(".part")
        part.write_bytes(src.read_bytes())
        part.replace(final)
    reg_path = folder / "registry.json"
    reg = json.loads(reg_path.read_text()) if reg_path.exists() else {"models": []}
    entry = {"id": model_id, "version": sha[:8], "file": final.name, "input_size": 640, "classes": ["person"],
             "class_index": {"person": 0}, "licence": licence, "sha256": sha, "format": "detr",
             "tiles": list(tiles), "overlap": 0.2, "source": source}
    reg["models"] = [x for x in reg["models"] if x.get("id") != model_id] + [entry]
    reg_path.write_text(json.dumps(reg, indent=2) + "\n")
    return reg_path


def listing() -> list[dict]:
    return [{**asdict(m), "default": m.id == DEFAULT} for m in CATALOGUE.values()]
