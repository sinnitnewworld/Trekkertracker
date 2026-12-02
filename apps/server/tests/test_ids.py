from tt_server.ids import uuid7


def test_uuid7_version_and_variant():
    u = uuid7()
    assert u.version == 7
    assert (u.int >> 62) & 0b11 == 0b10


def test_uuid7_strictly_increasing_even_within_a_millisecond():
    ids = [uuid7() for _ in range(20000)]
    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)
