#!/usr/bin/env bash
# scripts/includes/quota-snapshot.sh — lightweight quota pre-flight + snapshot
#
# Replaces the duplicated inline quota pre-flight block that appears in ~47
# workflows. Provides a single function that:
#
#   1. Reads current GitHub REST core quota (1 API call)
#   2. Writes remaining/reset/skip to GITHUB_OUTPUT (for step conditionals)
#   3. Optionally writes a compact snapshot to a repo Actions variable
#      (QUOTA_SNAPSHOT) so downstream workflows can read it without an API call
#   4. Optionally writes a quota status line to GITHUB_STEP_SUMMARY
#
# Usage in a workflow step:
#
#   - name: Quota pre-flight
#     id: quota
#     env:
#       GH_TOKEN: ${{ secrets.SYNC_TOKEN }}
#       MIN_QUOTA: "1000"          # optional — default 500
#       QUOTA_WRITE_VAR: "true"    # optional — write repo variable
#       QUOTA_REPO: ${{ github.repository }}  # required if QUOTA_WRITE_VAR=true
#     run: |
#       source scripts/includes/quota-snapshot.sh
#       quota_snapshot
#
#   Then gate subsequent steps with:
#     if: steps.quota.outputs.skip == 'false'
#
# IMPORTANT: actions/checkout@v7 must run BEFORE this step.
# This script sources time_format.py via a path relative to BASH_SOURCE[0].
# Without checkout the file does not exist on the runner and the source call
# fails with "No such file or directory". The time_format.py calls have inline
# fallbacks (datetime.utcfromtimestamp) so timezone display degrades gracefully
# when the file is missing, but the script itself must be present first.
#
# GITHUB_OUTPUT keys written:
#   remaining   — integer, current core remaining
#   reset_ts    — unix timestamp of next reset
#   reset_time  — human-readable reset time (HH:MM UTC, 24h)
#   reset_time_12 — human-readable reset time (12h with AM/PM)
#   reset_display — full dual-format world-timezone display string
#   skip        — "true" if remaining < MIN_QUOTA, else "false"
#
# Repo variable written (when QUOTA_WRITE_VAR=true):
#   QUOTA_SNAPSHOT — JSON: {"remaining":N,"reset":T,
#                           "reset_time":"HH:MM UTC",       ← 24h
#                           "reset_time_12":"H:MM AM/PM UTC", ← 12h
#                           "reset_display":"...",           ← full world display
#                           "reset_zones":{...},             ← per-zone dict
#                           "workflow":"NAME","run_id":N,"ts":"ISO8601"}
#   Downstream workflows read this via ${{ vars.QUOTA_SNAPSHOT }} with zero
#   API calls. Useful for chained workflows to know quota state at handoff.
#
# Environment variables (all optional except GH_TOKEN):
#   GH_TOKEN          — GitHub PAT (required)
#   MIN_QUOTA         — skip threshold (default: 500)
#   QUOTA_WRITE_VAR   — "true" to write QUOTA_SNAPSHOT repo variable (default: false)
#   QUOTA_REPO        — owner/repo for variable write (default: $GITHUB_REPOSITORY)
#   QUOTA_SILENT      — "true" to suppress stdout log lines (default: false)
#
# Token requirements for QUOTA_WRITE_VAR=true:
#   Classic PAT  — needs `repo` scope (already required by most workflows here)
#   Fine-grained — needs `variables: write` repository permission
#
# If the write fails (wrong scope, token too restricted, network error) the
# function logs a warning to stderr and returns 0 — the workflow continues
# normally. QUOTA_SNAPSHOT simply won't be updated for that run.
# Downstream workflows reading ${{ vars.QUOTA_SNAPSHOT }} will see the last
# successfully written value (or empty string on first run).
#
# The workflow file must also declare the permission:
#   permissions:
#     variables: write
# Without this declaration GitHub will reject the API call with 403 even if
# the token has the right scope.
#
# Guard against double-sourcing
[[ -n "${_QUOTA_SNAPSHOT_LOADED:-}" ]] && return 0
_QUOTA_SNAPSHOT_LOADED=1

_qs_info() { [[ "${QUOTA_SILENT:-false}" == "true" ]] || echo "[quota-snapshot] $*" >&2; }

quota_snapshot() {
  local min_quota="${MIN_QUOTA:-500}"
  local write_var="${QUOTA_WRITE_VAR:-false}"
  local repo="${QUOTA_REPO:-${GITHUB_REPOSITORY:-}}"
  local output="${GITHUB_OUTPUT:-/dev/null}"
  local summary="${GITHUB_STEP_SUMMARY:-}"

  # ── Fetch quota ─────────────────────────────────────────────────────────────
  local response remaining reset_ts reset_time quota_http_status quota_error quota_values
  quota_http_status="000"
  quota_error=""
  response=$(curl -sS -w 
  # Use time_format.py for dual-format, world-timezone display.
  # Falls back to plain datetime if time_format.py is unavailable (e.g. when
  # running in a context where the repo is not checked out, or on first boot).
  local _tf_dir _tf_available
  _tf_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _tf_available="false"
  [[ -f "${_tf_dir}/time_format.py" ]] && _tf_available="true"

  local reset_time reset_time_12 reset_display reset_zones_json
  if [[ "$reset_ts" -le 0 ]]; then
    reset_time="unknown"
    reset_time_12=""
    reset_display="unknown"
    reset_zones_json="{}"
  elif [[ "$_tf_available" == "true" ]]; then
    reset_time=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_24'])" \
      2>/dev/null || python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_12'])" \
      2>/dev/null || echo "")
    reset_display=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['display'])" \
      2>/dev/null || echo "$reset_time")
    reset_zones_json=$(python3 -c \
      "import sys,json; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(json.dumps(i['json_extra']['zones'],separators=(',',':')))" \
      2>/dev/null || echo "{}")
  else
    # Minimal fallback — no timezone display, just UTC
    reset_time=$(python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=""
    reset_display="$reset_time"
    reset_zones_json="{}"
  fi

  # ── Determine skip ──────────────────────────────────────────────────────────
  local skip="false"
  if [[ -n "$quota_error" ]]; then
    skip="true"
    _qs_info "Quota API unavailable (${quota_error}) — failing closed; skip=true."
  elif [[ "${remaining}" -lt "${min_quota}" ]]; then
    skip="true"
    _qs_info "Quota too low (${remaining} < ${min_quota}) — skip=true. Resets ${reset_time} / ${reset_time_12}."
  else
    _qs_info "Quota OK: ${remaining} remaining (min=${min_quota}). Resets ${reset_time} / ${reset_time_12}."
  fi
  [[ -n "$reset_display" ]] && _qs_info "Reset times: ${reset_display}"

  # ── Write GITHUB_OUTPUT ─────────────────────────────────────────────────────
  {
    echo "remaining=${remaining}"
    echo "reset_ts=${reset_ts}"
    echo "reset_time=${reset_time}"
    echo "reset_time_12=${reset_time_12}"
    echo "reset_display=${reset_display}"
    echo "quota_status=$([[ -z "$quota_error" ]] && echo "ok" || echo "unavailable")"
    echo "skip=${skip}"
  } >> "$output"

  # ── Write step summary line ─────────────────────────────────────────────────
  if [[ -n "$summary" ]]; then
    local icon="✅"
    [[ "${remaining}" -lt $(( min_quota * 2 )) ]] && icon="⚠️"
    [[ "$skip" == "true" ]] && icon="❌"
    {
      echo "**Quota:** ${icon} ${remaining} remaining — resets ${reset_time} / ${reset_time_12}"
      echo ""
      echo "<details><summary>Reset times — all timezones</summary>"
      echo ""
      echo "${reset_display}"
      echo ""
      echo "</details>"
    } >> "$summary"
  fi

  # ── Write repo variable (optional) ──────────────────────────────────────────
  if [[ "$write_var" == "true" && -n "$repo" ]]; then
    local workflow="${GITHUB_WORKFLOW:-unknown}"
    local run_id="${GITHUB_RUN_ID:-0}"
    local ts
    ts=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
    local payload
    payload=$(python3 -c "
import json, sys
print(json.dumps({
  'remaining':    int(sys.argv[1]),
  'reset':        int(sys.argv[2]),
  'reset_time':   sys.argv[3],
  'reset_time_12': sys.argv[4],
  'reset_display': sys.argv[5],
  'reset_zones':  json.loads(sys.argv[6]),
  'workflow':     sys.argv[7],
  'run_id':       int(sys.argv[8]),
  'ts':           sys.argv[9],
}, separators=(',',':')))
" "$remaining" "$reset_ts" "$reset_time" "$reset_time_12" "$reset_display" \
  "$reset_zones_json" "$workflow" "$run_id" "$ts" 2>/dev/null)

    local http_code
    http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
      -X PATCH \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Accept: application/vnd.github+json" \
      -H "Content-Type: application/json" \
      "https://api.github.com/repos/${repo}/actions/variables/QUOTA_SNAPSHOT" \
      -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
      2>/dev/null || echo "000")

    # Variable may not exist yet — try POST if PATCH returned 404
    if [[ "$http_code" == "404" ]]; then
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "Authorization: token ${GH_TOKEN}" \
        -H "Accept: application/vnd.github+json" \
        -H "Content-Type: application/json" \
        "https://api.github.com/repos/${repo}/actions/variables" \
        -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
        2>/dev/null || echo "000")
    fi

    if [[ "$http_code" == "201" || "$http_code" == "204" ]]; then
      _qs_info "QUOTA_SNAPSHOT variable updated (HTTP ${http_code})"
    else
      _qs_info "QUOTA_SNAPSHOT variable write failed (HTTP ${http_code}) — continuing"
    fi
  fi

  return 0
}
\n%{http_code}' \
    -H "Authorization: token ${GH_TOKEN}" \
    -H "Accept: application/vnd.github+json" \
    "https://api.github.com/rate_limit" 2>/dev/null) || {
      response=""
      quota_error="transport failure"
    }

  if [[ -n "$response" ]]; then
    quota_http_status="${response##*
  # Use time_format.py for dual-format, world-timezone display.
  # Falls back to plain datetime if time_format.py is unavailable (e.g. when
  # running in a context where the repo is not checked out, or on first boot).
  local _tf_dir _tf_available
  _tf_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _tf_available="false"
  [[ -f "${_tf_dir}/time_format.py" ]] && _tf_available="true"

  local reset_time reset_time_12 reset_display reset_zones_json
  if [[ "$_tf_available" == "true" ]]; then
    reset_time=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_24'])" \
      2>/dev/null || python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_12'])" \
      2>/dev/null || echo "")
    reset_display=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['display'])" \
      2>/dev/null || echo "$reset_time")
    reset_zones_json=$(python3 -c \
      "import sys,json; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(json.dumps(i['json_extra']['zones'],separators=(',',':')))" \
      2>/dev/null || echo "{}")
  else
    # Minimal fallback — no timezone display, just UTC
    reset_time=$(python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=""
    reset_display="$reset_time"
    reset_zones_json="{}"
  fi

  # ── Determine skip ──────────────────────────────────────────────────────────
  local skip="false"
  if [[ "${remaining}" -lt "${min_quota}" ]]; then
    skip="true"
    _qs_info "Quota too low (${remaining} < ${min_quota}) — skip=true. Resets ${reset_time} / ${reset_time_12}."
  else
    _qs_info "Quota OK: ${remaining} remaining (min=${min_quota}). Resets ${reset_time} / ${reset_time_12}."
  fi
  [[ -n "$reset_display" ]] && _qs_info "Reset times: ${reset_display}"

  # ── Write GITHUB_OUTPUT ─────────────────────────────────────────────────────
  {
    echo "remaining=${remaining}"
    echo "reset_ts=${reset_ts}"
    echo "reset_time=${reset_time}"
    echo "reset_time_12=${reset_time_12}"
    echo "reset_display=${reset_display}"
    echo "skip=${skip}"
  } >> "$output"

  # ── Write step summary line ─────────────────────────────────────────────────
  if [[ -n "$summary" ]]; then
    local icon="✅"
    [[ "${remaining}" -lt $(( min_quota * 2 )) ]] && icon="⚠️"
    [[ "$skip" == "true" ]] && icon="❌"
    {
      echo "**Quota:** ${icon} ${remaining} remaining — resets ${reset_time} / ${reset_time_12}"
      echo ""
      echo "<details><summary>Reset times — all timezones</summary>"
      echo ""
      echo "${reset_display}"
      echo ""
      echo "</details>"
    } >> "$summary"
  fi

  # ── Write repo variable (optional) ──────────────────────────────────────────
  if [[ "$write_var" == "true" && -n "$repo" ]]; then
    local workflow="${GITHUB_WORKFLOW:-unknown}"
    local run_id="${GITHUB_RUN_ID:-0}"
    local ts
    ts=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
    local payload
    payload=$(python3 -c "
import json, sys
print(json.dumps({
  'remaining':    int(sys.argv[1]),
  'reset':        int(sys.argv[2]),
  'reset_time':   sys.argv[3],
  'reset_time_12': sys.argv[4],
  'reset_display': sys.argv[5],
  'reset_zones':  json.loads(sys.argv[6]),
  'workflow':     sys.argv[7],
  'run_id':       int(sys.argv[8]),
  'ts':           sys.argv[9],
}, separators=(',',':')))
" "$remaining" "$reset_ts" "$reset_time" "$reset_time_12" "$reset_display" \
  "$reset_zones_json" "$workflow" "$run_id" "$ts" 2>/dev/null)

    local http_code
    http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
      -X PATCH \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Accept: application/vnd.github+json" \
      -H "Content-Type: application/json" \
      "https://api.github.com/repos/${repo}/actions/variables/QUOTA_SNAPSHOT" \
      -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
      2>/dev/null || echo "000")

    # Variable may not exist yet — try POST if PATCH returned 404
    if [[ "$http_code" == "404" ]]; then
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "Authorization: token ${GH_TOKEN}" \
        -H "Accept: application/vnd.github+json" \
        -H "Content-Type: application/json" \
        "https://api.github.com/repos/${repo}/actions/variables" \
        -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
        2>/dev/null || echo "000")
    fi

    if [[ "$http_code" == "201" || "$http_code" == "204" ]]; then
      _qs_info "QUOTA_SNAPSHOT variable updated (HTTP ${http_code})"
    else
      _qs_info "QUOTA_SNAPSHOT variable write failed (HTTP ${http_code}) — continuing"
    fi
  fi

  return 0
}
\n'}"
    response="${response%
  # Use time_format.py for dual-format, world-timezone display.
  # Falls back to plain datetime if time_format.py is unavailable (e.g. when
  # running in a context where the repo is not checked out, or on first boot).
  local _tf_dir _tf_available
  _tf_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _tf_available="false"
  [[ -f "${_tf_dir}/time_format.py" ]] && _tf_available="true"

  local reset_time reset_time_12 reset_display reset_zones_json
  if [[ "$_tf_available" == "true" ]]; then
    reset_time=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_24'])" \
      2>/dev/null || python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_12'])" \
      2>/dev/null || echo "")
    reset_display=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['display'])" \
      2>/dev/null || echo "$reset_time")
    reset_zones_json=$(python3 -c \
      "import sys,json; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(json.dumps(i['json_extra']['zones'],separators=(',',':')))" \
      2>/dev/null || echo "{}")
  else
    # Minimal fallback — no timezone display, just UTC
    reset_time=$(python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=""
    reset_display="$reset_time"
    reset_zones_json="{}"
  fi

  # ── Determine skip ──────────────────────────────────────────────────────────
  local skip="false"
  if [[ "${remaining}" -lt "${min_quota}" ]]; then
    skip="true"
    _qs_info "Quota too low (${remaining} < ${min_quota}) — skip=true. Resets ${reset_time} / ${reset_time_12}."
  else
    _qs_info "Quota OK: ${remaining} remaining (min=${min_quota}). Resets ${reset_time} / ${reset_time_12}."
  fi
  [[ -n "$reset_display" ]] && _qs_info "Reset times: ${reset_display}"

  # ── Write GITHUB_OUTPUT ─────────────────────────────────────────────────────
  {
    echo "remaining=${remaining}"
    echo "reset_ts=${reset_ts}"
    echo "reset_time=${reset_time}"
    echo "reset_time_12=${reset_time_12}"
    echo "reset_display=${reset_display}"
    echo "skip=${skip}"
  } >> "$output"

  # ── Write step summary line ─────────────────────────────────────────────────
  if [[ -n "$summary" ]]; then
    local icon="✅"
    [[ "${remaining}" -lt $(( min_quota * 2 )) ]] && icon="⚠️"
    [[ "$skip" == "true" ]] && icon="❌"
    {
      echo "**Quota:** ${icon} ${remaining} remaining — resets ${reset_time} / ${reset_time_12}"
      echo ""
      echo "<details><summary>Reset times — all timezones</summary>"
      echo ""
      echo "${reset_display}"
      echo ""
      echo "</details>"
    } >> "$summary"
  fi

  # ── Write repo variable (optional) ──────────────────────────────────────────
  if [[ "$write_var" == "true" && -n "$repo" ]]; then
    local workflow="${GITHUB_WORKFLOW:-unknown}"
    local run_id="${GITHUB_RUN_ID:-0}"
    local ts
    ts=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
    local payload
    payload=$(python3 -c "
import json, sys
print(json.dumps({
  'remaining':    int(sys.argv[1]),
  'reset':        int(sys.argv[2]),
  'reset_time':   sys.argv[3],
  'reset_time_12': sys.argv[4],
  'reset_display': sys.argv[5],
  'reset_zones':  json.loads(sys.argv[6]),
  'workflow':     sys.argv[7],
  'run_id':       int(sys.argv[8]),
  'ts':           sys.argv[9],
}, separators=(',',':')))
" "$remaining" "$reset_ts" "$reset_time" "$reset_time_12" "$reset_display" \
  "$reset_zones_json" "$workflow" "$run_id" "$ts" 2>/dev/null)

    local http_code
    http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
      -X PATCH \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Accept: application/vnd.github+json" \
      -H "Content-Type: application/json" \
      "https://api.github.com/repos/${repo}/actions/variables/QUOTA_SNAPSHOT" \
      -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
      2>/dev/null || echo "000")

    # Variable may not exist yet — try POST if PATCH returned 404
    if [[ "$http_code" == "404" ]]; then
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "Authorization: token ${GH_TOKEN}" \
        -H "Accept: application/vnd.github+json" \
        -H "Content-Type: application/json" \
        "https://api.github.com/repos/${repo}/actions/variables" \
        -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
        2>/dev/null || echo "000")
    fi

    if [[ "$http_code" == "201" || "$http_code" == "204" ]]; then
      _qs_info "QUOTA_SNAPSHOT variable updated (HTTP ${http_code})"
    else
      _qs_info "QUOTA_SNAPSHOT variable write failed (HTTP ${http_code}) — continuing"
    fi
  fi

  return 0
}
\n'*}"
  fi

  if [[ "$quota_http_status" == "200" ]]; then
    if quota_values=$(echo "$response" | python3 -c \
      "import sys,json; d=json.load(sys.stdin); c=d['resources']['core']; r=c['remaining']; t=c['reset']; assert isinstance(r,int) and isinstance(t,int); print(r); print(t)" \
      2>/dev/null); then
      remaining="${quota_values%%
  # Use time_format.py for dual-format, world-timezone display.
  # Falls back to plain datetime if time_format.py is unavailable (e.g. when
  # running in a context where the repo is not checked out, or on first boot).
  local _tf_dir _tf_available
  _tf_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _tf_available="false"
  [[ -f "${_tf_dir}/time_format.py" ]] && _tf_available="true"

  local reset_time reset_time_12 reset_display reset_zones_json
  if [[ "$_tf_available" == "true" ]]; then
    reset_time=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_24'])" \
      2>/dev/null || python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_12'])" \
      2>/dev/null || echo "")
    reset_display=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['display'])" \
      2>/dev/null || echo "$reset_time")
    reset_zones_json=$(python3 -c \
      "import sys,json; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(json.dumps(i['json_extra']['zones'],separators=(',',':')))" \
      2>/dev/null || echo "{}")
  else
    # Minimal fallback — no timezone display, just UTC
    reset_time=$(python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=""
    reset_display="$reset_time"
    reset_zones_json="{}"
  fi

  # ── Determine skip ──────────────────────────────────────────────────────────
  local skip="false"
  if [[ "${remaining}" -lt "${min_quota}" ]]; then
    skip="true"
    _qs_info "Quota too low (${remaining} < ${min_quota}) — skip=true. Resets ${reset_time} / ${reset_time_12}."
  else
    _qs_info "Quota OK: ${remaining} remaining (min=${min_quota}). Resets ${reset_time} / ${reset_time_12}."
  fi
  [[ -n "$reset_display" ]] && _qs_info "Reset times: ${reset_display}"

  # ── Write GITHUB_OUTPUT ─────────────────────────────────────────────────────
  {
    echo "remaining=${remaining}"
    echo "reset_ts=${reset_ts}"
    echo "reset_time=${reset_time}"
    echo "reset_time_12=${reset_time_12}"
    echo "reset_display=${reset_display}"
    echo "skip=${skip}"
  } >> "$output"

  # ── Write step summary line ─────────────────────────────────────────────────
  if [[ -n "$summary" ]]; then
    local icon="✅"
    [[ "${remaining}" -lt $(( min_quota * 2 )) ]] && icon="⚠️"
    [[ "$skip" == "true" ]] && icon="❌"
    {
      echo "**Quota:** ${icon} ${remaining} remaining — resets ${reset_time} / ${reset_time_12}"
      echo ""
      echo "<details><summary>Reset times — all timezones</summary>"
      echo ""
      echo "${reset_display}"
      echo ""
      echo "</details>"
    } >> "$summary"
  fi

  # ── Write repo variable (optional) ──────────────────────────────────────────
  if [[ "$write_var" == "true" && -n "$repo" ]]; then
    local workflow="${GITHUB_WORKFLOW:-unknown}"
    local run_id="${GITHUB_RUN_ID:-0}"
    local ts
    ts=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
    local payload
    payload=$(python3 -c "
import json, sys
print(json.dumps({
  'remaining':    int(sys.argv[1]),
  'reset':        int(sys.argv[2]),
  'reset_time':   sys.argv[3],
  'reset_time_12': sys.argv[4],
  'reset_display': sys.argv[5],
  'reset_zones':  json.loads(sys.argv[6]),
  'workflow':     sys.argv[7],
  'run_id':       int(sys.argv[8]),
  'ts':           sys.argv[9],
}, separators=(',',':')))
" "$remaining" "$reset_ts" "$reset_time" "$reset_time_12" "$reset_display" \
  "$reset_zones_json" "$workflow" "$run_id" "$ts" 2>/dev/null)

    local http_code
    http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
      -X PATCH \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Accept: application/vnd.github+json" \
      -H "Content-Type: application/json" \
      "https://api.github.com/repos/${repo}/actions/variables/QUOTA_SNAPSHOT" \
      -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
      2>/dev/null || echo "000")

    # Variable may not exist yet — try POST if PATCH returned 404
    if [[ "$http_code" == "404" ]]; then
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "Authorization: token ${GH_TOKEN}" \
        -H "Accept: application/vnd.github+json" \
        -H "Content-Type: application/json" \
        "https://api.github.com/repos/${repo}/actions/variables" \
        -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
        2>/dev/null || echo "000")
    fi

    if [[ "$http_code" == "201" || "$http_code" == "204" ]]; then
      _qs_info "QUOTA_SNAPSHOT variable updated (HTTP ${http_code})"
    else
      _qs_info "QUOTA_SNAPSHOT variable write failed (HTTP ${http_code}) — continuing"
    fi
  fi

  return 0
}
\n'*}"
      reset_ts="${quota_values##*
  # Use time_format.py for dual-format, world-timezone display.
  # Falls back to plain datetime if time_format.py is unavailable (e.g. when
  # running in a context where the repo is not checked out, or on first boot).
  local _tf_dir _tf_available
  _tf_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _tf_available="false"
  [[ -f "${_tf_dir}/time_format.py" ]] && _tf_available="true"

  local reset_time reset_time_12 reset_display reset_zones_json
  if [[ "$_tf_available" == "true" ]]; then
    reset_time=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_24'])" \
      2>/dev/null || python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_12'])" \
      2>/dev/null || echo "")
    reset_display=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['display'])" \
      2>/dev/null || echo "$reset_time")
    reset_zones_json=$(python3 -c \
      "import sys,json; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(json.dumps(i['json_extra']['zones'],separators=(',',':')))" \
      2>/dev/null || echo "{}")
  else
    # Minimal fallback — no timezone display, just UTC
    reset_time=$(python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=""
    reset_display="$reset_time"
    reset_zones_json="{}"
  fi

  # ── Determine skip ──────────────────────────────────────────────────────────
  local skip="false"
  if [[ "${remaining}" -lt "${min_quota}" ]]; then
    skip="true"
    _qs_info "Quota too low (${remaining} < ${min_quota}) — skip=true. Resets ${reset_time} / ${reset_time_12}."
  else
    _qs_info "Quota OK: ${remaining} remaining (min=${min_quota}). Resets ${reset_time} / ${reset_time_12}."
  fi
  [[ -n "$reset_display" ]] && _qs_info "Reset times: ${reset_display}"

  # ── Write GITHUB_OUTPUT ─────────────────────────────────────────────────────
  {
    echo "remaining=${remaining}"
    echo "reset_ts=${reset_ts}"
    echo "reset_time=${reset_time}"
    echo "reset_time_12=${reset_time_12}"
    echo "reset_display=${reset_display}"
    echo "skip=${skip}"
  } >> "$output"

  # ── Write step summary line ─────────────────────────────────────────────────
  if [[ -n "$summary" ]]; then
    local icon="✅"
    [[ "${remaining}" -lt $(( min_quota * 2 )) ]] && icon="⚠️"
    [[ "$skip" == "true" ]] && icon="❌"
    {
      echo "**Quota:** ${icon} ${remaining} remaining — resets ${reset_time} / ${reset_time_12}"
      echo ""
      echo "<details><summary>Reset times — all timezones</summary>"
      echo ""
      echo "${reset_display}"
      echo ""
      echo "</details>"
    } >> "$summary"
  fi

  # ── Write repo variable (optional) ──────────────────────────────────────────
  if [[ "$write_var" == "true" && -n "$repo" ]]; then
    local workflow="${GITHUB_WORKFLOW:-unknown}"
    local run_id="${GITHUB_RUN_ID:-0}"
    local ts
    ts=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
    local payload
    payload=$(python3 -c "
import json, sys
print(json.dumps({
  'remaining':    int(sys.argv[1]),
  'reset':        int(sys.argv[2]),
  'reset_time':   sys.argv[3],
  'reset_time_12': sys.argv[4],
  'reset_display': sys.argv[5],
  'reset_zones':  json.loads(sys.argv[6]),
  'workflow':     sys.argv[7],
  'run_id':       int(sys.argv[8]),
  'ts':           sys.argv[9],
}, separators=(',',':')))
" "$remaining" "$reset_ts" "$reset_time" "$reset_time_12" "$reset_display" \
  "$reset_zones_json" "$workflow" "$run_id" "$ts" 2>/dev/null)

    local http_code
    http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
      -X PATCH \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Accept: application/vnd.github+json" \
      -H "Content-Type: application/json" \
      "https://api.github.com/repos/${repo}/actions/variables/QUOTA_SNAPSHOT" \
      -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
      2>/dev/null || echo "000")

    # Variable may not exist yet — try POST if PATCH returned 404
    if [[ "$http_code" == "404" ]]; then
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "Authorization: token ${GH_TOKEN}" \
        -H "Accept: application/vnd.github+json" \
        -H "Content-Type: application/json" \
        "https://api.github.com/repos/${repo}/actions/variables" \
        -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
        2>/dev/null || echo "000")
    fi

    if [[ "$http_code" == "201" || "$http_code" == "204" ]]; then
      _qs_info "QUOTA_SNAPSHOT variable updated (HTTP ${http_code})"
    else
      _qs_info "QUOTA_SNAPSHOT variable write failed (HTTP ${http_code}) — continuing"
    fi
  fi

  return 0
}
\n'}"
    else
      quota_error="invalid rate-limit response"
    fi
  else
    [[ -n "$quota_error" ]] || quota_error="HTTP ${quota_http_status}"
  fi

  # Missing or malformed quota data must remain fail-closed. Do not interpret
  # an unavailable endpoint as a healthy quota, and never format Unix epoch 0.
  if [[ -n "$quota_error" ]]; then
    remaining="0"
    reset_ts="0"
  fi

  # Use time_format.py for dual-format, world-timezone display.
  # Falls back to plain datetime if time_format.py is unavailable (e.g. when
  # running in a context where the repo is not checked out, or on first boot).
  local _tf_dir _tf_available
  _tf_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _tf_available="false"
  [[ -f "${_tf_dir}/time_format.py" ]] && _tf_available="true"

  local reset_time reset_time_12 reset_display reset_zones_json
  if [[ "$_tf_available" == "true" ]]; then
    reset_time=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_24'])" \
      2>/dev/null || python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['utc_12'])" \
      2>/dev/null || echo "")
    reset_display=$(python3 -c \
      "import sys; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(i['display'])" \
      2>/dev/null || echo "$reset_time")
    reset_zones_json=$(python3 -c \
      "import sys,json; sys.path.insert(0,'${_tf_dir}'); from time_format import fmt_unix; i=fmt_unix(${reset_ts}); print(json.dumps(i['json_extra']['zones'],separators=(',',':')))" \
      2>/dev/null || echo "{}")
  else
    # Minimal fallback — no timezone display, just UTC
    reset_time=$(python3 -c \
      "import datetime; print(datetime.datetime.utcfromtimestamp(${reset_ts}).strftime('%H:%M UTC'))" \
      2>/dev/null || echo "unknown")
    reset_time_12=""
    reset_display="$reset_time"
    reset_zones_json="{}"
  fi

  # ── Determine skip ──────────────────────────────────────────────────────────
  local skip="false"
  if [[ "${remaining}" -lt "${min_quota}" ]]; then
    skip="true"
    _qs_info "Quota too low (${remaining} < ${min_quota}) — skip=true. Resets ${reset_time} / ${reset_time_12}."
  else
    _qs_info "Quota OK: ${remaining} remaining (min=${min_quota}). Resets ${reset_time} / ${reset_time_12}."
  fi
  [[ -n "$reset_display" ]] && _qs_info "Reset times: ${reset_display}"

  # ── Write GITHUB_OUTPUT ─────────────────────────────────────────────────────
  {
    echo "remaining=${remaining}"
    echo "reset_ts=${reset_ts}"
    echo "reset_time=${reset_time}"
    echo "reset_time_12=${reset_time_12}"
    echo "reset_display=${reset_display}"
    echo "skip=${skip}"
  } >> "$output"

  # ── Write step summary line ─────────────────────────────────────────────────
  if [[ -n "$summary" ]]; then
    local icon="✅"
    [[ "${remaining}" -lt $(( min_quota * 2 )) ]] && icon="⚠️"
    [[ "$skip" == "true" ]] && icon="❌"
    {
      echo "**Quota:** ${icon} ${remaining} remaining — resets ${reset_time} / ${reset_time_12}"
      echo ""
      echo "<details><summary>Reset times — all timezones</summary>"
      echo ""
      echo "${reset_display}"
      echo ""
      echo "</details>"
    } >> "$summary"
  fi

  # ── Write repo variable (optional) ──────────────────────────────────────────
  if [[ "$write_var" == "true" && -n "$repo" ]]; then
    local workflow="${GITHUB_WORKFLOW:-unknown}"
    local run_id="${GITHUB_RUN_ID:-0}"
    local ts
    ts=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
    local payload
    payload=$(python3 -c "
import json, sys
print(json.dumps({
  'remaining':    int(sys.argv[1]),
  'reset':        int(sys.argv[2]),
  'reset_time':   sys.argv[3],
  'reset_time_12': sys.argv[4],
  'reset_display': sys.argv[5],
  'reset_zones':  json.loads(sys.argv[6]),
  'workflow':     sys.argv[7],
  'run_id':       int(sys.argv[8]),
  'ts':           sys.argv[9],
}, separators=(',',':')))
" "$remaining" "$reset_ts" "$reset_time" "$reset_time_12" "$reset_display" \
  "$reset_zones_json" "$workflow" "$run_id" "$ts" 2>/dev/null)

    local http_code
    http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
      -X PATCH \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Accept: application/vnd.github+json" \
      -H "Content-Type: application/json" \
      "https://api.github.com/repos/${repo}/actions/variables/QUOTA_SNAPSHOT" \
      -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
      2>/dev/null || echo "000")

    # Variable may not exist yet — try POST if PATCH returned 404
    if [[ "$http_code" == "404" ]]; then
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "Authorization: token ${GH_TOKEN}" \
        -H "Accept: application/vnd.github+json" \
        -H "Content-Type: application/json" \
        "https://api.github.com/repos/${repo}/actions/variables" \
        -d "{\"name\":\"QUOTA_SNAPSHOT\",\"value\":$(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$payload")}" \
        2>/dev/null || echo "000")
    fi

    if [[ "$http_code" == "201" || "$http_code" == "204" ]]; then
      _qs_info "QUOTA_SNAPSHOT variable updated (HTTP ${http_code})"
    else
      _qs_info "QUOTA_SNAPSHOT variable write failed (HTTP ${http_code}) — continuing"
    fi
  fi

  return 0
}
