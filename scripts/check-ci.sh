#!/usr/bin/env bash
#
# scripts/check-ci.sh — agnostic CI status checker
#
# Checks the CI status of the default-branch HEAD for every repo in a given
# org/group, across any supported platform. Replaces check-osp-ci.sh and
# check-ooc-ci.sh with a single configurable engine.
#
# Outputs a JSON array of repos that are not verified-success (failure, pending, no-status, or incomplete) to stdout:
#   [{"repo":"name","sha":"abc123","url":"https://...","failures":["job1"]}, ...]
#
# Required env vars:
#   PLATFORM       — github | gitlab (more via platform-adapter.sh)
#   TARGET_ORG     — org/group name on the platform
#   TOKEN          — API token (PAT for GitHub, personal/project token for GitLab)
#
# Optional env vars:
#   SUBGROUPS_CONFIG — path to subgroups YAML for repo enumeration
#                      (default: config/gitlab-subgroups.yml for github platform)
#   REPO_FILTER    — optional substring filter on repo name
#   API_URL        — base API URL (default: platform canonical URL)
#   BUDGET_MINUTES — time budget (default: 25)
#   MIN_QUOTA      — skip if GitHub quota below this (default: 500, GitHub only)
#   TARGET_ID      — human-readable label for logs (default: PLATFORM/TARGET_ORG)
#   GH_TOKEN       — alias for TOKEN when PLATFORM=github (for includes compat)

set -uo pipefail

PLATFORM="${PLATFORM:?PLATFORM is required (github|gitlab)}"
TARGET_ORG="${TARGET_ORG:?TARGET_ORG is required}"
TOKEN="${TOKEN:-${GH_TOKEN:-}}"
: "${TOKEN:?TOKEN (or GH_TOKEN) is required}"

REPO_FILTER="${REPO_FILTER:-}"
BUDGET_MINUTES="${BUDGET_MINUTES:-25}"
MIN_QUOTA="${MIN_QUOTA:-500}"
TARGET_ID="${TARGET_ID:-${PLATFORM}/${TARGET_ORG}}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHONPATH="${REPO_ROOT}${PYTHONPATH:+:${PYTHONPATH}}"
export PYTHONPATH

# ── Logging ───────────────────────────────────────────────────────────────────
info() { echo "[check-ci:${TARGET_ID}] $*" >&2; }
warn() { echo "[check-ci:${TARGET_ID}] ⚠  $*" >&2; }
ok()   { echo "[check-ci:${TARGET_ID}] ✓ $*" >&2; }

_emit_scope_incomplete() {
  local reason="$1"
  FSA_REASON="$reason" python3 -c 'import json,os; print(json.dumps([{"repo":"*","full_repo":os.environ.get("TARGET_ORG",""),"platform":os.environ.get("PLATFORM",""),"branch":"","sha":"","sha_short":"","url":"","classification":"incomplete","is_verified_success":False,"failures":["scope_not_checked"],"evidence":[],"errors":[os.environ["FSA_REASON"]]}]))'
}

# ── Platform defaults ─────────────────────────────────────────────────────────
case "$PLATFORM" in
  github)
    API_URL="${API_URL:-https://api.github.com}"
    API_URL="${API_URL%/}"
    if [[ -z "${GRAPHQL_URL:-}" ]]; then
      if [[ "$API_URL" == */api/v3 ]]; then
        GRAPHQL_URL="${API_URL%/api/v3}/api/graphql"
      else
        GRAPHQL_URL="${API_URL}/graphql"
      fi
    fi
    if [[ -z "${GITHUB_WEB_URL:-}" ]]; then
      if [[ "$API_URL" == */api/v3 ]]; then
        GITHUB_WEB_URL="${API_URL%/api/v3}"
      else
        GITHUB_WEB_URL="https://github.com"
      fi
    fi
    GH_TOKEN="$TOKEN"
    export GH_TOKEN
    SUBGROUPS_CONFIG="${SUBGROUPS_CONFIG:-${REPO_ROOT}/config/gitlab-subgroups.yml}"
    ;;
  gitlab)
    API_URL="${API_URL:-https://gitlab.com}"
    API_URL="${API_URL%/}"
    GITLAB_TOKEN="$TOKEN"
    export GITLAB_TOKEN
    SUBGROUPS_CONFIG="${SUBGROUPS_CONFIG:-${REPO_ROOT}/config/gitlab-subgroups.yml}"
    ;;
  *)
    warn "Unsupported platform '${PLATFORM}'. Supported: github, gitlab"
    echo "[]"
    exit 1
    ;;
esac

# ── Budget + API helpers (GitHub only) ────────────────────────────────────────
if [[ "$PLATFORM" == "github" ]]; then
  source "${SCRIPT_DIR}/includes/budget.sh"
  source "${SCRIPT_DIR}/includes/gh-api.sh"
  budget_init

  _quota_json=$(curl -sf \
    -H "Authorization: token ${TOKEN}" \
    "${API_URL}/rate_limit" 2>/dev/null || echo '{}')
  _quota_remaining=$(echo "$_quota_json" | python3 -c \
    "import sys,json; d=json.load(sys.stdin); print(d.get('resources',{}).get('core',{}).get('remaining',0))" \
    2>/dev/null || echo 0)
  _quota_reset=$(echo "$_quota_json" | python3 -c \
    "import sys,json,datetime; d=json.load(sys.stdin); \
     ts=d.get('resources',{}).get('core',{}).get('reset',0); \
     print((lambda dt: dt.strftime('%H:%M UTC') + ' / ' + dt.strftime('%I:%M %p UTC').lstrip('0') or '12:00 AM UTC')(datetime.datetime.utcfromtimestamp(ts)) if ts else 'unknown')" \
    2>/dev/null || echo 'unknown')

  if (( _quota_remaining < MIN_QUOTA )); then
    warn "Quota too low (${_quota_remaining} < ${MIN_QUOTA}) — resets at ${_quota_reset}. Results are unverified."
    _emit_scope_incomplete "GitHub API quota below threshold; no repositories were checked"
    exit 2
  fi
  info "Quota: ${_quota_remaining} remaining"
fi

# ── Repo list ─────────────────────────────────────────────────────────────────
_load_repos_from_config() {
  local config="$1"
  python3 - <<PYEOF
import yaml, sys
data = yaml.safe_load(open("${config}"))
repos = []
for sg in (data.get("subgroups") or {}).values():
    repos.extend(sg.get("repos") or [])
for r in sorted(set(repos)):
    print(r)
PYEOF
}

_enumerate_github_org() {
  local owner="$1"
  local cursor=""
  while true; do
    local after_arg=""
    [[ -n "$cursor" ]] && after_arg=", after: \\\"${cursor}\\\""
    local result
    result=$(curl -sf \
      -H "Authorization: token ${TOKEN}" \
      -H "Content-Type: application/json" \
      "${GRAPHQL_URL}" \
      -d "{\"query\":\"{ organization(login: \\\"${owner}\\\") { repositories(first: 100${after_arg}) { nodes { name } pageInfo { hasNextPage endCursor } } } }\"}" \
      2>/dev/null || echo "{}")
    echo "$result" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for n in d.get('data',{}).get('organization',{}).get('repositories',{}).get('nodes',[]):
    print(n['name'])
" 2>/dev/null || true
    local has_next
    has_next=$(echo "$result" | python3 -c "
import json,sys
d=json.load(sys.stdin)
pi=d.get('data',{}).get('organization',{}).get('repositories',{}).get('pageInfo',{})
print('true' if pi.get('hasNextPage') else 'false')
" 2>/dev/null || echo "false")
    [[ "$has_next" != "true" ]] && break
    cursor=$(echo "$result" | python3 -c "
import json,sys
d=json.load(sys.stdin)
print(d.get('data',{}).get('organization',{}).get('repositories',{}).get('pageInfo',{}).get('endCursor',''))
" 2>/dev/null || echo "")
  done
}

_enumerate_gitlab_group() {
  local group="$1"
  local page=1
  while true; do
    local result
    result=$(curl -sf \
      -H "Authorization: Bearer ${TOKEN}" \
      "${API_URL}/api/v4/groups/${group}/projects?per_page=100&page=${page}&include_subgroups=true" \
      2>/dev/null || echo "[]")
    local count
    count=$(echo "$result" | python3 -c "import json,sys; d=json.load(sys.stdin); [print(p['path']) for p in d]" 2>/dev/null | wc -l || echo 0)
    echo "$result" | python3 -c "
import json,sys
for p in json.load(sys.stdin):
    print(p['path'])
" 2>/dev/null || true
    (( count < 100 )) && break
    (( page++ ))
  done
}

# Load repo list: config file first, fall back to org enumeration
mapfile -t REPOS < <(
  if [[ -f "$SUBGROUPS_CONFIG" ]]; then
    _load_repos_from_config "$SUBGROUPS_CONFIG"
  fi
)

if [[ "${#REPOS[@]}" -eq 0 ]]; then
  info "No repos in ${SUBGROUPS_CONFIG} — enumerating ${TARGET_ORG} via API..."
  if [[ "$PLATFORM" == "github" ]]; then
    mapfile -t REPOS < <(_enumerate_github_org "$TARGET_ORG")
  elif [[ "$PLATFORM" == "gitlab" ]]; then
    mapfile -t REPOS < <(_enumerate_gitlab_group "$TARGET_ORG")
  fi
fi

info "Repos to check: ${#REPOS[@]}"
if [[ "${#REPOS[@]}" -eq 0 ]]; then
  warn "No repositories could be enumerated; scope is unverified."
  _emit_scope_incomplete "Repository enumeration returned no repositories"
  exit 2
fi

# ── GitHub: GraphQL prefetch branch + SHA ─────────────────────────────────────
declare -A _BRANCH_CACHE=()
declare -A _SHA_CACHE=()

_prefetch_github_metadata() {
  local owner="$1"; shift
  local repos=("$@")
  local total="${#repos[@]}"
  local page_size=100
  local offset=0

  while (( offset < total )); do
    local aliases=""
    local i
    for (( i=offset; i < offset+page_size && i < total; i++ )); do
      local r="${repos[$i]}"
      local safe
      safe=$(echo "$r" | tr '-' '_' | tr '.' '_')
      aliases+="r_${safe}: repository(owner: \"${owner}\", name: \"${r}\") { defaultBranchRef { name target { oid } } } "
    done

    local gql_result
    gql_result=$(curl -sf \
      -H "Authorization: token ${TOKEN}" \
      -H "Content-Type: application/json" \
      "${GRAPHQL_URL}" \
      -d "{\"query\":\"{ ${aliases} }\"}" \
      2>/dev/null || echo "{}")

    python3 - <<PYEOF
import json, sys
result = json.loads('''${gql_result}''')
data = result.get("data") or {}
for key, val in data.items():
    if not val:
        continue
    repo_name = key[2:].replace("_", "-")
    ref = (val.get("defaultBranchRef") or {})
    branch = ref.get("name") or "main"
    sha = (ref.get("target") or {}).get("oid") or ""
    print(f"{repo_name}\t{branch}\t{sha}")
PYEOF

    (( offset += page_size ))
  done
}

if [[ "$PLATFORM" == "github" && "${#REPOS[@]}" -gt 0 ]]; then
  info "Prefetching branch + SHA for ${#REPOS[@]} repos via GraphQL…"
  while IFS=$'\t' read -r _repo _branch _sha; do
    _BRANCH_CACHE["$_repo"]="$_branch"
    _SHA_CACHE["$_repo"]="$_sha"
  done < <(_prefetch_github_metadata "$TARGET_ORG" "${REPOS[@]}")
  info "Prefetch complete (${#_BRANCH_CACHE[@]} repos resolved)"
fi

# ── Check CI per repo ─────────────────────────────────────────────────────────
failing_repos="[]"
checked=0
skipped=0

_append_lifecycle_result() {
  local payload="$1"
  local repo="$2"
  local full_repo="$3"
  local platform="$4"
  local branch="$5"
  local sha="$6"
  local url="$7"
  local pipeline_status="${8:-}"

  local next
  next=$(printf '%s' "$payload" | FSA_PREVIOUS="$failing_repos" \
    FSA_REPO="$repo" FSA_FULL_REPO="$full_repo" FSA_PLATFORM="$platform" \
    FSA_BRANCH="$branch" FSA_SHA="$sha" FSA_URL="$url" \
    FSA_PIPELINE_STATUS="$pipeline_status" python3 -c '
import json, os, sys
try:
    payload = json.load(sys.stdin)
except Exception as exc:
    payload = {}
result = payload.get("result") if isinstance(payload, dict) else {}
if not isinstance(result, dict):
    result = {}
classification = result.get("classification", "incomplete")
verified = result.get("is_verified_success") is True
errors = result.get("errors") if isinstance(result.get("errors"), list) else ["observation output missing or malformed"]
pipeline = os.environ.get("FSA_PIPELINE_STATUS", "")
if classification != "incomplete" and os.environ["FSA_PLATFORM"] == "gitlab" and pipeline != "success":
    if pipeline in ("failed", "failure"):
        classification = "failure"
    elif pipeline in ("running", "pending", "created", "preparing", "waiting_for_resource", "scheduled"):
        classification = "pending"
    elif pipeline in ("canceled", "cancelled", "skipped", "manual"):
        classification = "attention_required"
    else:
        classification = "incomplete"
    verified = False
if not verified or classification != "success":
    previous = json.loads(os.environ["FSA_PREVIOUS"])
    evidence = result.get("evidence") if isinstance(result.get("evidence"), list) else []
    non_success_evidence = [item for item in evidence if isinstance(item, dict)
                            and item.get("state") not in ("success", "passed")]
    failures = [str(item.get("name", "evidence")) for item in non_success_evidence]
    if os.environ["FSA_PLATFORM"] == "gitlab" and pipeline and pipeline != "success":
        failures.append("pipeline")
    if not failures:
        failures = [classification]
    previous.append({
        "repo": os.environ["FSA_REPO"],
        "full_repo": os.environ["FSA_FULL_REPO"],
        "platform": os.environ["FSA_PLATFORM"],
        "branch": os.environ["FSA_BRANCH"],
        "sha": os.environ["FSA_SHA"],
        "sha_short": os.environ["FSA_SHA"][:7],
        "url": os.environ["FSA_URL"],
        "classification": classification,
        "is_verified_success": False,
        "failures": failures,
        "evidence": non_success_evidence,
        "errors": errors,
    })
    print(json.dumps(previous))
else:
    print(os.environ["FSA_PREVIOUS"])
')
  failing_repos="$next"
  if [[ -z "$payload" ]]; then
    warn "${full_repo}: observation unavailable; recorded as incomplete"
  else
    local classification
    classification=$(printf '%s' "$payload" | python3 -c \
      'import json,sys; print(json.load(sys.stdin).get("result",{}).get("classification","incomplete"))' 2>/dev/null || echo "incomplete")
    if [[ "$platform" == "gitlab" && "$pipeline_status" != "success" && "$classification" != "incomplete" ]]; then
      case "$pipeline_status" in
        failed|failure) classification="failure" ;;
        running|pending|created|preparing|waiting_for_resource|scheduled) classification="pending" ;;
        canceled|cancelled|skipped|manual) classification="attention_required" ;;
        *) classification="incomplete" ;;
      esac
    fi
    if [[ "$classification" == "success" && ( "$platform" != "gitlab" || "$pipeline_status" == "success" ) ]]; then
      ok "${full_repo}: verified success on ${sha:0:7}"
    else
      warn "${full_repo}: ${classification} on ${sha:0:7}"
    fi
  fi
}

_check_github_repo() {
  local repo="$1"
  local full_repo="${TARGET_ORG}/${repo}"
  local default_branch="${_BRANCH_CACHE[$repo]:-main}"
  local sha="${_SHA_CACHE[$repo]:-}"
  local commit_url="${GITHUB_WEB_URL}/${full_repo}/commit/${sha}"

  (( checked++ )) || true
  local observation
  observation=$(python3 -m scripts.observe_commit_lifecycle \
    --provider github --repository "$full_repo" --commit-sha "$sha" \
    --github-api-root "$API_URL" 2>/dev/null || true)
  _append_lifecycle_result "$observation" "$repo" "$full_repo" github \
    "$default_branch" "$sha" "$commit_url"
}

_check_gitlab_repo() {
  local repo="$1"
  local group_path="${TARGET_ORG}/${repo}"
  local encoded_path
  encoded_path=$(python3 -c "import urllib.parse; print(urllib.parse.quote('${group_path}', safe=''))")

  local project_json
  project_json=$(curl -sf \
    -H "Authorization: Bearer ${TOKEN}" \
    "${API_URL}/api/v4/projects/${encoded_path}" 2>/dev/null || echo "{}")
  local default_branch
  default_branch=$(echo "$project_json" | python3 -c \
    "import json,sys; print(json.load(sys.stdin).get('default_branch','main'))" 2>/dev/null || echo "main")

  local pipelines_json
  pipelines_json=$(curl -sf \
    -H "Authorization: Bearer ${TOKEN}" \
    "${API_URL}/api/v4/projects/${encoded_path}/pipelines?ref=${default_branch}&per_page=1" \
    2>/dev/null || echo "[]")
  local pipeline_status sha commit_url
  pipeline_status=$(echo "$pipelines_json" | python3 -c \
    "import json,sys; d=json.load(sys.stdin); print(d[0].get('status','unknown') if d else 'no_pipeline')" \
    2>/dev/null || echo "unknown")
  sha=$(echo "$pipelines_json" | python3 -c \
    "import json,sys; d=json.load(sys.stdin); print(d[0].get('sha','') if d else '')" \
    2>/dev/null || echo "")
  commit_url="${API_URL}/${group_path}/-/commit/${sha}"

  (( checked++ )) || true
  local observation
  observation=$(python3 -m scripts.observe_commit_lifecycle \
    --provider gitlab --repository "$group_path" --commit-sha "$sha" \
    --api-root "${API_URL}/api/v4" 2>/dev/null || true)
  _append_lifecycle_result "$observation" "$repo" "$group_path" gitlab \
    "$default_branch" "$sha" "$commit_url" "$pipeline_status"
}

# ── Main loop ─────────────────────────────────────────────────────────────────
budget_exhausted=0
for repo in "${REPOS[@]}"; do
  if [[ "$PLATFORM" == "github" ]] && ! budget_check "$repo"; then
    budget_exhausted=1
    break
  fi

  if [[ -n "$REPO_FILTER" && "$repo" != *"$REPO_FILTER"* ]]; then
    continue
  fi

  case "$PLATFORM" in
    github) _check_github_repo "$repo" ;;
    gitlab) _check_gitlab_repo "$repo" ;;
  esac
done

if (( checked == 0 )); then
  warn "No repositories matched the requested scope/filter; results are unverified."
  _emit_scope_incomplete "No repositories were checked (empty scope or filter matched none)"
  exit 2
fi

if (( budget_exhausted )); then
  failing_repos=$(FSA_PREVIOUS="$failing_repos" FSA_TARGET="$TARGET_ORG" FSA_PLATFORM="$PLATFORM" python3 -c 'import json,os; items=json.loads(os.environ["FSA_PREVIOUS"]); items.append({"repo":"*","full_repo":os.environ["FSA_TARGET"],"platform":os.environ["FSA_PLATFORM"],"branch":"","sha":"","sha_short":"","url":"","classification":"incomplete","is_verified_success":False,"failures":["budget_exhausted"],"evidence":[],"errors":["Execution budget exhausted before all repositories were checked"]}); print(json.dumps(items))')
fi

info "Checked: ${checked} | Non-success/unverified: $(echo "$failing_repos" | python3 -c "import json,sys; print(len(json.load(sys.stdin)))" 2>/dev/null || echo '?') | Skipped: ${skipped}"

echo "$failing_repos"
if [[ "$failing_repos" != "[]" ]]; then
  exit 2
fi
