"""Evidence frames (T-VID-5): saved as PNG with a SHA-256 so exports can prove they are unchanged. No faces are
cropped or stored separately (T-AI-8); the frame is kept as captured."""
import hashlib
import pathlib
import struct
import uuid
import zlib
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models.operations import Evidence
from .detector import Frame


def png_bytes(f: Frame, scale: int = 2) -> bytes:
    """Encodes an rgb24 frame as PNG (downscaled by `scale` to keep files small)."""
    w, h = f.width // scale, f.height // scale
    rows = bytearray()
    stride = f.width * 3
    for y in range(h):
        rows.append(0)
        src = f.rgb[y * scale * stride:(y * scale + 1) * stride]
        if scale == 1:
            rows += src
        else:
            for x in range(w):
                i = x * scale * 3
                rows += src[i:i + 3]

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b""))


def save_frame(db: Session, site_id: uuid.UUID, f: Frame, scale: int = 2) -> Evidence:
    data = png_bytes(f, scale)
    digest = hashlib.sha256(data).hexdigest()
    folder = pathlib.Path(get_settings().data_dir) / "evidence" / str(site_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}.png"
    if not path.exists():
        path.write_bytes(data)
    e = Evidence(site_id=site_id, kind="frame", object_uri=f"file://{path.resolve()}", sha256=digest,
                 captured_at=datetime.fromtimestamp(f.t, UTC))
    db.add(e)
    db.flush()
    return e
