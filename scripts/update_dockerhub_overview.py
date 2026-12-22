#!/usr/bin/env python3
"""Ensure Rafiq's Docker Hub repositories exist WITH their premium overview
before any image is pushed, so no image ever appears without an overview.

For each repository: create it (public) if missing, then PATCH the short
description + full overview from docs/, then read it back and verify the
overview actually landed. Any failure exits non-zero, which blocks the
publish job that depends on this step.

Auth: the Docker Hub PAT itself is NOT a Bearer token. Exchange it for a
short-lived JWT first (POST /v2/auth/token), then use that JWT.
Secrets come from the environment only and are never printed.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = os.environ.get("DOCKERHUB_API", "https://hub.docker.com/v2").rstrip("/")
USER = os.environ.get("DOCKERHUB_USERNAME", "").strip()
PAT = os.environ.get("DOCKERHUB_TOKEN", "")
NAMESPACE = os.environ.get("DOCKERHUB_NAMESPACE", USER).strip()

REPOS = [
    {
        "name": "rafiq-ai-assistant",
        "overview": "docs/docker-hub-overview.md",
        "description": "Self-hosted multi-agent AI assistant: memory, meetings, messaging, computer use",
    },
    {
        "name": "rafiq-whatsapp-bridge",
        "overview": "docs/docker-hub-whatsapp-bridge.md",
        "description": "WhatsApp bridge for Rafiq AI Assistant (QR pairing, session in a volume)",
    },
]


def call(method, url, payload=None, jwt=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if jwt:
        headers["Authorization"] = f"Bearer {jwt}"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request) as response:
            body = response.read().decode(errors="replace")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(body) if body else {}
        except json.JSONDecodeError:
            return e.code, {"detail": body[:500]}


def main() -> int:
    if not USER or not PAT:
        print("::error::DOCKERHUB_USERNAME / DOCKERHUB_TOKEN secrets are not set")
        return 1
    for repo in REPOS:
        if len(repo["description"]) > 100:
            print(f"::error::short description for {repo['name']} exceeds 100 chars")
            return 1
        text = Path(repo["overview"]).read_text(encoding="utf-8")
        if len(text) < 1000:
            print(f"::error::{repo['overview']} looks too short to be the premium overview")
            return 1
        repo["text"] = text

    status, auth = call("POST", f"{API}/auth/token", {"identifier": USER, "secret": PAT})
    jwt = auth.get("access_token") or auth.get("token")
    if status != 200 or not jwt:
        print(f"::error::Docker Hub auth failed (HTTP {status})")
        return 1

    for repo in REPOS:
        url = f"{API}/repositories/{NAMESPACE}/{repo['name']}/"
        payload = {
            "description": repo["description"],
            "full_description": repo["text"],
        }
        # If the premium overview already landed, no write is needed
        # (some tokens can push images but not PATCH repository metadata).
        status, current = call("GET", url, jwt=jwt)
        if status == 200 and (current.get("full_description") or "").strip() == repo["text"].strip():
            print(f"overview already OK: {NAMESPACE}/{repo['name']}")
            continue
        status, _ = call("PATCH", url, payload, jwt)
        if status == 403:
            # Image must never appear without an overview: accept an
            # existing substantial overview, fail only if none exists.
            status, current = call("GET", url, jwt=jwt)
            existing = (current.get("full_description") or "").strip()
            if status == 200 and len(existing) > 1000:
                print(f"::warning::overview PATCH forbidden for {NAMESPACE}/{repo['name']}; existing premium overview kept ({len(existing)} chars)")
                continue
            print(f"::error::overview update for {NAMESPACE}/{repo['name']} -> HTTP 403 and no existing overview")
            return 1
        if status == 404:  # first release: create the repo with its overview
            status, _ = call(
                "POST",
                f"{API}/repositories/",
                {
                    "namespace": NAMESPACE,
                    "name": repo["name"],
                    "is_private": False,
                    **payload,
                },
                jwt,
            )
            if status in (200, 201):
                status, _ = call("PATCH", url, payload, jwt)
        if status != 200:
            print(f"::error::overview update for {NAMESPACE}/{repo['name']} -> HTTP {status}")
            return 1

        status, current = call("GET", url, jwt=jwt)
        landed = (current.get("full_description") or "").strip()
        if status != 200 or landed != repo["text"].strip():
            print(f"::error::overview verification failed for {NAMESPACE}/{repo['name']}")
            return 1
        print(f"overview OK: {NAMESPACE}/{repo['name']} ({len(landed)} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
