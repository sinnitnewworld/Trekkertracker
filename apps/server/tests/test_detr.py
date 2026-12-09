"""DETR-style ONNX detector (D-FINE, RT-DETR) over overlapping tiles (D74), and the model catalogue and installer.
A stand-in session replaces onnxruntime, so these run without a model file."""
import hashlib
import json

import numpy as np
import pytest

from tt_server.perception import models as catalogue
from tt_server.perception.detector import (
    DetrOnnxDetector, Frame, ModelEntry, ModelError, get_detector, load_registry)


class _IO:
    def __init__(self, name):
        self.name = name


class FakeSession:
    """Finds one 'person' in any tile whose centre pixel is pure red, as a box around the tile's centre.
    Class 0 is person; class 2 is something else that must be ignored."""

    def __init__(self, score=3.0):
        self.calls, self.score = 0, score

    def get_inputs(self):
        return [_IO("pixel_values")]

    def get_outputs(self):
        return [_IO("logits"), _IO("pred_boxes")]

    def run(self, _names, feeds):
        self.calls += 1
        x = feeds["pixel_values"][0]  # 3, S, S
        s = x.shape[1]
        r, g, b = x[:, s // 2, s // 2]
        logits = np.full((1, 300, 80), -9.0, np.float32)
        boxes = np.zeros((1, 300, 4), np.float32)
        if r > 0.9 and g < 0.1 and b < 0.1:
            logits[0, 0, 0] = self.score
            boxes[0, 0] = [0.5, 0.5, 0.1, 0.2]
        logits[0, 1, 2] = 5.0  # a confident "car": not a person, never reported
        boxes[0, 1] = [0.2, 0.2, 0.1, 0.1]
        return [logits, boxes]


def entry(**kw):
    base = dict(id="dfine-s", version="1", file="m.onnx", input_size=64, classes=["person"], licence="Apache-2.0",
                sha256="0" * 64, format="detr", class_index={"person": 0}, tiles=(3, 2), overlap=0.2)
    return ModelEntry(**{**base, **kw})


def frame(w=300, h=200, red=()):
    img = np.zeros((h, w, 3), np.uint8)
    for x, y in red:
        img[max(0, y - 15):y + 16, max(0, x - 15):x + 16] = (255, 0, 0)
    return Frame(w, h, img.tobytes(), t=0.0)


def test_tiles_cover_the_frame_with_overlap():
    det = DetrOnnxDetector(entry(), None, session=FakeSession())
    tiles = det.tile_boxes(1280, 720)
    assert len(tiles) == 6
    assert min(t[0] for t in tiles) == 0 and max(t[0] + t[2] for t in tiles) == 1280
    assert min(t[1] for t in tiles) == 0 and max(t[1] + t[3] for t in tiles) == 720
    # neighbouring tiles overlap, so a person on a seam is inside one tile whole
    xs = sorted({t[0] for t in tiles})
    w = tiles[0][2]
    assert all(b < a + w for a, b in zip(xs, xs[1:]))
    assert DetrOnnxDetector(entry(tiles=(1, 1)), None, session=FakeSession()).tile_boxes(640, 360) == [(0, 0, 640, 360)]


def test_people_found_in_tiles_are_placed_on_the_whole_frame():
    sess = FakeSession()
    det = DetrOnnxDetector(entry(tiles=(1, 1)), None, session=sess)
    [found] = det.infer([frame(red=[(150, 100)])])
    assert sess.calls == 1
    assert [d.cls for d in found] == ["person"]  # the "car" output is ignored
    x1, y1, x2, y2 = found[0].bbox
    assert (x1 + x2) / 2 == pytest.approx(150, abs=1) and (y1 + y2) / 2 == pytest.approx(100, abs=1)
    assert x2 - x1 == pytest.approx(30, abs=1) and y2 - y1 == pytest.approx(40, abs=1)
    assert found[0].confidence == pytest.approx(1 / (1 + np.exp(-3.0)), abs=1e-3)


def test_tiles_run_once_each_and_duplicates_merge():
    sess = FakeSession()
    det = DetrOnnxDetector(entry(), None, session=sess)
    w, h = 300, 200
    tiles = det.tile_boxes(w, h)
    # put a red dot at the centre of every tile: each tile finds one person
    [found] = det.infer([frame(w, h, red=[(x + tw // 2, y + th // 2) for x, y, tw, th in tiles])])
    assert sess.calls == 6
    assert len(found) == 6
    # two tiles that both see the same person report one
    sess2 = FakeSession()
    det2 = DetrOnnxDetector(entry(tiles=(2, 1), overlap=0.9), None, session=sess2)
    [one] = det2.infer([frame(300, 200, red=[(150, 100)])])
    assert sess2.calls == 2 and len(one) == 1


class BatchSession(FakeSession):
    """The same answers as FakeSession, but takes any batch size, like the real D-FINE export."""

    def get_inputs(self):
        io = _IO("pixel_values")
        io.shape = ["batch_size", 3, "height", "width"]
        return [io]

    def run(self, names, feeds):
        x = feeds["pixel_values"]
        one = [FakeSession.run(self, names, {"pixel_values": x[i:i + 1]}) for i in range(len(x))]
        self.calls -= len(x) - 1
        return [np.concatenate([o[0] for o in one]), np.concatenate([o[1] for o in one])]


def test_all_tiles_go_in_one_call_with_the_same_results():
    w, h = 300, 200
    one_by_one = DetrOnnxDetector(entry(), None, session=FakeSession())
    tiles = one_by_one.tile_boxes(w, h)
    f = frame(w, h, red=[(x + tw // 2, y + th // 2) for x, y, tw, th in tiles[:4]])
    sess = BatchSession()
    batched = DetrOnnxDetector(entry(), None, session=sess)
    assert batched.batched and not one_by_one.batched
    [a], [b] = one_by_one.infer([f]), batched.infer([f])
    assert sess.calls == 1 and len(b) == 4
    assert [(d.confidence, d.bbox) for d in a] == [(d.confidence, d.bbox) for d in b]


def test_low_scores_are_dropped():
    det = DetrOnnxDetector(entry(tiles=(1, 1)), None, session=FakeSession(score=-2.0), conf=0.3)
    assert det.infer([frame(red=[(150, 100)])]) == [[]]


def test_wrong_outputs_are_refused():
    class Yolo(FakeSession):
        def get_outputs(self):
            return [_IO("output0")]
    with pytest.raises(ModelError, match="logits"):
        DetrOnnxDetector(entry(), None, session=Yolo())


def test_registry_reads_detr_fields_and_picks_the_detector(tmp_path):
    (tmp_path / "m.onnx").write_bytes(b"not a real model")
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"models": [dict(
        id="dfine-s", version="1", file="m.onnx", input_size=640, classes=["person"], licence="Apache-2.0",
        sha256="0" * 64, format="detr", class_index={"person": 0}, tiles=[3, 2])]}))
    [e] = load_registry(reg)
    assert e.tiles == (3, 2) and e.format == "detr" and e.class_index == {"person": 0}
    with pytest.raises(ModelError, match="checksum"):
        get_detector("dfine-s", str(reg))
    reg.write_text(json.dumps({"models": [dict(
        id="odd", version="1", file="m.onnx", input_size=640, classes=["person"], licence="MIT",
        sha256=hashlib.sha256(b"not a real model").hexdigest(), format="other")]}))
    with pytest.raises(ModelError, match="unknown model format"):
        get_detector("odd", str(reg))


# ------------------------------------------------------------------ catalogue and installer


def test_catalogue_models_are_permissive_and_pinned():
    assert catalogue.DEFAULT in catalogue.CATALOGUE
    for m in catalogue.CATALOGUE.values():
        assert m.licence in {"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause"}
        assert len(m.sha256) == 64 and len(m.revision) == 40
        assert m.revision in m.url and m.url.startswith("https://huggingface.co/")


def test_install_verifies_and_writes_the_registry(tmp_path, monkeypatch):
    blob = b"pretend model bytes"
    spec = catalogue.CATALOGUE[catalogue.DEFAULT]
    monkeypatch.setitem(catalogue.CATALOGUE, spec.id, spec.__class__(
        **{**spec.__dict__, "sha256": hashlib.sha256(blob).hexdigest()}))
    monkeypatch.setattr(catalogue, "_download", lambda url, dest: dest.write_bytes(blob))
    path = catalogue.install(spec.id, tmp_path)
    reg = json.loads((tmp_path / "registry.json").read_text())
    [m] = reg["models"]
    assert m["id"] == spec.id and m["format"] == "detr" and m["licence"] == "Apache-2.0"
    assert (tmp_path / m["file"]).read_bytes() == blob and path == tmp_path / "registry.json"
    # installing again keeps one entry; a second model is added beside it
    catalogue.install(spec.id, tmp_path)
    assert len(json.loads((tmp_path / "registry.json").read_text())["models"]) == 1
    # a corrupted download is refused and nothing is registered for it
    other = next(k for k in catalogue.CATALOGUE if k != spec.id)
    monkeypatch.setattr(catalogue, "_download", lambda url, dest: dest.write_bytes(b"tampered"))
    with pytest.raises(ModelError, match="checksum"):
        catalogue.install(other, tmp_path)
    assert [x["id"] for x in json.loads((tmp_path / "registry.json").read_text())["models"]] == [spec.id]
    assert not list(tmp_path.glob("*.part"))


def test_a_model_trained_here_is_checked_and_registered_but_not_switched_on(tmp_path, monkeypatch):
    """tools/training makes model.onnx; `tt-admin model add` copies it in beside the catalogue models (D81)."""
    import onnxruntime
    from tt_server.config import Settings
    blob = b"trained model bytes"
    trained = tmp_path / "model.onnx"
    trained.write_bytes(blob)
    folder = tmp_path / "models"
    monkeypatch.setattr(onnxruntime, "InferenceSession", lambda *a, **k: FakeSession())
    with pytest.raises(ModelError, match="approved"):
        catalogue.add_local(trained, "dfine-s-aerial", folder, licence="CC-BY-NC-4.0", source="x")
    with pytest.raises(ModelError, match="catalogue model"):
        catalogue.add_local(trained, catalogue.DEFAULT, folder, licence="Apache-2.0", source="x")
    with pytest.raises(ModelError, match="letters"):
        catalogue.add_local(trained, "../evil", folder, licence="Apache-2.0", source="x")
    with pytest.raises(ModelError, match="No such file"):
        catalogue.add_local(tmp_path / "missing.onnx", "dfine-s-aerial", folder, licence="Apache-2.0", source="x")

    class Yolo(FakeSession):
        def get_outputs(self):
            return [_IO("output0")]
    monkeypatch.setattr(onnxruntime, "InferenceSession", lambda *a, **k: Yolo())
    with pytest.raises(ModelError, match="logits and pred_boxes"):
        catalogue.add_local(trained, "dfine-s-aerial", folder, licence="Apache-2.0", source="x")
    assert not (folder / "registry.json").exists()

    monkeypatch.setattr(onnxruntime, "InferenceSession", lambda *a, **k: FakeSession())
    reg_path = catalogue.add_local(trained, "dfine-s-aerial", folder, licence="Apache-2.0",
                                   source="fine-tuned from dfine-s on HERIDAL")
    [m] = json.loads(reg_path.read_text())["models"]
    assert m["id"] == "dfine-s-aerial" and m["format"] == "detr" and m["class_index"] == {"person": 0}
    assert m["sha256"] == hashlib.sha256(blob).hexdigest() and (folder / m["file"]).read_bytes() == blob
    assert m["source"] == "fine-tuned from dfine-s on HERIDAL" and m["input_size"] == 640
    # adding it again replaces the entry; the station's detector setting is untouched
    catalogue.add_local(trained, "dfine-s-aerial", folder, licence="Apache-2.0", source="again")
    assert [x["source"] for x in json.loads(reg_path.read_text())["models"]] == ["again"]
    assert Settings().detector != "dfine-s-aerial"
    # and the station can load it from the registry like any catalogue model
    [e] = load_registry(reg_path)
    assert DetrOnnxDetector(e, folder, session=FakeSession()).model_id == "dfine-s-aerial"


class BoxesSession(FakeSession):
    """Returns fixed person boxes (centre x, y, width, height as tile fractions) with fixed scores, in any tile."""

    def __init__(self, found):
        super().__init__()
        self.found = found

    def run(self, _names, feeds):
        logits = np.full((1, 300, 80), -9.0, np.float32)
        boxes = np.zeros((1, 300, 4), np.float32)
        for q, (score, box) in enumerate(self.found):
            logits[0, q, 0] = score
            boxes[0, q] = box
        return [logits, boxes]


def test_a_part_of_a_person_inside_their_box_is_not_counted_again():
    # A whole person, their head (inside, smaller, weaker) and a tiny far-away person inside a big wrong box.
    sess = BoxesSession([(3.0, [0.3, 0.5, 0.1, 0.4]), (0.0, [0.3, 0.35, 0.06, 0.08]),
                         (2.0, [0.75, 0.5, 0.4, 0.8]), (1.0, [0.75, 0.5, 0.02, 0.04])])
    det = DetrOnnxDetector(entry(tiles=(1, 1)), None, session=sess, conf=0.3)
    found = det.infer([frame(400, 400)])[0]
    assert len(found) == 3  # the head is merged; the far-away person is kept
    det.contain = 1.0  # the merge can be switched off
    assert len(det.infer([frame(400, 400)])[0]) == 4


class PerTileSession(FakeSession):
    """Answers call n (one tile per call, in tile order) with the boxes given for that tile, in pixels of the
    whole frame, converted to fractions of the tile."""

    def __init__(self, tiles, boxes_by_tile):
        super().__init__()
        self.tiles, self.boxes_by_tile, self.n = tiles, boxes_by_tile, 0

    def run(self, _names, feeds):
        x0, y0, tw, th = self.tiles[self.n]
        found = self.boxes_by_tile.get(self.n, [])
        self.n += 1
        logits = np.full((1, 300, 80), -9.0, np.float32)
        boxes = np.zeros((1, 300, 4), np.float32)
        for q, (score, (x1, y1, x2, y2)) in enumerate(found):
            logits[0, q, 0] = score
            boxes[0, q] = [((x1 + x2) / 2 - x0) / tw, ((y1 + y2) / 2 - y0) / th, (x2 - x1) / tw, (y2 - y1) / th]
        return [logits, boxes]


def _run_tiles(boxes_by_tile, w=1280, h=720):
    tiles = DetrOnnxDetector(entry(), None, session=FakeSession()).tile_boxes(w, h)
    det = DetrOnnxDetector(entry(), None, session=PerTileSession(tiles, boxes_by_tile), conf=0.3)
    return tiles, det.infer([frame(w, h)])[0]


def test_a_person_split_by_a_tile_seam_is_one_person():
    """Seen on the station: someone reclining across the seam between the upper and lower tiles got two boxes,
    head and chest from the upper tile (88 %) and the rest from the lower one (55 %), so "2 in view"."""
    tiles, _ = _run_tiles({})
    top, bottom = tiles[2], tiles[5]  # right-hand column
    assert bottom[1] < top[1] + top[3]  # the lower tile starts inside the upper one
    seam_top, seam_bottom = bottom[1], top[1] + top[3]
    upper = (2.0, (820, seam_top - 100, 980, seam_bottom))  # cut by the upper tile's bottom edge
    lower = (0.2, (840, seam_top, 1000, seam_bottom + 80))  # cut by the lower tile's top edge
    _, found = _run_tiles({2: [upper], 5: [lower]})
    assert len(found) == 1
    [d] = found
    assert d.bbox == pytest.approx((820, seam_top - 100, 1000, seam_bottom + 80), abs=1)
    assert d.confidence == pytest.approx(1 / (1 + np.exp(-2.0)), abs=1e-3)


def test_two_people_near_a_seam_stay_two():
    tiles, _ = _run_tiles({})
    top, bottom = tiles[2], tiles[5]
    seam_top, seam_bottom = bottom[1], top[1] + top[3]
    # Side by side, each cut by the seam but not lined up: two people.
    _, found = _run_tiles({2: [(2.0, (800, seam_top - 100, 860, seam_bottom))],
                           5: [(2.0, (1000, seam_top, 1060, seam_bottom + 80))]})
    assert len(found) == 2
    # One above the seam that doesn't reach it, one below: two people.
    _, found = _run_tiles({2: [(2.0, (820, 100, 980, 200))],
                           5: [(2.0, (840, seam_top, 1000, seam_bottom + 80))]})
    assert len(found) == 2
