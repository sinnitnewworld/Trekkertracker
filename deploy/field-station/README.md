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

## Not in this installer yet

- **Signed updates** (TRD T-OPS-2): `update` installs from a folder you trust; updates aren't signed or delivered through sync yet.
- **Client certificate for cloud sync** (T-SEC-3): the station uses its revocable token.
- **The detection model**: none is chosen yet (benchmark R0, O3). The station runs with the test detector until one is installed.
