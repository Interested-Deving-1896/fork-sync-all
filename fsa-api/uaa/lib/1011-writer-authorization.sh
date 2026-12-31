#!/usr/bin/env bash
# lib/1011-writer-authorization.sh — centralized #1011 writer-boundary gate.
#
# This tranche deliberately supports plan-only requests and fails closed for
# every live operation. It does not accept caller-supplied authorization claims,
# environment overrides, bearer tokens, or mutable policy files as proof of a
# verified immutable #1011 decision.
[[ -n "${_UAA_1011_WRITER_AUTH_LOADED:-}" ]] && return 0
_UAA_1011_WRITER_AUTH_LOADED=1

# uaa_1011_writer_gate WRITER_ID true|false
#   true  -> emit a non-sensitive plan-only result; never call a provider.
#   false -> emit 403; live execution remains unavailable until a separately
#            reviewed immutable-decision verifier is integrated here.
uaa_1011_writer_gate() {
  local writer="${1:-}" dry_run="${2:-true}"
  if [[ -z "$writer" ]]; then
    respond_error 500 "writer identifier is required"
    return 0
  fi
  case "$dry_run" in
    true)
      respond_json 200 "$(python3 - "$writer" <<'PY'
import json, sys
print(json.dumps({
    "ok": True,
    "action": "plan_only",
    "writer": sys.argv[1],
    "live_execution": False,
    "authorization": "not_integrated",
}, sort_keys=True))
PY
)"
      ;;
    false)
      respond_error 403 "live writer operation denied: verified immutable #1011 authorization is not integrated at this boundary"
      ;;
    *)
      respond_error 400 "invalid dry_run; expected boolean true or false"
      ;;
  esac
}

# uaa_1011_writer_gate_json WRITER_ID REQUEST_JSON
# Parses dry_run strictly (default true) from a JSON object and delegates to
# the single centralized gate. Invalid/non-object input fails closed.
uaa_1011_writer_gate_json() {
  local writer="${1:-}" request_json="${2:-}" dry_run
  if ! dry_run="$(printf '%s' "$request_json" | python3 -c '
import json, sys
try:
    value = json.load(sys.stdin)
except Exception:
    raise SystemExit(2)
if not isinstance(value, dict):
    raise SystemExit(2)
dry_run = value.get("dry_run", True)
if not isinstance(dry_run, bool):
    raise SystemExit(2)
print("true" if dry_run else "false")
')"; then
    respond_error 400 "request body must be a JSON object with an optional boolean dry_run"
    return 0
  fi
  uaa_1011_writer_gate "$writer" "$dry_run"
}
