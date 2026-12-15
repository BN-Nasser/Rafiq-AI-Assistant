"""One place that knows where services.env lives and how to write it safely.

The integration setup page used to write credentials to
config/routes/envs/services.env, a file nothing reads: the app loads
config/envs/services.env. Saving "succeeded" while the integration stayed
unconfigured, and the value only worked until the next restart because the
handler also set os.environ for the running process.
"""
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVICES_ENV_PATH = REPO_ROOT / "config" / "envs" / "services.env"


def env_path():
    """The services.env file the rest of the app actually loads."""
    return Path(SERVICES_ENV_PATH)


def read_values(path=None):
    """Current key/value pairs, without comments or blank lines."""
    path = Path(path or env_path())
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def write_values(updates, path=None):
    """Merge updates into the env file, keeping every other line as it was.

    Returns the list of keys written. Raises ValueError for a key that is not a
    usable environment name, or a value that would break the file.
    """
    path = Path(path or env_path())

    clean = {}
    for key, value in (updates or {}).items():
        name = str(key).strip()
        if not name or not name.replace("_", "").isalnum() or name[:1].isdigit():
            raise ValueError(f"Invalid environment key: {key!r}")
        text = "" if value is None else str(value).strip()
        if "\n" in text or "\r" in text:
            raise ValueError(f"Value for {name} must be a single line")
        clean[name] = text

    if not clean:
        return []

    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    remaining = dict(clean)
    written = []
    out = []
    for line in lines:
        stripped = line.strip()
        target = stripped[len("export "):] if stripped.startswith("export ") else stripped
        key = target.split("=", 1)[0].strip() if "=" in target else None
        if key and key in remaining:
            out.append(f"{key}={remaining.pop(key)}")
            written.append(key)
        else:
            out.append(line)
    for key, value in remaining.items():
        out.append(f"{key}={value}")
        written.append(key)

    path.write_text("\n".join(out) + "\n", encoding="utf-8")

    for key in written:
        os.environ[key] = clean[key]
    return written
