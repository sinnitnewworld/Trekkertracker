"""Detection people can trust (D79, docs/qa/detection-check-3.md): one frame never counts, a moving camera doesn't
make one person into several, implausible boxes are dropped, and a fall needs two looks and the person model's
agreement. Pure unit tests: no database."""
import random
import uuid
from types import SimpleNamespace

from tt_server.perception.checks import count_people, count_tracked, sure_tracks
from tt_server.perception.detector import Detection, Frame
from tt_server.perception.pipeline import supported_by_person
from tt_server.perception.tracker import (SMALL_CONFIRM_CONF, IouTracker, camera_shift, drop_duplicates, implausible,
                                         small_gray)

W, H = 960, 540


def textured(shift_x: int = 0, seed: int = 7) -> Frame:
    """A hillside-like random texture, the whole picture moved `shift_x` pixels right (the drone turned)."""
    rnd = random.Random(seed)
    cols = [bytes(rnd.randrange(256) for _ in range(3 * H)) for _ in range(W + 200)]
    rows = bytearray()
    for y in range(H):
        for x in range(W):
            c = cols[(x - shift_x) % len(cols)]
            rows += c[3 * y:3 * y + 3]
    return Frame(W, H, bytes(rows), t=0.0)


def test_one_frame_never_counts_two_do():
    tr = IouTracker()
    [d] = tr.update([Detection("person", 0.9, (100, 100, 120, 140))])
    assert not d.confirmed
    [d] = tr.update([Detection("person", 0.9, (102, 100, 122, 140))])
    assert d.confirmed


def test_a_box_seen_once_is_forgotten():
    tr = IouTracker()
    tr.update([Detection("person", 0.9, (100, 100, 120, 140))])  # a post, once
    tr.update([])
    tr.update([])
    assert tr.tracks == []


def test_a_faint_box_that_keeps_appearing_is_not_confirmed():
    """Rocks and bushes on a ridge came back frame after frame at 0.4-0.52 in empty scenes."""
    tr = IouTracker()
    for _ in range(10):
        [d] = tr.update([Detection("person", 0.5, (300, 50, 310, 70))])
    assert not d.confirmed


def test_camera_movement_is_measured():
    a, b = small_gray(textured(0)), small_gray(textured(40))
    dx, dy = camera_shift(a, b)
    assert abs(dx * W / a.shape[1] - 40) <= 4 and abs(dy) <= 1


def test_the_same_person_after_the_drone_turns_is_one_track():
    """At 1 frame a second a turn moves a distant person further than their own size: plain overlap lost them."""
    tr = IouTracker()
    small = (400, 300, 410, 320)
    moved = (440, 300, 450, 320)  # the whole picture moved 40 px
    tr.update([Detection("person", 0.9, small)], textured(0))
    [d] = tr.update([Detection("person", 0.9, moved)], textured(40))
    assert d.track_id == 1 and d.confirmed
    without_camera = IouTracker()
    without_camera.update([Detection("person", 0.9, small)])
    [d] = without_camera.update([Detection("person", 0.9, moved)])
    assert d.track_id == 2  # what happened before: a second "person"


def test_giant_faint_person_is_dropped_but_a_clear_close_one_is_kept():
    assert implausible(Detection("person", 0.45, (100, 0, 400, 290)), H)  # a hillside
    assert not implausible(Detection("person", 0.85, (100, 0, 400, 290)), H)  # someone right below the drone
    assert not implausible(Detection("person", 0.45, (100, 0, 120, 40)), H)


def test_a_fall_needs_the_person_model_and_a_body_that_is_not_upright():
    lying = Detection("person_lying", 0.6, (100, 100, 160, 130))
    assert not supported_by_person(lying, [])  # a rock or a tarp
    assert supported_by_person(lying, [Detection("person", 0.8, (102, 100, 158, 132))])
    # The real false alarm: a walking hiker, box twice as tall as wide.
    assert not supported_by_person(Detection("person_lying", 0.57, (658, 302, 688, 338)),
                                   [Detection("person", 0.81, (664, 303, 682, 336))])


def _obs(t, track, conf, vs=None):
    return SimpleNamespace(video_source_id=vs or "v", frame_t=t, track_id=track, id=uuid.uuid4(), confidence=conf)


def test_a_person_counts_by_their_best_sighting_not_each_frame():
    obs = [_obs(1, 1, 0.9), _obs(1, 2, 0.8), _obs(2, 1, 0.9), _obs(2, 2, 0.3), _obs(3, 3, 0.35), _obs(4, 3, 0.35)]
    kept = sure_tracks(obs, 0.4)
    assert {o.track_id for o in kept} == {1, 2}  # track 3 was never sure
    assert count_people(kept) == 2  # the faint box of track 2 in frame 2 still counts


# D82: count different people, not sightings (docs/qa/detection-check-4.md)

def test_a_second_box_on_part_of_a_person_is_dropped():
    person = Detection("person", 0.9, (100, 100, 140, 200))
    rucksack = Detection("person", 0.6, (105, 110, 135, 150))  # inside the surer box
    walker = Detection("person", 0.7, (300, 100, 340, 200))  # someone else
    car = Detection("vehicle", 0.5, (110, 120, 130, 140))  # other classes are left alone
    assert drop_duplicates([rucksack, person, walker, car]) == [person, walker, car]


def test_a_person_lost_for_a_few_seconds_keeps_their_id():
    tr = IouTracker()
    for i in range(3):
        [d] = tr.update([Detection("person", 0.9, (100 + 4 * i, 100, 120 + 4 * i, 140))])
    first = d.track_id
    assert d.confirmed
    for _ in range(7):  # hidden behind a tree: the track ends
        tr.update([])
    assert tr.tracks == []
    for i in range(2):  # found again, a little further along the way they were walking
        [d] = tr.update([Detection("person", 0.9, (150 + 4 * i, 100, 170 + 4 * i, 140))])
    assert d.confirmed and d.track_id == first and tr.rejoined == 1


def test_someone_found_far_away_or_much_later_is_a_different_person():
    for gap, x in ((7, 600), (20, 130)):
        tr = IouTracker()
        for i in range(3):
            [d] = tr.update([Detection("person", 0.9, (100, 100, 120, 140))])
        first = d.track_id
        for _ in range(gap):
            tr.update([])
        for _ in range(2):
            [d] = tr.update([Detection("person", 0.9, (x, 100, x + 20, 140))])
        assert d.confirmed and d.track_id != first


def test_two_people_at_once_never_share_an_id():
    tr = IouTracker()
    for i in range(3):
        a, b = tr.update([Detection("person", 0.9, (100, 100, 120, 140)), Detection("person", 0.9, (130, 100, 150, 140))])
    assert a.confirmed and b.confirmed and a.track_id != b.track_id


def test_a_small_round_person_needs_to_be_surer():
    """Stones beside a trail: small and about as wide as tall. Small but tall-and-thin people keep the usual bar."""
    frame = SimpleNamespace(height=1000)
    stone = Detection("person", 0.6, (100, 100, 115, 115))
    far_hiker = Detection("person", 0.6, (100, 100, 108, 125))
    near = Detection("person", 0.6, (100, 100, 140, 200))
    assert IouTracker._bar(stone, frame) == SMALL_CONFIRM_CONF > 0.6
    assert IouTracker._bar(far_hiker, frame) < 0.6
    assert IouTracker._bar(near, frame) < 0.6


def test_count_tracked_counts_different_people_and_never_less_than_together():
    # track 1 in frames 1-5, track 2 in frames 1-3 (the same person found again would have kept id 1),
    # track 3 in two frames only (too brief to count)
    obs = [_obs(t, 1, 0.9) for t in range(1, 6)] + [_obs(t, 2, 0.9) for t in range(1, 4)] + \
          [_obs(t, 3, 0.9) for t in (4, 5)] + [_obs(t, 4, 0.9) for t in range(6, 10)]
    assert count_tracked(obs) == 3
    assert count_people(obs) == 2
    # two cameras over the same people: the larger, not the sum
    both = obs + [_obs(t, 1, 0.9, vs="w") for t in range(1, 6)]
    assert count_tracked(both) == 3
    assert count_tracked([]) == 0
