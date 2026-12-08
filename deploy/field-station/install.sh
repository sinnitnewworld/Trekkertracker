#!/usr/bin/env bash
# Installs a Trekker Tracker field station on Linux with one command (TRD T-OPS-1). Ubuntu 22.04/24.04 LTS and
# Debian 12 are supported; any other Linux with Docker (and the compose plugin) and systemd already set up works too.
# On a Mac use install-mac.sh, on Windows install-windows.ps1 (README part B).
#
#   sudo deploy/field-station/install.sh [--demo] [--ip 192.168.1.10] [--allow-unencrypted] [--no-model] [--dry-run]
#
#   --demo               load the demo site after installing (for trying it out)
#   --no-model           skip downloading the person-detection model (D74; it needs internet once)
#   --ip ADDR            the station's address on the site Wi-Fi (default: found automatically)
#   --allow-unencrypted  install on a disk without full-disk encryption (test machines only)
#   --dry-run            print what would be done, change nothing
#
# What it does: checks the machine, installs Docker from Ubuntu's own packages if missing, copies the software to
# /opt/trekker-station, writes /etc/trekker-station/station.env with new random passwords, builds and starts the
# station, makes it start at boot and after a power cut, sets up a daily backup, and prints the addresses to use.
# Running it again keeps the passwords and the data, and applies the version it is run from.
set -euo pipefail

DEMO=0; IP=""; ALLOW_UNENCRYPTED=0; DRY=0; MODEL=1
while [ $# -gt 0 ]; do
  case "$1" in
    --demo) DEMO=1 ;;
    --ip) IP="${2:?--ip needs an address}"; shift ;;
    --allow-unencrypted) ALLOW_UNENCRYPTED=1 ;;
    --dry-run) DRY=1 ;;
    --no-model) MODEL=0 ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) echo "Unknown option $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done

TT_HOME="${TT_HOME:-/opt/trekker-station}"
ETC="${TT_ETC:-/etc/trekker-station}"
ENV_FILE="$ETC/station.env"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"

step() { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
die() { printf '\nStopped: %s\n' "$*" >&2; exit 1; }
run() { if [ "$DRY" = 1 ]; then printf '   would run: %s\n' "$*"; else "$@"; fi; }

# ------------------------------------------------------------------ 1. the machine
step "Checking this machine"
[ "$DRY" = 1 ] || [ "$(id -u)" -eq 0 ] || die "run it with sudo"
. /etc/os-release 2>/dev/null || die "can't tell which system this is"
APT=0
case "${ID:-}:${VERSION_ID:-}" in
  ubuntu:22.04|ubuntu:24.04) note "Ubuntu $VERSION_ID: supported"; APT=1 ;;
  debian:12) note "Debian 12: supported"; APT=1 ;;
  *)
    command -v systemctl >/dev/null || die "this Linux (${PRETTY_NAME:-unknown}) has no systemd; use Ubuntu LTS or Debian 12"
    command -v docker >/dev/null && docker compose version >/dev/null 2>&1 \
      || die "on ${PRETTY_NAME:-this Linux}, install Docker and its compose plugin first (your distribution's packages or docs.docker.com), then run this again"
    note "${PRETTY_NAME:-This Linux}: not tested, but Docker and systemd are here, so the station can run on it" ;;
esac

root_dev="$(findmnt -no SOURCE / || true)"
if lsblk -s -no TYPE "$root_dev" 2>/dev/null | grep -qx crypt; then
  note "Disk encryption: on"
elif [ "$ALLOW_UNENCRYPTED" = 1 ]; then
  note "Disk encryption: OFF. Allowed for a test machine only; a real station must use full-disk encryption (TRD T-SEC-5)."
else
  die "the system disk is not encrypted. Reinstall Ubuntu with 'Encrypt the new Ubuntu installation' (TRD T-SEC-5), or add --allow-unencrypted on a test machine"
fi

avail_gb=$(( $(df --output=avail -k /var | tail -1) / 1024 / 1024 ))
[ "$avail_gb" -ge 20 ] || die "only ${avail_gb} GB free on /var; the station needs at least 20 GB (video and evidence)"
note "Free disk: ${avail_gb} GB"

if [ -z "$IP" ]; then
  IP="$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1)"
  [ -n "$IP" ] || IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
fi
[[ "$IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "couldn't find this machine's address on the site network; give it with --ip"
note "Address on the site network: $IP (give the station a fixed address in the router so phones keep finding it)"
HOST="$(hostname).local"

# ------------------------------------------------------------------ 2. Docker
step "Docker"
if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
  note "Already installed: $(docker --version)"
else
  note "Installing Docker from the system's own packages"
  run apt-get update -q
  if [ "${ID:-}" = debian ]; then run apt-get install -y -q docker.io docker-compose
  else run apt-get install -y -q docker.io docker-compose-v2; fi
fi
for tool in rsync curl openssl; do
  if ! command -v "$tool" >/dev/null; then
    [ "$APT" = 1 ] || die "please install $tool, then run this again"
    run apt-get update -q; run apt-get install -y -q "$tool"
  fi
done
run systemctl enable --now docker
GPU=0
if command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
  if docker info 2>/dev/null | grep -qi 'runtimes.*nvidia'; then
    GPU=1; note "NVIDIA GPU found and usable by Docker: person detection will use it (5 analysed frames a second)"
  else
    note "NVIDIA GPU found, but Docker can't use it yet: install the NVIDIA container toolkit, then run this again. Using the CPU for now."
  fi
else
  note "No NVIDIA GPU: person detection runs on the processor, 1 analysed frame a second (D74)"
fi

# ------------------------------------------------------------------ 3. the software and its settings
step "Copying the software to $TT_HOME"
run mkdir -p "$TT_HOME/src" "$ETC" /var/lib/trekker-station/backups
run rsync -a --delete --exclude .git --exclude node_modules --exclude dist --exclude .venv --exclude var \
  --exclude __pycache__ "$SRC"/ "$TT_HOME/src"/

step "Settings ($ENV_FILE)"
secret() { openssl rand -hex 24; }
keep() { [ -f "$ENV_FILE" ] && sed -n "s/^$1=//p" "$ENV_FILE" | tail -1; }
PG="$(keep POSTGRES_PASSWORD || true)"; PG_KEPT="$PG"; PG="${PG:-$(secret)}"
MR="$(keep TT_MEDIA_READ_TOKEN || true)"; MR="${MR:-$(secret)}"
MT="$(keep TT_METRICS_TOKEN || true)"; MT="${MT:-$(secret)}"
SITE="$(keep TT_SITE_ID || true)"
DETECTOR="$(keep TT_DETECTOR || true)"; DETECTOR="${DETECTOR:-test-marker}"
HAZARD="$(keep TT_HAZARD_DETECTOR || true)"
FPS="$(keep TT_LIVE_FPS || true)"; [ -n "$FPS" ] || { [ "$GPU" = 1 ] && FPS=5 || FPS=1; }
ACCEL=cpu; [ "$GPU" = 1 ] && ACCEL=cuda
envtext="# Written by install.sh. Keep private: it holds the station's passwords.
POSTGRES_PASSWORD=$PG
TT_MEDIA_READ_TOKEN=$MR
TT_METRICS_TOKEN=$MT
TT_STATION_IP=$IP
TT_STATION_HOST=$HOST
TT_NODE_ID=field:$(hostname)
TT_SITE_ID=$SITE
TT_GPU=$GPU
TT_ACCEL=$ACCEL
TT_DETECTOR=$DETECTOR
TT_HAZARD_DETECTOR=$HAZARD
TT_LIVE_FPS=$FPS
TT_NIGHT_RULE=true"
if [ "$DRY" = 1 ]; then
  note "would write $ENV_FILE with new random passwords (kept if it already exists), address $IP"
else
  umask 077; printf '%s\n' "$envtext" > "$ENV_FILE"; chmod 600 "$ENV_FILE"
  if [ -n "$PG_KEPT" ]; then note "Updated; existing passwords kept"; else note "Written with new random passwords"; fi
fi

# ------------------------------------------------------------------ 4. build and start
step "Building and starting the station (the first build takes several minutes)"
run install -m 755 "$TT_HOME/src/deploy/field-station/trekker-station" /usr/local/bin/trekker-station
run /usr/local/bin/trekker-station start
if [ "$DRY" = 0 ]; then
  for _ in $(seq 1 120); do
    curl -skf "https://127.0.0.1/health" -H "Host: localhost" >/dev/null && break
    sleep 2
  done
  curl -skf "https://127.0.0.1/health" -H "Host: localhost" >/dev/null || die "the station didn't answer; see: trekker-station logs"
  note "The station answers on https://$IP"
fi

# ------------------------------------------------------------------ 4b. person detection (D74)
step "Person detection"
if [ "$MODEL" = 0 ]; then
  note "Skipped (--no-model). Later: sudo trekker-station model install dfine-s"
elif [ "$DRY" = 1 ]; then
  note "would download D-FINE small (Apache-2.0, 42 MB, checked against its checksum) and switch to it"
elif /usr/local/bin/trekker-station model install dfine-s; then
  note "D-FINE small installed; about 1 analysed frame a second on a laptop processor"
else
  note "Couldn't download the model (no internet?). The station runs with the test detector until you run:"
  note "  sudo trekker-station model install dfine-s"
fi

# ------------------------------------------------------------------ 5. start at boot, daily backup, firewall
step "Start at boot and after a power cut; daily backup"
unit_dir="/etc/systemd/system"
service="[Unit]
Description=Trekker Tracker field station
After=docker.service network-online.target
Requires=docker.service
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/bin/trekker-station start
ExecStop=/usr/local/bin/trekker-station stop
TimeoutStartSec=600

[Install]
WantedBy=multi-user.target"
backup_service="[Unit]
Description=Trekker Tracker field station backup

[Service]
Type=oneshot
ExecStart=/usr/local/bin/trekker-station backup"
backup_timer="[Unit]
Description=Daily Trekker Tracker backup

[Timer]
OnCalendar=*-*-* 02:30:00
Persistent=true

[Install]
WantedBy=timers.target"
if [ "$DRY" = 1 ]; then
  note "would write trekker-station.service and a daily trekker-station-backup.timer, and enable them"
else
  printf '%s\n' "$service" > "$unit_dir/trekker-station.service"
  printf '%s\n' "$backup_service" > "$unit_dir/trekker-station-backup.service"
  printf '%s\n' "$backup_timer" > "$unit_dir/trekker-station-backup.timer"
  systemctl daemon-reload
  systemctl enable trekker-station.service trekker-station-backup.timer >/dev/null
  systemctl start trekker-station-backup.timer
fi
if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; then
  note "Firewall: opening the station's ports on the site network"
  for p in 80/tcp 443/tcp 1935/tcp 8554/tcp 8189/tcp 8890/udp 8189/udp; do run ufw allow "$p" >/dev/null; done
fi

# ------------------------------------------------------------------ 6. demo, and what to do next
if [ "$DEMO" = 1 ]; then
  step "Loading the demo site"
  run /usr/local/bin/trekker-station demo
fi

step "Done"
cat <<EOF
   Open on this laptop:      https://$IP   (or https://$HOST)
   Phones and tablets:       first open http://$IP/station-ca.crt and install the certificate
                             (Android: Settings > Security > Install a certificate > CA certificate;
                              iPhone: install the profile, then Settings > General > About >
                              Certificate Trust Settings > turn it on). Then use https://$IP
   Screens:                  /  dashboard   /checkpoint.html  guides   /tracker.html  group leaders
                             /pilot.html  pilot   /admin.html  platform admin
EOF
if [ "$DEMO" = 1 ]; then
  echo "   Demo logins (private):    $TT_HOME/demo-logins.json"
else
  echo "   First admin:              sudo trekker-station first-admin <username> \"<Your name>\""
fi
cat <<EOF
   Every day at 02:30 a backup goes to /var/lib/trekker-station/backups. Copy it off the machine regularly.
   In the BIOS, set "Restore on AC power loss" to "Power on" so the station restarts after a power cut.
   Status: trekker-station status    Logs: trekker-station logs    Help: trekker-station help
EOF
