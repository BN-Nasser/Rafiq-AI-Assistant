#!/usr/bin/env python3
"""Container/installer health check for the Rafiq API.

Exit 0 only when GET /api/health answers HTTP 200. Uses the standard
library so it works in the slim image and in a bare Conda env.
"""
import os
import sys
import urllib.error
import urllib.request


def main() -> int:
    port = os.environ.get("RAFIQ_PORT", "8000")
    url = os.environ.get("RAFIQ_HEALTH_URL", f"http://127.0.0.1:{port}/api/health")
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    token = os.environ.get("API_TOKEN", "").strip()
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return 0 if response.status == 200 else 1
    except (urllib.error.URLError, OSError, ValueError):
        return 1


if __name__ == "__main__":
    sys.exit(main())
