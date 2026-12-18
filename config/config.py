import os
import json
import tempfile
from pathlib import Path

# `python-dotenv` is optional at runtime; provide a tiny fallback parser
try:
    from dotenv import dotenv_values
except Exception:
    def dotenv_values(path):
        vals = {}
        try:
            with open(path, encoding='utf-8') as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    if '=' in line:
                        k, v = line.split('=', 1)
                        vals[k.strip()] = v.strip().strip('"').strip("'")
        except FileNotFoundError:
            return {}
        return vals

BASE_DIR = Path(__file__).resolve().parent.parent
ENVS_DIR = BASE_DIR / "config" / "envs"
CONFIG_JSON = BASE_DIR / "config" / "config.json"

# Active profile name (defaults to gemma if not set)
ACTIVE_PROFILE = "gemma"

# Profiles that are NOT user-selectable models (infra/services configs)
_EXCLUDED_PROFILES = {"services"}


def detect_provider_from_profile(profile: dict) -> str:
    """Auto-detect the API provider from the profile's base_url and client_type.
    
    Returns one of: 'local', 'gemini', 'groq', 'openai', 'anthropic'
    """
    base_url = (profile.get("base_url") or "").lower()
    client_type = (profile.get("client_type") or "").lower()
    api_key = profile.get("api_key") or ""

    # Local Ollama
    if client_type == "local" or "localhost:11434" in base_url:
        return "local"
    # Gemini
    if "generativelanguage.googleapis.com" in base_url:
        return "gemini"
    # Groq
    if "api.groq.com" in base_url or api_key.startswith("gsk_"):
        return "groq"
    # Anthropic
    if "api.anthropic.com" in base_url or api_key.startswith("sk-ant-"):
        return "anthropic"
    # OpenAI
    if "api.openai.com" in base_url or api_key.startswith("sk-"):
        return "openai"
    # Fallback
    if client_type == "api":
        return "openai"  # generic OpenAI-compatible
    return "local"


def get_available_models() -> list[str]:
    """Returns a list of available model profiles (e.g. ['qwen', 'phi3', 'grok']).
    Excludes infrastructure profiles like 'services'."""
    if not ENVS_DIR.exists():
        return []
    
    models = []
    for file in os.listdir(ENVS_DIR):
        if file.endswith(".env") and not file.endswith(".example"):
            name = file.replace(".env", "")
            if name not in _EXCLUDED_PROFILES:
                models.append(name)
    return sorted(models)


def _read_profile_env(name: str) -> dict:
    """Read an env profile and return parsed config dict."""
    env_file = ENVS_DIR / f"{name}.env"
    if not env_file.exists():
        return {
            "api_key": "ollama",
            "base_url": "http://localhost:11434/v1",
            "model_name": "qwen2.5:3b-instruct-q5_K_M",
            "client_type": "local"
        }
    
    env_vars = dotenv_values(env_file)
    
    return {
        "api_key": env_vars.get("OPENAI_API_KEY", env_vars.get("GOOGLE_API_KEY",
                  env_vars.get("GEMINI_API_KEY", env_vars.get("LLM_API_KEY", "")))),
        "base_url": env_vars.get("BASE_URL", env_vars.get("LLM_BASE_URL", "")),
        "model_name": env_vars.get("MODEL_NAME", env_vars.get("LLM_MODEL", "")),
        "client_type": env_vars.get("CLIENT_TYPE", "api")
    }


def _write_config_json(config: dict) -> None:
    """Replace config.json in one step.

    It holds the model mode, provider, task routing and the API key. Writing it
    in place meant an interrupted write left it truncated, and every later
    start failed to read the app's own config.
    """
    CONFIG_JSON.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        dir=str(CONFIG_JSON.parent),
        prefix=f".{CONFIG_JSON.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, CONFIG_JSON)
        tmp = ""
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def load_model_profile(name: str, force: bool = False) -> None:
    """Sets the active model profile and updates config.json + ModelRouter.

    A profile that could not be written to config.json is not switched: the
    next start reads the file, so the model would silently revert while the
    switch had been reported as done.
    """
    global ACTIVE_PROFILE
    if name == ACTIVE_PROFILE and not force:
        return
    
    available = get_available_models()
    if name not in available:
        raise ValueError(f"Model profile '{name}' not found. Available: {available}")

    previous_profile = ACTIVE_PROFILE
    ACTIVE_PROFILE = name
    
    # Read the profile to determine provider and model
    profile = _read_profile_env(name)
    provider = detect_provider_from_profile(profile)
    model_name = profile.get("model_name", "")
    api_key = profile.get("api_key", "")
    
    # Determine mode based on provider
    if provider == "local":
        mode = "local_only"
    else:
        mode = "api_only"
    
    # Update config.json so ModelRouter picks up the change
    try:
        if CONFIG_JSON.exists():
            with open(CONFIG_JSON, encoding="utf-8") as f:
                config = json.load(f)
        else:
            config = {}
        config.setdefault("model_config", {})

        config["model_config"]["mode"] = mode
        config["model_config"]["api_provider"] = provider if provider != "local" else config["model_config"].get("api_provider", "gemini")
        
        if provider == "local":
            config["model_config"]["local_model"] = model_name
            # Set all tasks to local
            for task in config["model_config"].get("task_routing", {}):
                config["model_config"]["task_routing"][task] = "local"
        else:
            config["model_config"]["api_model"] = model_name
            config["model_config"]["api_provider"] = provider
            config["model_config"]["api_key"] = api_key
            # Set all tasks to api
            for task in config["model_config"].get("task_routing", {}):
                config["model_config"]["task_routing"][task] = "api"
        
        _write_config_json(config)
    except Exception as e:
        ACTIVE_PROFILE = previous_profile
        raise RuntimeError(
            f"Could not save config.json for profile '{name}': {e}"
        ) from e

    # The file is on disk; the rest only affects this running process.
    try:
        # Also inject env vars for the new profile
        _inject_profile_env(name)

        # Force-reload the ModelRouter singleton (clear cached LLM instances)
        try:
            from utils.model_router import reload_model_router
            reload_model_router()
        except ImportError:
            pass
    except Exception as e:
        print(f"[Config] Warning: profile '{name}' was saved but this process could not reload it: {e}")

    print(f"[Config] Switched to profile '{name}' (provider={provider}, model={model_name})")


def _inject_profile_env(name: str) -> None:
    """Inject a profile's env variables into os.environ."""
    env_file = ENVS_DIR / f"{name}.env"
    if not env_file.exists():
        return
    with open(env_file, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, val = line.split('=', 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                os.environ[key] = val


def get_active_profile_name() -> str:
    return ACTIVE_PROFILE


# Auto-inject services on import
_inject_profile_env("services")

def get_active_profile() -> dict:
    """Reads the current active profile .env file and returns its config."""
    return _read_profile_env(ACTIVE_PROFILE)

def get_config() -> dict:
    """Reads and returns the main config.json file."""
    if not CONFIG_JSON.exists():
        return {}
    with open(CONFIG_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def get_data_dir() -> Path:
    """Returns the base data directory for Rafiq."""
    data_dir = BASE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir

def get_reports_dir() -> Path:
    """Returns the reports directory."""
    d = get_data_dir() / "reports"
    d.mkdir(parents=True, exist_ok=True)
    return d

def get_chroma_dir() -> Path:
    """Returns the chroma database directory."""
    d = get_data_dir() / "chroma_db"
    d.mkdir(parents=True, exist_ok=True)
    return d

def get_uploads_dir() -> Path:
    """Returns the file uploads directory."""
    d = get_data_dir() / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d
