#!/usr/bin/env bash
# Rafiq AI Assistant — installer (Linux/macOS)
#
# Run it with bash explicitly (safe from fish/zsh too):
#   bash install.sh                 interactive: choose Conda or Docker
#   bash install.sh --conda         Conda env "rafiq" (Python 3.11) + run
#   bash install.sh --docker        pull public images + run (no clone needed)
#   bash install.sh --help          all options
#
# The installer is idempotent: re-running updates in place, never
# overwrites an existing .env, and never deletes data or volumes.
set -euo pipefail

MODE=""
FULL=1
RUN=1
DRY_RUN=0
CHECK_ONLY=0
ASSUME_YES=0
NO_PROMPT=0
WITH_WHATSAPP=0
WITH_BROWSER=1
PROFILE=""
NAMESPACE="${RAFIQ_NAMESPACE:-bnnasser}"
TAG="${RAFIQ_TAG:-latest}"
PORT="${RAFIQ_PORT:-8000}"
ENV_NAME="rafiq"
HEALTH_TIMEOUT=180

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

log()  { printf '\033[1;34m[rafiq]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[rafiq]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[rafiq] ERROR:\033[0m %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Rafiq AI Assistant installer

Usage:
  bash install.sh [options]

Mode (choose one; interactive prompt when omitted):
  --conda             Install into a Conda environment named "rafiq"
  --docker            Pull public Docker images and run with Compose

Options:
  --full              Install core + optional feature packs (default)
  --core-only         Install core dependencies only (Conda mode)
  --with-whatsapp     Also start the WhatsApp bridge (Docker profile)
  --profile NAME      Extra Compose profile to enable (Docker mode)
  --skip-browser      Do not download Playwright Chromium (Conda mode)
  --no-run            Install only; do not start Rafiq
  --namespace NAME    Docker Hub namespace (default: bnnasser)
  --tag TAG           Image tag (default: latest; "full" adds Chromium)
  --port PORT         API port to check/report (default: 8000)
  --check             Report what is installed/configured, change nothing
  --dry-run           Print every command instead of running it
  --yes               Do not ask for confirmation (also skips key prompts)
  --no-prompt         Do not prompt for API keys (edit .env yourself)
  -h, --help          Show this help

Examples:
  bash install.sh --conda
  bash install.sh --docker --with-whatsapp
  bash install.sh --docker --tag full
  bash install.sh --check
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --conda) MODE="conda" ;;
    --docker) MODE="docker" ;;
    --full) FULL=1 ;;
    --core-only) FULL=0 ;;
    --with-whatsapp) WITH_WHATSAPP=1 ;;
    --profile) shift; PROFILE="${1:-}" ;;
    --skip-browser) WITH_BROWSER=0 ;;
    --no-run) RUN=0 ;;
    --namespace) shift; NAMESPACE="${1:-}" ;;
    --tag) shift; TAG="${1:-}" ;;
    --port) shift; PORT="${1:-}" ;;
    --check) CHECK_ONLY=1 ;;
    --dry-run) DRY_RUN=1 ;;
    --yes|-y) ASSUME_YES=1 ;;
    --no-prompt) NO_PROMPT=1 ;;
    -h|--help) usage; exit 0 ;;
    *) die "Unknown option: $1 (see --help)" ;;
  esac
  shift
done

run_cmd() {
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

have() { command -v "$1" >/dev/null 2>&1; }

find_conda() {
  local candidate
  for candidate in conda mamba micromamba \
      "$HOME/anaconda3/bin/conda" "$HOME/miniconda3/bin/conda" \
      "$HOME/miniconda/bin/conda" "/opt/conda/bin/conda"; do
    if have "$candidate" || [ -x "$candidate" ]; then
      printf '%s' "$candidate"
      return 0
    fi
  done
  return 1
}


# --- Easy, private API-key entry -------------------------------------
# Keys are typed hidden (read -s), written only into the local .env
# (chmod 600), never echoed, never logged, and never baked into the
# Docker image or committed to Git (.env is gitignored/dockerignored).
env_value() {
  # Print current value of $1 in .env (empty if missing). Never logged by caller.
  [ -f .env ] || return 0
  sed -n "s/^$1=//p" .env | head -n 1
}

set_env_value() {
  # set_env_value KEY VALUE — replace or append KEY=VALUE in .env.
  # Value passes via the environment, not argv, so it stays out of `ps`.
  local key="$1" tmp=".env.tmp.$$"
  ( umask 077
    RAFIQ_NEW_VALUE="$2" awk -v key="$key" '
      BEGIN { done = 0 }
      index($0, key "=") == 1 { print key "=" ENVIRON["RAFIQ_NEW_VALUE"]; done = 1; next }
      { print }
      END { if (!done) print key "=" ENVIRON["RAFIQ_NEW_VALUE"] }
    ' .env > "$tmp"
  )
  chmod 600 "$tmp" 2>/dev/null || true
  mv "$tmp" .env
  chmod 600 .env 2>/dev/null || true
}

prompt_secret() {
  # prompt_secret "Label" KEY — hidden input, Enter skips, filled values kept.
  local label="$1" key="$2" value=""
  if [ -n "$(env_value "$key")" ]; then
    log "$key already set — keeping it."
    return 0
  fi
  printf '%s (hidden input, Enter to skip): ' "$label"
  IFS= read -r -s value || value=""
  printf '\n'
  if [ -n "$value" ]; then
    set_env_value "$key" "$value"
    log "$key saved to local .env."
  else
    log "Skipped $key — you can add it to .env later."
  fi
  value=""
}

prompt_for_keys() {
  if [ "$DRY_RUN" -eq 1 ] || [ "$NO_PROMPT" -eq 1 ] || [ "$ASSUME_YES" -eq 1 ] || [ ! -t 0 ]; then
    log "Add your API keys to .env when ready (it stays on this machine only)."
    return 0
  fi
  printf '\n'
  log "Optional: enter your keys now. Input is hidden, Enter skips any step."
  log "Keys go only into your local .env (chmod 600) — never into Git or Docker images."

  local have_ai=0 k
  for k in OPENAI_API_KEY ANTHROPIC_API_KEY GOOGLE_API_KEY GROQ_API_KEY; do
    [ -n "$(env_value "$k")" ] && have_ai=1
  done
  if [ "$have_ai" -eq 1 ]; then
    log "An AI provider key is already set — keeping it."
  else
    printf 'Which AI provider do you use?\n'
    printf '  1) OpenAI   2) Anthropic (Claude)   3) Google (Gemini)   4) Groq   Enter) skip / local Ollama\n'
    printf 'Choose [1-4]: '
    local choice=""
    read -r choice || choice=""
    case "$choice" in
      1) prompt_secret "OpenAI API key" OPENAI_API_KEY ;;
      2) prompt_secret "Anthropic API key" ANTHROPIC_API_KEY ;;
      3) prompt_secret "Google API key" GOOGLE_API_KEY ;;
      4) prompt_secret "Groq API key" GROQ_API_KEY ;;
      *) log "No AI key entered — add one to .env later, or run Ollama locally." ;;
    esac
  fi

  prompt_secret "WhatsApp owner number (digits with country code, e.g. 2010...)" WHATSAPP_OWNER_NUMBER
  prompt_secret "Telegram bot token" TELEGRAM_BOT_TOKEN
  log "Done. Everything else is optional — see .env.example for more integrations."
}

ensure_env_file() {
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] ensure .env exists (chmod 600); key prompts skipped in dry-run\n'
    return 0
  fi
  if [ -f .env ]; then
    log ".env already exists — filled values will not be overwritten."
    chmod 600 .env 2>/dev/null || true
    prompt_for_keys
    return 0
  fi
  if [ -f .env.example ]; then
    cp .env.example .env
  else
    cat > .env <<'EOF'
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
EOF
  fi
  chmod 600 .env || true
  log "Created .env (chmod 600)."
  prompt_for_keys
}

wait_for_health() {
  local url="http://127.0.0.1:${PORT}/api/health"
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] poll %s for up to %ss\n' "$url" "$HEALTH_TIMEOUT"
    return 0
  fi
  log "Waiting for Rafiq at $url ..."
  local waited=0
  while [ "$waited" -lt "$HEALTH_TIMEOUT" ]; do
    if have curl && curl -fsS --max-time 3 "$url" >/dev/null 2>&1; then
      log "Rafiq is up: http://localhost:${PORT}"
      return 0
    fi
    if have python3 && RAFIQ_PORT="$PORT" python3 scripts/healthcheck.py 2>/dev/null; then
      log "Rafiq is up: http://localhost:${PORT}"
      return 0
    fi
    sleep 3
    waited=$((waited + 3))
  done
  warn "Health check did not pass within ${HEALTH_TIMEOUT}s."
  warn "Check the logs, then open http://localhost:${PORT} manually."
  return 1
}

check_report() {
  log "Rafiq install check (no changes will be made)"
  printf '  directory : %s\n' "$SCRIPT_DIR"
  printf '  .env      : %s\n' "$([ -f .env ] && echo present || echo missing)"
  if conda_bin="$(find_conda)"; then
    printf '  conda     : %s\n' "$conda_bin"
    if "$conda_bin" env list 2>/dev/null | awk '{print $1}' | grep -qx "$ENV_NAME"; then
      printf '  env %-6s: present\n' "$ENV_NAME"
    else
      printf '  env %-6s: not created yet\n' "$ENV_NAME"
    fi
  else
    printf '  conda     : not found\n'
  fi
  if have docker; then
    printf '  docker    : %s\n' "$(docker --version 2>/dev/null || echo present)"
    if docker compose version >/dev/null 2>&1; then
      printf '  compose   : %s\n' "$(docker compose version --short 2>/dev/null || echo v2)"
    else
      printf '  compose   : NOT available (need Compose v2)\n'
    fi
  else
    printf '  docker    : not found\n'
  fi
  printf '  images    : %s/rafiq-ai-assistant:%s\n' "$NAMESPACE" "$TAG"
  printf '              %s/rafiq-whatsapp-bridge:%s\n' "$NAMESPACE" "$TAG"
}

install_conda() {
  local conda_bin
  if ! conda_bin="$(find_conda)"; then
    if [ "$DRY_RUN" -eq 1 ]; then conda_bin="conda"; else
      die "Conda not found. Install Miniconda/Anaconda, or use --docker."
    fi
  fi
  [ -f requirements/base.txt ] || die "requirements/base.txt not found. Run the Conda installer from a Rafiq checkout (Docker mode works without one)."

  ensure_env_file
  run_cmd mkdir -p data logs outputs

  local env_exists=0
  if [ "$DRY_RUN" -eq 0 ] && "$conda_bin" env list 2>/dev/null | awk '{print $1}' | grep -qx "$ENV_NAME"; then
    env_exists=1
  fi

  if [ "$FULL" -eq 1 ] && [ -f requirements/environment.yml ]; then
    if [ "$env_exists" -eq 1 ]; then
      log "Updating Conda environment '$ENV_NAME' from requirements/environment.yml ..."
      run_cmd "$conda_bin" env update -n "$ENV_NAME" -f requirements/environment.yml --prune
    else
      log "Creating Conda environment '$ENV_NAME' from requirements/environment.yml ..."
      run_cmd "$conda_bin" env create -f requirements/environment.yml
    fi
  else
    if [ "$env_exists" -eq 0 ]; then
      log "Creating Conda environment '$ENV_NAME' (Python 3.11) ..."
      run_cmd "$conda_bin" create -n "$ENV_NAME" python=3.11 pip -y
    else
      log "Conda environment '$ENV_NAME' already exists — reusing it."
    fi
    local lock="requirements/core.lock.txt"
    [ "$FULL" -eq 1 ] && lock="requirements/full.lock.txt"
    if [ -f "$lock" ]; then
      log "Installing pinned dependencies from $lock ..."
      run_cmd "$conda_bin" run -n "$ENV_NAME" python -m pip install -r "$lock"
    else
      warn "$lock not found; falling back to bounded requirements files."
      if [ "$FULL" -eq 1 ]; then
        run_cmd "$conda_bin" run -n "$ENV_NAME" python -m pip install -r requirements/base.txt -r requirements/extra.txt
      else
        run_cmd "$conda_bin" run -n "$ENV_NAME" python -m pip install -r requirements/base.txt
      fi
    fi
  fi

  log "Verifying the environment (pip check + import smoke test) ..."
  run_cmd "$conda_bin" run -n "$ENV_NAME" python -m pip check
  if [ -f scripts/check_install.py ]; then
    if [ "$FULL" -eq 1 ]; then
      run_cmd "$conda_bin" run -n "$ENV_NAME" python scripts/check_install.py --full
    else
      run_cmd "$conda_bin" run -n "$ENV_NAME" python scripts/check_install.py
    fi
  fi

  if [ "$FULL" -eq 1 ] && [ "$WITH_BROWSER" -eq 1 ]; then
    log "Installing Playwright Chromium (computer-use browser) ..."
    run_cmd "$conda_bin" run -n "$ENV_NAME" python -m playwright install chromium \
      || warn "Chromium download failed; computer-use will stay off until you run: conda run -n $ENV_NAME python -m playwright install chromium"
  fi

  if [ "$RUN" -eq 0 ]; then
    log "Install complete. Start Rafiq with:"
    printf '  conda activate %s && python graph/main.py\n' "$ENV_NAME"
    printf '  # or the existing launcher: bash run\n'
    return 0
  fi

  if [ ! -f config/SETUP_COMPLETE.json ] && [ -t 0 ] && [ "$DRY_RUN" -eq 0 ]; then
    log "First run: starting the setup wizard ..."
    "$conda_bin" run --no-capture-output -n "$ENV_NAME" python graph/setup.py || true
  fi

  log "Starting Rafiq in the background (logs/rafiq-installer.log) ..."
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] nohup %s run --no-capture-output -n %s python graph/main.py > logs/rafiq-installer.log 2>&1 &\n' "$conda_bin" "$ENV_NAME"
  else
    mkdir -p logs
    nohup "$conda_bin" run --no-capture-output -n "$ENV_NAME" \
      python graph/main.py > logs/rafiq-installer.log 2>&1 &
    printf '%s\n' "$!" > rafiq-installer.pid
    log "PID $(cat rafiq-installer.pid). Stop it with: kill \$(cat rafiq-installer.pid)"
  fi
  wait_for_health || warn "See logs/rafiq-installer.log for the startup error."
}

write_standalone_compose() {
  # Docker mode must work for downloaders who only have this script:
  # no source checkout, just the public images.
  log "No docker-compose.yml here — writing a standalone one (public images only)."
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] write standalone docker-compose.yml for %s/*:%s\n' "$NAMESPACE" "$TAG"
    return 0
  fi
  cat > docker-compose.yml <<EOF
# Rafiq AI Assistant — standalone Compose (generated by install.sh)
# Public images, no login needed. Data lives in named volumes.
name: rafiq
services:
  api:
    image: ${NAMESPACE}/rafiq-ai-assistant:${TAG}
    restart: unless-stopped
    env_file:
      - path: .env
        required: false
    environment:
      - DATABASE_URL=\${DATABASE_URL:-sqlite:///./data/rafiq.db}
      - REDIS_URL=\${REDIS_URL:-redis://redis:6379/0}
      - CHROMA_HOST=\${CHROMA_HOST:-chroma}
    ports:
      - "${PORT}:8000"
      - "127.0.0.1:3001:3001"
    volumes:
      - rafiq-data:/app/data
      - rafiq-logs:/app/logs
      - rafiq-outputs:/app/outputs
    healthcheck:
      test: ["CMD", "python", "scripts/healthcheck.py"]
      interval: 30s
      timeout: 10s
      start_period: 60s
      retries: 3
  whatsapp:
    profiles: ["whatsapp"]
    image: ${NAMESPACE}/rafiq-whatsapp-bridge:${TAG}
    restart: unless-stopped
    network_mode: "service:api"
    depends_on: [api]
    env_file:
      - path: .env
        required: false
    environment:
      - WHATSAPP_SERVICE_PORT=\${WHATSAPP_SERVICE_PORT:-3001}
    volumes:
      - whatsapp-session:/app/.wwebjs_auth
      - whatsapp-cache:/app/.wwebjs_cache
      - rafiq-data:/app/data
  redis:
    profiles: ["workers", "full"]
    image: redis:7-alpine
    restart: unless-stopped
    command: redis-server --appendonly yes
    volumes: [redis-data:/data]
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 5
  worker:
    profiles: ["workers"]
    image: ${NAMESPACE}/rafiq-ai-assistant:${TAG}
    restart: unless-stopped
    command: celery -A workers.celery_app worker --loglevel=info
    env_file:
      - path: .env
        required: false
    environment:
      - REDIS_URL=\${REDIS_URL:-redis://redis:6379/0}
    volumes:
      - rafiq-data:/app/data
      - rafiq-logs:/app/logs
      - rafiq-outputs:/app/outputs
    depends_on:
      redis:
        condition: service_healthy
volumes:
  rafiq-data:
  rafiq-logs:
  rafiq-outputs:
  whatsapp-session:
  whatsapp-cache:
  redis-data:
EOF
}

install_docker() {
  if ! have docker && [ "$DRY_RUN" -eq 0 ]; then
    die "Docker not found. Install Docker Engine/Desktop, or use --conda."
  fi
  if [ "$DRY_RUN" -eq 0 ]; then
    docker compose version >/dev/null 2>&1 || die "Docker Compose v2 not available (docker compose version failed)."
    docker info >/dev/null 2>&1 || die "Docker daemon is not reachable. Start Docker and re-run."
  fi

  ensure_env_file
  [ -f docker-compose.yml ] || write_standalone_compose

  local profiles=()
  [ "$WITH_WHATSAPP" -eq 1 ] && profiles+=(--profile whatsapp)
  [ -n "$PROFILE" ] && profiles+=(--profile "$PROFILE")

  export RAFIQ_NAMESPACE="$NAMESPACE" RAFIQ_TAG="$TAG"
  log "Pulling ${NAMESPACE}/rafiq-ai-assistant:${TAG} (public image, no login needed) ..."
  run_cmd docker compose ${profiles[@]+"${profiles[@]}"} pull api
  if [ "$WITH_WHATSAPP" -eq 1 ]; then
    run_cmd docker compose ${profiles[@]+"${profiles[@]}"} pull whatsapp
  fi

  if [ "$RUN" -eq 0 ]; then
    log "Images pulled. Start Rafiq with:"
    printf '  docker compose %sup -d\n' "${profiles[*]:+${profiles[*]} }"
    return 0
  fi

  log "Starting Rafiq ..."
  run_cmd docker compose ${profiles[@]+"${profiles[@]}"} up -d
  if ! wait_for_health; then
    warn "Recent container logs:"
    [ "$DRY_RUN" -eq 0 ] && docker compose ${profiles[@]+"${profiles[@]}"} logs --tail=50 api || true
    die "Rafiq did not become healthy. Fix the error above and re-run (safe to repeat)."
  fi
  log "Stop it with: docker compose down   (data volumes are kept)"
  if [ "$WITH_WHATSAPP" -eq 1 ]; then
    log "WhatsApp: watch for the QR code with: docker compose logs -f whatsapp"
  fi
}

if [ "$CHECK_ONLY" -eq 1 ]; then
  check_report
  exit 0
fi

if [ -z "$MODE" ]; then
  if [ -t 0 ]; then
    printf '\nHow do you want to install Rafiq?\n'
    printf '  1) Docker  — pull the public images and run (recommended, no clone needed)\n'
    printf '  2) Conda   — environment "rafiq" with Python 3.11 (needs this checkout)\n'
    printf 'Choose [1/2]: '
    read -r choice
    case "$choice" in
      1) MODE="docker" ;;
      2) MODE="conda" ;;
      *) die "Please choose 1 or 2." ;;
    esac
  else
    die "No mode given and no terminal for the menu. Use --conda or --docker."
  fi
fi

if [ "$ASSUME_YES" -eq 0 ] && [ -t 0 ] && [ "$DRY_RUN" -eq 0 ]; then
  printf 'Install Rafiq via %s in %s? [y/N] ' "$MODE" "$SCRIPT_DIR"
  read -r answer
  case "$answer" in
    y|Y|yes|YES) ;;
    *) log "Cancelled."; exit 0 ;;
  esac
fi

case "$MODE" in
  conda) install_conda ;;
  docker) install_docker ;;
  *) die "Unknown mode: $MODE" ;;
esac

log "Done. Web UI: http://localhost:${PORT}"
log "Keys live only in your local .env. Edit it anytime, then restart Rafiq to apply changes."
