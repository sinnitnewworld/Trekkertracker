<#
Day-to-day commands for a field station on Windows (TRD T-OPS-1, D74). The same commands as trekker-station on
Linux and macOS. Installed as C:\TrekkerStation\bin\trekker-station.ps1 by install-windows.ps1.

  trekker-station status | logs [service] | start | stop | restart
  trekker-station model [list | install <id>]                detection models (D74, D78; internet once)
  trekker-station first-admin <username> "<Display name>"   first platform admin (asks for a password)
  trekker-station demo                                       load the demo site, save the demo logins
  trekker-station add-phone "<name>"                         set up a checkpoint phone: shows a QR code to scan (D75)
  trekker-station admin <tt-admin arguments>                 e.g. admin map-pack --site-id <id>
  trekker-station backup | restore <file.dump>
  trekker-station reset-data [-KeepLogins] [-Yes]   delete the demo and test data; keeps settings, certificate and
                                             models. -KeepLogins: keep logins and site setup. Backs up first
  trekker-station update <folder with the new version> [-Force]
  trekker-station ca                                         where phones get the station's certificate
  trekker-station uninstall [--purge]

Works in Windows PowerShell 5.1 and PowerShell 7.
#>
param([Parameter(Position = 0)][string]$Command = "status",
      [Parameter(Position = 1, ValueFromRemainingArguments = $true)][string[]]$Rest = @())
$ErrorActionPreference = "Stop"

$TT_HOME = if ($env:TT_HOME) { $env:TT_HOME } else { "C:\TrekkerStation" }
$TT_ENV = Join-Path $TT_HOME "station.env"
$TT_BACKUPS = Join-Path $TT_HOME "backups"
$KEEP = 14
$Here = Join-Path $TT_HOME "src\deploy\field-station"

function Say([string]$m) { Write-Host $m }
function Die([string]$m) { Write-Host "trekker-station: $m" -ForegroundColor Red; exit 1 }

function Setting([string]$name) {
    if (-not (Test-Path $TT_ENV)) { return "" }
    $line = Get-Content $TT_ENV | Where-Object { $_ -like "$name=*" } | Select-Object -Last 1
    if ($line) { return $line.Substring($name.Length + 1) } else { return "" }
}

function Set-Setting([string]$name, [string]$value) {
    $lines = @(Get-Content $TT_ENV | Where-Object { $_ -notlike "$name=*" }) + "$name=$value"
    [IO.File]::WriteAllLines($TT_ENV, $lines)  # UTF-8 without a byte-order mark: docker compose reads it
}

function Dc {
    $files = @("-f", (Join-Path $Here "compose.yaml"))
    if ((Setting "TT_GPU") -eq "1") { $files += @("-f", (Join-Path $Here "compose.gpu.yaml")) }
    & docker compose --project-directory $Here --env-file $TT_ENV @files @args
    if ($LASTEXITCODE -ne 0) { throw "docker compose $($args -join ' ') failed" }
}

# Runs a program and drops what it writes to its error output. Windows PowerShell 5.1 would otherwise turn that output
# into an error that stops this script ($ErrorActionPreference = "Stop"). Check $LASTEXITCODE afterwards.
function Quiet([scriptblock]$b) { $ErrorActionPreference = "Continue"; & $b 2>$null }
function Running-Treks {
    try {
        $n = Quiet { docker compose --project-directory $Here --env-file $TT_ENV -f (Join-Path $Here "compose.yaml") `
            exec -T db psql -U tt -d tt -tAc "select count(*) from booking.trek t join platform.site s on s.id = t.site_id where t.status = 'running' and s.name not like 'Demo site%'" }
        return ("$n").Trim()
    } catch { return "?" }
}

function Save-Output([string]$path, [string[]]$dcArgs) {
    # Binary-safe: PowerShell pipes would re-encode a database dump, so run docker through cmd.exe redirection.
    $files = "-f `"$(Join-Path $Here 'compose.yaml')`""
    $cmd = "docker compose --project-directory `"$Here`" --env-file `"$TT_ENV`" $files $($dcArgs -join ' ') > `"$path`""
    cmd.exe /c $cmd
    if ($LASTEXITCODE -ne 0) { throw "couldn't write $path" }
}

function Backup {
    New-Item -ItemType Directory -Force -Path $TT_BACKUPS | Out-Null
    # An empty or half-written file is not a backup: remove what failed runs left.
    Get-ChildItem $TT_BACKUPS -File | Where-Object {
        ($_.Name -like "tt-*" -or $_.Name -like "files-*") -and ($_.Length -eq 0 -or $_.Name -like "*.partial")
    } | Remove-Item -Force
    # After a restart Docker may still be starting: wait up to 10 minutes for the database.
    for ($i = 0; ; $i++) {
        Quiet { Dc exec -T db pg_isready -U tt -q } | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
        if ($i -ge 60) { Die "backup NOT made: the station's database isn't running (is Docker Desktop started?)" }
        Start-Sleep -Seconds 10
    }
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $db = Join-Path $TT_BACKUPS "tt-$stamp.dump"; $files = Join-Path $TT_BACKUPS "files-$stamp.tar.gz"
    try {
        Save-Output "$db.partial" @("exec", "-T", "db", "pg_dump", "-U", "tt", "-d", "tt", "-Fc")
        $head = [System.IO.File]::ReadAllBytes("$db.partial") | Select-Object -First 5
        if ([System.Text.Encoding]::ASCII.GetString([byte[]]$head) -ne "PGDMP") { throw "the database copy is empty or damaged" }
        # Evidence pictures, uploads and map packs. Raw recordings are left out: they are large and kept only briefly.
        Save-Output "$files.partial" @("exec", "-T", "app", "tar", "-C", "/var/lib/trekker/data",
            "--exclude=./recordings", "-czf", "-", ".")
        if ((Get-Item "$files.partial").Length -eq 0) { throw "the files copy is empty" }
    } catch {
        Remove-Item -Force -ErrorAction SilentlyContinue "$db.partial", "$files.partial"
        Die "backup NOT made: $_"
    }
    Move-Item "$db.partial" $db; Move-Item "$files.partial" $files
    # Only now drop old ones: failed runs never push out good backups.
    foreach ($kind in @("tt", "files")) {
        Get-ChildItem $TT_BACKUPS -Filter "$kind-*" | Sort-Object LastWriteTime -Descending |
            Select-Object -Skip $KEEP | Remove-Item -Force
    }
    # The dashboard warns when the last good backup is more than a day and a half old.
    Quiet { Dc exec -T app sh -c 'date -u +%Y-%m-%dT%H:%M:%SZ > "${TT_DATA_DIR:-/var/lib/trekker/data}/backup.last"' } | Out-Null
    Say "Backup made: $db and files-$stamp.tar.gz"
}

switch ($Command) {
    "status" { Dc ps; Say ""; Say "Treks running now: $(Running-Treks)" }
    "logs" { Dc logs --tail 200 -f @Rest }
    "start" { Dc up -d }
    "stop" { Dc stop }
    "restart" { Dc restart @Rest }
    "admin" { Dc exec app tt-admin @Rest }
    "model" {
        $action = if ($Rest.Count -ge 1) { $Rest[0] } else { "list" }
        if ($action -eq "list") { Dc exec -T app tt-admin model list; Say ""; Say "In use now: $(Setting 'TT_DETECTOR')" }
        elseif ($action -eq "install") {
            $id = if ($Rest.Count -ge 2) { $Rest[1] } else { "dfine-s" }
            try { Dc exec -T app tt-admin model install $id } catch { Die "the model wasn't installed (it needs internet once)" }
            if ($id -eq "gdino-tiny") {
                Set-Setting "TT_HAZARD_DETECTOR" $id
                Dc up -d
                Say "Fall check is on: $id looks at one frame every 10 seconds beside the person model."
            } else {
                Set-Setting "TT_DETECTOR" $id
                Dc up -d
                Say "Person detection now uses $id. Check this machine's speed: trekker-station admin benchmark --video <clip> --detector $id --fps 1"
            }
        } else { Die "usage: trekker-station model [list | install <id>]" }
    }
    "first-admin" {
        if ($Rest.Count -lt 2) { Die 'usage: trekker-station first-admin <username> "<Display name>"' }
        Dc exec app tt-admin create-user --username $Rest[0] --kind staff --display-name $Rest[1]
        Dc exec -T app tt-admin assign-role --username $Rest[0] --role platform_admin --scope platform
        Say "Done. Open the admin screen (/admin.html), log in as $($Rest[0]) and add the sites, people and roles."
    }
    "demo" {
        Dc exec -T app python -m tt_server.demo --out /var/lib/trekker/data/demo.json | Out-Null
        $out = Join-Path $TT_HOME "demo-logins.json"
        Save-Output $out @("exec", "-T", "app", "cat", "/var/lib/trekker/data/demo.json")
        Dc exec -T app rm -f /var/lib/trekker/data/demo.json
        icacls $out /inheritance:r /grant:r "${env:USERNAME}:F" "Administrators:F" | Out-Null
        Say "Demo site loaded. Logins, PIN and codes (keep private): $out"
    }
    "add-phone" {
        if ($Rest.Count -lt 1 -or $Rest[0].Length -lt 2) { Die 'usage: trekker-station add-phone "<name, e.g. Gate phone 1>"' }
        $ip = Setting 'TT_STATION_IP'
        if (-not $ip) { Die "the station's address isn't in $TT_ENV" }
        Say "Scan this QR code with the phone's camera and open the link. The phone is then set up;"
        Say "guides log in on it with their name and PIN. The code is shown only now."
        Say ""
        Dc exec app tt-admin enrol-device --kind checkpoint --label $Rest[0] --link-base "https://$ip"
        if ($LASTEXITCODE -ne 0) { Die "the phone wasn't added (with more than one site: trekker-station admin enrol-device --site-id <id> ...)" }
        Say "If the camera can't read it, make this window bigger, or type the device code on the phone instead."
    }
    "backup" { Backup }
    "reset-data" {
        # For going live after trying the station out. Kept: station.env, the HTTPS certificate, models, map caches.
        $active = ("$(Quiet { docker compose --project-directory $Here --env-file $TT_ENV -f (Join-Path $Here 'compose.yaml') `
            exec -T db psql -U tt -d tt -tAc "select count(*) from aerial.patrol where status = 'active'" })").Trim()
        if ($active -ne "0") { Die "a drone patrol is active (or the database isn't running); end it first. Nothing deleted" }
        if ((Running-Treks) -ne "0") { Die "a trek is running on a real site; close it first. Nothing deleted" }
        $keep = $Rest -contains "-KeepLogins"
        if (-not ($Rest -contains "-Yes")) {
            if ($keep) {
                Say "This deletes every trek, trekker, alert, incident, patrol, AI finding, picture and recording on this"
                Say "station. Logins, sites and their setup (map, zones, drones, phones) are kept. A backup is made first."
            } else {
                Say "This deletes EVERY site, person, login, trek, patrol, alert, picture and recording on this station,"
                Say "including the demo site. A backup is made first. Settings, the certificate and models are kept."
            }
            if ((Read-Host "Type DELETE to go on") -ne "DELETE") { Die "nothing deleted" }
        }
        Backup
        Dc stop app worker second-look media
        if ($keep) {
            Dc run --rm -T --no-deps app tt-admin clear-activity --yes
            $ok = $LASTEXITCODE -eq 0
            Dc up -d
            if (-not $ok) { Die "nothing was cleared" }
            Say "Done. Logins and site setup kept; everything that happened is gone. The backup made just now can bring it back."
            return
        }
        Dc exec -T db psql -U tt -d postgres -q -c "drop database tt with (force)" -c "create database tt owner tt"
        if ($LASTEXITCODE -ne 0) { Die "the database wasn't reset; start the station again with: trekker-station start" }
        Dc run --rm -T --no-deps --user root --entrypoint sh app -c 'cd /var/lib/trekker/data && for f in * .[!.]*; do case "$f" in models|map-cache|"*"|".[!.]*") ;; *) rm -rf -- "$f" ;; esac; done'
        Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $TT_HOME "demo-logins.json")
        Dc up -d
        Say "Done: the station is empty. The backup made just now can bring everything back (trekker-station restore)."
        Say "Next: trekker-station first-admin <username> `"<Your name>`", then add the real site on /admin.html."
    }
    "restore" {
        $dump = if ($Rest.Count -ge 1) { $Rest[0] } else { "" }
        if (-not (Test-Path $dump)) { Die "usage: trekker-station restore <tt-YYYYMMDD-HHMMSS.dump>" }
        if ((Running-Treks) -ne "0") { Die "a trek is running; close it before restoring" }
        Dc stop app worker second-look media
        cmd.exe /c "docker compose --project-directory `"$Here`" --env-file `"$TT_ENV`" -f `"$(Join-Path $Here 'compose.yaml')`" exec -T db pg_restore -U tt -d tt --clean --if-exists < `"$dump`""
        $files = ($dump -replace '\\tt-', '\files-') -replace '\.dump$', '.tar.gz'
        if (Test-Path $files) {
            cmd.exe /c "docker compose --project-directory `"$Here`" --env-file `"$TT_ENV`" -f `"$(Join-Path $Here 'compose.yaml')`" run --rm -T --no-deps --entrypoint tar app -C /var/lib/trekker/data -xzf - < `"$files`""
        }
        Dc up -d
        Say "Restored from $dump"
    }
    "update" {
        $src = if ($Rest.Count -ge 1) { $Rest[0] } else { "" }
        if (-not (Test-Path (Join-Path $src "deploy\field-station\compose.yaml"))) { Die "usage: trekker-station update <folder with the new version>" }
        if ((Running-Treks) -ne "0" -and -not ($Rest -contains "-Force")) { Die "a trek is running; updates wait until every trek is closed" }
        Backup
        $cur = Join-Path $TT_HOME "src"; $prev = Join-Path $TT_HOME "src.previous"
        if (Test-Path $prev) { Remove-Item -Recurse -Force $prev }
        Copy-Item -Recurse $cur $prev
        robocopy $src $cur /MIR /XD .git node_modules dist .venv var __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
        try { Dc build; Dc up -d }
        catch {
            Say "The new version didn't start; going back to the previous one."
            Remove-Item -Recurse -Force $cur; Move-Item $prev $cur; Dc build; Dc up -d
            Die "update failed; the previous version is running again"
        }
        # This command comes with the new version too (new options, new settings).
        $newCli = Join-Path $cur "deploy\field-station\trekker-station.ps1"
        if ((Test-Path $newCli) -and $PSCommandPath) { Copy-Item -Force $newCli $PSCommandPath }
        Say "Updated. The previous version is kept in $prev until the next update."
    }
    "ca" {
        $ip = Setting "TT_STATION_IP"
        Say "On each phone or tablet, open http://$ip/station-ca.crt and install it as a trusted certificate,"
        Say "then use https://$ip"
    }
    "uninstall" {
        foreach ($t in @("Trekker Station start", "Trekker Station backup")) {
            Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue
        }
        Get-NetFirewallRule -DisplayName "Trekker Station*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        if ($Rest -contains "--purge") {
            Dc down --volumes
            Get-ChildItem $TT_HOME | Where-Object { $_.Name -ne "backups" } | Remove-Item -Recurse -Force
            Say "Removed, with all data. Backups remain in $TT_BACKUPS."
        } else {
            Dc down
            Say "Stopped and removed the containers. Data is kept; run with --purge to delete it."
        }
    }
    default { Get-Content $PSCommandPath | Select-Object -Skip 1 -First 15; exit 2 }
}
