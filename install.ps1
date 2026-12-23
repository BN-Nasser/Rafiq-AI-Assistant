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
    [switch]$NoPrompt,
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


# --- Easy, private API-key entry -------------------------------------
# Keys are typed hidden (Read-Host -AsSecureString), written only into
# the local .env, never echoed or logged, and never baked into the
# Docker image or committed to Git (.env is gitignored/dockerignored).
function Get-EnvValue($Key) {
    if (-not (Test-Path .env)) { return "" }
    foreach ($line in [IO.File]::ReadAllLines((Resolve-Path .env))) {
        if ($line.StartsWith("$Key=")) { return $line.Substring($Key.Length + 1) }
    }
    return ""
}
function Set-EnvValue($Key, $Value) {
    $lines = @()
    if (Test-Path .env) { $lines = [IO.File]::ReadAllLines((Resolve-Path .env)) }
    $done = $false
    $out = foreach ($line in $lines) {
        if ($line.StartsWith("$Key=")) { $done = $true; "$Key=$Value" } else { $line }
    }
    if (-not $done) { $out += "$Key=$Value" }
    [IO.File]::WriteAllLines((Join-Path $PWD ".env"), [string[]]$out, (New-Object Text.UTF8Encoding($false)))
    try { icacls .env /inheritance:r /grant:r "$($env:USERNAME):F" | Out-Null } catch {}
}
function Read-Secret($Label) {
    $secure = Read-Host "$Label (hidden input, Enter to skip)" -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}
function Prompt-Secret($Label, $Key) {
    if (Get-EnvValue $Key) { Log "$Key already set - keeping it."; return }
    $value = Read-Secret $Label
    if ($value) { Set-EnvValue $Key $value; Log "$Key saved to local .env." }
    else { Log "Skipped $Key - you can add it to .env later." }
    $value = $null
}
function Prompt-ForKeys {
    if ($DryRun -or $NoPrompt -or $Yes -or [Console]::IsInputRedirected) {
        Log "Add your API keys to .env when ready (it stays on this machine only)."
        return
    }
    Log "Optional: enter your keys now. Input is hidden, Enter skips any step."
    Log "Keys go only into your local .env - never into Git or Docker images."
    $haveAi = $false
    foreach ($k in "OPENAI_API_KEY","ANTHROPIC_API_KEY","GOOGLE_API_KEY","GROQ_API_KEY") {
        if (Get-EnvValue $k) { $haveAi = $true }
    }
    if ($haveAi) { Log "An AI provider key is already set - keeping it." }
    else {
        Write-Host "Which AI provider do you use?"
        Write-Host "  1) OpenAI   2) Anthropic (Claude)   3) Google (Gemini)   4) Groq   Enter) skip / local Ollama"
        switch (Read-Host "Choose [1-4]") {
            "1" { Prompt-Secret "OpenAI API key" "OPENAI_API_KEY" }
            "2" { Prompt-Secret "Anthropic API key" "ANTHROPIC_API_KEY" }
            "3" { Prompt-Secret "Google API key" "GOOGLE_API_KEY" }
            "4" { Prompt-Secret "Groq API key" "GROQ_API_KEY" }
            default { Log "No AI key entered - add one to .env later, or run Ollama locally." }
        }
    }
    Prompt-Secret "WhatsApp owner number (digits with country code, e.g. 2010...)" "WHATSAPP_OWNER_NUMBER"
    Prompt-Secret "Telegram bot token" "TELEGRAM_BOT_TOKEN"
    Log "Done. Everything else is optional - see .env.example for more integrations."
}

function Ensure-EnvFile {
    if ($DryRun) { Write-Host "[dry-run] ensure .env exists; key prompts skipped in dry-run"; return }
    if (Test-Path .env) {
        Log ".env already exists - filled values will not be overwritten."
        Prompt-ForKeys
        return
    }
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
    Log "Created .env."
    Prompt-ForKeys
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
    if (-not (Test-Path requirements/base.txt)) {
        throw "requirements/base.txt not found. Run the Conda installer from a Rafiq checkout (Docker mode works without one)."
    }
    Ensure-EnvFile
    foreach ($d in "data", "logs", "outputs") {
        if (-not $DryRun) { New-Item -ItemType Directory -Force $d | Out-Null }
    }
    $exists = $false
    if (-not $DryRun) {
        $exists = (conda env list) -match "^$EnvName\s"
    }
    if (-not $CoreOnly -and (Test-Path requirements/environment.yml)) {
        if ($exists) { RunCmd @("conda", "env", "update", "-n", $EnvName, "-f", "requirements/environment.yml", "--prune") }
        else { RunCmd @("conda", "env", "create", "-f", "requirements/environment.yml") }
    } else {
        if (-not $exists) { RunCmd @("conda", "create", "-n", $EnvName, "python=3.11", "pip", "-y") }
        $lock = if ($CoreOnly) { "requirements/core.lock.txt" } else { "requirements/full.lock.txt" }
        if (Test-Path $lock) { RunCmd @("conda", "run", "-n", $EnvName, "python", "-m", "pip", "install", "-r", $lock) }
        elseif ($CoreOnly) { RunCmd @("conda", "run", "-n", $EnvName, "python", "-m", "pip", "install", "-r", "requirements/base.txt") }
        else { RunCmd @("conda", "run", "-n", $EnvName, "python", "-m", "pip", "install", "-r", "requirements/base.txt", "-r", "requirements/extra.txt") }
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
Log "Keys live only in your local .env. Edit it anytime, then restart Rafiq to apply changes."
