#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"
body="$(request_body)"
if [[ -z "$body" ]]; then respond_error 400 "request body must be a JSON object"; exit 0; fi
set +e
result="$(printf '%s' "$body" | python3 "$_FSA_ROOT/scripts/semver_policy.py")"
status=$?
set -e
if [[ "$status" -eq 0 ]]; then respond_json 200 "$result"; else respond_json 400 "$result"; fi
