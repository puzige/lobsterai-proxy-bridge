# Architecture

How the LobsterAI → aggregator bridge works, and where each fact comes from.

## 1. Credential storage

The desktop app (Electron) persists its login in a SQLite database:

```
~/Library/Application Support/LobsterAI/lobsterai.sqlite
```

Table `kv` (key → JSON value):

| key | contents |
|---|---|
| `auth_tokens` | `{"accessToken": "<JWT>", "refreshToken": "<JWT>"}` |
| `auth_user` | `{"userId", "yid", "nickname", ...}` |

The app refreshes `auth_tokens` on login and on 401 during use, so simply opening the
app re-arms a fresh token for extraction.

## 2. The local forwarding proxy

The Electron main process runs an in-process HTTP server ("OpenClawTokenProxy") that:

1. Listens on a **random local port** (`listen(0, ...)`, e.g. `60355`).
2. Prefixes every incoming path with `/api/proxy` and forwards to the official backend:
   `POST {serverBaseUrl}/api/proxy/v1/chat/completions`.
3. Sends `Authorization: Bearer <accessToken>` plus two business headers.
4. On HTTP 401, refreshes via `refreshToken` and retries once.

The local port is not stable; never hardcode it. Call the official backend directly instead.

## 3. Official endpoints (from the app bundle)

| Purpose | URL |
|---|---|
| Chat completions (prod) | `https://lobsterai-server.youdao.com/api/proxy/v1/chat/completions` |
| Chat completions (test) | `https://lobsterai-server.inner.youdao.com/api/proxy/v1/chat/completions` |
| Portal / web | `https://lobsterai.youdao.com` |
| Update check | `https://api-overmind.youdao.com/openapi/get/luna/hardware/lobsterai/prod/update` |

`LOBSTER_SERVER_BASE_URL` env overrides the base URL in dev builds.

## 4. Mandatory business headers

Reverse-engineered from `dist-electron/main.js` (`buildUpstreamRequestHeaders`):

```
X-LobsterAI-Client-Capabilities: kimi-k3-agentic-v1,thinking-level-control-v1
X-LobsterAI-Client-Version: <app version, e.g. 2026.8.12>
```

`Content-Type: application/json` and `Authorization: Bearer <accessToken>` are also required.
Requests without the capability header are rejected.

## 5. Streaming-only backend

The backend only serves SSE (`text/event-stream`), including `reasoning_content` deltas.
`stream: false` requests are rejected (`code 11101: Non-stream chat request is not
currently supported`). Aggregators that proxy this provider must therefore support
streaming passthrough and, for non-streaming clients, SSE aggregation.

## 6. Token lifecycle

| token | lifetime | refreshable by bridge |
|---|---|---|
| `accessToken` | ~30 days | no (desktop app only) |
| `refreshToken` | ~180 days | no |

The bridge is therefore a **static-credential** integration: rotation requires re-extracting
from the desktop app. Monitor `expiresAt` and alert ~3 days before expiry.

## 7. Aggregator integration (CLI Proxy API)

The `openai-compatibility` provider block:

```yaml
- name: lobsterai
  base-url: https://lobsterai-server.youdao.com/api/proxy/v1
  api-key-entries:
    - api-key: <accessToken>          # sent as Bearer upstream
  headers:
    X-LobsterAI-Client-Capabilities: "kimi-k3-agentic-v1,thinking-level-control-v1"
    X-LobsterAI-Client-Version: "2026.8.12"
  disable-cooling: true
  models:
    - name: deepseek-v4-flash
      alias: lobsterai/deepseek-v4-flash
      thinking:
        levels: [minimal, low, medium, high, xhigh, max, auto]
```

Use a unique alias prefix (e.g. `lobsterai/...`) so model names do not collide with other
providers. After editing, restart the aggregator service and run
`scripts/check-upstream.sh`.

## 8. Security notes

- Tokens are bearer credentials; treat them like passwords. Never commit them.
- The sqlite store is mode-0600 by the app; keep it that way.
- The capability header advertises `kimi-k3-agentic-v1` — the backend may gate agentic
  features behind it. Only send it if the aggregator actually supports the feature.
- Quota is account-level (有道积分); heavy use depletes it and triggers 401/429s.
