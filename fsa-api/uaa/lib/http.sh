#!/usr/bin/env bash
# lib/http.sh — HTTP response helpers for adapter scripts
#
# Adapter scripts write their response to stdout. These helpers format
# the output correctly for shell2http, webhook, and CGI backends.
#
# Usage:
#   source lib/http.sh
#   respond_json 200 '{"status":"ok"}'
#   respond_text 404 "not found"
#   respond_error 500 "adapter failed"

[[ -n "${_UAA_HTTP_LOADED:-}" ]] && return 0
_UAA_HTTP_LOADED=1

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/log.sh"

# UAA_BACKEND is set by server/start.sh; default to shell2http format
UAA_BACKEND="${UAA_BACKEND:-shell2http}"

# curl wrapper: keep authentication header values out of process arguments.
curl() {
  local -a _uaa_args=() _uaa_files=()
  local _arg _header _name _lower _file _status=0
  while (($#)); do
    _arg="$1"
    shift
    if [[ "$_arg" == "-H" || "$_arg" == "--header" ]]; then
      if (($# == 0)); then _uaa_args+=("$_arg"); break; fi
      _header="$1"
      shift
      _name="${_header%%:*}"
      _lower="${_name,,}"
      case "$_lower" in
        authorization|proxy-authorization|x-api-key|x-auth-token|x-access-token|private-token)
          local _clean_header
          _clean_header="$(printf '%s' "$_header" | tr -d '\r\n')"
          if [[ "$_header" != "$_clean_header" || ${#_header} -gt 8192 ]]; then
            printf '%s\n' "uaa: refusing malformed authentication header" >&2
            return 2
          fi
          _file="$(mktemp "${TMPDIR:-/tmp}/uaa-auth-header.XXXXXX")" || return 2
          chmod 600 "$_file" || { rm -f -- "$_file"; return 2; }
          if ! printf '%s\n' "$_header" > "$_file"; then rm -f -- "$_file"; return 2; fi
          _uaa_files+=("$_file")
          _uaa_args+=("$_arg" "@$_file")
          ;;
        *) _uaa_args+=("$_arg" "$_header") ;;
      esac
    else
      _uaa_args+=("$_arg")
    fi
  done
  command curl "${_uaa_args[@]}" || _status=$?
  if ((${#_uaa_files[@]})); then rm -f -- "${_uaa_files[@]}"; fi
  return "$_status"
}

# respond_json STATUS BODY
respond_json() {
  local status="${1:-200}" body="${2:-}"
  [[ -n "$body" ]] || body="{}"
  _emit_response "$status" "application/json" "$body"
}

# respond_text STATUS BODY
respond_text() {
  local status="${1:-200}" body="${2:-}"
  _emit_response "$status" "text/plain" "$body"
}

# respond_error STATUS MESSAGE
respond_error() {
  local status="${1:-500}" msg="${2:-internal error}"
  respond_json "$status" "{\"error\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$msg")}"
}

# respond_stream — write chunked lines (for streaming adapters)
respond_stream() {
  # shell2http supports streaming via -form flag; just write to stdout
  while IFS= read -r line; do
    echo "$line"
  done
}

_emit_response() {
  local status="$1" content_type="$2" body="$3"
  case "$UAA_BACKEND" in
    cgi)
      # CGI: emit HTTP headers then body
      printf 'Status: %s\r\nContent-Type: %s\r\n\r\n%s\n' \
        "$status" "$content_type" "$body"
      ;;
    shell2http|webhook|*)
      # shell2http/webhook: just emit body; status via exit code convention
      # shell2http supports X-Status header for non-200
      if [[ "$status" != "200" ]]; then
        printf 'X-Status: %s\n' "$status" >&2
      fi
      printf '%s\n' "$body"
      ;;
  esac
}

# auth_check — fail-closed bearer/API-key check for direct adapter entry points.
# HTTP routes marked auth: true are withheld by uaa-merge-routes.py until every
# server backend has a verified pre-handler authentication middleware.
auth_check() {
  local configured="${UAA_AUTH:-}"
  if [[ ${#configured} -lt 32 || ${#configured} -gt 4096 ]]; then
    respond_error 503 "protected operation unavailable: authentication is not securely configured"
    exit 0
  fi

  local provided="${HTTP_AUTHORIZATION:-${HTTP_X_API_KEY:-}}"
  if [[ "$provided" == "Bearer "* ]]; then
    provided="${provided#Bearer }"
  fi
  if [[ -z "$provided" || ${#provided} -gt 4096 ]]; then
    respond_error 401 "unauthorized"
    exit 0
  fi

  if UAA_EXPECTED="$configured" UAA_PROVIDED="$provided" python3 - <<'PYEOF'
import hmac, os, sys
sys.exit(0 if hmac.compare_digest(
    os.environ.get("UAA_EXPECTED", ""),
    os.environ.get("UAA_PROVIDED", ""),
) else 1)
PYEOF
  then
    return 0
  fi

  respond_error 401 "unauthorized"
  exit 0
}

# json_field KEY JSON — extract a field from a JSON string
json_field() {
  local key="$1" json="$2"
  echo "$json" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('$key',''))" 2>/dev/null
}
\n'* || "$_header" == *
# respond_json STATUS BODY
respond_json() {
  local status="${1:-200}" body="${2:-}"
  [[ -n "$body" ]] || body="{}"
  _emit_response "$status" "application/json" "$body"
}

# respond_text STATUS BODY
respond_text() {
  local status="${1:-200}" body="${2:-}"
  _emit_response "$status" "text/plain" "$body"
}

# respond_error STATUS MESSAGE
respond_error() {
  local status="${1:-500}" msg="${2:-internal error}"
  respond_json "$status" "{\"error\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$msg")}"
}

# respond_stream — write chunked lines (for streaming adapters)
respond_stream() {
  # shell2http supports streaming via -form flag; just write to stdout
  while IFS= read -r line; do
    echo "$line"
  done
}

_emit_response() {
  local status="$1" content_type="$2" body="$3"
  case "$UAA_BACKEND" in
    cgi)
      # CGI: emit HTTP headers then body
      printf 'Status: %s\r\nContent-Type: %s\r\n\r\n%s\n' \
        "$status" "$content_type" "$body"
      ;;
    shell2http|webhook|*)
      # shell2http/webhook: just emit body; status via exit code convention
      # shell2http supports X-Status header for non-200
      if [[ "$status" != "200" ]]; then
        printf 'X-Status: %s\n' "$status" >&2
      fi
      printf '%s\n' "$body"
      ;;
  esac
}

# auth_check — fail-closed bearer/API-key check for direct adapter entry points.
# HTTP routes marked auth: true are withheld by uaa-merge-routes.py until every
# server backend has a verified pre-handler authentication middleware.
auth_check() {
  local configured="${UAA_AUTH:-}"
  if [[ ${#configured} -lt 32 || ${#configured} -gt 4096 ]]; then
    respond_error 503 "protected operation unavailable: authentication is not securely configured"
    exit 0
  fi

  local provided="${HTTP_AUTHORIZATION:-${HTTP_X_API_KEY:-}}"
  if [[ "$provided" == "Bearer "* ]]; then
    provided="${provided#Bearer }"
  fi
  if [[ -z "$provided" || ${#provided} -gt 4096 ]]; then
    respond_error 401 "unauthorized"
    exit 0
  fi

  if UAA_EXPECTED="$configured" UAA_PROVIDED="$provided" python3 - <<'PYEOF'
import hmac, os, sys
sys.exit(0 if hmac.compare_digest(
    os.environ.get("UAA_EXPECTED", ""),
    os.environ.get("UAA_PROVIDED", ""),
) else 1)
PYEOF
  then
    return 0
  fi

  respond_error 401 "unauthorized"
  exit 0
}

# json_field KEY JSON — extract a field from a JSON string
json_field() {
  local key="$1" json="$2"
  echo "$json" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('$key',''))" 2>/dev/null
}
\r'* || ${#_header} -gt 8192 ]]; then
            printf '%s\n' "uaa: refusing malformed authentication header" >&2
            return 2
          fi
          _file="$(mktemp "${TMPDIR:-/tmp}/uaa-auth-header.XXXXXX")" || return 2
          chmod 600 "$_file" || { rm -f -- "$_file"; return 2; }
          if ! printf '%s\n' "$_header" > "$_file"; then rm -f -- "$_file"; return 2; fi
          _uaa_files+=("$_file")
          _uaa_args+=("$_arg" "@$_file")
          ;;
        *) _uaa_args+=("$_arg" "$_header") ;;
      esac
    else
      _uaa_args+=("$_arg")
    fi
  done
  command curl "${_uaa_args[@]}" || _status=$?
  if ((${#_uaa_files[@]})); then rm -f -- "${_uaa_files[@]}"; fi
  return "$_status"
}

# respond_json STATUS BODY
respond_json() {
  local status="${1:-200}" body="${2:-}"
  [[ -n "$body" ]] || body="{}"
  _emit_response "$status" "application/json" "$body"
}

# respond_text STATUS BODY
respond_text() {
  local status="${1:-200}" body="${2:-}"
  _emit_response "$status" "text/plain" "$body"
}

# respond_error STATUS MESSAGE
respond_error() {
  local status="${1:-500}" msg="${2:-internal error}"
  respond_json "$status" "{\"error\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$msg")}"
}

# respond_stream — write chunked lines (for streaming adapters)
respond_stream() {
  # shell2http supports streaming via -form flag; just write to stdout
  while IFS= read -r line; do
    echo "$line"
  done
}

_emit_response() {
  local status="$1" content_type="$2" body="$3"
  case "$UAA_BACKEND" in
    cgi)
      # CGI: emit HTTP headers then body
      printf 'Status: %s\r\nContent-Type: %s\r\n\r\n%s\n' \
        "$status" "$content_type" "$body"
      ;;
    shell2http|webhook|*)
      # shell2http/webhook: just emit body; status via exit code convention
      # shell2http supports X-Status header for non-200
      if [[ "$status" != "200" ]]; then
        printf 'X-Status: %s\n' "$status" >&2
      fi
      printf '%s\n' "$body"
      ;;
  esac
}

# auth_check — fail-closed bearer/API-key check for direct adapter entry points.
# HTTP routes marked auth: true are withheld by uaa-merge-routes.py until every
# server backend has a verified pre-handler authentication middleware.
auth_check() {
  local configured="${UAA_AUTH:-}"
  if [[ ${#configured} -lt 32 || ${#configured} -gt 4096 ]]; then
    respond_error 503 "protected operation unavailable: authentication is not securely configured"
    exit 0
  fi

  local provided="${HTTP_AUTHORIZATION:-${HTTP_X_API_KEY:-}}"
  if [[ "$provided" == "Bearer "* ]]; then
    provided="${provided#Bearer }"
  fi
  if [[ -z "$provided" || ${#provided} -gt 4096 ]]; then
    respond_error 401 "unauthorized"
    exit 0
  fi

  if UAA_EXPECTED="$configured" UAA_PROVIDED="$provided" python3 - <<'PYEOF'
import hmac, os, sys
sys.exit(0 if hmac.compare_digest(
    os.environ.get("UAA_EXPECTED", ""),
    os.environ.get("UAA_PROVIDED", ""),
) else 1)
PYEOF
  then
    return 0
  fi

  respond_error 401 "unauthorized"
  exit 0
}

# json_field KEY JSON — extract a field from a JSON string
json_field() {
  local key="$1" json="$2"
  echo "$json" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('$key',''))" 2>/dev/null
}
