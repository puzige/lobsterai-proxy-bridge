# LobsterAI Proxy Bridge

Bridge the model capability of the **Youdao LobsterAI desktop app** into your own
OpenAI-compatible aggregator proxy (e.g. [CLI Proxy API](https://github.com/cli-proxy-api)
`openai-compatibility`), then expose the models to local agents and clients.

Works as an [Agent Skills](https://agentskills.io/specification) package: drop the directory
into `~/.pi/agent/skills/`, `~/.claude/skills/`, or `~/.codex/skills/` and your agent can
extract the credential, verify it, wire up the proxy, and rotate it when it expires.

## What it does

```
Local agent / client
   │  /v1/chat/completions
   ▼
Aggregator proxy (openai-compatibility) ──▶ https://lobsterai-server.youdao.com/api/proxy/v1
```

- **Extract** the login credential (`accessToken` / `refreshToken`) from the desktop app's
  SQLite store (`~/Library/Application Support/LobsterAI/lobsterai.sqlite`, `kv` table).
- **Verify** the token directly against the official backend with the exact business headers
  the app sends.
- **Register** it as an OpenAI-compatible provider in your aggregator config (CLI Proxy API
  `openai-compatibility`), with backup + idempotency.
- **Check** the whole chain end-to-end and **rotate** the token when it expires.

## Quick start

```bash
# 1. extract (masked by default)
./scripts/extract-token.py --show > /tmp/lobster.json

# 2. verify against the official backend (read-only)
./scripts/verify-token.py --token "$(jq -r .accessToken /tmp/lobster.json)"

# 3. register in the aggregator (MUTATING; backs up config first)
LOBSTER_TOKEN="$(jq -r .accessToken /tmp/lobster.json)" \
  ./scripts/add-provider.py --config /opt/aggregator/config.yaml

# 4. restart the aggregator, then check end-to-end
systemctl restart aggregator
./scripts/check-upstream.sh --base-url https://aggregator.example.com/v1 \
  --api-key "$AGGREGATOR_API_KEY" --expect-model lobsterai/deepseek-v4-flash
```

## Scripts

| Script | Effect |
|---|---|
| `scripts/extract-token.py` | read-only; dumps token metadata from the desktop sqlite store |
| `scripts/verify-token.py` | read-only; one chat probe against the official backend |
| `scripts/add-provider.py` | MUTATING; inserts an `openai-compatibility` provider block (with backup) |
| `scripts/check-upstream.sh` | read-only; `/v1/models` + chat probe through the aggregator |

All scripts are dependency-free (Python 3.8+ / bash / curl).

## Default model set

`deepseek-v4-flash`, `deepseek-v4-pro`, `kimi-k3` (multimodal), `glm-5.2`, `qwen3.8-max`
(override with `--models`). Upstream thinking levels: `minimal/low/medium/high/xhigh/max/auto`.

## Notes & caveats

- The official backend is **streaming-only** (SSE); non-streaming clients must be aggregated
  by the proxy layer.
- The `accessToken` expires roughly every 30 days (`refreshToken` ~180 days). The desktop app
  refreshes automatically, but a self-hosted bridge cannot — plan a rotation job.
- Usage consumes the LobsterAI account's quota (有道积分).
- The two business headers (`X-LobsterAI-Client-Capabilities`,
  `X-LobsterAI-Client-Version`) are mandatory.
- **Never commit tokens.** Keep them in env vars / secret stores.

## License

MIT
