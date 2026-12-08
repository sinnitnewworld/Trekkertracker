#!/usr/bin/env bash
# Runs the field station in a GitHub Codespace, for trying it out (README part D). Not for a real site.
#
#   deploy/field-station/codespace.sh start          start it (the first time builds it: 5 to 10 minutes) and load the demo site
#   deploy/field-station/codespace.sh logins         the link, demo usernames, password, PIN, device code and wristband codes
#   deploy/field-station/codespace.sh code operator  the 6-digit authenticator code for a demo login, right now
#                                                    (operator, site_lead, guide, pilot, platform_admin, company_manager,
#                                                     authority_viewer, support_engineer)
#   deploy/field-station/codespace.sh logs           what the station is doing
#   deploy/field-station/codespace.sh reset          delete the demo data and start again with a fresh demo site
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
LOGINS="$here/demo-logins.json"

dc() { docker compose --project-directory "$here" --env-file "$here/try.env" -f "$here/compose.yaml" -f "$here/compose.codespace.yaml" "$@"; }
link() {
  if [ -n "${CODESPACE_NAME:-}" ]; then echo "https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  else echo "http://localhost:8000"; fi
}
in_app() { dc exec -T app python -c "$1" "${@:2}" < "$LOGINS"; }

logins() {
  [ -s "$LOGINS" ] || { echo "No demo logins yet: run  deploy/field-station/codespace.sh start"; exit 1; }
  echo
  echo "Trekker Tracker is running:  $(link)"
  echo "(or open the Ports tab below and click the globe next to \"Trekker Tracker\")"
  echo
  in_app '
import json, sys
d = json.load(sys.stdin)
print("Password for every demo login:  " + d["password"])
print("Log in with a username below, the password, and the code from:  deploy/field-station/codespace.sh code <who>")
for who, u in d["users"].items():
    name = u["username"]
    print(f"  {who:18} {name}")
print()
print("Guides (/checkpoint.html):  device code " + d["device_token"] + ",  guide name " + d["users"]["guide"]["username"] + ",  PIN " + d["pin"])
print("Group leaders (/tracker.html), wristband codes:  " + ", ".join(d["wristbands"][:3]))
'
  echo
  echo "Then follow the checklist: docs/qa/uat-checklist.md"
}

case "${1:-start}" in
  start)
    echo "Starting the field station (the first time builds it: 5 to 10 minutes)..."
    dc up -d --build
    for _ in $(seq 1 150); do curl -sf http://127.0.0.1:8000/health >/dev/null && break; sleep 2; done
    curl -sf http://127.0.0.1:8000/health >/dev/null || { echo "The station didn't start. What it said:"; dc logs --tail 60 app migrate; exit 1; }
    sites="$(dc exec -T db psql -U tt -d tt -tAc 'select count(*) from platform.site' | tr -d '[:space:]')"
    if [ "$sites" = "0" ]; then
      echo "Loading the demo site..."
      dc exec -T app python -m tt_server.demo --out /tmp/demo.json >/dev/null
      dc exec -T app cat /tmp/demo.json > "$LOGINS"
      dc exec -T app rm -f /tmp/demo.json
    elif [ ! -s "$LOGINS" ]; then
      echo "The demo site is loaded but its logins file is gone: run  deploy/field-station/codespace.sh reset"; exit 1
    fi
    logins
    ;;
  logins) logins ;;
  code)
    who="${2:-operator}"; who="${who//-/_}"
    in_app 'import json, sys, pyotp; print(pyotp.TOTP(json.load(sys.stdin)["users"][sys.argv[1]]["totp_secret"]).now())' "$who" \
      || echo "Unknown login \"$who\". Try: operator, site_lead, guide, pilot, platform_admin, company_manager, authority_viewer, support_engineer"
    ;;
  logs) dc logs --tail 100 -f app worker second-look ;;
  reset)
    dc down --volumes
    rm -f "$LOGINS"
    exec "$0" start
    ;;
  *) sed -n '2,13p' "$0"; exit 2 ;;
esac
