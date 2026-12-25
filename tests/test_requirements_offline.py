"""Every module the code imports must be installable from a requirements file.

Scans all non-vendored source (top-level and lazy imports), maps each import
root to its pip package, and asserts it is covered by requirements/base.txt or
requirements/extra.txt, or is on the documented known-missing list.
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDORED = ("agents/file_agent/tools/libs", "desktop_ui")  # desktop_ui ships its own requirements/base.txt
LOCAL = {"agents", "api", "config", "database", "external", "graph", "core",
         "integrations", "services", "ui", "utils", "run", "sitecustomize", "tests", "conftest"}
MODULE_TO_DIST = {
    "yaml": "pyyaml", "dotenv": "python-dotenv", "docx": "python-docx",
    "multipart": "python-multipart", "sse_starlette": "sse-starlette",
    "duckduckgo_search": "duckduckgo-search", "newspaper": "newspaper3k",
    "tavily": "tavily-python", "fitz": "pymupdf",
    "sentence_transformers": "sentence-transformers", "edge_tts": "edge-tts",
    "faster_whisper": "faster-whisper", "bs4": "beautifulsoup4",
    "langchain_core": "langchain-core", "langchain_community": "langchain-community",
    "langchain_openai": "langchain-openai", "langchain_google_genai": "langchain-google-genai",
    "langchain_anthropic": "langchain-anthropic", "langchain_ollama": "langchain-ollama",
    "PIL": "pillow", "cv2": "opencv-python-headless", "dateutil": "python-dateutil",
    "googleapiclient": "google-api-python-client", "google_auth_oauthlib": "google-auth-oauthlib",
    "google": "google-api-python-client", "infinity": "infinity-emb",
    "pyannote": "pyannote.audio", "sklearn": "scikit-learn", "slack_bolt": "slack-bolt",
    "roman_numbers": "roman-numbers", "discord": "discord.py", "packaging": "packaging",
    "websockets": "websockets", "pynvml": "pynvml",
}
KNOWN_MISSING = {
    "workers": "celery app package, not in this repo; the import is lazy and optional",
    "supertonic": "optional TTS engine with no public pip package; lazy import with a guard",
}


def dists(req_file):
    out = set()
    for line in (ROOT / req_file).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.add(re.split(r"[<>=!~;\[ ]", line)[0].strip().lower())
    return out


def imported_modules():
    mods = set()
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith(VENDORED) or rel.startswith("tests/") or "__pycache__" in rel:
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                mods.add(n.module.split(".")[0])
    return mods


def test_all_imports_are_covered():
    covered = {MODULE_TO_DIST.get(d, d) for d in dists("requirements/base.txt") | dists("requirements/extra.txt")}
    stdlib = set(sys.stdlib_module_names)
    missing = sorted(m for m in imported_modules()
                     if m not in stdlib and m not in LOCAL
                     and MODULE_TO_DIST.get(m, m) not in covered
                     and m not in KNOWN_MISSING)
    assert not missing, f"imports with no installable package: {missing}"


def test_core_requirements_include_the_startup_path():
    # pandas/redis/sqlalchemy/docker/celery are imported on live app paths
    core = dists("requirements/base.txt")
    for pkg in ("sqlalchemy", "pandas", "redis", "docker", "celery", "langchain-core"):
        assert pkg in core, f"{pkg} missing from requirements/base.txt"


def test_docker_lock_carries_pytorch_cpu_index():
    # torch==...+cpu exists only on the PyTorch CPU index. The lock's own
    # --index-url line makes pip ignore the Dockerfile's --extra-index-url,
    # so the extra index must live inside the lock file itself; without it
    # the Docker build fails resolving torch (v1.1.1 publish).
    lines = (ROOT / "requirements/docker.lock.txt").read_text(encoding="utf-8").splitlines()
    assert "--extra-index-url https://download.pytorch.org/whl/cpu" in lines
    assert any(line.startswith("torch==") and line.endswith("+cpu") for line in lines)
