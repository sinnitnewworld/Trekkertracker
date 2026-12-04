# Field station installer

Installs everything a trail's control room needs on one laptop or mini PC (TRD T-OPS-1): the screens, the server, the background process, the media server for drone video, the database, and HTTPS on the site Wi-Fi with the station's own certificate.

## A. Try it on your laptop (Mac, Windows or Linux)

For trying the software, not for a real site: the passwords in `try.env` are public.

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and start it.
2. Get this repository onto the laptop (download the ZIP of the branch from GitHub and unpack it, or `git clone`).
3. Open a terminal (Windows: PowerShell) in the `deploy/field-station` folder and run:
   ```
   docker compose --env-file try.env up -d --build
   ```
   The first time takes 5 to 10 minutes (it builds the screens and the server).
4. Load the demo site and get its logins:
   ```
   docker compose --env-file try.env exec app python -m tt_server.demo
   ```
   It prints the usernames, the authenticator secrets (add them to an authenticator app), the guide PIN and wristband codes.
5. Open **https://localhost:8443**. The browser warns that the certificate isn't trusted: that's the station's own certificate, so continue to the site. Then follow the acceptance checklist, [docs/qa/uat-checklist.md](../../docs/qa/uat-checklist.md).

Stop it with `docker compose --env-file try.env stop`; start again with `... up -d`. Remove everything, including the demo data, with `docker compose --env-file try.env down --volumes`.

Phones on the same Wi-Fi can open `https://<laptop-address>:8443` only after trusting the certificate (see C below), and only on Linux; Docker Desktop on Mac and Windows may block other devices, so test phones with a real install (B).

## B. Install a real station (Ubuntu 22.04 or 24.04 LTS)

1. Install Ubuntu LTS and choose **Encrypt the new Ubuntu installation** (TRD T-SEC-5). The installer refuses an unencrypted disk unless you add `--allow-unencrypted` on a test machine.
2. Give the station a fixed address in the site router (for example 192.168.1.10).
3. Copy this repository onto it and run:
   ```
   sudo deploy/field-station/install.sh
   ```
   Add `--demo` to load the demo site, `--ip 192.168.1.10` if it picks the wrong address, `--dry-run` to see what it would do.
4. Create the first platform admin, who then adds sites, people and roles on the admin screen:
   ```
   sudo trekker-station first-admin ravi "Ravi Kumar"
   ```
5. In the BIOS, set **Restore on AC power loss** to **Power on**.

What the installer sets up:

| | |
|---|---|
| Software | Copied to `/opt/trekker-station`, built into one image, run with Docker Compose |
| Passwords | `/etc/trekker-station/station.env`, made at random, readable by root only; kept when you run the installer again |
| HTTPS | The station's own certificate authority; phones install its certificate once (C) |
| Start-up | At boot, and by itself after a crash or power cut |
| Backups | Every day at 02:30 to `/var/lib/trekker-station/backups` (database and evidence; the newest 14). Copy them off the machine regularly |
| Video | Drone video in on RTMP 1935, RTSP 8554, SRT 8890/udp; live video to the dashboard on 8189/udp. The firewall (ufw) is opened for these if it is on |
| GPU | Used when an NVIDIA GPU and the NVIDIA container toolkit are present; otherwise the CPU |

Day to day:

| Command | What it does |
|---|---|
| `trekker-station status` | Each part's state and how many treks are running |
| `trekker-station logs [app\|worker\|media\|db\|proxy]` | Recent log lines |
| `sudo trekker-station backup` / `restore <file.dump>` | Backup now / put a backup back (not while a trek is running) |
| `sudo trekker-station update <folder>` | Install a newer version from a folder. Refused while a trek is running (T-OPS-2); makes a backup first and goes back to the previous version if the new one doesn't start |
| `trekker-station admin <command>` | The `tt-admin` tools, e.g. `admin map-pack --site-id <id>` |
| `trekker-station ca` | Where phones get the certificate |
| `sudo trekker-station uninstall [--purge]` | Remove it (with `--purge`, also all data) |

## C. Phones and tablets

1. Connect to the site Wi-Fi and open `http://<station-address>/station-ca.crt`.
2. Install it as a trusted certificate:
   - **Android:** Settings → Security → Encryption & credentials → Install a certificate → CA certificate.
   - **iPhone / iPad:** install the downloaded profile (Settings → Profile downloaded), then Settings → General → About → Certificate Trust Settings → turn on "Trekker Tracker field station".
3. Open `https://<station-address>`: guides use `/checkpoint.html`, group leaders `/tracker.html`, pilots `/pilot.html`.

## D. Try it on GitHub (Codespaces), no install

A codespace is a computer GitHub runs for you in the browser. This is for trying the screens with the demo site, not for a real site.

1. On the repository page on GitHub, press **Code** → **Codespaces** → **⋯** → **New with options**. Pick the branch with this README, keep the 4-core machine, and press **Create codespace**.
2. Wait. The first start builds everything: about 5 to 10 minutes. When it's done the terminal at the bottom shows **"Trekker Tracker is running"** with a link, the demo usernames, the password, a guide PIN and wristband codes.
3. Open the link (or the **Ports** tab → port 8000 "Trekker Tracker" → the globe icon). GitHub asks you to sign in to GitHub first: that's GitHub protecting the link, not the app.
4. Log in on the dashboard with a demo username and the password. For the 6-digit code, type in the terminal:
   `deploy/field-station/codespace.sh code operator` (or `site_lead`, `guide`, `pilot` …). The code changes every 30 seconds.
5. Phone screens: add `/checkpoint.html` (guides: device code, guide name and PIN from step 2) or `/tracker.html` (group leaders: a wristband code) to the link.

| In the terminal | What it does |
|---|---|
| `deploy/field-station/codespace.sh logins` | Show the link and the demo logins again |
| `deploy/field-station/codespace.sh code <who>` | The authenticator code for a demo login, right now |
| `deploy/field-station/codespace.sh logs` | What the station is doing |
| `deploy/field-station/codespace.sh reset` | Delete the demo data and start with a fresh demo site |

**On a phone:** sign in to GitHub in the phone's browser and open the same link. If you can't, in the Ports tab right-click port 8000 → **Port visibility** → **Public**. Then anyone with the link can open it, so set it back to **Private** when you're done. Use demo data only: no real trekker details in a codespace.

**What doesn't work there:** drone video (the drone ports can't be reached from outside GitHub) and the station's own certificate (GitHub's link is already HTTPS). Everything else is the same software as a real station.

**When you're done:** GitHub → your avatar → **Your codespaces** → **⋯** → **Stop** (it also stops by itself after about 30 minutes idle). Stopped codespaces keep the demo data; delete it to free your storage. Free GitHub accounts get a monthly allowance of codespace hours; a 4-core machine uses it twice as fast as a 2-core one.

## Not in this installer yet

- **Signed updates** (TRD T-OPS-2): `update` installs from a folder you trust; updates aren't signed or delivered through sync yet.
- **Client certificate for cloud sync** (T-SEC-3): the station uses its revocable token.
- **The detection model**: none is chosen yet (benchmark R0, O3). The station runs with the test detector until one is installed.
