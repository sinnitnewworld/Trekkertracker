# Field station installer

Installs everything a trail's control room needs on one ordinary laptop or desktop, on Linux, macOS or Windows (TRD T-OPS-1, D74): the screens, the server, the background process, the media server for drone video, the database, and HTTPS on the site Wi-Fi with the station's own certificate.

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
   It prints the usernames, the authenticator secrets (add them to an authenticator app: you log in with username and password, and risky actions such as publishing settings or exporting evidence ask for the 6-digit code), the guide PIN and wristband codes.
5. Open **https://localhost:8443**. The browser warns that the certificate isn't trusted: that's the station's own certificate, so continue to the site. Then follow the acceptance checklist, [docs/qa/uat-checklist.md](../../docs/qa/uat-checklist.md).

Stop it with `docker compose --env-file try.env stop`; start again with `... up -d`. Remove everything, including the demo data, with `docker compose --env-file try.env down --volumes`.

Phones on the same Wi-Fi can open `https://<laptop-address>:8443` only after trusting the certificate (see C below). This try-out setup is for one machine; for phones, use a real install (B), which opens the station's ports on Mac and Windows too.

## B. Install a real station

Any standard laptop or desktop works (D74). A 4-core processor, 8 GB of memory and 30 GB free disk is enough; 16 GB of memory is better. An NVIDIA graphics card makes person detection about 5 times faster but isn't needed. Pick the steps for the machine's system; afterwards everything works the same.

Before any of them: give the station a fixed address in the site router (for example 192.168.1.10; on a Mac you can instead use System Settings → Wi-Fi → Details → TCP/IP → **Using DHCP with manual address**). If the address changes anyway, phones can't reach the station; `trekker-station status` warns, and `trekker-station address` switches the station to its new address, and set the machine to power on after a power cut where it allows it (BIOS: **Restore on AC power loss** → **Power on**; Mac: System Settings → Energy → **Start up automatically after a power failure**).

### B1. Linux (Ubuntu 22.04 / 24.04, Debian 12; other Linux with Docker and systemd)

1. Install Linux with disk encryption (Ubuntu: **Encrypt the new Ubuntu installation**; TRD T-SEC-5). The installer refuses an unencrypted disk unless you add `--allow-unencrypted` on a test machine.
2. Copy this repository onto it and run:
   ```
   sudo deploy/field-station/install.sh
   ```
   Add `--demo` to load the demo site, `--ip 192.168.1.10` if it picks the wrong address, `--no-model` to skip the person-detection download, `--dry-run` to see what it would do.
3. Create the first platform admin, who then adds sites, people and roles on the admin screen:
   ```
   sudo trekker-station first-admin ravi "Ravi Kumar"
   ```

### B2. Mac (Intel or Apple silicon, macOS 13 or later)

1. Turn on **FileVault** (System Settings → Privacy & Security → FileVault). The installer refuses a Mac without it unless you add `--allow-unencrypted` on a test machine.
2. Install [Docker Desktop for Mac](https://www.docker.com/products/docker-desktop/) and start it. In its Settings:
   - **Resources:** give it at least 4 CPUs and 6 GB of memory; 8 CPUs and 8 GB if the Mac has 12 or more processor threads and 16 GB (detection runs faster).
   - **Advanced:** turn on **Allow privileged port mapping** (asks for your password). Without it the station only answers on the Mac itself and phones get "connection reset".
   - **General:** optional; the station's sign-in item opens Docker Desktop by itself.
3. Copy this repository onto the Mac, open **Terminal** in it and run (as yourself, not with sudo):
   ```
   deploy/field-station/install-mac.sh
   ```
   Same options as Linux: `--demo`, `--ip`, `--no-model`, `--dry-run`. Everything goes in `~/TrekkerStation`; the command is `~/TrekkerStation/bin/trekker-station`.
4. Create the first admin: `~/TrekkerStation/bin/trekker-station first-admin ravi "Ravi Kumar"`
5. macOS asks once whether Docker may accept incoming connections: choose **Allow**, or phones can't reach the station.
6. The installer adds the station's certificate to the Mac's keychain (macOS asks you to approve), so Safari and Chrome open `https://localhost` without a warning. It also checks the station answers on the Mac's network address and says what to change if it doesn't.

The station starts when you sign in, so set the Mac to sign in by itself after a restart only if it is kept somewhere safe; otherwise sign in after a power cut. It keeps the Mac awake while the station runs; keep it on the charger.

### B3. Windows (10 or 11)

1. Turn on **BitLocker** or **Device encryption** (Settings → Privacy & security). The installer refuses an unencrypted drive unless you add `-AllowUnencrypted` on a test machine.
2. Install [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/) with the WSL 2 option, start it, and turn on **Start Docker Desktop when you sign in**.
3. Copy this repository onto the computer, open **PowerShell as Administrator** in it and run:
   ```
   powershell -ExecutionPolicy Bypass -File deploy\field-station\install-windows.ps1
   ```
   Options: `-Demo`, `-Ip 192.168.1.10`, `-NoModel`, `-DryRun`. Everything goes in `C:\TrekkerStation`; the command is `C:\TrekkerStation\bin\trekker-station.ps1`. It opens the station's ports in Windows Firewall for private networks, so mark the site Wi-Fi as **Private** in Windows.
4. Create the first admin: `C:\TrekkerStation\bin\trekker-station.ps1 first-admin ravi "Ravi Kumar"`

What the installer sets up:

| | |
|---|---|
| Software | Copied to `/opt/trekker-station` (Mac: `~/TrekkerStation`, Windows: `C:\TrekkerStation`), built into one image, run with Docker Compose |
| Passwords | `station.env` (Linux: `/etc/trekker-station`), made at random, readable only by the administrator; kept when you run the installer again |
| HTTPS | The station's own certificate authority; phones install its certificate once (C) |
| Start-up | Linux: at boot. Mac and Windows: when you sign in, once Docker Desktop is up. Each part restarts by itself after a crash |
| Backups | Every day at 02:30 to the `backups` folder (Linux: `/var/lib/trekker-station/backups`) (database and evidence; the newest 14). If Docker is still starting it waits up to 10 minutes; a run that fails leaves no file and says "backup NOT made", and never pushes out good backups. The dashboard's status list shows when the last good backup was made and warns after 36 hours. Copy them off the machine regularly |
| Video | Drone video in on RTMP 1935, RTSP 8554, SRT 8890/udp; live video to the dashboard on 8189/udp, or 8189/tcp where UDP is blocked. The firewall (ufw on Linux, Windows Firewall) is opened for these |
| Person detection | D-FINE small, downloaded once and checked (below). 1 frame a second on the processor; 5 with an NVIDIA GPU (Linux with the NVIDIA container toolkit, or Windows) |

Day to day (on Linux with `sudo` where shown; on a Mac `~/TrekkerStation/bin/trekker-station`; on Windows `C:\TrekkerStation\bin\trekker-station.ps1` in an Administrator PowerShell):

| Command | What it does |
|---|---|
| `trekker-station status` | Each part's state and how many treks are running |
| `trekker-station logs [app\|worker\|media\|db\|proxy]` | Recent log lines |
| `sudo trekker-station backup` / `restore <file.dump>` | Backup now / put a backup back (not while a trek is running) |
| `sudo trekker-station update <folder>` | Install a newer version from a folder. Refused while a trek is running on a real site (T-OPS-2; the demo site's sample treks don't count); makes a backup first and goes back to the previous version if the new one doesn't start |
| `trekker-station admin <command>` | The `tt-admin` tools, e.g. `admin map-pack --site-id <id>` |
| `trekker-station model list` / `model install <id>` | Detection models, and which are in use. `model install gdino-tiny` adds the fall check (D78) |
| `trekker-station ca` | Where phones get the certificate |
| `trekker-station cert-check` | Renews the HTTPS certificate if it ran out (a Mac runs it every 10 minutes and on waking, because a Mac that slept through the 12-hour renewal was found with an expired one) |
| `sudo trekker-station add-phone "Gate phone 1"` | Set up a checkpoint phone: shows a QR code to scan with the phone's camera (D75). The site lead can do the same on the dashboard (Setup → Checkpoint phones) |
| `sudo trekker-station reset-data --keep-logins` | Delete everything that happened (treks, trekkers, alerts, incidents, patrols, AI findings, pictures, recordings, GPS positions, the audit log), but **keep the logins** and each site's setup (map, zones, drones, phone codes). Backs up first |
| `sudo trekker-station reset-data` | **Going live:** also delete every site, person and login (the demo site too). Then run `first-admin`. Backs up first; keeps settings, the certificate phones trust, and models |
| `sudo trekker-station uninstall [--purge]` | Remove it (with `--purge`, also all data) |

### Person detection

The installer downloads **D-FINE small** (Apache-2.0 licence, 42 MB) from Hugging Face, checks it against a fixed checksum, and switches the station to it. That needs internet once; after that it works offline. If it couldn't download, the station runs with the test detector (it only marks the coloured test targets) until you run `trekker-station model install dfine-s`.

**Fall check (optional, D78):** `trekker-station model install gdino-tiny` downloads Grounding DINO tiny (Apache-2.0, 686 MB) and looks for a person lying on the ground on one frame every 10 seconds. It needs about 1.5 GB of extra memory. Smoke detection is not included: it gave too many false alarms (docs/qa/detection-check-2.md).

It cuts each frame into 6 overlapping tiles so small people are found, and analyses 1 frame a second on a laptop processor (5 with an NVIDIA GPU). That's enough to place people on the map: they move a few metres a second. Fly high enough that a person is at least 15–20 pixels tall in the picture; smaller people are missed. `dfine-m` finds a few more people and is about 1.6 times slower; use it on a fast desktop or a GPU.

These models are trained on everyday photos (COCO, Objects365), not drone footage, and those datasets' terms for commercial use are still being checked (D74). Use them for the pilot; the release model will be one trained on our own drone footage.

### Second look, recordings and review (D80)

- Live video is **recorded** in one-minute pieces and deleted after the site's video retention (Setup → retention, "raw video").
- A separate service, `second-look`, analyses the recording again after every zone scan and every 3 minutes of flight, more carefully than the live view, and gives a verdict on the dashboard's **Review** page: go there, check again, or can move on.
- On the same page, operators and site leads confirm what the AI found (Person / Not a person / Can't tell). "Not a person" corrects the count at once.
- `trekker-station admin labels export --out <dir>` and `trekker-station admin model compare --labels <dir> --candidate <model>` test a new model on those answers. Nothing switches by itself.
- Settings in `station.env`: `TT_SECOND_LOOK_FPS` (2), `TT_SECOND_LOOK_EVERY_MIN` (3), `TT_SECOND_LOOK_DETECTOR` (empty = same model as live). On a Mac, check the "seconds taken" under each verdict; if looks fall behind, set `TT_SECOND_LOOK_FPS=1`.

Full description: [docs/SECOND-LOOK-AND-REVIEW.md](../../docs/SECOND-LOOK-AND-REVIEW.md).

## C. Phones and tablets

1. Connect to the site Wi-Fi and open `http://<station-address>/station-ca.crt`.
2. Install it as a trusted certificate:
   - **Android:** Settings → Security → Encryption & credentials → Install a certificate → CA certificate.
   - **iPhone / iPad:** install the downloaded profile (Settings → Profile downloaded), then Settings → General → About → Certificate Trust Settings → turn on "Trekker Tracker field station".
3. Open `https://<station-address>`: guides use `/checkpoint.html`, group leaders `/tracker.html`, pilots `/pilot.html`.
4. The illustrated user guides, with a printable PDF for each role, are at `https://<station-address>/guides/` (also linked under every login). No login needed, no internet needed.

## D. Try it on GitHub (Codespaces), no install

A codespace is a computer GitHub runs for you in the browser. This is for trying the screens with the demo site, not for a real site.

1. On the repository page on GitHub, press **Code** → **Codespaces** → **⋯** → **New with options**. Pick the branch with this README, keep the 4-core machine, and press **Create codespace**.
2. Wait. The first start builds everything: about 5 to 10 minutes. When it's done the terminal at the bottom shows **"Trekker Tracker is running"** with a link, the demo usernames, the password, a guide PIN and wristband codes.
3. Open the link (or the **Ports** tab → port 8000 "Trekker Tracker" → the globe icon). GitHub asks you to sign in to GitHub first: that's GitHub protecting the link, not the app.
4. Log in on the dashboard with a demo username and the password. For the 6-digit code, type in the terminal:
   `deploy/field-station/codespace.sh code operator` (or `site_lead`, `guide`, `pilot` …). The code changes every 30 seconds.
5. Phone screens: add `/checkpoint.html` (guides: device code, guide name and PIN from step 2) or `/tracker.html` (group leaders: a wristband code) to the link. A phone can also be set up with no typing: the site lead adds it on the dashboard (Setup → Checkpoint phones) and scans the QR code shown there.

| In the terminal | What it does |
|---|---|
| `deploy/field-station/codespace.sh logins` | Show the link and the demo logins again |
| `deploy/field-station/codespace.sh code <who>` | The authenticator code for a demo login, right now |
| `deploy/field-station/codespace.sh logs` | What the station is doing |
| `deploy/field-station/codespace.sh reset` | Delete the demo data and start with a fresh demo site |

**On a phone:** sign in to GitHub in the phone's browser and open the same link. If you can't, in the Ports tab right-click port 8000 → **Port visibility** → **Public**. Then anyone with the link can open it, so set it back to **Private** when you're done. Use demo data only: no real trekker details in a codespace.

**What doesn't work there:** drone video (the drone ports can't be reached from outside GitHub) and the station's own certificate (GitHub's link is already HTTPS). Everything else is the same software as a real station.

**When you're done:** GitHub → your avatar → **Your codespaces** → **⋯** → **Stop** (it also stops by itself after about 30 minutes idle). Stopped codespaces keep the demo data; delete it to free your storage. Free GitHub accounts get a monthly allowance of codespace hours; a 4-core machine uses it twice as fast as a 2-core one.

## E. Check this machine's speed

Run this once on a new station with a drone clip of your own (any MP4; 30 seconds is enough). It reports how many frames a second this machine analyses with the model.

1. Copy the clip into the station (Linux and Mac shown; on Windows use `C:\TrekkerStation\src\deploy\field-station`):
   ```
   cd /opt/trekker-station/deploy/field-station        # Mac: cd ~/TrekkerStation/src/deploy/field-station
   docker compose --env-file <station.env> cp ~/clip.mp4 app:/tmp/clip.mp4
   ```
   `<station.env>` is `/etc/trekker-station/station.env` (Linux), `~/TrekkerStation/station.env` (Mac) or `C:\TrekkerStation\station.env` (Windows).
2. Run:
   ```
   trekker-station admin benchmark --video /tmp/clip.mp4 --detector dfine-s --fps 1 --batch 1
   ```
3. Read `analysed_fps` in the result. 1 or more: keep the setting. Below 1: close other programs, give Docker Desktop more CPUs, or lower the rate with `TT_LIVE_FPS=0.5` in `station.env` and `trekker-station start`. With an NVIDIA GPU expect about 5.

On a laptop, watch the temperature during a long run: keep it on the charger, on a hard surface, out of the sun.

## Not in this installer yet

- **Signed updates** (TRD T-OPS-2): `update` installs from a folder you trust; updates aren't signed or delivered through sync yet.
- **Client certificate for cloud sync** (T-SEC-3): the station uses its revocable token.
- **A model trained on drone footage** (D39): the station uses D-FINE trained on everyday photos for the pilot (D74).
- **Apple's graphics chips**: Docker on a Mac can't use them, so a Mac analyses on its processor (1 frame a second).
- **Real-machine runs on Mac and Windows**: the installers are checked by GitHub's Mac and Windows test machines (parse and dry run); the first full installs are UAT I1c–I1e. The GPU image is built and checked in CI, not yet run on a real NVIDIA card.
