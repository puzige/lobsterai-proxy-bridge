#!/usr/bin/env python3
"""Register a LobsterAI openai-compatibility provider in an aggregator proxy config.

MUTATING: backs up the target config first, then inserts the provider block.
Idempotent: refuses to run when the provider name already exists.

Usage:
  LOBSTER_TOKEN=<accessToken> ./add-provider.py \
    --config /path/to/config.yaml \
    --name lobsterai \
    --base-url https://lobsterai-server.youdao.com/api/proxy/v1 \
    [--models deepseek-v4-flash,deepseek-v4-pro,kimi-k3,glm-5.2,qwen3.8-max] \
    [--alias-prefix lobsterai] \
    [--client-version 2026.8.12] \
    [--no-thinking]
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

CAPABILITIES = "kimi-k3-agentic-v1,thinking-level-control-v1"
THINKING_LEVELS = ["minimal", "low", "medium", "high", "xhigh", "max", "auto"]

# model -> (input modalities)
DEFAULT_MODELS = {
    "deepseek-v4-flash": ["text"],
    "deepseek-v4-pro": ["text"],
    "kimi-k3": ["text", "image"],
    "glm-5.2": ["text"],
    "qwen3.8-max": ["text", "image"],
}


def render_models(ids: list[str], alias_prefix: str, thinking: bool) -> list[str]:
    lines: list[str] = []
    for mid in ids:
        name = mid.split("/")[-1]
        alias = f"{alias_prefix}/{name}"
        lines.append(f"      - name: {name}")
        lines.append(f"        alias: {alias}")
        if DEFAULT_MODELS.get(name) and "image" in DEFAULT_MODELS[name]:
            lines.append("        image: true")
        if thinking:
            lines.append("        thinking:")
            lines.append("          levels:")
            for lvl in THINKING_LEVELS:
                lines.append(f"            - {lvl}")
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True, help="path to aggregator config.yaml")
    ap.add_argument("--name", default="lobsterai", help="provider name")
    ap.add_argument("--base-url", default="https://lobsterai-server.youdao.com/api/proxy/v1")
    ap.add_argument("--token", default=os.environ.get("LOBSTER_TOKEN", ""))
    ap.add_argument("--client-version", default="2026.8.12")
    ap.add_argument("--alias-prefix", default="lobsterai")
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS.keys()),
                    help="comma-separated upstream model names")
    ap.add_argument("--no-thinking", action="store_true", help="omit thinking level config")
    args = ap.parse_args()

    if not args.token:
        print("error: --token or LOBSTER_TOKEN env is required", file=sys.stderr)
        return 1

    cfg = Path(args.config)
    if not cfg.exists():
        print(f"error: config not found: {cfg}", file=sys.stderr)
        return 1
    src = cfg.read_text()
    if f"name: {args.name}" in src:
        print(f"error: provider '{args.name}' already exists in {cfg}; edit it instead", file=sys.stderr)
        return 1

    # anchor: insert right before the last top-level list item of openai-compatibility,
    # or before the first line that starts a sibling top-level key.
    lines = src.splitlines()
    anchor_idx = None
    for i, line in enumerate(lines):
        if line.startswith("  - name: ") and i > 0:
            anchor_idx = i
            break
    if anchor_idx is None:
        print("error: could not locate an openai-compatibility list item to anchor to", file=sys.stderr)
        return 1

    models = render_models(
        [m.strip() for m in args.models.split(",") if m.strip()],
        args.alias_prefix,
        not args.no_thinking,
    )
    block_lines = [
        f"  - name: {args.name}",
        f"    base-url: {args.base_url}",
        "    api-key-entries:",
        f"      - api-key: {args.token}",
        "    headers:",
        f'      X-LobsterAI-Client-Capabilities: "{CAPABILITIES}"',
        f'      X-LobsterAI-Client-Version: "{args.client_version}"',
        "    disable-cooling: true",
        "    models:",
    ] + models

    ts = time.strftime("%Y%m%d%H%M%S")
    backup = cfg.with_name(f"{cfg.name}.bak-{args.name}-{ts}")
    shutil.copy(cfg, backup)
    print(f"backup: {backup}")

    new_lines = lines[:anchor_idx] + block_lines + ["", ""] + lines[anchor_idx:]
    cfg.write_text("\n".join(new_lines))

    # validate YAML if available
    try:
        import yaml  # type: ignore
        yaml.safe_load(cfg.read_text())
        print("validated: config parses as YAML")
    except ImportError:
        print("warn: PyYAML not installed, skipped validation")
    except Exception as e:  # noqa: BLE001
        print(f"error: YAML validation failed: {e}", file=sys.stderr)
        return 1

    print(f"added provider '{args.name}' -> {args.base_url}")
    print("next: restart the aggregator service, then run check-upstream.sh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
