# The field station image (TRD T-OPS-1): the screens, the server, the background process and the media server.
# Built on the station from this repository by install.sh, or in CI. Build context: the repository root.
#   docker build -f deploy/field-station/Dockerfile -t trekker-station:local .

# ---- the screens (apps/web, using the design system's source in packages/ui)
FROM node:22.16.0-bookworm-slim AS web
WORKDIR /src
COPY packages/ui/package.json packages/ui/package-lock.json packages/ui/
RUN cd packages/ui && npm ci --no-audit --no-fund
COPY apps/web/package.json apps/web/package-lock.json apps/web/
RUN cd apps/web && npm ci --no-audit --no-fund
COPY packages/ui packages/ui
COPY apps/web apps/web
# The user guides become pages at /guides/ (with their PDFs), built by apps/web/scripts/build-guides.mjs.
COPY docs/guides docs/guides
RUN cd apps/web && npm run build

# ---- the media server (MediaMTX, MIT licence): one static binary from its official image
FROM bluenviron/mediamtx:1.21.4 AS mediamtx

# ---- the station
FROM python:3.13.17-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    VIRTUAL_ENV=/app/.venv PATH=/app/.venv/bin:$PATH
# ffmpeg decodes drone video for analysis (tt-vision). The upgrade takes Debian's security fixes released since the
# base image was made (CI scans the image, T-SEC-7).
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv==0.11.32 \
    && useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin trekker
WORKDIR /app
COPY apps/server/pyproject.toml apps/server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY apps/server/ ./
# uv, pip and setuptools are only for building: they leave the image once the packages are in (the app runs from
# /app/.venv). pip carries its own old copies of urllib3 and msgpack, which the CI scan flags.
# TT_ACCEL=cuda (set by the installers when Docker can use an NVIDIA GPU) swaps in ONNX Runtime's GPU build with
# its CUDA and cuDNN libraries from PyPI (about 3 GB more). Without it the person model runs on the processor (D74).
ARG TT_ACCEL=cpu
RUN uv sync --frozen --no-dev && rm -rf tests \
    && if [ "$TT_ACCEL" = cuda ]; then \
         uv pip uninstall onnxruntime && uv pip install --no-cache "onnxruntime-gpu[cuda,cudnn]==1.22.0"; fi \
    && /usr/local/bin/python -m pip uninstall -y uv setuptools pip
COPY --from=web /src/apps/web/dist /app/web
COPY --from=mediamtx /mediamtx /usr/local/bin/mediamtx
RUN mkdir -p /var/lib/trekker/data && chown -R trekker:trekker /var/lib/trekker
USER trekker
ENV TT_WEB_DIST=/app/web TT_DATA_DIR=/var/lib/trekker/data TT_ROLE=field
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"
CMD ["uvicorn", "tt_server.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
