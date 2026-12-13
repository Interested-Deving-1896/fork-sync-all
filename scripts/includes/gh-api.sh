#!/usr/bin/env bash
# scripts/includes/gh-api.sh — shared GitHub API helper
#
# Source this file from any script that needs to call the GitHub REST API:
#
#   source "$(dirname "${BASH_SOURCE[0]}")/includes/gh-api.sh"
#
# Migration: many scripts carry a local gh_get() or gh_api() definition.
# Those should eventually be removed in favour of sourcing this file.
# gh_get() here is the canonical implementation — full retry with
# reset-aware backoff. Scripts with bare curl -sf gh_get() (no retry)
# will get improved behaviour automatically once migrated.
#
# Provides:
#   gh_api METHOD URL [CURL_ARGS...]  — authenticated REST call with rate-limit
#                                       retry and header capture
#   gh_get URL [CURL_ARGS...]         — convenience GET wrapper around gh_api;
#                                       returns body, exits 1 on unrecoverable error
#   gh_api_graphql QUERY              — GraphQL wrapper around gh_api
#   gh_create_repo OWNER NAME         — create a repository for the authenticated
#                                       user or an organization, as appropriate
#   merge_upstream FORK BRANCH        — POST merge-upstream for a GitHub fork
#   get_default_sha REPO BRANCH       — resolve a branch ref to its commit SHA
#
# Requires:
#   GH_TOKEN   — set before sourcing; must be a valid PAT
#
# Sets:
#   _GH_API_HEADER_FILE  — temp file for response headers (cleaned up on EXIT
#                          if this file sets the trap; callers that set their
#                          own EXIT trap must clean it up themselves via
#                          rm -f "$_GH_API_HEADER_FILE")
#
# Rate-limit behaviour:
#   HTTP 403/429: reads X-RateLimit-Reset, sleeps until reset (max 3 retries)
#   HTTP 5xx:     retries with 10s backoff (max 3 retries)
#   HTTP 404/409/422: returns body and exits with status 1 immediately

# Guard against double-sourcing
[[ -n "${_GH_API_LOADED:-}" ]] && return 0
_GH_API_LOADED=1

: "${GH_TOKEN:?GH_TOKEN must be set before sourcing gh-api.sh}"

_GH_API="https://api.github.com"
GH_API_LAST_HTTP_CODE=""
_GH_API_HEADER_FILE=$(mktemp)

# Clean up header file on exit — only if no trap is already set by the caller.
# Callers that set their own EXIT trap should add:
#   trap 'rm -f "$_GH_API_HEADER_FILE"' EXIT
if [[ "$(trap -p EXIT)" == "" ]]; then
  trap 'rm -f "$_GH_API_HEADER_FILE"' EXIT
fi

# ── gh_api ────────────────────────────────────────────────────────────────────
# Usage: gh_api METHOD URL [CURL_ARGS...]
# Prints response body to stdout. Returns 0 on 2xx, 1 on unrecoverable error.
gh_api() {
  local method="$1" url="$2"
  shift 2

  local max_retries=3
  local attempt=0

  while true; do
    local response http_code body

    local curl_status=0
    response=$(curl -sS -w "\n%{http_code}" \
      -X "$method" \
      -H "Authorization: token ${GH_TOKEN}" \
      -H "Accept: application/vnd.github+json" \
      -H "X-GitHub-Api-Version: 2022-11-28" \
      -D "$_GH_API_HEADER_FILE" \
      "$@" \
      "$url" 2>/dev/null) || curl_status=$?

    http_code=$(echo "$response" | tail -1)
    GH_API_LAST_HTTP_CODE="$http_code"
    body=$(echo "$response" | sed '$d')

    # curl transport failures can leave an empty response or HTTP 000. Never
    # treat either as a successful API call, and avoid numeric comparisons on
    # an invalid status. Retry with bounded backoff just like transient 5xx.
    if (( curl_status != 0 )) || [[ ! "$http_code" =~ ^[0-9]{3}$ || "$http_code" == "000" ]]; then
      (( attempt++ )) || true
      if (( attempt > max_retries )); then
        echo "  [gh-api] transport failure (curl exit ${curl_status:-unknown}, HTTP ${http_code:-missing})" >&2
        [[ -n "$body" ]] && echo "$body" >&2
        return 1
      fi
      echo "  [gh-api] transport failure (curl exit ${curl_status}, HTTP ${http_code:-missing}) — retrying in 10s (attempt ${attempt}/${max_retries})" >&2
      sleep 10
      continue
    fi

    if [[ "$http_code" == "403" || "$http_code" == "429" ]]; then
      (( attempt++ )) || true
      if (( attempt > max_retries )); then
        echo "$body"
        return 1
      fi
      local reset now wait_seconds
      reset=$(grep -i "x-ratelimit-reset:" "$_GH_API_HEADER_FILE" 2>/dev/null \
              | tr -d '\r' | awk '{print $2}')
      now=$(date +%s)
      wait_seconds=$(( ${reset:-0} - now + 5 ))
      if [[ "$wait_seconds" -gt 0 && "$wait_seconds" -lt 3700 ]]; then
        echo "  [gh-api] rate limited — waiting ${wait_seconds}s (attempt ${attempt}/${max_retries})" >&2
        sleep "$wait_seconds"
      else
        echo "  [gh-api] rate limited — backing off 60s (attempt ${attempt}/${max_retries})" >&2
        sleep 60
      fi
      continue

    elif [[ "$http_code" == "404" || "$http_code" == "409" || "$http_code" == "422" ]]; then
      echo "  [gh-api] request failed with HTTP ${http_code}" >&2
      echo "$body"
      return 1

    elif [[ "$http_code" -ge 500 ]]; then
      (( attempt++ )) || true
      if (( attempt > max_retries )); then
        echo "$body"
        return 1
      fi
      echo "  [gh-api] server error ${http_code} — retrying in 10s (attempt ${attempt}/${max_retries})" >&2
      sleep 10
      continue
    elif [[ "$http_code" -lt 200 || "$http_code" -ge 300 ]]; then
      # Only a 2xx response is success. Keep unhandled client errors and
      # redirects from masquerading as successful API operations.
      echo "  [gh-api] request failed with HTTP ${http_code}" >&2
      echo "$body"
      return 1
    fi

    echo "$body"
    return 0
  done
}

# ── gh_get ────────────────────────────────────────────────────────────────────
# Usage: gh_get URL [CURL_ARGS...]
# Convenience GET wrapper around gh_api. Identical retry/backoff behaviour.
# Prints response body to stdout. Returns 0 on 2xx, 1 on unrecoverable error.
#
# Drop-in replacement for the local gh_get() definitions found in individual
# scripts. Scripts can migrate by sourcing this file and removing their local
# definition — the behaviour is identical to the full-retry variants in
# check-osp-ci.sh and cleanup-branches.sh.
gh_get() {
  local url="$1"
  shift
  gh_api GET "$url" "$@"
}
# ── gh_repo_exists ───────────────────────────────────────────────────────────
# Usage: gh_repo_exists OWNER/NAME
# Returns 0 for a confirmed 200, 1 for a confirmed 404, and 2 for every
# unknown outcome (transport, permissions, rate limits, malformed JSON, etc.).
gh_repo_exists() {
  local repo="$1" response_file body api_rc=0
  response_file=$(mktemp) || return 2
  gh_get "${_GH_API}/repos/${repo}" > "$response_file" || api_rc=$?
  body=$(cat "$response_file")
  rm -f "$response_file"
  if (( api_rc == 0 )); then
    python3 -c '
import json,sys
try:
    data=json.load(sys.stdin)
except (ValueError, TypeError):
    raise SystemExit(1)
raise SystemExit(0 if isinstance(data,dict) and data.get("full_name") else 1)
' <<< "$body" && return 0
    return 2
  fi
  [[ "$GH_API_LAST_HTTP_CODE" == "404" ]] && return 1
  return 2
}

# ── gh_api_graphql ────────────────────────────────────────────────────────────
# Usage: gh_api_graphql QUERY_STRING
# Wraps gh_api for GraphQL. Prints the full JSON response.
gh_api_graphql() {
  local query="$1"
  local payload
  payload=$(python3 -c "import sys,json; print(json.dumps({'query': sys.argv[1]}))" "$query")
  gh_api POST "${_GH_API}/graphql" \
    -H "Content-Type: application/json" \
    -d "$payload"
}

# ── gh_create_repo ───────────────────────────────────────────────────────────
# Usage: gh_create_repo OWNER NAME [OBJECT_FORMAT] [PRIVATE]
# GitHub uses /user/repos for repositories owned by the authenticated user and
# /orgs/{org}/repos for organization repositories. Selecting the wrong endpoint
# returns a misleading 404, so resolve the authenticated login once and cache it.
# Prints the API response body and preserves gh_api's exit status.
_GH_AUTH_LOGIN="${_GH_AUTH_LOGIN:-}"

gh_resolve_authenticated_login() {
  if [[ -z "$_GH_AUTH_LOGIN" ]]; then
    local auth_json
    auth_json=$(gh_get "${_GH_API}/user") || {
      echo "$auth_json" >&2
      return 1
    }
    _GH_AUTH_LOGIN=$(python3 -c \
      'import json,sys; print(json.load(sys.stdin).get("login", ""))' \
      <<< "$auth_json" 2>/dev/null || true)
    if [[ -z "$_GH_AUTH_LOGIN" ]]; then
      echo '[gh-api] Unable to resolve authenticated GitHub login' >&2
      return 1
    fi
  fi
}

# ── Git object-format policy ─────────────────────────────────────────────────
# Git object format is distinct from SHA-256 content-integrity checksums.
# GitHub exposes the repository's native format through:
#   GET /repos/{owner}/{repo}/hash-algorithm
# Unknown/unsupported values are never guessed from object-ID length.
gh_repo_hash_algorithm() {
  local repo="$1" response algorithm
  response=$(gh_get "${_GH_API}/repos/${repo}/hash-algorithm") || return 1
  algorithm=$(python3 -c '
import json,sys
try:
    value=json.load(sys.stdin).get("hash_algorithm")
except (ValueError, AttributeError):
    raise SystemExit(1)
if value not in ("sha1", "sha256"):
    raise SystemExit(1)
print(value)
' <<< "$response") || {
    echo "[gh-api] unknown or unsupported Git object format for ${repo}" >&2
    return 1
  }
  printf '%s\n' "$algorithm"
}

# Detect the storage format of an already-cloned local repository.
git_repo_object_format() {
  local repo_dir="$1" format
  format=$(git -C "$repo_dir" rev-parse --show-object-format=storage 2>/dev/null) || return 1
  case "$format" in
    sha1|sha256) printf '%s\n' "$format" ;;
    *) echo "[gh-api] unknown or unsupported local Git object format" >&2; return 1 ;;
  esac
}

# ── gh_create_repo ────────────────────────────────────────────────────────────
# Usage: gh_create_repo OWNER NAME [OBJECT_FORMAT]
# Independent new repositories default to SHA-256. Import/mirror callers MUST
# pass the source repository's observed format to preserve object compatibility.
gh_create_repo() {
  local owner="$1" name="$2" object_format="${3:-sha256}" private="${4:-false}"
  case "$object_format" in
    sha1|sha256) ;;
    *) echo "[gh-api] invalid Git object format: ${object_format}" >&2; return 2 ;;
  esac
  case "$private" in
    true|false) ;;
    *) echo "[gh-api] invalid repository visibility: ${private}" >&2; return 2 ;;
  esac

  gh_resolve_authenticated_login || return 1

  local endpoint
  if [[ "$owner" == "$_GH_AUTH_LOGIN" ]]; then
    endpoint="${_GH_API}/user/repos"
  else
    endpoint="${_GH_API}/orgs/${owner}/repos"
  fi

  local payload
  payload=$(python3 -c \
    'import json,sys; print(json.dumps({"name":sys.argv[1],"private":sys.argv[3] == "true","auto_init":False,"hash_algorithm":sys.argv[2]}))' \
    "$name" "$object_format" "$private")
  gh_api POST "$endpoint" \
    -H "Content-Type: application/json" \
    -d "$payload"
}

# ── merge_upstream ────────────────────────────────────────────────────────────
# Usage: merge_upstream FORK_REPO BRANCH [DRY_RUN]
# Fast-forwards FORK_REPO/BRANCH to its upstream HEAD via the GitHub API.
# FORK_REPO format: owner/repo
# Returns 0 on success or already-up-to-date, 1 on unrecoverable divergence.
merge_upstream() {
  local fork="$1" branch="$2" dry="${3:-${DRY_RUN:-false}}"

  if [[ "$dry" == "true" ]]; then
    echo "  [gh-api][dry-run] would merge upstream: ${fork}@${branch}" >&2
    return 0
  fi

  local result merge_type
  result=$(gh_api POST "${_GH_API}/repos/${fork}/merge-upstream" \
    -H "Content-Type: application/json" \
    -d "{\"branch\":\"${branch}\"}" 2>&1) || true

  merge_type=$(echo "$result" \
    | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("merge_type","error"))' \
    2>/dev/null || echo "error")

  case "$merge_type" in
    merge)        echo "  [gh-api] merged:             ${fork}@${branch}" >&2 ;;
    fast-forward) echo "  [gh-api] fast-forwarded:     ${fork}@${branch}" >&2 ;;
    none)         echo "  [gh-api] already up-to-date: ${fork}@${branch}" >&2 ;;
    *)
      local msg
      msg=$(echo "$result" \
        | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("message","?"))' \
        2>/dev/null || echo "$result")
      echo "  [gh-api] merge failed for ${fork}@${branch}: ${msg}" >&2
      return 1
      ;;
  esac
  return 0
}

# ── get_default_sha ───────────────────────────────────────────────────────────
# Usage: get_default_sha REPO BRANCH
# Prints the commit SHA at REPO/BRANCH HEAD, or empty string on failure.
get_default_sha() {
  local repo="$1" branch="$2"
  gh_api GET "${_GH_API}/repos/${repo}/git/ref/heads/${branch}" \
    | python3 -c \
      'import sys,json; d=json.load(sys.stdin); print(d.get("object",{}).get("sha",""))' \
    2>/dev/null || echo ""
}
