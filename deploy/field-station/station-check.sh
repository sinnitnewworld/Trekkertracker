#!/bin/bash
# Trekker Tracker: update this Mac's field station, then run the network security check (VAPT part 2).
#
#   curl -fsSL https://raw.githubusercontent.com/sinnitnewworld/Trekkertracker/ccr-0764290e-nwsxvq/deploy/field-station/station-check.sh | bash
#
# It never prints passwords or the contents of station.env. Updating restarts the station's services and is
# refused while a trek is running. To only run the checks: ... | SKIP_UPDATE=1 bash
# The report is also saved in ~/TrekkerStation/security-check-<date>.txt. Written for macOS (bash 3.2).
set -u
# Everything runs inside main, so when piped into bash nothing reads the rest of this script as input.
main() {
  BRANCH=ccr-0764290e-nwsxvq
  REPO=sinnitnewworld/Trekkertracker
  TT_HOME="${TT_HOME:-$HOME/TrekkerStation}"
  CLI="$TT_HOME/bin/trekker-station"
  ENV_FILE="$TT_HOME/station.env"
  CA="$TT_HOME/station-ca.crt"

  [ -x "$CLI" ] || { echo "No station found in $TT_HOME (expected $CLI). Nothing done."; exit 1; }
  OUT="$TT_HOME/security-check-$(date +%Y%m%d-%H%M).txt"
  exec > >(tee "$OUT") 2>&1

  setting() { sed -n "s/^$1=//p" "$ENV_FILE" 2>/dev/null | tail -1; }
  in_time() { local s="$1"; shift; perl -e 'alarm shift; exec @ARGV' "$s" "$@"; }  # macOS has no `timeout`
  PASS=0; FAIL=0
  row() {  # row CHECK EXPECTED RESULT ok|bad
    if [ "$4" = ok ]; then PASS=$((PASS + 1)); m="PASS"; else FAIL=$((FAIL + 1)); m="FAIL"; fi
    printf '%-4s | %-38s | %-28s | %s\n' "$m" "$1" "$2" "$3"
  }

  IP="$(setting TT_STATION_IP)"; HTTPS_PORT="$(setting TT_HTTPS_PORT)"; HTTPS_PORT="${HTTPS_PORT:-443}"
  [ -n "$IP" ] || { echo "The station's address isn't in $ENV_FILE. Nothing done."; exit 1; }
  CT=(--connect-timeout 5 --max-time 20)
  NOW_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
  if [ -n "$NOW_IP" ] && [ "$NOW_IP" != "$IP" ]; then
    echo "WARNING: the station is set up for $IP but this Mac's address is now $NOW_IP."
    echo "Phones using $IP can't reach it. Checks below use $NOW_IP (ports) and localhost (web)."
    MOVED="$IP"; IP="$NOW_IP"; B="https://localhost:$HTTPS_PORT"
  else
    MOVED=""; B="https://$IP:$HTTPS_PORT"
  fi
  if [ -f "$CA" ]; then TLS=(--cacert "$CA"); else TLS=(-k); echo "Note: $CA not found; TLS not verified."; fi

  echo "== Trekker Tracker station check, $(date '+%Y-%m-%d %H:%M'), station $IP"

  # ---------- Part 1: update ----------
  if [ "${SKIP_UPDATE:-}" = 1 ]; then
    echo "== Update skipped (SKIP_UPDATE=1)"
  else
    echo "== Part 1: update"
    sha="$(curl -fsSL "https://api.github.com/repos/$REPO/commits/$BRANCH" 2>/dev/null | sed -n 's/^  "sha": "\([0-9a-f]\{7\}\).*/\1/p' | head -1)"
    echo "Latest version on GitHub: ${sha:-unknown}"
    tmp="$(mktemp -d)"
    if curl -fsSL "https://codeload.github.com/$REPO/tar.gz/refs/heads/$BRANCH" | tar -xz -C "$tmp"; then
      src="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -1)"
      echo "Downloaded. Updating (backup first; this takes several minutes)..."
      if "$CLI" update "$src" </dev/null; then
        echo "UPDATE: done (${sha:-unknown})"
        [ -n "$sha" ] && echo "$sha" > "$TT_HOME/VERSION-COMMIT"
      else
        echo "UPDATE: NOT done (see the message above; a running trek blocks updates)"
      fi
    else
      echo "UPDATE: download failed; the station was not changed"
    fi
    rm -rf "$tmp"
    echo "Waiting for the station to answer..."
    for _ in $(seq 1 24); do curl "${CT[@]}" -sf "${TLS[@]}" "$B/health" >/dev/null 2>&1 && break; sleep 5; done
  fi
  echo "== Status"
  "$CLI" status </dev/null 2>&1 | sed 's/^/  /'

  # ---------- Part 2: security check ----------
  echo
  echo "== Part 2: security check"
  printf '%-4s | %-38s | %-28s | %s\n' "" "Check" "Expected" "Result"
  if [ -n "$MOVED" ]; then row "station address" "$MOVED (as set up)" "Mac is now $IP" bad; fi

  # Ports
  for p in 80 443 1935 8554 8189; do
    if nc -z -G 3 "$IP" "$p" >/dev/null 2>&1; then row "port $p" "open (needed)" "open" ok; else row "port $p" "open (needed)" "closed" bad; fi
  done
  for p in 8000 5432 8889 9997 9998; do
    if nc -z -G 3 "$IP" "$p" >/dev/null 2>&1; then row "port $p" "closed (internal only)" "OPEN" bad; else row "port $p" "closed (internal only)" "closed" ok; fi
  done

  # TLS and redirect
  h="$(curl "${CT[@]}" -s -o /dev/null -w '%{http_code}' "${TLS[@]}" "$B/health")"
  v="$(curl "${CT[@]}" -sv -o /dev/null "${TLS[@]}" "$B/health" 2>&1 | sed -n 's/.*SSL connection using \([^ ]*\).*/\1/p' | head -1)"
  [ "$h" = 200 ] && row "HTTPS /health, certificate trusted" "200" "$h ${v}" ok || row "HTTPS /health, certificate trusted" "200" "$h ${v}" bad
  case "$v" in TLSv1.3|TLSv1.2) row "TLS version" "1.2 or 1.3" "$v" ok ;; *) row "TLS version" "1.2 or 1.3" "${v:-unknown}" bad ;; esac
  r="$(curl "${CT[@]}" -s -o /dev/null -w '%{http_code} %{redirect_url}' "http://$IP/anything")"
  case "$r" in 308\ https://*) row "plain HTTP redirects to HTTPS" "308 to https" "$r" ok ;; *) row "plain HTTP redirects to HTTPS" "308 to https" "$r" bad ;; esac
  c="$(curl "${CT[@]}" -s -o /dev/null -w '%{http_code}' "http://$IP/station-ca.crt")"
  [ "$c" = 200 ] && row "certificate download for phones" "200" "$c" ok || row "certificate download for phones" "200" "$c" bad

  # The checks below only mean something if the station answers.
  if [ "$h" = 200 ]; then
    # Internal routes must not be reachable through HTTPS
    for path in /metrics /Metrics //metrics /metrics/ /METRICS /%6detrics; do
      body="$(curl "${CT[@]}" -s -L --max-redirs 3 --path-as-is "${TLS[@]}" "$B$path")"
      if printf '%s' "$body" | grep -q '^# TYPE'; then row "GET $path" "no metrics" "METRICS SHOWN" bad; else row "GET $path" "no metrics" "blocked" ok; fi
    done
    for path in /media/auth //media/auth /media/auth/ /MEDIA/auth /media%2fauth /media/%61uth; do
      c="$(curl "${CT[@]}" -s -o /dev/null -w '%{http_code}' --path-as-is "${TLS[@]}" -X POST -H 'Content-Type: application/json' \
           -d '{"action":"read","path":"live/x","user":"station","password":"x","ip":"127.0.0.1"}' "$B$path")"
      case "$c" in 200|400|401) row "POST $path" "blocked (not 200/400/401)" "$c REACHED APP" bad ;; *) row "POST $path" "blocked (not 200/400/401)" "$c" ok ;; esac
    done

    # API explorer off
    for path in /docs /redoc /openapi.json; do
      body="$(curl "${CT[@]}" -s "${TLS[@]}" "$B$path")"
      if printf '%s' "$body" | grep -qiE 'swagger-ui|redoc|"openapi"'; then row "GET $path" "gone" "STILL THERE" bad; else row "GET $path" "gone" "gone" ok; fi
    done

    # Security headers
    hdr="$(curl "${CT[@]}" -sI "${TLS[@]}" "$B/")"
    for name in x-frame-options x-content-type-options content-security-policy referrer-policy; do
      val="$(printf '%s' "$hdr" | tr -d '\r' | grep -i "^$name:" | head -1 | cut -c1-60)"
      [ -n "$val" ] && row "header $name" "present" "$(printf '%s' "$val" | cut -d: -f2- | cut -c1-28)" ok || row "header $name" "present" "missing" bad
    done

    # Media server without credentials
    app="$(docker ps --format '{{.Names}}' | grep -m1 -- '-app-')"
    mx() { if command -v "$1" >/dev/null 2>&1; then in_time 25 "$@" </dev/null; elif [ -n "$app" ]; then in_time 25 docker exec -i "$app" "$@" </dev/null; else return 99; fi; }
    mx ffprobe -v error -rtsp_transport tcp "rtsp://$IP:8554/live/test" >/dev/null 2>&1; rc=$?
    case "$rc" in 0) row "watch video with no password (RTSP)" "refused" "ALLOWED" bad ;; 99) row "watch video with no password (RTSP)" "refused" "not checked (no ffprobe)" bad ;; *) row "watch video with no password (RTSP)" "refused" "refused" ok ;; esac
    mx ffmpeg -v error -re -f lavfi -i testsrc=size=320x240:rate=5 -t 3 -f flv "rtmp://$IP:1935/live/test" >/dev/null 2>&1; rc=$?
    case "$rc" in 0) row "send video with no key (RTMP)" "refused" "ALLOWED" bad ;; 99) row "send video with no key (RTMP)" "refused" "not checked (no ffmpeg)" bad ;; *) row "send video with no key (RTMP)" "refused" "refused" ok ;; esac
    if mx ffmpeg -hide_banner -protocols 2>/dev/null | grep -qw srt; then rc=1; else rc=98; fi
    [ "$rc" = 98 ] || { mx ffmpeg -v error -re -f lavfi -i testsrc=size=320x240:rate=5 -t 3 -f mpegts "srt://$IP:8890?streamid=publish:live/test&connect_timeout=5000000" >/dev/null 2>&1; rc=$?; }
    case "$rc" in 0) row "send video with no key (SRT, UDP 8890)" "refused" "ALLOWED" bad ;; 98|99) row "send video with no key (SRT, UDP 8890)" "refused" "not checked (no SRT in ffmpeg)" bad ;; *) row "send video with no key (SRT, UDP 8890)" "refused" "refused" ok ;; esac
  else
    row "routes, headers, video checks" "station answering" "NOT CHECKED: no answer over HTTPS" bad
  fi

  # Passwords: not the public sample ones, file private. Values are never printed.
  TRY="$TT_HOME/src/deploy/field-station/try.env"
  for k in POSTGRES_PASSWORD TT_MEDIA_READ_TOKEN; do
    a="$(setting "$k")"; b="$(sed -n "s/^$k=//p" "$TRY" 2>/dev/null | tail -1)"
    if [ -z "$a" ]; then row "$k" "set, not the sample" "missing" bad
    elif [ -n "$b" ] && [ "$a" = "$b" ]; then row "$k" "set, not the sample" "SAME AS PUBLIC SAMPLE" bad
    elif [ "${#a}" -lt 20 ]; then row "$k" "set, not the sample" "short (${#a} chars)" bad
    else row "$k" "set, not the sample" "different, ${#a} chars" ok; fi
    unset a b
  done
  perm="$(stat -f %Lp "$ENV_FILE" 2>/dev/null)"
  [ "$perm" = 600 ] && row "station.env readable only by owner" "600" "$perm" ok || row "station.env readable only by owner" "600" "${perm:-?}" bad

  echo
  echo "== Published container ports"
  docker ps --format '  {{.Names}}  {{.Ports}}'
  echo
  echo "== Result: $PASS passed, $FAIL failed. Report saved to $OUT"
  echo "Copy everything from '== Trekker Tracker station check' down to here and paste it to Claude."
}
main "$@"
