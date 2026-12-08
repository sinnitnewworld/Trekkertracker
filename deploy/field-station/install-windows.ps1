<#
Installs a Trekker Tracker field station on Windows 10 or 11 with Docker Desktop (TRD T-OPS-1, D74).
Open PowerShell as Administrator in the repository folder and run:

  powershell -ExecutionPolicy Bypass -File deploy\field-station\install-windows.ps1 [-Demo] [-Ip 192.168.1.10]
      [-AllowUnencrypted] [-NoModel] [-DryRun]

  -Demo              load the demo site after installing (for trying it out)
  -Ip ADDR           the computer's address on the site Wi-Fi (default: found automatically)
  -AllowUnencrypted  install without BitLocker / device encryption (test machines only)
  -NoModel           skip downloading the person-detection model (it needs internet once)
  -DryRun            print what would be done, change nothing

What it does: checks the computer (disk encryption, free space, Docker Desktop, NVIDIA GPU), copies the software to
C:\TrekkerStation, writes C:\TrekkerStation\station.env with new random passwords (readable by Administrators
only), builds and starts the station, downloads the person-detection model, opens the station's ports in Windows
Firewall, and adds two scheduled tasks: start the station when you sign in, and a daily backup at 02:30. It also
stops the computer sleeping while it is plugged in. Running it again keeps the passwords and the data.
#>
param([switch]$Demo, [string]$Ip = "", [switch]$AllowUnencrypted, [switch]$NoModel, [switch]$DryRun)
$ErrorActionPreference = "Stop"

$TT_HOME = if ($env:TT_HOME) { $env:TT_HOME } else { "C:\TrekkerStation" }
$EnvFile = Join-Path $TT_HOME "station.env"
$Src = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Cli = Join-Path $TT_HOME "bin\trekker-station.ps1"

function Step([string]$m) { Write-Host ""; Write-Host "== $m" }
function Note([string]$m) { Write-Host "   $m" }
function Die([string]$m) { Write-Host ""; Write-Host "Stopped: $m" -ForegroundColor Red; exit 1 }
# Runs a program and drops what it writes to its error output. Windows PowerShell 5.1 would otherwise turn that output
# into an error that stops this script ($ErrorActionPreference = "Stop"). Check $LASTEXITCODE afterwards.
function Quiet([scriptblock]$b) { $ErrorActionPreference = "Continue"; & $b 2>$null }
function Run([scriptblock]$b, [string]$what) { if ($DryRun) { Note "would $what" } else { & $b } }

# ------------------------------------------------------------------ 1. the computer
Step "Checking this computer"
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin -and -not $DryRun) { Die "open PowerShell with 'Run as administrator' and run this again" }
$os = Get-CimInstance Win32_OperatingSystem
Note "$($os.Caption) ($([Environment]::ProcessorCount) processor threads, $([math]::Round($os.TotalVisibleMemorySize / 1MB)) GB memory)"

$encrypted = $false
try {
    $vol = Get-BitLockerVolume -MountPoint $env:SystemDrive -ErrorAction Stop
    $encrypted = ($vol.ProtectionStatus -eq "On") -or ("$($vol.VolumeStatus)" -eq "FullyEncrypted" -and "$($vol.ProtectionStatus)" -ne "Off")
} catch {
    # Windows Home has no BitLocker tools; its "Device encryption" also shows in manage-bde.
    $mb = (Quiet { manage-bde -status $env:SystemDrive }) -join "`n"
    $encrypted = $mb -match "Protection On"
}
if ($encrypted) { Note "Disk encryption: on" }
elseif ($AllowUnencrypted) { Note "Disk encryption: OFF. Allowed for a test machine only; a real station must use BitLocker or Device encryption (TRD T-SEC-5)." }
else { Die "the system disk is not encrypted. Turn on BitLocker or Device encryption (Settings > Privacy & security > Device encryption) and run this again (TRD T-SEC-5), or add -AllowUnencrypted on a test machine" }

$free = [math]::Floor((Get-PSDrive ($env:SystemDrive.TrimEnd(':'))).Free / 1GB)
if ($free -lt 30) {
    $msg = "only $free GB free; the station needs at least 30 GB (Docker, video and evidence)"
    if ($DryRun) { Note "Would stop here: $msg" } else { Die $msg }
}
Note "Free disk: $free GB"

if (-not $Ip) {
    $route = Get-NetRoute -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue | Sort-Object RouteMetric | Select-Object -First 1
    if ($route) {
        $Ip = (Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Select-Object -First 1).IPAddress
    }
}
if ($Ip -notmatch '^\d+\.\d+\.\d+\.\d+$') { Die "couldn't find this computer's address on the site Wi-Fi; join it, or give it with -Ip" }
Note "Address on the site network: $Ip (give the computer a fixed address in the router so phones keep finding it)"
$HostName = "$($env:COMPUTERNAME.ToLower()).local"

# ------------------------------------------------------------------ 2. Docker Desktop and the GPU
Step "Docker Desktop"
$dockerOk = $false
if (Get-Command docker -ErrorAction SilentlyContinue) {
    $osType = (Quiet { docker info --format "{{.OSType}}" })
    $dockerOk = ($LASTEXITCODE -eq 0)
    if ($dockerOk -and $osType -ne "linux") {
        $msg = "Docker is in Windows-containers mode; right-click the Docker icon and choose 'Switch to Linux containers', then run this again"
        if ($DryRun) { Note "$msg (fine for a dry run)"; $dockerOk = $false } else { Die $msg }
    }
}
if ($dockerOk) {
    Note "Running: $(& docker --version)"
    Note "Docker may use $(& docker info --format '{{.NCPU}}') processor threads (Docker Desktop > Settings > Resources; on WSL 2 it uses all of them)"
} elseif ($DryRun) { Note "Docker Desktop isn't running (fine for a dry run)" }
else { Die "install Docker Desktop for Windows (docker.com/products/docker-desktop, with WSL 2), start it, wait until it says it is running, then run this again" }
Note "In Docker Desktop > Settings > General, turn on 'Start Docker Desktop when you sign in to your computer'"

$gpu = "0"
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Quiet { nvidia-smi -L } | Out-Null
    if ($LASTEXITCODE -eq 0) { $gpu = "1"; Note "NVIDIA GPU found: person detection will use it (Docker Desktop passes it through WSL 2)" }
}
if ($gpu -eq "0") { Note "No NVIDIA GPU: person detection runs on the processor, 1 analysed frame a second (D74)" }

# ------------------------------------------------------------------ 3. the software and its settings
Step "Copying the software to $TT_HOME"
Run {
    New-Item -ItemType Directory -Force -Path (Join-Path $TT_HOME "src"), (Join-Path $TT_HOME "bin"), (Join-Path $TT_HOME "backups") | Out-Null
    robocopy $Src (Join-Path $TT_HOME "src") /MIR /XD .git node_modules dist .venv var __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { Die "copying the software failed (robocopy $LASTEXITCODE)" }
    Copy-Item -Force (Join-Path $Src "deploy\field-station\trekker-station.ps1") $Cli
} "copy $Src to $TT_HOME\src and install $Cli"

Step "Settings ($EnvFile)"
function Keep([string]$name) {
    if (-not (Test-Path $EnvFile)) { return "" }
    $l = Get-Content $EnvFile | Where-Object { $_ -like "$name=*" } | Select-Object -Last 1
    if ($l) { return $l.Substring($name.Length + 1) } else { return "" }
}
function Secret { $b = New-Object byte[] 24; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); return (($b | ForEach-Object { $_.ToString("x2") }) -join "") }
$pg = Keep "POSTGRES_PASSWORD"; $pgKept = [bool]$pg; if (-not $pg) { $pg = Secret }
$mr = Keep "TT_MEDIA_READ_TOKEN"; if (-not $mr) { $mr = Secret }
$mt = Keep "TT_METRICS_TOKEN"; if (-not $mt) { $mt = Secret }
$detector = Keep "TT_DETECTOR"; if (-not $detector) { $detector = "test-marker" }
$fps = Keep "TT_LIVE_FPS"; if (-not $fps) { $fps = if ($gpu -eq "1") { "5" } else { "1" } }
$accel = if ($gpu -eq "1") { "cuda" } else { "cpu" }
$lines = @(
    "# Written by install-windows.ps1. Keep private: it holds the station's passwords.",
    "POSTGRES_PASSWORD=$pg", "TT_MEDIA_READ_TOKEN=$mr", "TT_METRICS_TOKEN=$mt",
    "TT_STATION_IP=$Ip", "TT_STATION_HOST=$HostName", "TT_NODE_ID=field:$($env:COMPUTERNAME.ToLower())",
    "TT_SITE_ID=$(Keep 'TT_SITE_ID')", "TT_GPU=$gpu", "TT_ACCEL=$accel", "TT_DETECTOR=$detector",
    "TT_HAZARD_DETECTOR=$(Keep 'TT_HAZARD_DETECTOR')", "TT_LIVE_FPS=$fps", "TT_NIGHT_RULE=true")
Run {
    [IO.File]::WriteAllLines($EnvFile, $lines)  # UTF-8 without a byte-order mark
    icacls $EnvFile /inheritance:r /grant:r "Administrators:F" "SYSTEM:F" | Out-Null
    if ($pgKept) { Note "Updated (Administrators only); existing passwords kept" } else { Note "Written with new random passwords (Administrators only)" }
} "write $EnvFile with new random passwords (kept if it already exists), address $Ip"

# ------------------------------------------------------------------ 4. build and start
Step "Building and starting the station (the first build takes 10 to 20 minutes)"
Run { & powershell -ExecutionPolicy Bypass -File $Cli start; if ($LASTEXITCODE -ne 0) { Die "the station didn't start; see: $Cli logs" } } "run $Cli start"
if (-not $DryRun) {
    # Windows PowerShell 5.1 can't be told to accept the station's own certificate, so ask over plain http for the
    # certificate phones download: the web proxy only starts once the server is healthy.
    $up = $false
    for ($i = 0; $i -lt 120 -and -not $up; $i++) {
        try { Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1/station-ca.crt" -ErrorAction Stop | Out-Null; $up = $true }
        catch { Start-Sleep 2 }
    }
    if (-not $up) { Die "the station didn't answer; see: $Cli logs" }
    Note "The station answers on https://$Ip"
}

Step "Person detection"
if ($NoModel) { Note "Skipped (-NoModel). Later: $Cli model install dfine-s" }
elseif ($DryRun) { Note "would download D-FINE small (Apache-2.0, 42 MB, checked against its checksum) and switch to it" }
else {
    & powershell -ExecutionPolicy Bypass -File $Cli model install dfine-s
    if ($LASTEXITCODE -eq 0) { Note "D-FINE small installed" }
    else { Note "Couldn't download the model (no internet?). Until you run '$Cli model install dfine-s' the test detector runs." }
}

# ------------------------------------------------------------------ 5. firewall, sign-in start, backup, sleep
Step "Firewall, start when you sign in, daily backup, no sleep on mains power"
Run {
    Get-NetFirewallRule -DisplayName "Trekker Station*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName "Trekker Station (web, RTMP, RTSP)" -Direction Inbound -Protocol TCP -LocalPort 80, 443, 1935, 8554, 8189 -Action Allow -Profile Private, Domain | Out-Null
    New-NetFirewallRule -DisplayName "Trekker Station (SRT, live video)" -Direction Inbound -Protocol UDP -LocalPort 8890, 8189 -Action Allow -Profile Private, Domain | Out-Null
    Note "Ports opened on Private networks. Set the site Wi-Fi to 'Private' (Settings > Network > Wi-Fi > the network > Private)."
} "open TCP 80, 443, 1935, 8554, 8189 and UDP 8890, 8189 in Windows Firewall (Private networks)"
$ps = "powershell.exe"
$cliArgs = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Cli`""
Run {
    $user = "$env:USERDOMAIN\$env:USERNAME"
    $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
    $p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
    # Docker Desktop starts at sign-in; wait for it, then start the station (containers also restart by themselves).
    $startCmd = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command `"for(`$i=0;`$i -lt 120;`$i++){docker info *> `$null; if(`$LASTEXITCODE -eq 0){break}; Start-Sleep 5}; & '$Cli' start`""
    Register-ScheduledTask -Force -TaskName "Trekker Station start" -Principal $p -Settings $set `
        -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $user) -Action (New-ScheduledTaskAction -Execute $ps -Argument $startCmd) | Out-Null
    Register-ScheduledTask -Force -TaskName "Trekker Station backup" -Principal $p -Settings $set `
        -Trigger (New-ScheduledTaskTrigger -Daily -At "02:30") -Action (New-ScheduledTaskAction -Execute $ps -Argument "$cliArgs backup") | Out-Null
    powercfg /change standby-timeout-ac 0
    powercfg /change hibernate-timeout-ac 0
    Note "Added; the computer no longer sleeps while plugged in (on battery it still does)"
} "add scheduled tasks 'Trekker Station start' (at sign-in) and 'Trekker Station backup' (daily 02:30), and stop sleep on mains power"

# ------------------------------------------------------------------ 6. demo, and what to do next
if ($Demo) {
    Step "Loading the demo site"
    Run { & powershell -ExecutionPolicy Bypass -File $Cli demo } "run $Cli demo"
}

Step "Done"
Note "Open on this computer:    https://$Ip   (or https://$HostName)"
Note "Phones and tablets:       first open http://$Ip/station-ca.crt and install the certificate"
Note "                          (Android: Settings > Security > Install a certificate > CA certificate;"
Note "                           iPhone: install the profile, then Settings > General > About >"
Note "                           Certificate Trust Settings > turn it on). Then use https://$Ip"
Note "Screens:                  /  dashboard   /checkpoint.html  guides   /tracker.html  group leaders"
Note "                          /pilot.html  pilot   /admin.html  platform admin"
if ($Demo) { Note "Demo logins (private):    $TT_HOME\demo-logins.json" }
else { Note "First admin:              powershell -File $Cli first-admin <username> `"<Your name>`"" }
Note "Every day at 02:30 a backup goes to $TT_HOME\backups (if the computer was off, as soon as it is on)."
Note "Copy backups off the computer regularly. In the BIOS, set 'Restore on AC power loss' to 'Power on' (desktops)."
Note "Day to day: powershell -File $Cli status | logs | backup | model list"
