#!/usr/bin/env python3
"""Extract the Youdao LobsterAI login credential from the desktop app's SQLite store.

Read-only. Prints a JSON object with token metadata (tokens masked unless --show).

Usage:
  ./extract-token.py [--sqlite <path>] [--show]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

DEFAULT_SQLITE = Path.home() / "Library/Application Support/LobsterAI/lobsterai.sqlite"


def redact(value: str) -> str:
    return value[:12] + "..." if len(value) > 24 else value


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sqlite", default=str(DEFAULT_SQLITE), help="path to lobsterai.sqlite")
    ap.add_argument("--show", action="store_true", help="print full tokens (default: masked)")
    args = ap.parse_args()

    db_path = Path(args.sqlite)
    if not db_path.exists():
        print(f"error: sqlite store not found at {db_path}", file=sys.stderr)
        return 1

    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error as e:
        print(f"error: cannot open sqlite store: {e}", file=sys.stderr)
        return 1

    def kv(key: str) -> dict | None:
        row = con.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        if not row:
            return None
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return None

    tokens = kv("auth_tokens")
    user = kv("auth_user")
    if not tokens or not tokens.get("accessToken"):
        print("error: no auth_tokens found (desktop app not logged in?)", file=sys.stderr)
        return 1

    out = {
        "accessToken": tokens.get("accessToken", ""),
        "refreshToken": tokens.get("refreshToken", ""),
        "user": user or {},
        "source": str(db_path),
    }
    if args.show:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        masked = dict(out)
        masked["accessToken"] = redact(masked["accessToken"])
        masked["refreshToken"] = redact(masked["refreshToken"])
        print(json.dumps(masked, ensure_ascii=False, indent=2))
        print("# re-run with --show to emit full tokens", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
