# Rafiq AI Assistant — installer (Windows PowerShell)
#
#   powershell -ExecutionPolicy Bypass -File install.ps1            # menu
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Docker
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Conda
#
# Idempotent: never overwrites an existing .env, never deletes data.
[CmdletBinding()]
param(
    [switch]$Conda,
    [switch]$Docker,
    [switch]$CoreOnly,
    [switch]$WithWhatsApp,
    [switch]$SkipBrowser,
    [switch]$NoRun,
    [switch]$Check,
    [switch]$DryRun,
    [switch]$Yes,
    [string]$Namespace = $(if ($env:RAFIQ_NAMESPACE) { $env:RAFIQ_NAMESPACE } else { "bnnasser" }),
    [string]$Tag = $(if ($env:RAFIQ_TAG) { $env:RAFIQ_TAG } else { "latest" }),
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$EnvName = "rafiq"

function Log($msg)  { Write-Host "[rafiq] $msg" -ForegroundColor Cyan }
function Warn($msg) { Write-Host "[rafiq] $msg" -ForegroundColor Yellow }
function RunCmd([string[]]$Cmd) {
    if ($DryRun) { Write-Host "[dry-run] $($Cmd -join ' ')" }
    else {
        & $Cmd[0] $Cmd[1..($Cmd.Count - 1)]
        if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $($Cmd -join ' ')" }
    }
}
function Have($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }

function Ensure-EnvFile {
    if (Test-Path .env) { Log ".env already exists - leaving it untouched."; return }
    if ($DryRun) { Write-Host "[dry-run] create .env from template"; return }
    if (Test-Path .env.example) { Copy-Item .env.example .env }
    else {
        @"
# Rafiq configuration. Fill in at least one AI provider key,
# or run a local model with Ollama. Never share this file.
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
GOOGLE_API_KEY=
GROQ_API_KEY=
TAVILY_API_KEY=
API_TOKEN=
WHATSAPP_OWNER_NUMBER=
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_USERS=
"@ | Set-Content -Encoding utf8 .env
    }
    Log "Created .env - add your API keys there when ready."
}

function Wait-Health {
    $url = "http://127.0.0.1:$Port/api/health"
    if ($DryRun) { Write-Host "[dry-run] poll $url"; return $true }
    Log "Waiting for Rafiq at $url ..."
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $r = Invoke-WebRequest -Uri $url -TimeoutSec 3 -UseBasicParsing
            if ($r.StatusCode -eq 200) { Log "Rafiq is up: http://localhost:$Port"; return $true }
        } catch { Start-Sleep -Seconds 3 }
    }
    Warn "Health check did not pass. Check the logs, then open http://localhost:$Port"
    return $false
}

function Install-Conda {
    if (-not (Have conda)) { throw "Conda not found. Install Miniconda/Anaconda, or use -Docker." }
    if (-not (Test-Path requirements.txt)) {
        throw "requirements.txt not found. Run the Conda installer from a Rafiq checkout (Docker mode works without one)."
    }
    Ensure-EnvFile
    foreach ($d in "data", "logs", "outputs") {
        if (-not $DryRun) { New-Item -ItemType Directory -Force $d | Out-Null }
    }
    $exists = $false
    if (-not $DryRun) {
        $exists = (conda env list) -match "^$EnvName\s"
    }
    if (-not $CoreOnly -and (Test-Path environment.yml)) {
        if ($exists) { RunCmd @("conda", "env", "update", "-n", $EnvName, "-f", "environment.yml", "--prune") }
        else { RunCmd @("conda", "env", "create", "-f", "environment.yml") }
    } else {
        if (-not $exists) { RunCmd @("conda", "create", "-n", $EnvName, "python=3.11", "pip", "-y") }
        $lock = if ($CoreOnly) { "requirements-core.lock.txt" } else { "requirements.lock.txt" }
        if (Test-Path $lock) { RunCmd @("conda", "run", "-n", $EnvName, "python", "-m", "pip", "install", "-r", $lock) }
        elseif ($CoreOnly) { RunCmd @("conda", "run", "-n", $EnvName, "python", "-m", "pip", "install", "-r", "requirements.txt") }
        else { RunCmd @("conda", "run", "-n", $EnvName, "python", "-m", "pip", "install", "-r", "requirements.txt", "-r", "requirements-extra.txt") }
    }
    RunCmd @("conda", "run", "-n", $EnvName, "python", "-m", "pip", "check")
    if (Test-Path scripts/check_install.py) {
        if ($CoreOnly) { RunCmd @("conda", "run", "-n", $EnvName, "python", "scripts/check_install.py") }
        else { RunCmd @("conda", "run", "-n", $EnvName, "python", "scripts/check_install.py", "--full") }
    }
    if (-not $CoreOnly -and -not $SkipBrowser) {
        try { RunCmd @("conda", "run", "-n", $EnvName, "python", "-m", "playwright", "install", "chromium") }
        catch { Warn "Chromium download failed; computer-use stays off until you install it manually." }
    }
    if ($NoRun) {
        Log "Install complete. Start Rafiq with: conda activate $EnvName; python graph/main.py"
        return
    }
    if (-not (Test-Path config/SETUP_COMPLETE.json) -and -not $DryRun) {
        Log "First run: starting the setup wizard ..."
        conda run --no-capture-output -n $EnvName python graph/setup.py
    }
    Log "Starting Rafiq in the background (logs\rafiq-installer.log) ..."
    if ($DryRun) {
        Write-Host "[dry-run] Start-Process conda run -n $EnvName python graph/main.py"
    } else {
        $proc = Start-Process conda -ArgumentList @("run", "--no-capture-output", "-n", $EnvName, "python", "graph/main.py") `
            -RedirectStandardOutput logs/rafiq-installer.log -RedirectStandardError logs/rafiq-installer.err.log -PassThru -WindowStyle Hidden
        $proc.Id | Set-Content rafiq-installer.pid
        Log "PID $($proc.Id). Stop it with: Stop-Process -Id $($proc.Id)"
    }
    [void](Wait-Health)
}

function Install-Docker {
    if (-not (Have docker)) { throw "Docker not found. Install Docker Desktop, or use -Conda." }
    if (-not $DryRun) {
        docker compose version | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Docker Compose v2 not available." }
    }
    Ensure-EnvFile
    if (-not (Test-Path docker-compose.yml)) {
        throw "docker-compose.yml not found. Download it next to install.ps1, or use install.sh which can generate one."
    }
    $env:RAFIQ_NAMESPACE = $Namespace
    $env:RAFIQ_TAG = $Tag
    $profiles = @()
    if ($WithWhatsApp) { $profiles += @("--profile", "whatsapp") }
    Log "Pulling $Namespace/rafiq-ai-assistant:$Tag (public image, no login needed) ..."
    RunCmd (@("docker", "compose") + $profiles + @("pull", "api"))
    if ($WithWhatsApp) { RunCmd (@("docker", "compose") + $profiles + @("pull", "whatsapp")) }
    if ($NoRun) {
        Log "Images pulled. Start Rafiq with: docker compose $($profiles -join ' ') up -d"
        return
    }
    RunCmd (@("docker", "compose") + $profiles + @("up", "-d"))
    if (-not (Wait-Health)) {
        if (-not $DryRun) { docker compose logs --tail=50 api }
        throw "Rafiq did not become healthy. Fix the error above and re-run (safe to repeat)."
    }
    Log "Stop it with: docker compose down (data volumes are kept)"
    if ($WithWhatsApp) { Log "WhatsApp QR code: docker compose logs -f whatsapp" }
}

if ($Check) {
    Log "Rafiq install check (no changes)"
    Write-Host "  .env   : $(if (Test-Path .env) { 'present' } else { 'missing' })"
    Write-Host "  conda  : $(if (Have conda) { 'present' } else { 'not found' })"
    Write-Host "  docker : $(if (Have docker) { 'present' } else { 'not found' })"
    Write-Host "  images : $Namespace/rafiq-ai-assistant:$Tag"
    exit 0
}

if (-not $Conda -and -not $Docker) {
    Write-Host "`nHow do you want to install Rafiq?"
    Write-Host "  1) Docker - pull the public images and run (recommended)"
    Write-Host "  2) Conda  - environment 'rafiq' with Python 3.11 (needs this checkout)"
    $choice = Read-Host "Choose [1/2]"
    if ($choice -eq "1") { $Docker = $true }
    elseif ($choice -eq "2") { $Conda = $true }
    else { throw "Please choose 1 or 2." }
}

if ($Docker) { Install-Docker } else { Install-Conda }
Log "Done. Web UI: http://localhost:$Port"
Log "Next: put at least one AI provider key in .env (or run Ollama locally), then restart Rafiq."
