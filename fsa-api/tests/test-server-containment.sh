#!/usr/bin/env bash
# Verify FSA API refuses network binds until route auth is verified.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

expect_rejected() {
  local label="$1"
  shift
  local output
  if output="$(env -u GH_TOKEN "$@" bash fsa-api/server/fsa-start.sh 2>&1)"; then
    echo "ERROR: $label unexpectedly accepted" >&2
    exit 1
  fi
  if ! grep -q "refusing non-loopback bind" <<<"$output"; then
    echo "ERROR: $label failed for an unexpected reason:" >&2
    printf '%s\n' "$output" >&2
    exit 1
  fi
}

expect_rejected "non-loopback environment bind" FSA_HOST=0.0.0.0
output="$(env -u GH_TOKEN FSA_HOST=127.0.0.1 bash fsa-api/server/fsa-start.sh --host 192.0.2.10 2>&1)" || status=$?
if [[ "${status:-0}" -eq 0 ]] || ! grep -q "refusing non-loopback bind" <<<"$output"; then
  echo "ERROR: non-loopback command-line override was not rejected:" >&2
  printf '%s\\n' "$output" >&2
  exit 1
fi

for host in 127.0.0.1 localhost ::1; do
  output="$(env -u GH_TOKEN FSA_HOST="$host" bash fsa-api/server/fsa-start.sh 2>&1 || true)"
  if ! grep -q "GH_TOKEN is required" <<<"$output"; then
    echo "ERROR: loopback host '$host' did not pass the bind guard:" >&2
    printf '%s\n' "$output" >&2
    exit 1
  fi
done

echo "FSA API loopback containment: ok"
