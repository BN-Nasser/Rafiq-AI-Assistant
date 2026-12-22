#!/usr/bin/env python3
"""Run only Telegram polling (Docker `telegram` profile).

graph/main.py starts API + Telegram + bridges together; in Compose the
api service already runs the API, so this entrypoint runs just the
Telegram long-polling loop from the same image. Requires
TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_USERS in .env (fail-closed:
no allowlist = all messages ignored).
"""
import asyncio
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def load_config() -> dict:
    path = BASE_DIR / "config" / "config.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"channels": {"telegram": True}}


def main() -> int:
    if not os.environ.get("TELEGRAM_BOT_TOKEN"):
        print("TELEGRAM_BOT_TOKEN is not set; telegram profile idle.",
              file=sys.stderr)
        return 1
    from graph.main import start_telegram_polling

    asyncio.run(start_telegram_polling(load_config()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
