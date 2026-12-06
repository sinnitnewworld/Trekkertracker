"""Text-prompted hazard model (Grounding DINO tiny) and running it beside the person model at a low rate (A4, A9).
A stand-in session replaces onnxruntime, so these run without a model file."""
import numpy as np

from tt_server.perception.detector import Detection, Frame, ModelEntry, ScriptedDetector
from tt_server.perception.grounding import GroundingDetector, WithHazards, WordPiece

VOCAB = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", ".", "person", "lying", "on", "the", "ground", "smoke", "##s"]


class _Vocab(WordPiece):
    def __init__(self):
        self.v = {w: i for i, w in enumerate(VOCAB)}


class FakeSession:
    """Scores the prompt's own words high for query 0 when the frame is red ("lying person") or grey ("smoke"),
    and always returns a whole-frame box at query 1, which must be ignored."""

    def __init__(self):
        self.prompts = []

    def run(self, _names, feeds):
        ids = feeds["input_ids"][0].tolist()
        self.prompts.append(ids)
        x = feeds["pixel_values"][0]
        red = x[0].mean() > 1.5 and x[1].mean() < 0
        logits = np.full((1, 900, 256), -6.0, np.float32)
        boxes = np.zeros((1, 900, 4), np.float32)
        boxes[0, 0] = [0.5, 0.5, 0.2, 0.1]
        boxes[0, 1] = [0.5, 0.5, 1.0, 1.0]
        logits[0, 1, : len(ids)] = 4.0
        if (red and VOCAB.index("lying") in ids) or (not red and VOCAB.index("smoke") in ids):
            logits[0, 0, 1] = 2.0  # 0.88 on the phrase's first word
        logits[0, 0, 0] = 9.0  # [CLS] is never part of the phrase's score
        return [logits, boxes]


def entry():
    return ModelEntry(id="gdino-tiny", version="ff690b0a", file="g.onnx", input_size=800, classes=[],
                      licence="Apache-2.0", sha256="0" * 64, format="grounding",
                      extra={"prompts": {"person_lying": ["person lying on the ground", 0.5], "smoke": ["smoke", 0.5]}})


def frame(color, t=0.0, w=320, h=180):
    return Frame(w, h, np.full((h, w, 3), color, np.uint8).tobytes(), t=t)


def test_wordpiece_splits_unknown_endings():
    v = _Vocab()
    assert v.pieces("Smokes.") == ["smoke", "##s", "."]
    assert v.ids("smoke") == [2, 10, 4, 3]


def test_one_pass_per_phrase_and_the_right_label():
    s = FakeSession()
    det = GroundingDetector(entry(), None, session=s, vocab=_Vocab())
    [red] = det.infer([frame((255, 0, 0))])
    assert len(s.prompts) == 2  # one phrase per pass: several phrases in one prompt mislabel in this export
    assert [d.cls for d in red] == ["person_lying"]
    d = red[0]
    assert d.confidence > 0.8 and d.bbox == (128.0, 81.0, 192.0, 99.0)
    [grey] = det.infer([frame((128, 128, 128))])
    assert [d.cls for d in grey] == ["smoke"]  # and the whole-frame box was ignored


def test_hazard_model_runs_on_one_frame_every_ten_seconds():
    person = ScriptedDetector([[Detection("person", 0.9, (0, 0, 10, 20))]] * 30)
    person.model_id, person.model_version = "dfine-s", "f69c4ca9"
    s = FakeSession()
    hz = GroundingDetector(entry(), None, session=s, vocab=_Vocab())
    both = WithHazards(person, hz, every_s=10)
    out = both.infer([frame((255, 0, 0), t=float(t)) for t in range(25)])
    looked = [i for i, dets in enumerate(out) if any(d.cls == "person_lying" for d in dets)]
    assert looked == [0, 10, 20]
    assert all(dets[0].cls == "person" for dets in out)
    assert out[0][0].model == ("dfine-s", "f69c4ca9") and out[0][1].model == ("gdino-tiny", "ff690b0a")
    assert "smoke" in both.classes and "person" in both.classes


def test_install_registers_the_hazard_model_with_its_vocabulary(tmp_path, monkeypatch):
    import hashlib
    import json

    from tt_server.perception import grounding
    from tt_server.perception import models as catalogue
    from tt_server.perception.detector import get_detector

    model, vocab = b"pretend model", "\n".join(VOCAB).encode()
    spec = catalogue.CATALOGUE["gdino-tiny"]
    monkeypatch.setitem(catalogue.CATALOGUE, spec.id, spec.__class__(**{
        **spec.__dict__, "sha256": hashlib.sha256(model).hexdigest(),
        "vocab": (spec.vocab[0], hashlib.sha256(vocab).hexdigest())}))
    monkeypatch.setattr(catalogue, "_download", lambda url, dest: dest.write_bytes(vocab if url.endswith(".txt")
                                                                                   else model))
    path = catalogue.install(spec.id, tmp_path)
    [m] = json.loads(path.read_text())["models"]
    assert m["format"] == "grounding" and m["classes"] == ["person_lying"]  # smoke left out (D78)
    assert (tmp_path / m["extra"]["vocab"]).read_bytes() == vocab
    # The station builds it from the registry (checksums checked) and runs it beside the person model.
    monkeypatch.setattr(grounding, "new_session", lambda ort, path, threads=0: FakeSession())
    reg = tmp_path / "registry.json"
    det = get_detector("test-marker", str(reg), hazard="gdino-tiny")
    assert isinstance(det, WithHazards) and det.hazard.classes == ["person_lying"]


def test_person_and_fall_models_get_their_own_share_of_the_processor(tmp_path, monkeypatch):
    """Left to itself each model takes every core, so they fought and person frames slowed 3-4x during a fall look."""
    from tt_server.perception import detector

    assert detector.split_threads(8) == (6, 2)
    assert detector.split_threads(4) == (3, 1)
    assert detector.split_threads(1) == (1, 1)
    made = []
    monkeypatch.setattr(detector, "split_threads", lambda: (6, 2))
    monkeypatch.setattr(detector, "_one_detector",
                        lambda name, registry, model_dir, release, threads=0:
                        made.append((name, threads)) or ScriptedDetector([]))
    detector.get_detector("dfine-s", "", hazard="gdino-tiny")
    assert made == [("dfine-s", 6), ("gdino-tiny", 2)]
    made.clear()
    detector.get_detector("dfine-s", "")
    assert made == [("dfine-s", 0)]  # alone, the person model keeps every core


class _FakeOrt:
    class SessionOptions:
        pass

    def __init__(self):
        self.calls = []

    def get_available_providers(self):
        return ["CPUExecutionProvider"]

    def InferenceSession(self, path, **kw):  # noqa: N802
        self.calls.append(kw)


def test_the_thread_cap_reaches_onnxruntime():
    from tt_server.perception.detector import new_session

    ort = _FakeOrt()
    new_session(ort, "m.onnx", 2)
    new_session(ort, "m.onnx")
    capped, default = ort.calls
    assert capped["sess_options"].intra_op_num_threads == 2 and capped["sess_options"].inter_op_num_threads == 1
    assert "sess_options" not in default
