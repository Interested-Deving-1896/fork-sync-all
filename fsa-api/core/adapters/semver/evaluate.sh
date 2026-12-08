#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../../lib/fsa-adapter.sh"
body="$(cat)"
if [[ -z "$body" ]]; then
  result='{"schema_version":1,"status":"error","decision":"blocked_invalid_input","error":{"code":"invalid_policy_input","message":"request body must be a JSON object"}}'
  status=400
else
  set +e
  result="$(printf '%s' "$body" | python3 "$_FSA_ROOT/scripts/semver_policy.py")"
  status=$?
  set -e
  [[ "$status" -eq 0 ]] && status=200 || status=400
fi
if [[ "${UAA_BACKEND:-shell2http}" == "cgi" ]]; then
  printf 'Status: %s\r\nContent-Type: application/json\r\n\r\n%s\n' "$status" "$result"
else
  [[ "$status" == "200" ]] || printf 'X-Status: %s\n' "$status" >&2
  printf '%s\n' "$result"
fi
