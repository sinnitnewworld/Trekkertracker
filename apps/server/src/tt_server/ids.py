"""UUIDv7: time-ordered IDs generated wherever a record is created (ADR-005).

Monotonic within a process: IDs created in the same millisecond still sort in creation order.
"""
import os
import threading
import time
import uuid

_lock = threading.Lock()
_last_ms = -1
_last_rand = 0
_RAND_BITS = 74
_RAND_MASK = (1 << _RAND_BITS) - 1


def uuid7() -> uuid.UUID:
    global _last_ms, _last_rand
    with _lock:
        ms = time.time_ns() // 1_000_000
        if ms <= _last_ms:
            ms = _last_ms
            rand = (_last_rand + 1) & _RAND_MASK
            if rand == 0:  # counter overflow: move to the next millisecond
                ms += 1
                rand = int.from_bytes(os.urandom(10), "big") & (_RAND_MASK >> 1)
        else:
            # Leave headroom so increments within the millisecond don't overflow.
            rand = int.from_bytes(os.urandom(10), "big") & (_RAND_MASK >> 1)
        _last_ms, _last_rand = ms, rand
    rand_a = rand >> 62  # 12 bits
    rand_b = rand & ((1 << 62) - 1)  # 62 bits
    value = ((ms & ((1 << 48) - 1)) << 80) | (0x7 << 76) | (rand_a << 64) | (0b10 << 62) | rand_b
    return uuid.UUID(int=value)
