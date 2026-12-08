#!/bin/bash
# Installs a Trekker Tracker field station on a Mac (Intel or Apple silicon) with Docker Desktop (TRD T-OPS-1, D74).
# Run it as yourself, not with sudo, from a Terminal window:
#
#   deploy/field-station/install-mac.sh [--demo] [--ip 192.168.1.10] [--allow-unencrypted] [--no-model] [--dry-run]
#
#   --demo               load the demo site after installing (for trying it out)
#   --ip ADDR            the Mac's address on the site Wi-Fi (default: found automatically)
#   --allow-unencrypted  install without FileVault (test machines only)
#   --no-model           skip downloading the person-detection model (it needs internet once)
#   --dry-run            print what would be done, change nothing
#
# What it does: checks the Mac (FileVault, free space, Docker Desktop), copies the software to ~/TrekkerStation,
# writes ~/TrekkerStation/station.env with new random passwords, builds and starts the station, downloads the
# person-detection model, and adds four sign-in items: start the station, a daily backup at 02:30, and keep the
# Mac awake while it is on mains power, plus a check that renews the HTTPS certificate if it ran out during sleep.
# Running it again keeps the passwords and the data.
# Written for the bash that comes with macOS (3.2).
set -eu

DEMO=0; IP=""; ALLOW_UNENCRYPTED=0; DRY=0; MODEL=1
while [ $# -gt 0 ]; do
  case "$1" in
    --demo) DEMO=1 ;;
    --ip) IP="${2:?--ip needs an address}"; shift ;;
    --allow-unencrypted) ALLOW_UNENCRYPTED=1 ;;
    --no-model) MODEL=0 ;;
    --dry-run) DRY=1 ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "Unknown option $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done

TT_HOME="${TT_HOME:-$HOME/TrekkerStation}"
ENV_FILE="$TT_HOME/station.env"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
AGENTS="$HOME/Library/LaunchAgents"
CLI="$TT_HOME/bin/trekker-station"

step() { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
die() { printf '\nStopped: %s\n' "$*" >&2; exit 1; }
run() { if [ "$DRY" = 1 ]; then printf '   would run: %s\n' "$*"; else "$@"; fi; }

# ------------------------------------------------------------------ 1. the Mac
step "Checking this Mac"
[ "$(uname -s)" = Darwin ] || die "this installer is for macOS; on Linux use install.sh, on Windows install-windows.ps1"
[ "$(id -u)" -ne 0 ] || die "run it as yourself, without sudo (Docker Desktop belongs to the signed-in user)"
note "macOS $(sw_vers -productVersion 2>/dev/null || echo '?') on $(uname -m) ($(sysctl -n hw.ncpu 2>/dev/null || echo '?') processor threads)"
[ "$(uname -m)" = arm64 ] && note "Apple silicon: the database image runs through Docker's x86 emulation (a little slower, works)"

if fdesetup status 2>/dev/null | grep -q "FileVault is On"; then
  note "Disk encryption (FileVault): on"
elif [ "$ALLOW_UNENCRYPTED" = 1 ]; then
  note "Disk encryption: OFF. Allowed for a test machine only; a real station must use FileVault (TRD T-SEC-5)."
else
  die "FileVault is off. Turn it on (System Settings > Privacy & Security > FileVault) and run this again (TRD T-SEC-5), or add --allow-unencrypted on a test machine"
fi

avail_gb=$(( $(df -k "$HOME" | awk 'NR==2 {print $4}') / 1024 / 1024 ))
if [ "$avail_gb" -lt 30 ]; then
  msg="only ${avail_gb} GB free; the station needs at least 30 GB (Docker, video and evidence)"
  if [ "$DRY" = 1 ]; then note "Would stop here: $msg"; else die "$msg"; fi
fi
note "Free disk: ${avail_gb} GB"

if [ -z "$IP" ]; then
  iface="$(route -n get default 2>/dev/null | awk '/interface:/ {print $2}')"
  [ -n "$iface" ] && IP="$(ipconfig getifaddr "$iface" 2>/dev/null || true)"
  [ -n "$IP" ] || IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
fi
echo "$IP" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' || die "couldn't find this Mac's address on the site Wi-Fi; join it, or give it with --ip"
note "Address on the site network: $IP (give the Mac a fixed address in the router so phones keep finding it)"
HOST="$(scutil --get LocalHostName 2>/dev/null || hostname -s).local"

# ------------------------------------------------------------------ 2. Docker Desktop
step "Docker Desktop"
if command -v docker >/dev/null && docker info >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  note "Running: $(docker --version)"
  cpus="$(docker info --format '{{.NCPU}}' 2>/dev/null || echo 0)"
  mem_gb=$(( $(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0) / 1024 / 1024 / 1024 ))
  note "Docker may use ${cpus} processor threads and ${mem_gb} GB of memory"
  if [ "${cpus:-0}" -lt 4 ] || [ "$mem_gb" -lt 6 ]; then
    note "Give Docker more: Docker Desktop > Settings > Resources, at least 4 CPUs and 8 GB (more CPUs = faster detection)"
  fi
elif [ "$DRY" = 1 ]; then
  note "Docker Desktop isn't running (fine for a dry run)"
else
  die "install Docker Desktop for Mac (docker.com/products/docker-desktop), start it, wait until it says it is running, then run this again"
fi
note "At sign-in the station opens Docker Desktop itself, then starts (you may also turn on Docker Desktop > Settings > General > \"Start Docker Desktop when you sign in\")"

# ------------------------------------------------------------------ 3. the software and its settings
step "Copying the software to $TT_HOME"
run mkdir -p "$TT_HOME/src" "$TT_HOME/bin" "$TT_HOME/backups" "$AGENTS"
run rsync -a --delete --exclude .git --exclude node_modules --exclude dist --exclude .venv --exclude var \
  --exclude __pycache__ "$SRC"/ "$TT_HOME/src"/
run install -m 755 "$SRC/deploy/field-station/trekker-station" "$CLI"

step "Settings ($ENV_FILE)"
secret() { openssl rand -hex 24; }
keep() { [ -f "$ENV_FILE" ] && sed -n "s/^$1=//p" "$ENV_FILE" | tail -1; }
PG="$(keep POSTGRES_PASSWORD || true)"; PG_KEPT="$PG"; PG="${PG:-$(secret)}"
MR="$(keep TT_MEDIA_READ_TOKEN || true)"; MR="${MR:-$(secret)}"
MT="$(keep TT_METRICS_TOKEN || true)"; MT="${MT:-$(secret)}"
SITE="$(keep TT_SITE_ID || true)"
DETECTOR="$(keep TT_DETECTOR || true)"; DETECTOR="${DETECTOR:-test-marker}"
HAZARD="$(keep TT_HAZARD_DETECTOR || true)"
FPS="$(keep TT_LIVE_FPS || true)"; FPS="${FPS:-1}"
envtext="# Written by install-mac.sh. Keep private: it holds the station's passwords.
POSTGRES_PASSWORD=$PG
TT_MEDIA_READ_TOKEN=$MR
TT_METRICS_TOKEN=$MT
TT_STATION_IP=$IP
TT_STATION_HOST=$HOST
TT_NODE_ID=field:$(hostname -s)
TT_SITE_ID=$SITE
TT_GPU=0
TT_ACCEL=cpu
TT_DETECTOR=$DETECTOR
TT_HAZARD_DETECTOR=$HAZARD
TT_LIVE_FPS=$FPS
TT_NIGHT_RULE=true"
if [ "$DRY" = 1 ]; then
  note "would write $ENV_FILE with new random passwords (kept if it already exists), address $IP"
else
  (umask 077; printf '%s\n' "$envtext" > "$ENV_FILE"); chmod 600 "$ENV_FILE"
  if [ -n "$PG_KEPT" ]; then note "Updated; existing passwords kept"; else note "Written with new random passwords"; fi
fi

# ------------------------------------------------------------------ 4. build and start
step "Building and starting the station (the first build takes 10 to 20 minutes)"
run "$CLI" start
if [ "$DRY" = 0 ]; then
  i=0
  until curl -skf "https://127.0.0.1/health" -H "Host: localhost" >/dev/null; do
    i=$((i + 1)); [ "$i" -le 120 ] || die "the station didn't answer; see: $CLI logs"
    sleep 2
  done
  # Docker Desktop publishes ports below 1024 (80, 443) only on this Mac's loopback until its privileged helper is
  # on: https://localhost works, but https://$IP, and so every phone, gets "connection reset" (found on the first
  # real Mac install, UAT I1c).
  if curl -skf -o /dev/null --max-time 5 "https://$IP/health"; then
    note "The station answers on https://$IP"
  else
    note "WARNING: the station answers on this Mac but NOT on https://$IP, so phones can't reach it."
    note "  Fix: Docker Desktop > Settings > Advanced > turn on 'Allow privileged port mapping' (asks for your"
    note "  password) > Apply & restart. The station starts again by itself; check with: $CLI status"
  fi
  # Make this Mac's browsers (Safari, Chrome) trust the station's own certificate authority. macOS asks to approve.
  ca_tmp="$(mktemp)"
  if docker cp trekker-station-proxy-1:/data/caddy/pki/authorities/local/root.crt "$ca_tmp" >/dev/null 2>&1 &&
     security add-trusted-cert -r trustRoot -k "$HOME/Library/Keychains/login.keychain-db" "$ca_tmp"; then
    cp "$ca_tmp" "$TT_HOME/station-ca.crt"
    note "This Mac's browsers now trust the station's certificate (Firefox: import $TT_HOME/station-ca.crt)"
  else
    note "The station's certificate isn't trusted on this Mac yet: browsers will warn until you open"
    note "  http://$IP/station-ca.crt and trust it in Keychain Access"
  fi
  rm -f "$ca_tmp"
else
  note "would check the station answers on https://$IP and make this Mac's browsers trust its certificate"
fi

step "Person detection"
if [ "$MODEL" = 0 ]; then
  note "Skipped (--no-model). Later: $CLI model install dfine-s"
elif [ "$DRY" = 1 ]; then
  note "would download D-FINE small (Apache-2.0, 42 MB, checked against its checksum) and switch to it"
elif "$CLI" model install dfine-s; then
  note "D-FINE small installed; about 1 analysed frame a second on a laptop processor"
else
  note "Couldn't download the model (no internet?). Until you run '$CLI model install dfine-s' the test detector runs."
fi

# ------------------------------------------------------------------ 5. sign-in items: start, backup, stay awake
step "Start when you sign in; daily backup; stay awake on mains power"
agent() {  # agent NAME "<ProgramArguments strings>" "<extra keys>"
  printf '%s\n' '<?xml version="1.0" encoding="UTF-8"?>' \
    '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">' \
    '<plist version="1.0"><dict>' \
    "<key>Label</key><string>org.trekkertracker.station.$1</string>" \
    "<key>ProgramArguments</key><array>$2</array>" "$3" \
    "<key>EnvironmentVariables</key><dict><key>PATH</key><string>$(xml "$AGENT_PATH")</string></dict>" \
    "<key>StandardOutPath</key><string>$(xml "$TT_HOME/$1.log")</string>" \
    "<key>StandardErrorPath</key><string>$(xml "$TT_HOME/$1.log")</string>" \
    '</dict></plist>'
}
xml() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }
s() { for x in "$@"; do printf '<string>%s</string>' "$(xml "$x")"; done; }
# Sign-in items get a bare PATH (/usr/bin:/bin...), and Docker Desktop puts `docker` in ~/.docker/bin or
# /usr/local/bin, so give them the folder where docker is now, plus the usual ones (found on the first real Mac
# install: the start item failed with "docker: command not found", and so would the backup).
docker_dir="$(dirname "$(command -v docker 2>/dev/null || echo /usr/local/bin/docker)")"
AGENT_PATH="$docker_dir:$HOME/.docker/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
# At sign-in: open Docker Desktop (whether or not its own "start when you sign in" is on), wait for it, then start
# the station. Containers also restart by themselves once Docker is up.
start_cmd="open -g -a Docker >/dev/null 2>&1 || true; for i in \$(seq 1 120); do docker info >/dev/null 2>&1 && break; sleep 5; done; '$CLI' start"
start_plist="$(agent start "$(s /bin/bash -c "$start_cmd")" '<key>RunAtLoad</key><true/>')"
backup_plist="$(agent backup "$(s "$CLI" backup)" \
  '<key>StartCalendarInterval</key><dict><key>Hour</key><integer>2</integer><key>Minute</key><integer>30</integer></dict>')"
# -s: no system sleep while on mains power; -i: no idle sleep. The screen may still turn off. Keep the lid open.
awake_plist="$(agent awake "$(s /usr/bin/caffeinate -i -s)" '<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>')"
# Every 10 minutes (launchd also runs it on waking if a run was missed): renew the HTTPS certificate if it ran out
# while the Mac slept (seen on the first Mac: browsers refused the station until the proxy restarted).
certcheck_plist="$(agent certcheck "$(s "$CLI" cert-check)" '<key>StartInterval</key><integer>600</integer>')"
for a in start backup awake certcheck; do
  f="$AGENTS/org.trekkertracker.station.$a.plist"
  if [ "$DRY" = 1 ]; then
    note "would add $f"
  else
    case "$a" in start) printf '%s\n' "$start_plist" > "$f" ;; backup) printf '%s\n' "$backup_plist" > "$f" ;;
      awake) printf '%s\n' "$awake_plist" > "$f" ;; certcheck) printf '%s\n' "$certcheck_plist" > "$f" ;; esac
    plutil -lint "$f" >/dev/null || die "couldn't write $f"
    launchctl unload "$f" 2>/dev/null || true
    launchctl load "$f"
  fi
done

# ------------------------------------------------------------------ 6. demo, and what to do next
if [ "$DEMO" = 1 ]; then
  step "Loading the demo site"
  run "$CLI" demo
fi

step "Done"
cat <<EOF
   Open on this Mac:         https://$IP   (or https://$HOST)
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
  echo "   First admin:              $CLI first-admin <username> \"<Your name>\""
fi
cat <<EOF
   If macOS asks whether Docker may accept incoming connections, choose Allow (phones and drones connect to it).
   Every day at 02:30 a backup goes to $TT_HOME/backups (if the Mac was asleep, as soon as it wakes).
   Copy backups off the Mac regularly. Keep it plugged in, lid open, in the shade.
   Day to day: $CLI status | logs | backup | model list   (add $TT_HOME/bin to your PATH to type just trekker-station)
EOF
