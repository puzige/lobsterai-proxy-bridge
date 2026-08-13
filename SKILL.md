---
name: lobsterai-proxy-bridge
description: Extracts the login credential (accessToken/refreshToken) from a local Youdao LobsterAI desktop app, verifies it against the official backend, registers it as an OpenAI-compatible provider in a self-hosted aggregator proxy (e.g. CLI Proxy API openai-compatibility), and registers the exposed models in a local agent's model config. Use when bridging LobsterAI models into your own proxy or client, rotating an expired token, or adding/removing models on the bridge.
license: MIT
---

# LobsterAI Proxy Bridge

Bridge the model capability of the **Youdao LobsterAI desktop app** (有道 LobsterAI) into your
own OpenAI-compatible aggregator proxy, then expose the models to local agents/clients.

## Architecture

```
Local agent / client
   │  /v1/chat/completions
   ▼
Aggregator proxy (e.g. CLI Proxy API)          ── openai-compatibility provider ──▶  https://lobsterai-server.youdao.com/api/proxy/v1
   │
   ▼
LobsterAI desktop app (optional, only for token refresh)
```

Key facts:

- The desktop app stores the login credential in a SQLite `kv` table:
  `~/Library/Application Support/LobsterAI/lobsterai.sqlite` → keys `auth_tokens` / `auth_user`.
- The app itself exposes a local forwarding proxy (`/api/proxy` prefix added to upstream),
  but you can call the official backend **directly**:
  `POST https://lobsterai-server.youdao.com/api/proxy/v1/chat/completions`
  with `Authorization: Bearer <accessToken>` plus the two business headers below.
- The backend is **streaming-only** (SSE). Non-stream requests must be aggregated by the
  aggregator/proxy layer.
- Tokens expire: `accessToken` ~30 days, `refreshToken` ~180 days. The desktop app refreshes
  automatically; a self-hosted bridge cannot refresh and needs a token rotation workflow.

Required business headers (reverse-engineered from the app bundle):

```
X-LobsterAI-Client-Capabilities: kimi-k3-agentic-v1,thinking-level-control-v1
X-LobsterAI-Client-Version: <app version, e.g. 2026.8.12>
```

## Setup

Requirements: Python 3.8+, `sqlite3`, `curl`. The scripts have no third-party dependencies.

```bash
# Optional: install into pi / Claude / Codex skill locations
ln -s "$PWD" ~/.pi/agent/skills/lobsterai-proxy-bridge
```

## Usage

All commands are read-only except the ones explicitly marked as mutating.

### 1. Extract the credential from the local desktop app

```bash
./scripts/extract-token.py
# prints JSON: {accessToken, refreshToken, uid, userId, expiresAt, ...}
# pass --show to print the full tokens (default: masked)
```

- `--sqlite <path>` overrides the sqlite path (default: the standard LobsterAI path).
- Exit code 1 if the app is not logged in.

### 2. Verify the token against the official backend (read-only, ~1 model call)

```bash
./scripts/verify-token.py --token "$ACCESS_TOKEN"
# prints HTTP status, model, reasoning length, final reply
```

- `--version <app-version>` defaults to the app version read from Info.plist (macOS) or `2026.8.12`.
- Uses `deepseek-v4-flash` and the exact headers the desktop app sends.

### 3. Register the provider in the aggregator proxy (MUTATING)

```bash
export LOBSTER_TOKEN="<accessToken>"          # or --token
./scripts/add-provider.py \
  --config /path/to/config.yaml \
  --name lobsterai \
  --base-url https://lobsterai-server.youdao.com/api/proxy/v1
```

- Backs up `config.yaml` to `config.yaml.bak-<provider>-<timestamp>` before editing.
- Inserts the provider block with the two business headers and the standard model set
  (`deepseek-v4-flash`, `deepseek-v4-pro`, `kimi-k3`, `glm-5.2`, `qwen3.8-max`).
- `--models a,b,c` to override the model set; `--thinking off` to omit thinking levels.
- Idempotent: refuses to run if the provider name already exists (edit the block instead).

Example target config (CLI Proxy API `openai-compatibility`):

```yaml
openai-compatibility:
  - name: lobsterai
    base-url: https://lobsterai-server.youdao.com/api/proxy/v1
    api-key-entries:
      - api-key: <accessToken>
    headers:
      X-LobsterAI-Client-Capabilities: "kimi-k3-agentic-v1,thinking-level-control-v1"
      X-LobsterAI-Client-Version: "2026.8.12"
    disable-cooling: true
    models:
      - name: deepseek-v4-flash
        alias: lobsterai/deepseek-v4-flash
```

### 4. Restart the aggregator and verify end-to-end

```bash
systemctl restart <aggregator-service>        # e.g. cliproxyapi
./scripts/check-upstream.sh \
  --base-url https://aggregator.example.com/v1 \
  --api-key "$AGGREGATOR_API_KEY" \
  --model lobsterai/deepseek-v4-flash
```

- Fails loudly if the model is missing from `/v1/models` or the chat probe errors.

### 5. Register the models in a local agent (pi)

Append to the `cpa`-style provider block in `~/.pi/agent/models.json`:

```json
{
  "id": "lobsterai/deepseek-v4-flash",
  "name": "DeepSeek V4 Flash (LobsterAI)",
  "reasoning": true,
  "input": ["text"],
  "contextWindow": 1000000,
  "maxTokens": 50000,
  "thinkingLevelMap": {
    "off": "none", "minimal": "minimal", "low": "low", "medium": "medium",
    "high": "high", "xhigh": "xhigh", "max": "max"
  }
}
```

Then restart the agent session so the new model IDs are picked up.

## Token rotation (every ~30 days)

The `accessToken` expires roughly monthly; the bridge cannot refresh it. Rotation workflow:

1. Open the LobsterAI desktop app once so it refreshes `auth_tokens` in the sqlite db.
2. Re-run `extract-token.py` and `verify-token.py`.
3. Update the aggregator `config.yaml` (replace `api-key`) and restart the service.
4. Re-verify with `check-upstream.sh`.

Consider a cron/launchd job that alerts when `expiresAt` is within 3 days.

## Caveats

- **Streaming only**: the official backend only serves SSE; non-streaming clients must be
  aggregated by the proxy layer.
- **Quota**: usage consumes the LobsterAI account's quota/credits (有道积分).
- **Business headers** are mandatory; requests without them are rejected.
- Do not commit tokens, and do not paste token values into tickets, prompts, or repos.

## References

- [architecture.md](references/architecture.md) — endpoint discovery, header provenance, security notes
