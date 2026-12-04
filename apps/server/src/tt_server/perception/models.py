"""Person-detection models the station can install (D74, T-AI-1/T-AI-2), pinned by revision and checksum.

    tt-admin model list
    tt-admin model install [dfine-s | dfine-m] [--dir <folder>]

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

from .detector import ModelError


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


def install(model_id: str, folder: str | pathlib.Path) -> pathlib.Path:
    """Download, check and register one catalogue model in `folder`/registry.json. Returns the registry path."""
    m = CATALOGUE.get(model_id)
    if m is None:
        raise ModelError(f"Unknown model {model_id}; choose one of {', '.join(CATALOGUE)}")
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{m.id}-{m.revision[:8]}.onnx"
    if not (final.exists() and _sha256(final) == m.sha256):
        part = final.with_suffix(".part")
        try:
            _download(m.url, part)
            if _sha256(part) != m.sha256:
                raise ModelError(f"{m.id}: the downloaded file's checksum does not match; not installed")
            part.replace(final)
        finally:
            part.unlink(missing_ok=True)
    reg_path = folder / "registry.json"
    reg = json.loads(reg_path.read_text()) if reg_path.exists() else {"models": []}
    entry = {"id": m.id, "version": m.revision[:8], "file": final.name, "input_size": m.input_size,
             "classes": ["person"], "class_index": {"person": 0}, "licence": m.licence, "sha256": m.sha256,
             "format": "detr", "tiles": list(m.tiles), "overlap": 0.2, "source": m.source}
    reg["models"] = [x for x in reg["models"] if x.get("id") != m.id] + [entry]
    reg_path.write_text(json.dumps(reg, indent=2) + "\n")
    return reg_path


def listing() -> list[dict]:
    return [{**asdict(m), "default": m.id == DEFAULT} for m in CATALOGUE.values()]
