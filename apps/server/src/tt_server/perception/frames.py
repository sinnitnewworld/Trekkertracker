"""Frame sources for analysis (T-VID-1..3, T-TD-2): the media server's streams, a capture device or window on the
station, and uploaded files. All are decoded by ffmpeg to rgb24 at a fixed analysis size.

Live sources keep only the newest frame: if analysis falls behind, older frames are dropped rather than queued, so
the boxes never lag further and further behind the picture (T-VID-3). Uploads process every sampled frame.
"""
import shlex
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from urllib.parse import quote

from ..config import get_settings
from .detector import Frame


def live_url(media_path: str) -> str:
    s = get_settings()
    base = s.media_rtsp_internal.rstrip("/")
    scheme, rest = base.split("://", 1)
    return f"{scheme}://station:{quote(s.media_read_token, safe='')}@{rest}/{media_path}"


def capture_args(spec: str) -> list[str]:
    """Input arguments for a capture device or window on the station.

    spec examples: `avfoundation:1` (macOS device index, e.g. an HDMI capture card), `v4l2:/dev/video0` (Linux),
    `dshow:video=USB Video` (Windows), `x11grab::0.0+0,0` (Linux screen), `gdigrab:title=Potensic Eve` (Windows
    window), `avfoundation-screen:2` (macOS screen; use a crop to the mirrored window).
    """
    kind, _, dev = spec.partition(":")
    if kind == "avfoundation":
        return ["-f", "avfoundation", "-framerate", "30", "-i", f"{dev}:none"]
    if kind == "avfoundation-screen":
        return ["-f", "avfoundation", "-capture_cursor", "0", "-i", f"{dev}:none"]
    if kind == "v4l2":
        return ["-f", "v4l2", "-i", dev]
    if kind == "dshow":
        return ["-f", "dshow", "-i", dev]
    if kind == "x11grab":
        return ["-f", "x11grab", "-i", dev]
    if kind == "gdigrab":
        return ["-f", "gdigrab", "-i", dev]
    if kind == "lavfi":  # synthetic test pictures
        return ["-re", "-f", "lavfi", "-i", dev]
    if kind == "url":
        return ["-i", dev]
    raise ValueError(f"Unknown capture input {spec!r}")


def default_capture_hint() -> str:
    return {"darwin": "avfoundation:0", "win32": "dshow:video=USB Video"}.get(sys.platform, "v4l2:/dev/video0")


def _ffmpeg(input_args: list[str], fps: float, w: int, h: int, live: bool) -> subprocess.Popen:
    vf = f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
    pre = ["-fflags", "nobuffer", "-flags", "low_delay", "-rtsp_transport", "tcp"] if live and \
        input_args[-1].startswith("rtsp") else []
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", *pre, *input_args, "-an", "-vf", vf,
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=w * h * 3)


class LiveFrames:
    """Reads a live source on a thread and keeps only the newest frame."""

    def __init__(self, input_args: list[str], fps: float | None = None, w: int | None = None, h: int | None = None):
        s = get_settings()
        self.fps, self.w, self.h = fps or s.live_fps, w or s.analysis_width, h or s.analysis_height
        self.proc = _ffmpeg(input_args, self.fps, self.w, self.h, live=True)
        self._lock = threading.Lock()
        self._latest: Frame | None = None
        self.received = 0
        self.dropped = 0
        self.ended = False
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self) -> None:
        size = self.w * self.h * 3
        assert self.proc.stdout is not None
        while True:
            buf = self.proc.stdout.read(size)
            if len(buf) < size:
                self.ended = True
                return
            now = time.time()
            with self._lock:
                if self._latest is not None:
                    self.dropped += 1
                self._latest = Frame(self.w, self.h, buf, t=now, arrived=now)
                self.received += 1

    def take(self, timeout: float = 5.0) -> Frame | None:
        """The newest frame not yet taken, waiting up to timeout. None when the stream has ended or stalled."""
        end = time.time() + timeout
        while time.time() < end:
            with self._lock:
                f, self._latest = self._latest, None
            if f is not None:
                return f
            if self.ended:
                return None
            time.sleep(0.005)
        return None

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


# Uploaded files are opened as local media only (VAPT F7): no network protocols (an uploaded playlist could otherwise
# make ffmpeg fetch URLs) and only video and picture formats (no playlist or concat formats that read other files).
UPLOAD_INPUT_LIMITS = ["-protocol_whitelist", "file", "-format_whitelist",
                       "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,flv,h264,hevc,image2,jpeg_pipe,png_pipe,"
                       "tiff_pipe,webp_pipe,bmp_pipe"]


def file_frames(path: str, fps: float, start_t: float, w: int | None = None, h: int | None = None
                ) -> Iterator[tuple[float, Frame]]:
    """Every sampled frame of a file: (offset seconds from the start, frame)."""
    s = get_settings()
    w, h = w or s.analysis_width, h or s.analysis_height
    proc = _ffmpeg([*UPLOAD_INPUT_LIMITS, "-i", path], fps, w, h, live=False)
    size, i = w * h * 3, 0
    assert proc.stdout is not None
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            offset = i / fps
            yield offset, Frame(w, h, buf, t=start_t + offset, arrived=time.time())
            i += 1
    finally:
        proc.stdout.close()
        proc.wait()
    if proc.returncode not in (0, None) and i == 0:
        err = proc.stderr.read().decode(errors="replace") if proc.stderr else ""
        raise RuntimeError(f"Could not decode {path}: {err.strip()[:300]}")


def describe(input_args: list[str]) -> str:
    return " ".join(shlex.quote(a) for a in input_args)
