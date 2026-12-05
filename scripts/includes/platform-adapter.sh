#!/usr/bin/env bash
#
# scripts/includes/platform-adapter.sh — git hosting platform abstraction
#
# Provides a uniform interface for interacting with different git hosting
# platforms (GitHub, GitLab, Gitea, Forgejo, Codeberg) so that sync scripts
# can be written once and work against any backend.
#
# ── Supported platforms ───────────────────────────────────────────────────────
#
#   github    — github.com (or GitHub Enterprise via PLATFORM_HOST)
#   gitlab    — gitlab.com (or self-hosted via PLATFORM_HOST)
#   gitea     — any Gitea instance (PLATFORM_HOST required)
#   forgejo   — any Forgejo instance (PLATFORM_HOST required)
#   codeberg  — codeberg.org (Forgejo-based; PLATFORM_HOST defaults to codeberg.org)
#
# ── Configuration env vars ────────────────────────────────────────────────────
#
#   PLATFORM          — one of: github | gitlab | gitea | forgejo | codeberg
#   PLATFORM_HOST     — base URL override (e.g. https://gitlab.mycompany.com)
#                       Defaults to the platform's canonical public host.
#   PLATFORM_TOKEN    — auth token for the platform
#   PLATFORM_NAMESPACE — namespace to operate on (user, organization, group,
#                        subgroup, workspace, or equivalent)
#   PLATFORM_NAMESPACE_KIND — optional kind hint; defaults to namespace
#   PLATFORM_ORG      — deprecated compatibility alias for PLATFORM_NAMESPACE
#
# ── Functions ─────────────────────────────────────────────────────────────────
#
#   pa_init PLATFORM [HOST]
#     Initialise the adapter. Must be called before any other pa_* function.
#     Sets PA_HOST, PA_API, PA_AUTH_HEADER, PA_CLONE_PREFIX.
#
#   pa_list_projects NAMESPACE
#     Print one project name per line for the given namespace.
#     Handles pagination automatically.
#
#   pa_project_exists NAMESPACE PROJECT
#     Returns 0 if the project exists, 1 otherwise.
#
#   pa_clone_url ORG REPO
#     Print the authenticated HTTPS clone URL for the repo.
#
#   pa_push_url ORG REPO
#     Print the authenticated HTTPS push URL for the repo.
#     Same as clone_url for most platforms; separated for clarity.
#
#   pa_create_repo ORG REPO [DESCRIPTION]
#     Create the repo if it doesn't exist. No-op if it already exists.
#     Returns 0 on success or if already exists.
#
#   pa_api_get URL
#     Authenticated GET against the platform API. Handles rate-limit retry
#     (HTTP 429/403) with reset-aware backoff up to 3 attempts.
#     Prints response body on success; empty string on failure.
#
#   pa_rate_limit_remaining
#     Print the number of remaining API calls for the current token.
#     Returns 0 always (best-effort; not all platforms expose this).
#
#   pa_capacity_supports CAPABILITY
#     Test whether a capacity signal can be obtained in the current
#     configuration. Capabilities: configured-fallback, status-endpoint,
#     runner-job-query, native-limit, native-running, native-queued.
#
#   pa_capacity_capabilities
#     Print a JSON description of the capacity signals available for the
#     current platform/configuration.
#
#   pa_query_capacity [SCOPE]
#     Print a normalized JSON capacity observation. Native hosted-runner
#     account limits are not exposed by these platforms' stable project APIs,
#     so unset values remain null instead of being guessed. Operators can set
#     PA_CAPACITY_LIMIT, PA_CAPACITY_RUNNING, PA_CAPACITY_QUEUED and
#     PA_CAPACITY_OLDEST_QUEUED_SECONDS, or provide an authenticated
#     PA_CAPACITY_STATUS_URL returning those fields. GitLab can additionally
#     count running jobs for PA_CAPACITY_GITLAB_RUNNER_IDS.
#
# Guard against double-sourcing
[[ -n "${_PLATFORM_ADAPTER_LOADED:-}" ]] && return 0
_PLATFORM_ADAPTER_LOADED=1

# ── Internal state ────────────────────────────────────────────────────────────
PA_PLATFORM=""
PA_HOST=""
PA_API=""
PA_AUTH_HEADER=""
PA_CLONE_PREFIX=""   # https://TOKEN@host
PA_NAMESPACE=""
PA_NAMESPACE_KIND=""
_PA_HEADER_TMP=""

_pa_warn() { echo "[platform-adapter][warn] $*" >&2; }
_pa_info() { echo "[platform-adapter] $*" >&2; }

# ── pa_init ───────────────────────────────────────────────────────────────────
pa_init() {
  local platform="${1:-${PLATFORM:-}}"
  local host_override="${2:-${PLATFORM_HOST:-}}"
  local token="${PLATFORM_TOKEN:-${GH_TOKEN:-${GITLAB_TOKEN:-}}}"

  [[ -z "$platform" ]] && { _pa_warn "PLATFORM is required"; return 1; }
  [[ -z "$token"    ]] && { _pa_warn "PLATFORM_TOKEN (or GH_TOKEN/GITLAB_TOKEN) is required"; return 1; }

  PA_PLATFORM="$platform"
  PA_NAMESPACE="${PLATFORM_NAMESPACE:-${PLATFORM_ORG:-}}"
  PA_NAMESPACE_KIND="${PLATFORM_NAMESPACE_KIND:-namespace}"
  _PA_HEADER_TMP=$(mktemp)
  trap 'rm -f "$_PA_HEADER_TMP"' EXIT

  case "$platform" in
    github)
      PA_HOST="${host_override:-https://github.com}"
      PA_API="${host_override:+${host_override}/api/v3}"; PA_API="${PA_API:-https://api.github.com}"
      PA_AUTH_HEADER="Authorization: token ${token}"
      PA_CLONE_PREFIX="${PA_HOST/https:\/\//https://x-access-token:${token}@}"
      ;;
    gitlab)
      PA_HOST="${host_override:-https://gitlab.com}"
      PA_API="${PA_HOST}/api/v4"
      PA_AUTH_HEADER="PRIVATE-TOKEN: ${token}"
      PA_CLONE_PREFIX="${PA_HOST/https:\/\//https://oauth2:${token}@}"
      ;;
    gitea|forgejo)
      [[ -z "$host_override" ]] && { _pa_warn "${platform}: PLATFORM_HOST is required (no canonical public host)"; return 1; }
      PA_HOST="$host_override"
      PA_API="${PA_HOST}/api/v1"
      PA_AUTH_HEADER="Authorization: token ${token}"
      PA_CLONE_PREFIX="${PA_HOST/https:\/\//https://x-access-token:${token}@}"
      ;;
    codeberg)
      PA_HOST="${host_override:-https://codeberg.org}"
      PA_API="${PA_HOST}/api/v1"
      PA_AUTH_HEADER="Authorization: token ${token}"
      PA_CLONE_PREFIX="${PA_HOST/https:\/\//https://x-access-token:${token}@}"
      ;;
    *)
      _pa_warn "Unknown platform '${platform}'. Supported: github gitlab gitea forgejo codeberg"
      return 1
      ;;
  esac

  _pa_info "Initialised: platform=${PA_PLATFORM} host=${PA_HOST} api=${PA_API}"
}

# ── pa_api_get ────────────────────────────────────────────────────────────────
pa_api_get() {
  local url="$1"
  local max_retries=3 attempt=0

  while true; do
    local out http_code body
    out=$(curl -sf -w "\n%{http_code}" \
      -D "$_PA_HEADER_TMP" \
      -H "$PA_AUTH_HEADER" \
      -H "Accept: application/json" \
      "$url" 2>/dev/null) || true
    http_code=$(echo "$out" | tail -1)
    body=$(echo "$out" | sed '$d')

    if [[ "$http_code" == "429" || "$http_code" == "403" ]]; then
      (( attempt++ )) || true
      if (( attempt > max_retries )); then
        _pa_warn "API GET ${url} failed after ${max_retries} retries (HTTP ${http_code})"
        echo ""
        return 1
      fi
      # Try to read reset time from headers (GitHub: X-RateLimit-Reset, GitLab: RateLimit-Reset)
      local reset now wait=60
      reset=$(grep -i "x-ratelimit-reset:\|ratelimit-reset:" "$_PA_HEADER_TMP" 2>/dev/null \
        | tr -d '\r' | awk '{print $2}' | head -1)
      now=$(date +%s)
      if [[ -n "$reset" && "$reset" =~ ^[0-9]+$ ]]; then
        wait=$(( reset - now + 5 ))
        (( wait < 5   )) && wait=5
        (( wait > 3700 )) && wait=60
      fi
      _pa_warn "Rate limited (HTTP ${http_code}) — sleeping ${wait}s (attempt ${attempt}/${max_retries})"
      sleep "$wait"
      continue
    fi

    echo "$body"
    [[ "$http_code" =~ ^2 ]] && return 0
    return 1
  done
}

# ── pa_list_repos ─────────────────────────────────────────────────────────────
pa_list_repos() {
  local org="$1"
  local include_nested="${2:-false}"
  local page=1

  while true; do
    local url repos_json names

    case "$PA_PLATFORM" in
      github)
        # Try org endpoint first; fall back to user repos
        url="${PA_API}/orgs/${org}/repos?per_page=100&page=${page}&type=all"
        repos_json=$(pa_api_get "$url" 2>/dev/null)
        if [[ -z "$repos_json" || "$repos_json" == "[]" ]]; then
          url="${PA_API}/users/${org}/repos?per_page=100&page=${page}&type=all"
          repos_json=$(pa_api_get "$url" 2>/dev/null || echo "[]")
        fi
        names=$(echo "$repos_json" | python3 -c \
          "import sys,json; [print(r['name']) for r in json.load(sys.stdin)]" 2>/dev/null || true)
        ;;
      gitlab)
        # org is a group path (e.g. openos-project or openos-project/core)
        local encoded_org
        encoded_org=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote('${org}',safe=''))")
        url="${PA_API}/groups/${encoded_org}/projects?per_page=100&page=${page}&include_subgroups=${include_nested}&archived=false"
        repos_json=$(pa_api_get "$url" 2>/dev/null || echo "[]")
        names=$(echo "$repos_json" | python3 -c \
          "import sys,json; [print(r['path']) for r in json.load(sys.stdin)]" 2>/dev/null || true)
        ;;
      gitea|forgejo|codeberg)
        url="${PA_API}/orgs/${org}/repos?limit=50&page=${page}"
        repos_json=$(pa_api_get "$url" 2>/dev/null || echo "[]")
        names=$(echo "$repos_json" | python3 -c \
          "import sys,json; [print(r['name']) for r in json.load(sys.stdin)]" 2>/dev/null || true)
        ;;
    esac

    [[ -z "$names" ]] && break
    echo "$names"

    local count
    count=$(echo "$names" | wc -l)
    # GitHub/GitLab page at 100; Gitea/Forgejo at 50
    local page_size=100
    [[ "$PA_PLATFORM" == "gitea" || "$PA_PLATFORM" == "forgejo" || "$PA_PLATFORM" == "codeberg" ]] && page_size=50
    (( count < page_size )) && break
    (( page++ ))
  done
}

# Print full namespace/project coordinates. Unlike pa_list_repos, this keeps a
# GitLab subgroup in the result, which is required when a root-group inventory
# spans nested namespaces.
pa_list_project_coordinates() {
  local namespace="$1"
  local include_nested="${2:-false}"
  local page=1 page_size=100
  [[ "$PA_PLATFORM" =~ ^(gitea|forgejo|codeberg)$ ]] && page_size=50

  while true; do
    local url projects_json coordinates encoded_namespace
    case "$PA_PLATFORM" in
      github)
        url="${PA_API}/orgs/${namespace}/repos?per_page=100&page=${page}&type=all"
        projects_json=$(pa_api_get "$url" 2>/dev/null)
        if [[ -z "$projects_json" || "$projects_json" == "[]" ]]; then
          url="${PA_API}/users/${namespace}/repos?per_page=100&page=${page}&type=all"
          projects_json=$(pa_api_get "$url" 2>/dev/null || echo "[]")
        fi
        ;;
      gitlab)
        encoded_namespace=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1],safe=''))" "$namespace")
        url="${PA_API}/groups/${encoded_namespace}/projects?per_page=100&page=${page}&include_subgroups=${include_nested}&archived=false"
        projects_json=$(pa_api_get "$url" 2>/dev/null || echo "[]")
        ;;
      gitea|forgejo|codeberg)
        url="${PA_API}/orgs/${namespace}/repos?limit=50&page=${page}"
        projects_json=$(pa_api_get "$url" 2>/dev/null || echo "[]")
        ;;
    esac
    coordinates=$(echo "$projects_json" | python3 -c \
      "import sys,json; [print(p.get('path_with_namespace') or p.get('full_name') or '${namespace}/'+p['name']) for p in json.load(sys.stdin)]" \
      2>/dev/null || true)
    [[ -z "$coordinates" ]] && break
    echo "$coordinates"
    (( $(echo "$coordinates" | wc -l) < page_size )) && break
    (( page++ )) || true
  done
}

# ── pa_repo_exists ────────────────────────────────────────────────────────────
pa_repo_exists() {
  local org="$1" repo="$2"
  local url result

  case "$PA_PLATFORM" in
    github)          url="${PA_API}/repos/${org}/${repo}" ;;
    gitlab)
      local encoded
      encoded=$(python3 -c "import urllib.parse; print(urllib.parse.quote('${org}/${repo}',safe=''))")
      url="${PA_API}/projects/${encoded}"
      ;;
    gitea|forgejo|codeberg) url="${PA_API}/repos/${org}/${repo}" ;;
  esac

  result=$(pa_api_get "$url" 2>/dev/null)
  [[ -n "$result" && "$result" != "null" ]]
}

pa_project_default_branch() {
  local namespace="$1" project="$2" url encoded result
  case "$PA_PLATFORM" in
    github|gitea|forgejo|codeberg)
      url="${PA_API}/repos/${namespace}/${project}"
      ;;
    gitlab)
      encoded=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1],safe=''))" "${namespace}/${project}")
      url="${PA_API}/projects/${encoded}"
      ;;
  esac
  result=$(pa_api_get "$url" 2>/dev/null) || return 1
  echo "$result" | python3 -c \
    "import json,sys; value=json.load(sys.stdin).get('default_branch'); value and print(value)" \
    2>/dev/null
}

# Read a project file from its default branch and write decoded bytes to stdout.
pa_read_project_file() {
  local namespace="$1" project="$2" path="$3" ref="${4:-}"
  local encoded_project encoded_path encoded_ref url result
  if [[ -z "$ref" ]]; then
    ref=$(pa_project_default_branch "$namespace" "$project") || return 1
  fi
  [[ -z "$ref" ]] && return 1
  encoded_ref=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1],safe=''))" "$ref")
  case "$PA_PLATFORM" in
    github|gitea|forgejo|codeberg)
      url="${PA_API}/repos/${namespace}/${project}/contents/${path}?ref=${encoded_ref}"
      ;;
    gitlab)
      encoded_project=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1],safe=''))" "${namespace}/${project}")
      encoded_path=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1],safe=''))" "$path")
      url="${PA_API}/projects/${encoded_project}/repository/files/${encoded_path}?ref=${encoded_ref}"
      ;;
  esac
  result=$(pa_api_get "$url" 2>/dev/null) || return 1
  echo "$result" | python3 -c \
    "import base64,json,sys; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)['content']))" \
    2>/dev/null
}

# ── pa_clone_url ──────────────────────────────────────────────────────────────
pa_clone_url() {
  local org="$1" repo="$2"
  echo "${PA_CLONE_PREFIX}/${org}/${repo}.git"
}

# ── pa_push_url ───────────────────────────────────────────────────────────────
pa_push_url() {
  local org="$1" repo="$2"
  pa_clone_url "$org" "$repo"
}

# ── pa_create_repo ────────────────────────────────────────────────────────────
pa_create_repo() {
  local org="$1" repo="$2" description="${3:-Mirrored repository}"
  local token="${PLATFORM_TOKEN:-${GH_TOKEN:-${GITLAB_TOKEN:-}}}"

  # No-op if already exists
  if pa_repo_exists "$org" "$repo"; then
    _pa_info "  ${org}/${repo} already exists — skipping create"
    return 0
  fi

  _pa_info "  Creating ${org}/${repo} on ${PA_PLATFORM}"

  local payload http_code
  case "$PA_PLATFORM" in
    github)
      payload=$(python3 -c "import json; print(json.dumps({'name':'${repo}','description':'${description}','private':False,'auto_init':False}))")
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "$PA_AUTH_HEADER" \
        -H "Accept: application/vnd.github+json" \
        -H "Content-Type: application/json" \
        -d "$payload" \
        "${PA_API}/orgs/${org}/repos" 2>/dev/null || echo "0")
      ;;
    gitlab)
      local encoded_org
      encoded_org=$(python3 -c "import urllib.parse; print(urllib.parse.quote('${org}',safe=''))")
      local ns_id
      ns_id=$(pa_api_get "${PA_API}/groups/${encoded_org}" 2>/dev/null | \
        python3 -c "import sys,json; print(json.load(sys.stdin).get('id',''))" 2>/dev/null || echo "")
      [[ -z "$ns_id" ]] && { _pa_warn "Could not resolve GitLab namespace ID for ${org}"; return 1; }
      payload=$(python3 -c "import json; print(json.dumps({'name':'${repo}','path':'${repo}','namespace_id':${ns_id},'visibility':'public','description':'${description}','initialize_with_readme':False}))")
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "$PA_AUTH_HEADER" \
        -H "Content-Type: application/json" \
        -d "$payload" \
        "${PA_API}/projects" 2>/dev/null || echo "0")
      ;;
    gitea|forgejo|codeberg)
      payload=$(python3 -c "import json; print(json.dumps({'name':'${repo}','description':'${description}','private':False,'auto_init':False}))")
      http_code=$(curl -sf -o /dev/null -w "%{http_code}" \
        -X POST \
        -H "$PA_AUTH_HEADER" \
        -H "Content-Type: application/json" \
        -d "$payload" \
        "${PA_API}/orgs/${org}/repos" 2>/dev/null || echo "0")
      ;;
  esac

  if [[ "$http_code" =~ ^2 ]]; then
    _pa_info "  Created ${org}/${repo}"
    return 0
  else
    _pa_warn "  Failed to create ${org}/${repo} (HTTP ${http_code})"
    return 1
  fi
}

# ── pa_rate_limit_remaining ───────────────────────────────────────────────────
pa_rate_limit_remaining() {
  local remaining="unknown"
  case "$PA_PLATFORM" in
    github)
      remaining=$(pa_api_get "${PA_API}/rate_limit" 2>/dev/null | \
        python3 -c "import sys,json; print(json.load(sys.stdin)['resources']['core']['remaining'])" \
        2>/dev/null || echo "unknown")
      ;;
    gitlab)
      # GitLab exposes rate limit in response headers, not a dedicated endpoint.
      # Make a cheap call and read the header.
      curl -sf -o /dev/null -D "$_PA_HEADER_TMP" \
        -H "$PA_AUTH_HEADER" \
        "${PA_API}/version" 2>/dev/null || true
      remaining=$(grep -i "ratelimit-remaining:" "$_PA_HEADER_TMP" 2>/dev/null \
        | tr -d '\r' | awk '{print $2}' | head -1 || echo "unknown")
      ;;
    gitea|forgejo|codeberg)
      # Gitea/Forgejo: X-RateLimit-Remaining header on any response
      curl -sf -o /dev/null -D "$_PA_HEADER_TMP" \
        -H "$PA_AUTH_HEADER" \
        "${PA_API}/version" 2>/dev/null || true
      remaining=$(grep -i "x-ratelimit-remaining:" "$_PA_HEADER_TMP" 2>/dev/null \
        | tr -d '\r' | awk '{print $2}' | head -1 || echo "unknown")
      ;;
  esac
  echo "$remaining"
}

# ── Forge-neutral project vocabulary ─────────────────────────────────────────
# Capacity discovery
# Capacity values deliberately have no inferred defaults. Hosted-runner limits
# are not exposed by stable project APIs, GitLab runner inventory omits each
# manager's configured concurrency, and Gitea/Forgejo support varies by
# deployment. Unknown is safer than admitting work against an invented limit.
_pa_nonnegative_integer() {
  [[ "${1:-}" =~ ^[0-9]+$ ]]
}

pa_capacity_supports() {
  local capability="${1:-}"
  case "$capability" in
    configured-fallback) return 0 ;;
    status-endpoint) [[ -n "${PA_CAPACITY_STATUS_URL:-}" ]] ;;
    runner-job-query)
      [[ "$PA_PLATFORM" == "gitlab" && -n "${PA_CAPACITY_GITLAB_RUNNER_IDS:-}" ]]
      ;;
    native-limit|native-running|native-queued) return 1 ;;
    *)
      _pa_warn "Unknown capacity capability '${capability}'"
      return 2
      ;;
  esac
}

pa_capacity_capabilities() {
  local status_endpoint=false runner_job_query=false
  pa_capacity_supports status-endpoint && status_endpoint=true
  pa_capacity_supports runner-job-query && runner_job_query=true
  python3 - "$PA_PLATFORM" "$status_endpoint" "$runner_job_query" <<'PA_CAPABILITIES_PY'
import json
import sys

platform, status_endpoint, runner_job_query = sys.argv[1:]
print(json.dumps({
    "platform": platform,
    "configured_fallback": True,
    "status_endpoint": status_endpoint == "true",
    "runner_job_query": runner_job_query == "true",
    "native_limit": False,
    "native_running": False,
    "native_queued": False,
}, separators=(",", ":")))
PA_CAPABILITIES_PY
}

_pa_capacity_api_values() {
  local payload
  payload=$(pa_api_get "$PA_CAPACITY_STATUS_URL" 2>/dev/null) || return 1
  [[ -n "$payload" ]] || return 1
  python3 -c '
import json, sys

try:
    data = json.load(sys.stdin)
except (TypeError, ValueError):
    raise SystemExit(1)

def nonnegative(*names):
    for name in names:
        value = data.get(name)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value
    return None

values = [
    nonnegative("limit", "total"),
    nonnegative("running", "active"),
    nonnegative("queued", "waiting"),
    nonnegative("oldest_queued_seconds", "oldest_age_seconds"),
]
if all(value is None for value in values):
    raise SystemExit(1)
print("|".join("" if value is None else str(value) for value in values))
' <<<"$payload"
}

_pa_gitlab_running_jobs() {
  local runner_ids="${PA_CAPACITY_GITLAB_RUNNER_IDS:-}"
  [[ -n "$runner_ids" ]] || return 1
  local runner_id page payload count job_id valid_runners=0
  declare -A seen_jobs=()
  runner_ids=${runner_ids//,/ }
  for runner_id in $runner_ids; do
    [[ "$runner_id" =~ ^[0-9]+$ ]] || {
      _pa_warn "Ignoring invalid GitLab runner ID '${runner_id}'"
      continue
    }
    (( valid_runners++ )) || true
    page=1
    while true; do
      payload=$(pa_api_get "${PA_API}/runners/${runner_id}/jobs?status=running&per_page=100&page=${page}" 2>/dev/null) || return 1
      count=$(python3 -c 'import json,sys; data=json.load(sys.stdin); print(len(data) if isinstance(data,list) else -1)' <<<"$payload" 2>/dev/null) || return 1
      (( count >= 0 )) || return 1
      while IFS= read -r job_id; do
        [[ -n "$job_id" ]] && seen_jobs["$job_id"]=1
      done < <(python3 -c 'import json,sys; [print(job["id"]) for job in json.load(sys.stdin) if "id" in job]' <<<"$payload" 2>/dev/null) || return 1
      (( count < 100 )) && break
      (( page++ )) || true
    done
  done
  (( valid_runners > 0 )) || return 1
  echo "${#seen_jobs[@]}"
}

pa_query_capacity() {
  local scope="${1:-${PA_NAMESPACE:-}}"
  local limit="${PA_CAPACITY_LIMIT:-}" running="${PA_CAPACITY_RUNNING:-}"
  local queued="${PA_CAPACITY_QUEUED:-}" oldest="${PA_CAPACITY_OLDEST_QUEUED_SECONDS:-}"
  local source="unknown" api_values="" api_limit="" api_running="" api_queued="" api_oldest=""

  _pa_nonnegative_integer "$limit" || limit=""
  _pa_nonnegative_integer "$running" || running=""
  _pa_nonnegative_integer "$queued" || queued=""
  _pa_nonnegative_integer "$oldest" || oldest=""
  [[ -n "$limit$running$queued$oldest" ]] && source="configured"

  if pa_capacity_supports status-endpoint; then
    if api_values=$(_pa_capacity_api_values); then
      IFS='|' read -r api_limit api_running api_queued api_oldest <<<"$api_values"
      [[ -z "$limit" ]] && limit="$api_limit"
      [[ -z "$running" ]] && running="$api_running"
      [[ -z "$queued" ]] && queued="$api_queued"
      [[ -z "$oldest" ]] && oldest="$api_oldest"
      [[ "$source" == "configured" ]] && source="api+configured" || source="api"
    else
      _pa_warn "Capacity status endpoint did not return a valid observation"
    fi
  fi

  if [[ -z "$running" ]] && pa_capacity_supports runner-job-query; then
    if running=$(_pa_gitlab_running_jobs); then
      [[ "$source" == "unknown" ]] && source="runner-api" || source="${source}+runner-api"
    else
      running=""
      _pa_warn "Could not query configured GitLab runner jobs"
    fi
  fi

  python3 - "$PA_PLATFORM" "$scope" "$limit" "$running" "$queued" "$oldest" "$source" <<'PA_CAPACITY_PY'
import datetime
import json
import sys

platform, scope, limit, running, queued, oldest, source = sys.argv[1:]

def number(value):
    return int(value) if value else None

limit_value = number(limit)
running_value = number(running)
queued_value = number(queued)
known = sum(value is not None for value in (limit_value, running_value, queued_value))
if known == 3:
    confidence = "high" if "api" in source else "medium"
elif known:
    confidence = "low"
else:
    confidence = "unknown"
available = None
if limit_value is not None and running_value is not None:
    available = max(limit_value - running_value, 0)

print(json.dumps({
    "platform": platform,
    "scope": scope or None,
    "total": limit_value,
    "limit": limit_value,
    "running": running_value,
    "queued": queued_value,
    "available": available,
    "oldest_age_seconds": number(oldest),
    "oldest_queued_seconds": number(oldest),
    "confidence": confidence,
    "source": source,
    "observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
}, separators=(",", ":")))
PA_CAPACITY_PY
}

# Compatibility with noun-first callers.
pa_capacity_query() {
  pa_query_capacity "$@"
}

# Forge-neutral project vocabulary
# The original pa_*_repo functions remain public compatibility aliases. New
# subsystem code should use namespace/project terminology so GitHub's object
# model does not leak into GitLab groups/subgroups or other forge layouts.
pa_list_projects() {
  pa_list_repos "$@"
}

pa_project_exists() {
  pa_repo_exists "$@"
}

pa_project_clone_url() {
  pa_clone_url "$@"
}

pa_project_push_url() {
  pa_push_url "$@"
}

pa_create_project() {
  pa_create_repo "$@"
}


# Structured read-only transport. The response preserves HTTP and transport
# failures as data and never includes request headers or credentials.
pa_api_get_response() {
  local url="${1:?URL is required}"
  local headers_file body_file status curl_exit
  headers_file=$(mktemp) || return 1
  body_file=$(mktemp) || { rm -f "$headers_file"; return 1; }
  if status=$(curl -sS -D "$headers_file" -o "$body_file" -w '%{http_code}' \
      -H "$PA_AUTH_HEADER" -H "Accept: application/json" "$url" 2>/dev/null); then
    curl_exit=0
  else
    curl_exit=$?
  fi
  python3 - "$headers_file" "$body_file" "$status" "$curl_exit" <<'PA_RESPONSE_PY'
import json, sys
headers_path, body_path, status_text, curl_exit_text = sys.argv[1:]
headers = {}
try:
    for line in open(headers_path, encoding="iso-8859-1"):
        if ":" in line:
            name, value = line.split(":", 1)
            headers.setdefault(name.strip().lower(), []).append(value.strip())
except OSError:
    pass
try:
    body = open(body_path, encoding="utf-8", errors="replace").read()
except OSError:
    body = ""
try: status = int(status_text)
except (TypeError, ValueError): status = None
try: curl_exit = int(curl_exit_text)
except (TypeError, ValueError): curl_exit = 1
print(json.dumps({"http_status": status, "curl_exit": curl_exit,
    "ok": curl_exit == 0 and status is not None and 200 <= status < 300,
    "headers": headers, "body": body}, separators=(",", ":")))
PA_RESPONSE_PY
  local result=$?
  rm -f "$headers_file" "$body_file"
  return "$result"
}

# Consume every provider-advertised page. Any transport, HTTP, malformed-body,
# or safety-cap failure leaves complete=false; an empty successful final page
# is distinct from a failed request.
pa_api_get_pages() {
  local url="${1:?URL is required}" max_pages="${2:-100}"
  [[ "$max_pages" =~ ^[1-9][0-9]*$ ]] || { _pa_warn "max_pages must be positive"; return 2; }
  local state_file response next_url page_items page_ok pages
  state_file=$(mktemp) || return 1
  printf '{"items":[],"pages":0,"complete":false,"errors":[]}' >"$state_file"
  while true; do
    pages=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["pages"])' "$state_file")
    if (( pages >= max_pages )); then
      python3 - "$state_file" <<'PA_PAGE_CAP_PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d["errors"].append("pagination safety cap reached")
with open(p+'.next','w') as out: json.dump(d,out,separators=(',',':'))
PA_PAGE_CAP_PY
      mv "$state_file.next" "$state_file"
      break
    fi
    response=$(pa_api_get_response "$url") || {
      python3 - "$state_file" <<'PA_PAGE_TRANSPORT_PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d["errors"].append("structured transport failed")
with open(p+'.next','w') as out: json.dump(d,out,separators=(',',':'))
PA_PAGE_TRANSPORT_PY
      mv "$state_file.next" "$state_file"
      break
    }
    page_ok=$(python3 -c 'import json,sys; print("true" if json.load(sys.stdin).get("ok") else "false")' <<<"$response")
    if [[ "$page_ok" != "true" ]]; then
      python3 - "$state_file" "$response" <<'PA_PAGE_HTTP_PY'
import json,sys
p,r=sys.argv[1:]; d=json.load(open(p)); e=json.loads(r)
d["errors"].append("HTTP/transport failure: status=%s curl_exit=%s" % (e.get("http_status"),e.get("curl_exit")))
with open(p+'.next','w') as out: json.dump(d,out,separators=(',',':'))
PA_PAGE_HTTP_PY
      mv "$state_file.next" "$state_file"
      break
    fi
    page_items=$(python3 -c 'import json,sys; v=json.loads(json.load(sys.stdin)["body"]); assert isinstance(v,list); print(json.dumps(v,separators=(",",":")))' <<<"$response" 2>/dev/null) || {
      python3 - "$state_file" <<'PA_PAGE_JSON_PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d["errors"].append("response body was not a valid JSON array")
with open(p+'.next','w') as out: json.dump(d,out,separators=(',',':'))
PA_PAGE_JSON_PY
      mv "$state_file.next" "$state_file"
      break
    }
    python3 - "$state_file" "$page_items" <<'PA_PAGE_APPEND_PY'
import json,sys
p,raw=sys.argv[1:]; d=json.load(open(p)); d["items"].extend(json.loads(raw)); d["pages"]+=1
with open(p+'.next','w') as out: json.dump(d,out,separators=(',',':'))
PA_PAGE_APPEND_PY
    mv "$state_file.next" "$state_file"
    next_url=$(python3 - "$response" "$url" <<'PA_NEXT_URL_PY'
import json,re,sys
from urllib.parse import parse_qs,urlencode,urlsplit,urlunsplit
e=json.loads(sys.argv[1]); current=sys.argv[2]; nxt=None
for header in e.get("headers",{}).get("link",[]):
    for part in header.split(","):
        m=re.match(r'\s*<([^>]+)>\s*;\s*rel="?next"?',part,re.I)
        if m: nxt=m.group(1); break
    if nxt: break
if nxt: print(nxt)
else:
    pages=e.get("headers",{}).get("x-next-page",[])
    page=pages[-1].strip() if pages else ""
    if page:
        u=urlsplit(current); q=parse_qs(u.query,keep_blank_values=True); q["page"]=[page]
        print(urlunsplit((u.scheme,u.netloc,u.path,urlencode(q,doseq=True),u.fragment)))
PA_NEXT_URL_PY
)
    if [[ -z "$next_url" ]]; then
      python3 - "$state_file" <<'PA_PAGE_DONE_PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d["complete"]=True
with open(p+'.next','w') as out: json.dump(d,out,separators=(',',':'))
PA_PAGE_DONE_PY
      mv "$state_file.next" "$state_file"
      break
    fi
    url="$next_url"
  done
  cat "$state_file"
  rm -f "$state_file" "$state_file.next"
}
