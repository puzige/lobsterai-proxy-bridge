#!/usr/bin/env python3
"""Verify a LobsterAI access token against the official Youdao backend.

Read-only (consumes ~1 model call of the account's quota).

Usage:
  ./verify-token.py --token <accessToken> [--version <app-version>] [--model <model>]
  LOBSTER_TOKEN=<accessToken> ./verify-token.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_ENDPOINT = "https://lobsterai-server.youdao.com/api/proxy/v1/chat/completions"
DEFAULT_MODEL = "deepseek-v4-flash"
CAPABILITIES = "kimi-k3-agentic-v1,thinking-level-control-v1"

APP_INFO_PLIST = Path("/Applications/LobsterAI.app/Contents/Info.plist")


def app_version() -> str:
    """Best-effort read of the desktop app version; fall back to a stable default."""
    try:
        import plistlib
        with APP_INFO_PLIST.open("rb") as f:
            plist = plistlib.load(f)
        return str(plist.get("CFBundleShortVersionString") or "2026.8.12")
    except Exception:
        return "2026.8.12"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--token", default=os.environ.get("LOBSTER_TOKEN", ""), help="access token")
    ap.add_argument("--version", default=app_version(), help="X-LobsterAI-Client-Version")
    ap.add_argument("--model", default=DEFAULT_MODEL, help="model id to test with")
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="chat completions endpoint")
    args = ap.parse_args()

    if not args.token:
        print("error: --token (or LOBSTER_TOKEN env) is required", file=sys.stderr)
        return 1

    body = json.dumps({
        "model": args.model,
        "stream": True,
        "messages": [{"role": "user", "content": "reply with exactly: OK"}],
    }).encode()
    headers = {
        "Authorization": f"Bearer {args.token}",
        "Content-Type": "application/json",
        "X-LobsterAI-Client-Capabilities": CAPABILITIES,
        "X-LobsterAI-Client-Version": args.version,
        "Accept": "text/event-stream",
    }
    req = urllib.request.Request(args.endpoint, data=body, headers=headers, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=90)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:400]
        print(f"FAIL: HTTP {e.code}: {detail}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"FAIL: {type(e).__name__}: {e}", file=sys.stderr)
        return 1

    content: list[str] = []
    reasoning_len = 0
    for line in resp.read().decode("utf-8", errors="replace").splitlines():
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if payload == "[DONE]":
            break
        try:
            chunk = json.loads(payload)
            delta = chunk["choices"][0].get("delta", {})
            if delta.get("content"):
                content.append(delta["content"])
            reasoning_len += len(delta.get("reasoning_content") or "")
        except (json.JSONDecodeError, KeyError, IndexError):
            continue

    print(f"OK: HTTP {resp.status} | model={args.model} | reasoning_chars={reasoning_len}")
    print(f"reply: {''.join(content)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
