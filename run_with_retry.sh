#!/usr/bin/env bash
# Run the translation pipeline, retrying on parse errors ("СТОП: parse: ...").
# Usage: ./run_with_retry.sh [target_chapter]   (default: 1200)
# Env:   MAX_RETRIES (default 5), RETRY_DELAY seconds (default 5)

set -u
cd "$(dirname "$0")"

TARGET="${1:-2500}"
MAX_RETRIES="${MAX_RETRIES:-100}"
RETRY_DELAY="${RETRY_DELAY:-10}"
LOG="$(mktemp)"
trap 'rm -f "$LOG"' EXIT

attempt=0
while true; do
    attempt=$((attempt + 1))
    echo ">>> attempt $attempt (retries used: $((attempt - 1))/$MAX_RETRIES)"

    .venv/bin/python -m gu_pipeline run --to "$TARGET" 2>&1 | tee "$LOG"
    rc=${PIPESTATUS[0]}

    if [ "$rc" -eq 0 ]; then
        echo ">>> done"
        exit 0
    fi

    if ! grep -q 'СТОП: ' "$LOG"; then
        echo ">>> failed (exit $rc), not a parse error - not retrying" >&2
        exit "$rc"
    fi

    if [ "$attempt" -gt "$MAX_RETRIES" ]; then
        echo ">>> parse error persists after $MAX_RETRIES retries - giving up" >&2
        exit "$rc"
    fi

    echo ">>> parse error, retrying in ${RETRY_DELAY}s..." >&2
    sleep "$RETRY_DELAY"
done
