"""One-scan setup for a Checkpoint phone (D75).

The setup link carries the phone's device token after `#`, so it never reaches the server's or the proxy's logs:
the phone's camera opens the link, the Checkpoint page saves the token and removes it from the address bar.
"""
import re

import segno

_ORIGIN = re.compile(r"^https?://[A-Za-z0-9.\-]+(:\d{1,5})?$|^https?://\[[0-9A-Fa-f:.]+\](:\d{1,5})?$")


def safe_origin(value: str | None) -> str | None:
    """`https://host[:port]` if `value` is a plain web origin, otherwise None."""
    value = (value or "").strip().rstrip("/")
    return value if _ORIGIN.match(value) else None


def setup_link(origin: str, token: str) -> str:
    return f"{origin}/checkpoint.html#device={token}"


def qr_data_uri(link: str) -> str:
    return segno.make(link, error="m").svg_data_uri(scale=5, border=4, dark="#000", light="#fff")


def qr_text(link: str) -> str:
    """The QR code for a terminal: half-block characters with explicit black and white colours, so it reads the same
    on light and dark terminal themes (two rows of the code per line of text)."""
    rows = [list(r) for r in segno.make(link, error="m").matrix_iter(scale=1, border=3)]
    if len(rows) % 2:
        rows.append([0] * len(rows[0]))
    colour = {1: 30, 0: 97}  # dark module: black; light module: bright white
    lines = []
    for top, bottom in zip(rows[0::2], rows[1::2]):
        cells = "".join(f"\x1b[{colour[t]};{colour[b] + 10}m\u2580" for t, b in zip(top, bottom))
        lines.append(cells + "\x1b[0m")
    return "\n".join(lines) + "\n"
