#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$REPO_ROOT/lib/adapter.sh"
body="$(request_body)"
if [[ -z "$body" ]]; then respond_error 400 "request body must be a JSON object"; exit 0; fi
set +e
result="$(printf '%s' "$body" | python3 "$REPO_ROOT/lib/semver.py" --json)"
status=$?
set -e
if [[ "$status" -eq 0 ]]; then respond_json 200 "$result"; else respond_json 400 "$result"; fi
