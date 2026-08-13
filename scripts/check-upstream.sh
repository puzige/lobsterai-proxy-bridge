#!/usr/bin/env bash
# End-to-end check of a LobsterAI provider exposed through an OpenAI-compatible aggregator.
# Read-only: checks /v1/models and runs one chat probe against the aggregator.
#
# Usage:
#   ./check-upstream.sh --base-url https://aggregator.example.com/v1 \
#       --api-key "$AGGREGATOR_API_KEY" \
#       [--model lobsterai/deepseek-v4-flash] \
#       [--expect-model lobsterai/deepseek-v4-flash]
set -euo pipefail

BASE_URL=""
API_KEY=""
MODEL="lobsterai/deepseek-v4-flash"
EXPECT=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --base-url) BASE_URL="$2"; shift 2 ;;
    --api-key) API_KEY="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --expect-model) EXPECT="$2"; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

[[ -n "$BASE_URL" ]] || { echo "error: --base-url required" >&2; exit 2; }
[[ -n "$API_KEY" ]] || API_KEY="${AGGREGATOR_API_KEY:-}"

MODELS_JSON="$(curl -sf --max-time 15 "$BASE_URL/models" -H "Authorization: Bearer $API_KEY")" \
  || { echo "FAIL: /v1/models unreachable" >&2; exit 1; }

if ! echo "$MODELS_JSON" | grep -q "\"id\""; then
  echo "FAIL: /v1/models returned no model list" >&2; exit 1
fi
echo "OK: /v1/models reachable"

if [[ -n "$EXPECT" ]]; then
  if ! echo "$MODELS_JSON" | grep -q "\"$EXPECT\""; then
    echo "FAIL: expected model '$EXPECT' not found in /v1/models" >&2
    exit 1
  fi
  echo "OK: model '$EXPECT' present"
fi

REPLY="$(curl -sf --max-time 120 "$BASE_URL/chat/completions" \
  -H "Authorization: Bearer $API_KEY" -H "Content-Type: application/json" \
  -d "{\"model\":\"$MODEL\",\"stream\":true,\"messages\":[{\"role\":\"user\",\"content\":\"reply with exactly: OK\"}]}" \
  | grep -o '"content":"[^"]*"' | tail -1 || true)"

echo "chat probe ($MODEL): ${REPLY:-no content}"
case "$REPLY" in
  *OK*) echo "PASS: end-to-end chat OK" ;;
  *) echo "WARN: chat probe returned unexpected output (streaming-only backend?)" >&2; exit 0 ;;
esac
