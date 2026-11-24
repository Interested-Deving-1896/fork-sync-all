#!/usr/bin/env bash
#
# scripts/resolve-ci.sh — agnostic CI failure resolver
#
# Platform-agnostic counterpart to check-ci.sh. Resolves CI failures across
# any target registered in config/ci-check-targets.yml.
#
# For GitHub targets: delegates to resolve-failures.sh (LLM analysis + auto-fix
# + rate-limit rerun). Scopes the scan to the org registered in the target.
#
# For GitLab targets: retries failed/canceled pipelines on the default branch.
# No LLM analysis for GitLab — pipeline retries are the primary recovery action.
#
# Outputs a JSON summary to stdout:
#   {
#     "target_id": "osp-github",
#     "platform": "github",
#     "scanned": 42,
#     "failures_found": 3,
#     "fixed": 2,
#     "retried": 1,
#     "unfixable": 0
#   }
#
# Required env vars:
#   PLATFORM       — github | gitlab
#   TARGET_ORG     — org/group name on the platform
#   TOKEN          — API token
#   TARGET_ID      — human-readable label (used in logs + output)
#
# Optional env vars:
#   SUBGROUPS_CONFIG — path to subgroups YAML for repo enumeration
#   REPO_FILTER    — optional substring filter on repo name
#   API_URL        — base API URL (default: platform canonical URL)
#   BUDGET_MINUTES — time budget (default: 110)
#   MIN_QUOTA      — skip if GitHub quota below this (default: 100)
#   DRY_RUN        — "true" = report without applying fixes
#   WATCHDOG_REPO  — repo to close ci-watchdog issues in (GitHub only)
#   GH_TOKEN       — alias for TOKEN when PLATFORM=github

set -uo pipefail

PLATFORM="${PLATFORM:?PLATFORM is required (github|gitlab)}"
TARGET_ORG="${TARGET_ORG:?TARGET_ORG is required}"
TOKEN="${TOKEN:-${GH_TOKEN:-}}"
: "${TOKEN:?TOKEN (or GH_TOKEN) is required}"

TARGET_ID="${TARGET_ID:-${PLATFORM}/${TARGET_ORG}}"
REPO_FILTER="${REPO_FILTER:-}"
BUDGET_MINUTES="${BUDGET_MINUTES:-110}"
MIN_QUOTA="${MIN_QUOTA:-100}"
DRY_RUN="${DRY_RUN:-false}"
WATCHDOG_REPO="${WATCHDOG_REPO:-}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# ── Logging ───────────────────────────────────────────────────────────────────
info() { echo "[resolve-ci:${TARGET_ID}] $*" >&2; }
warn() { echo "[resolve-ci:${TARGET_ID}] ⚠  $*" >&2; }
ok()   { echo "[resolve-ci:${TARGET_ID}] ✓ $*" >&2; }

# ── Platform dispatch ─────────────────────────────────────────────────────────

_resolve_github() {
  local owner="$1"

  # Derive OSP-bound repo list from subgroups config for scoping the scan.
  # Without this, resolve-failures.sh would paginate the entire org (4000+ repos
  # for Interested-Deving-1896), exhausting quota and timing out.
  local repos_override=""
  local config="${SUBGROUPS_CONFIG:-${REPO_ROOT}/config/gitlab-subgroups.yml}"
  if [[ -f "$config" ]]; then
    repos_override=$(python3 -c "
import yaml, sys
data = yaml.safe_load(open('${config}'))
repos = []
for sg in (data.get('subgroups') or {}).values():
    repos.extend(sg.get('repos') or [])
print(' '.join(sorted(set(repos))))
" 2>/dev/null || echo "")
  fi

  info "Delegating to resolve-failures.sh (owner=${owner}, repos=$(echo "$repos_override" | wc -w | tr -d ' '))"

  local watchdog_arg="${WATCHDOG_REPO:-${REPO_ROOT##*/}}"
  local json_tmp
  json_tmp=$(mktemp /tmp/resolve-failures-summary-XXXXXX.json)

  GH_TOKEN="$TOKEN" \
  SCAN_OWNERS="$owner" \
  REPO_FILTER="$REPO_FILTER" \
  DRY_RUN="$DRY_RUN" \
  BUDGET_MINUTES="$BUDGET_MINUTES" \
  WATCHDOG_REPO="$watchdog_arg" \
  OSP_REPOS_OVERRIDE="$repos_override" \
  JSON_OUT="$json_tmp" \
    bash "${SCRIPT_DIR}/resolve-failures.sh"
  local rc=$?

  # Emit unified JSON summary to stdout
  if [[ -s "$json_tmp" ]]; then
    python3 -c "
import json
inner = json.load(open('${json_tmp}'))
print(json.dumps({
  'target_id':     '${TARGET_ID}',
  'platform':      'github',
  'org':           '${owner}',
  'scanned':       inner.get('scanned', 0),
  'failures_found': inner.get('failures_found', 0),
  'fixed':         inner.get('fixed', 0),
  'retried':       inner.get('rl_rerun', 0),
  'unfixable':     inner.get('unfixable', 0),
}))
"
  else
    python3 -c "import json; print(json.dumps({'target_id':'${TARGET_ID}','platform':'github','org':'${owner}','scanned':0,'failures_found':0,'fixed':0,'retried':0,'unfixable':0,'note':'no_summary_written'}))"
  fi
  rm -f "$json_tmp"
  return $rc
}

_resolve_gitlab() {
  local group="$1"
  local api_url="${API_URL:-https://gitlab.com}"

  info "Scanning GitLab group ${group} for failed/canceled pipelines…"

  source "${SCRIPT_DIR}/includes/budget.sh"
  budget_init

  # Only an explicitly configured, successfully parsed target list is eligible
  # for retry. API enumeration is intentionally not treated as an empty list:
  # it needs a separate fully paginated inventory contract before it can be used.
  local config="${SUBGROUPS_CONFIG:-${REPO_ROOT}/config/gitlab-subgroups.yml}"
  local repos_output=""
  local config_rc=0
  if [[ ! -f "$config" ]]; then
    config_rc=1
  else
    repos_output=$(python3 - "$config" <<'PY'
import sys
import yaml
with open(sys.argv[1], encoding="utf-8") as stream:
    data = yaml.safe_load(stream)
if not isinstance(data, dict) or not isinstance(data.get("subgroups"), dict):
    raise SystemExit("subgroups config must contain a mapping named 'subgroups'")
repos = []
for subgroup in data["subgroups"].values():
    if not isinstance(subgroup, dict):
        raise SystemExit("each subgroup entry must be a mapping")
    entries = subgroup.get("repos") or []
    if not isinstance(entries, list) or any(not isinstance(repo, str) or not repo.strip() for repo in entries):
        raise SystemExit("each subgroup repos value must be a list of non-empty strings")
    repos.extend(entries)
for repo in sorted(set(repos)):
    print(repo)
PY
    ) || config_rc=$?
  fi

  local repos=()
  if (( config_rc == 0 )); then
    mapfile -t repos <<< "$repos_output"
    [[ -z "${repos_output}" ]] && repos=()
  fi

  if (( config_rc != 0 )) || [[ "${#repos[@]}" -eq 0 ]]; then
    warn "GitLab scan blocked: target configuration is missing, malformed, or empty; no retry is permitted."
    python3 -c "
import json
print(json.dumps({
  'target_id': '${TARGET_ID}',
  'platform': 'gitlab',
  'org': '${group}',
  'scanned': 0,
  'failures_found': 0,
  'fixed': 0,
  'retried': 0,
  'unfixable': 0,
  'incomplete': 1,
  'scan_complete': False,
  'errors': ['missing_or_invalid_configured_target_inventory']
}, sort_keys=True))
"
    return 2
  fi

  info "Configured repos to scan: ${#repos[@]}"

  local scanned=0 failures_found=0 retried=0 unfixable=0 incomplete=0 matched=0
  local tmp_dir
  tmp_dir=$(mktemp -d) || return 2

  for repo in "${repos[@]}"; do
    budget_check "$repo" || { (( incomplete++ )) || true; break; }
    [[ -n "$REPO_FILTER" && "$repo" != *"$REPO_FILTER"* ]] && continue
    (( matched++ )) || true

    local group_path="${group}/${repo}"
    local encoded_path
    encoded_path=$(python3 -c "import urllib.parse; print(urllib.parse.quote('${group_path}', safe=''))")

    # Preserve transport and HTTP outcomes. Never turn an API failure into
    # an empty project or a guessed default branch.
    local project_file="${tmp_dir}/project.json" project_http project_rc
    project_http=$(curl -sS -o "$project_file" -w "%{http_code}" \
      -H "Authorization: Bearer ${TOKEN}" \
      "${api_url}/api/v4/projects/${encoded_path}" 2>"${tmp_dir}/curl.err")
    project_rc=$?
    local project_evidence=""
    if (( project_rc != 0 )); then
      warn "${group_path}: project lookup transport failure; scan incomplete"
      (( incomplete++ )) || true
      continue
    fi
    project_evidence=$(python3 "${SCRIPT_DIR}/gitlab_resolver_evidence.py" project \
      --http-status "$project_http" < "$project_file" 2>/dev/null)
    if (( $? != 0 )); then
      warn "${group_path}: project lookup returned incomplete/invalid evidence (HTTP ${project_http}); scan incomplete"
      (( incomplete++ )) || true
      continue
    fi

    local project_id default_branch
    project_id=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["project_id"])' <<< "$project_evidence")
    default_branch=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["default_branch"])' <<< "$project_evidence")
    local encoded_branch
    encoded_branch=$(python3 -c "import urllib.parse; print(urllib.parse.quote('${default_branch}', safe=''))")

    local pipelines_file="${tmp_dir}/pipelines.json" pipelines_http pipelines_rc
    pipelines_http=$(curl -sS -o "$pipelines_file" -w "%{http_code}" \
      -H "Authorization: Bearer ${TOKEN}" \
      "${api_url}/api/v4/projects/${project_id}/pipelines?ref=${encoded_branch}&per_page=1&order_by=id&sort=desc" \
      2>"${tmp_dir}/curl.err")
    pipelines_rc=$?
    if (( pipelines_rc != 0 )); then
      warn "${group_path}: pipeline lookup transport failure; scan incomplete"
      (( incomplete++ )) || true
      continue
    fi

    local pipeline_evidence=""
    pipeline_evidence=$(python3 "${SCRIPT_DIR}/gitlab_resolver_evidence.py" pipelines \
      --http-status "$pipelines_http" < "$pipelines_file" 2>/dev/null)
    if (( $? != 0 )); then
      warn "${group_path}: pipeline lookup returned incomplete/invalid evidence (HTTP ${pipelines_http}); scan incomplete"
      (( incomplete++ )) || true
      continue
    fi

    (( scanned++ )) || true
    local pipeline_status pipeline_id
    pipeline_status=$(python3 -c 'import json,sys; p=json.load(sys.stdin)["pipeline"]; print(p["status"] if p else "")' <<< "$pipeline_evidence")
    pipeline_id=$(python3 -c 'import json,sys; p=json.load(sys.stdin)["pipeline"]; print(p["id"] if p else "")' <<< "$pipeline_evidence")

    if [[ -z "$pipeline_id" ]]; then
      ok "${group_path}: no_pipeline (verified empty pipeline inventory)"
      continue
    fi

    if [[ "$pipeline_status" =~ ^(failed|canceled)$ ]]; then
      (( failures_found++ )) || true
      warn "${group_path}: pipeline ${pipeline_status} (id=${pipeline_id}) — retry candidate"
      if [[ "$DRY_RUN" == "true" ]]; then
        info "[dry-run] would POST /projects/${project_id}/pipelines/${pipeline_id}/retry"
      else
        local retry_http retry_rc
        retry_http=$(curl -sS -o "${tmp_dir}/retry.json" -w "%{http_code}" \
          -X POST \
          -H "Authorization: Bearer ${TOKEN}" \
          "${api_url}/api/v4/projects/${project_id}/pipelines/${pipeline_id}/retry" \
          2>"${tmp_dir}/curl.err")
        retry_rc=$?
        if (( retry_rc == 0 )) && [[ "$retry_http" == "201" ]]; then
          ok "${group_path}: pipeline retried (HTTP 201)"
          (( retried++ )) || true
        else
          warn "${group_path}: retry failed (HTTP ${retry_http:-000})"
          (( unfixable++ )) || true
        fi
      fi
    else
      ok "${group_path}: ${pipeline_status}"
    fi
  done

  rm -rf "$tmp_dir"
  if (( matched == 0 )); then
    warn "GitLab scan incomplete: REPO_FILTER matched no configured repositories."
    (( incomplete++ )) || true
  fi

  info "Scanned: ${scanned} | Failures: ${failures_found} | Retried: ${retried} | Unfixable: ${unfixable} | Incomplete: ${incomplete}"
  budget_report

  python3 - "${TARGET_ID}" "${group}" "$scanned" "$failures_found" "$retried" "$unfixable" "$incomplete" <<'PY'
import json, sys
target, group, scanned, failures, retried, unfixable, incomplete = sys.argv[1:]
incomplete = int(incomplete)
print(json.dumps({
    "target_id": target,
    "platform": "gitlab",
    "org": group,
    "scanned": int(scanned),
    "failures_found": int(failures),
    "fixed": 0,
    "retried": int(retried),
    "unfixable": int(unfixable),
    "incomplete": incomplete,
    "scan_complete": incomplete == 0,
    "errors": [] if incomplete == 0 else ["one_or_more_targets_unverified"],
}, sort_keys=True))
PY

  (( incomplete == 0 )) || return 2
}

# ── Platform defaults ─────────────────────────────────────────────────────────
case "$PLATFORM" in
  github)
    API_URL="${API_URL:-https://api.github.com}"
    GH_TOKEN="$TOKEN"
    export GH_TOKEN
    SUBGROUPS_CONFIG="${SUBGROUPS_CONFIG:-${REPO_ROOT}/config/gitlab-subgroups.yml}"

    # Quota pre-flight
    _quota_json=$(curl -sf \
      -H "Authorization: token ${TOKEN}" \
      "${API_URL}/rate_limit" 2>/dev/null || echo '{}')
    _quota_remaining=$(echo "$_quota_json" | python3 -c \
      "import sys,json; d=json.load(sys.stdin); print(d.get('resources',{}).get('core',{}).get('remaining',0))" \
      2>/dev/null || echo 0)
    _quota_reset=$(echo "$_quota_json" | python3 -c "
import sys, json
d = json.load(sys.stdin)
ts = d.get('resources',{}).get('core',{}).get('reset', 0)
if not ts:
    print('unknown')
else:
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath('${BASH_SOURCE[0]}')), 'includes'))
    try:
        from time_format import fmt_unix
        i = fmt_unix(ts)
        print(f\"{i['utc_24']} / {i['utc_12']}\")
    except Exception:
        from datetime import datetime, timezone
        print(datetime.utcfromtimestamp(ts).strftime('%H:%M UTC'))
" 2>/dev/null || echo 'unknown')

    if (( _quota_remaining < MIN_QUOTA )); then
      warn "Quota too low (${_quota_remaining} < ${MIN_QUOTA}) — resets at ${_quota_reset}. Skipping."
      python3 -c "import json; print(json.dumps({'target_id':'${TARGET_ID}','platform':'github','org':'${TARGET_ORG}','scanned':0,'failures_found':0,'fixed':0,'retried':0,'unfixable':0,'skipped':True,'reason':'quota_low'}))"
      exit 0
    fi
    info "Quota: ${_quota_remaining} remaining"

    _resolve_github "$TARGET_ORG"
    ;;

  gitlab)
    API_URL="${API_URL:-https://gitlab.com}"
    SUBGROUPS_CONFIG="${SUBGROUPS_CONFIG:-${REPO_ROOT}/config/gitlab-subgroups.yml}"
    _resolve_gitlab "$TARGET_ORG"
    ;;

  *)
    warn "Unsupported platform '${PLATFORM}'. Supported: github, gitlab"
    python3 -c "import json; print(json.dumps({'target_id':'${TARGET_ID}','platform':'${PLATFORM}','org':'${TARGET_ORG}','scanned':0,'failures_found':0,'fixed':0,'retried':0,'unfixable':0,'skipped':True,'reason':'unsupported_platform'}))"
    exit 1
    ;;
esac
