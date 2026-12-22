#!/usr/bin/env python3
"""Smoke-check a Rafiq install without needing API keys or services.

Verifies the Python version and imports the packages the boot path
needs. Optional feature packs are reported, not fatal, unless
--full is given. Exit code 0 means the core install is usable.
"""
import argparse
import importlib
import sys

CORE = [
    "fastapi", "uvicorn", "dotenv", "pydantic", "sse_starlette",
    "langgraph", "openai", "groq", "chromadb", "numpy", "httpx",
    "requests", "yaml", "sqlalchemy", "pandas", "apscheduler",
    "celery", "redis", "rich",
]
EXTRA = [
    "cv2", "playwright", "googleapiclient", "discord", "slack_bolt",
    "spotipy", "aiohttp", "websockets", "sklearn", "nltk", "tiktoken",
    "anthropic", "psutil", "mss", "plotly", "flower",
]


def check(names):
    missing = []
    for name in names:
        try:
            importlib.import_module(name)
        except Exception as exc:  # import errors and broken binaries alike
            missing.append(f"{name} ({type(exc).__name__}: {exc})")
    return missing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true",
                        help="treat missing optional packages as failure")
    args = parser.parse_args()

    version = sys.version_info
    print(f"Python {version.major}.{version.minor}.{version.micro} ({sys.executable})")
    if (version.major, version.minor) != (3, 11):
        print("WARNING: Rafiq is tested on Python 3.11; other versions may break.")

    core_missing = check(CORE)
    if core_missing:
        print("MISSING core packages:")
        for item in core_missing:
            print(f"  - {item}")
        return 1
    print(f"Core packages OK ({len(CORE)} imports)")

    extra_missing = check(EXTRA)
    if extra_missing:
        label = "MISSING" if args.full else "Optional packages not installed"
        print(f"{label}:")
        for item in extra_missing:
            print(f"  - {item}")
        return 1 if args.full else 0
    print(f"Optional packages OK ({len(EXTRA)} imports)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
