#!/usr/bin/env bash
#
# Collect open PRs from OSP and OOC mirror orgs and open matching PRs in
# Interested-Deving-1896 (the source of truth), then enable auto-merge so
# they land automatically once CI passes.
#
# Flow:
#   OpenOS-Project-OSP  ──┐
#                          ├─► this script ─► Interested-Deving-1896/<repo>
#   OpenOS-Project-OOC  ──┘
#
# For each open PR found in a mirror org:
#   1. Skip if the upstream repo doesn't exist in Interested-Deving-1896.
#   2. Skip if a PR for the same branch already exists upstream.
#   3. Push the PR's head branch into the upstream repo.
#   4. Open a PR upstream referencing the origin.
#   5. Enable auto-merge (squash) on the upstream PR.
#
# Requires:
#   GH_TOKEN        — PAT with repo + workflow + pull_request scopes on all three owners
#   UPSTREAM_OWNER  — e.g. Interested-Deving-1896
#   MIRROR_ORGS     — space-separated, e.g. "OpenOS-Project-OSP OpenOS-Project-Ecosystem-OOC"
#
set -uo pipefail

# Global #1011 fail-closed writer gate. Read-only planning is separate;
# no provider mutation is permitted unless a future authorization explicitly
# enables this entrypoint. Missing/unknown values remain disabled.
if [[ "${FSA_WRITER_AUTOMATION_ENABLED:-false}" != "true" ]]; then
  echo "[writer-gate] blocked: FSA_WRITER_AUTOMATION_ENABLED is not explicitly true; no writes performed." >&2
  exit 0
fi

: "${GH_TOKEN:?GH_TOKEN is required}"
: "${UPSTREAM_OWNER:?UPSTREAM_OWNER is required}"
: "${MIRROR_ORGS:?MIRROR_ORGS is required}"

DRY_RUN="${DRY_RUN:-false}"
REPO_FILTER="${REPO_FILTER:-}"

API="https://api.github.com"
AUTH=(-H "Authorization: token ${GH_TOKEN}" -H "Accept: application/vnd.github+json")
PER_PAGE=100


# ── Budget guard ─────────────────────────────────────────────────────────────
source "$(dirname "${BASH_SOURCE[0]}")/includes/budget.sh"
budget_init

opened=0
skipped=0
failed=0

# Repos not pushed within this window are skipped — saves API quota on idle repos.
# Set to 90 min (slightly > hourly interval) to avoid missing edge cases.
PRS_CUTOFF=$(( $(date +%s) - 5400 ))

# ── helpers ──────────────────────────────────────────────────────────────────

sanitize() { sed "s/${GH_TOKEN}/***TOKEN***/g"; }

api_get() {
  local url="$1"; shift
  local attempt=0
  while true; do
    local out http_code body
    out=$(curl --disable -s -w "\n%{http_code}" "${AUTH[@]}" "$@" "$url")
    http_code=$(tail -1 <<< "$out")
    body=$(head -n -1 <<< "$out")
    if [[ "$http_code" =~ ^2 ]]; then
      echo "$body"; return 0
    elif [[ "$http_code" == "403" || "$http_code" == "429" ]]; then
      (( attempt++ )) || true
      if (( attempt >= 3 )); then echo "$body"; return 1; fi
      local reset now sleep_sec
      reset=$(curl -sI "${AUTH[@]}" "$url" \
        | grep -i x-ratelimit-reset | awk '{print $2}' | tr -d '\r')
      now=$(date +%s)
      sleep_sec=$(( reset > now ? reset - now + 2 : 30 ))
      echo "Rate limited — sleeping ${sleep_sec}s" >&2
      sleep "$sleep_sec"
    else
      echo "$body"; return 1
    fi
  done
}

api_post() {
  local url="$1"; shift
  curl --disable --silent -X POST "${AUTH[@]}" -H "Content-Type: application/json" \
    --data "$1" "$url"
}

api_put() {
  local url="$1"; shift
  curl --disable --silent -X PUT "${AUTH[@]}" -H "Content-Type: application/json" \
    --data "$1" "$url"
}

# Get all open PRs for a repo (handles pagination)
get_open_prs() {
  local org="$1" repo="$2"
  local page=1
  while true; do
    local result
    result=$(api_get "${API}/repos/${org}/${repo}/pulls?state=open&per_page=${PER_PAGE}&page=${page}")
    local count
    count=$(echo "$result" | jq 'if type=="array" then length else 0 end' 2>/dev/null || echo 0)
    [[ "$count" -eq 0 ]] && break
    echo "$result" | jq -c '.[]'
    (( page++ ))
  done
}

# Check if upstream repo exists
upstream_exists() {
  local repo="$1"
  local status
  status=$(curl --disable --silent -o /dev/null -w "%{http_code}" \
    "${AUTH[@]}" "${API}/repos/${UPSTREAM_OWNER}/${repo}")
  [[ "$status" == "200" ]]
}

# Check if a PR for this branch already exists upstream
upstream_pr_exists() {
  local repo="$1" branch="$2"
  local count
  count=$(api_get "${API}/repos/${UPSTREAM_OWNER}/${repo}/pulls?state=open&head=${UPSTREAM_OWNER}:${branch}&per_page=1" | \
    jq 'if type=="array" then length else 0 end' 2>/dev/null || echo 0)
  [[ "$count" -gt 0 ]]
}

# Push the PR branch from mirror into upstream
push_branch() {
  local mirror_org="$1" repo="$2" branch="$3"
  local tmpdir
  tmpdir=$(mktemp -d)
  # Guarantee cleanup on any exit path, including a failed cd
# shellcheck disable=SC2064
 
  trap "cd /; rm -rf '${tmpdir}'" RETURN
  local clone_url="https://x-access-token:${GH_TOKEN}@github.com/${mirror_org}/${repo}.git"
  local upstream_url="https://x-access-token:${GH_TOKEN}@github.com/${UPSTREAM_OWNER}/${repo}.git"

  if ! git clone --bare --branch "$branch" --single-branch "$clone_url" "${tmpdir}/${repo}.git" \
      2>&1 | sanitize; then
    return 1
  fi

  cd "${tmpdir}/${repo}.git" || return 1
  if ! git push "$upstream_url" "refs/heads/${branch}:refs/heads/${branch}" --force \
      2>&1 | sanitize; then
    return 1
  fi

  return 0
}

# Open a PR upstream
open_upstream_pr() {
  local repo="$1" branch="$2" title="$3" body="$4" base="$5"
  local payload
  payload=$(jq -n \
    --arg title "$title" \
    --arg body  "$body" \
    --arg head  "$branch" \
    --arg base  "$base" \
    '{title: $title, body: $body, head: $head, base: $base}')
  api_post "${API}/repos/${UPSTREAM_OWNER}/${repo}/pulls" "$payload"
}

# Enable auto-merge on a PR (squash strategy)
enable_auto_merge() {
  local repo="$1" pr_number="$2"
  # GraphQL is required for auto-merge
  local pr_node_id
  pr_node_id=$(api_get "${API}/repos/${UPSTREAM_OWNER}/${repo}/pulls/${pr_number}" | \
    jq -r '.node_id // empty')
  [[ -z "$pr_node_id" ]] && return 1

  local query
  query=$(jq -n --arg id "$pr_node_id" \
    '{query: "mutation { enablePullRequestAutoMerge(input: {pullRequestId: \($id), mergeMethod: SQUASH}) { pullRequest { autoMergeRequest { mergeMethod } } } }"}')

  curl --disable --silent -X POST \
    "${AUTH[@]}" \
    -H "Content-Type: application/json" \
    --data "$query" \
    "https://api.github.com/graphql" | jq -r '.data.enablePullRequestAutoMerge.pullRequest.autoMergeRequest.mergeMethod // .errors[0].message // "unknown"'
}

# ── main ─────────────────────────────────────────────────────────────────────

# Source GraphQL helpers if available — falls back to REST pagination
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/gh-graphql.sh
[[ -f "${SCRIPT_DIR}/gh-graphql.sh" ]] && source "${SCRIPT_DIR}/gh-graphql.sh"
source "${SCRIPT_DIR}/includes/pr-lifecycle.sh"
pr_lifecycle_init "upstream-prs.yml" "upstream-prs"

echo "Validating token..."
remaining=$(api_get "${API}/rate_limit" | jq -r '.resources.core.remaining // empty')
[[ -z "$remaining" ]] && { echo "ERROR: GH_TOKEN invalid or missing permissions."; exit 1; }
echo "Token valid. Core API requests remaining: $remaining"
echo ""

for mirror_org in $MIRROR_ORGS; do
    budget_check "${mirror_org}" || break
    pr_lifecycle_deferred && break   # stop outer loop if inner loop already deferred
  echo "════════════════════════════════════════"
  echo "Scanning PRs in ${mirror_org}..."
  echo "════════════════════════════════════════"

  # Use GraphQL to list repos (1 request per 100 repos) with REST fallback
  if declare -f graphql_repos_for_owner > /dev/null 2>&1; then
    repos=$(graphql_repos_for_owner "$mirror_org" 2>/dev/null)
  fi
  if [[ -z "${repos:-}" ]]; then
    repos=""
    page=1
    while true; do
      batch=$(api_get "${API}/orgs/${mirror_org}/repos?type=all&per_page=${PER_PAGE}&page=${page}" | \
        jq -r '.[].name' 2>/dev/null)
      [[ -z "$batch" ]] && break
      repos+=$'\n'"$batch"
      (( page++ ))
    done
  fi

    while IFS= read -r repo; do
      [[ -z "$repo" ]] && continue
      [[ -n "$REPO_FILTER" && "$repo" != *"$REPO_FILTER"* ]] && continue

      # Quota guard — defer remaining repos if quota is exhausted
      pr_lifecycle_defer "${mirror_org}/${repo}"
      pr_lifecycle_check "${mirror_org}/${repo}" || break

      # Skip if no upstream counterpart
      if ! upstream_exists "$repo"; then
        continue
      fi

      # Skip repos not pushed recently — avoids burning API quota on idle repos
      mirror_meta=$(api_get "${API}/repos/${mirror_org}/${repo}" 2>/dev/null)
      pushed_at=$(echo "$mirror_meta" | python3 -c "
import sys, json
from datetime import datetime, timezone
d = json.load(sys.stdin)
pushed = d.get('pushed_at') or d.get('updated_at') or ''
if not pushed:
    print(0)
    sys.exit()
epoch = int(datetime.fromisoformat(pushed.replace('Z','+00:00')).timestamp())
print(epoch)
" 2>/dev/null || echo 0)
      if [[ -n "$pushed_at" && "$pushed_at" -gt 0 && "$pushed_at" -lt "$PRS_CUTOFF" ]]; then
        continue
      fi

      # Get open PRs
      while IFS= read -r pr_json; do
        [[ -z "$pr_json" ]] && continue

        pr_number=$(echo "$pr_json" | jq -r '.number')
        pr_title=$(echo  "$pr_json" | jq -r '.title')
        pr_branch=$(echo "$pr_json" | jq -r '.head.ref')
        pr_base=$(echo   "$pr_json" | jq -r '.base.ref')
        pr_url=$(echo    "$pr_json" | jq -r '.html_url')
        pr_body=$(echo   "$pr_json" | jq -r '.body // ""')

        echo ""
        echo "  PR #${pr_number}: ${pr_title}"
        echo "  Branch: ${pr_branch} → ${pr_base}"
        echo "  Origin: ${pr_url}"

        # Skip if upstream PR already exists for this branch
        if upstream_pr_exists "$repo" "$pr_branch"; then
          echo "  → already upstreamed, skipping"
          (( skipped++ )) || true
          continue
        fi

        # Push branch upstream
        echo "  → pushing branch to ${UPSTREAM_OWNER}/${repo}..."
        if [[ "$DRY_RUN" == "true" ]]; then
          echo "  → [DRY_RUN] would push branch ${pr_branch}"
        elif ! push_branch "$mirror_org" "$repo" "$pr_branch" 2>&1 | sanitize; then
          echo "  → ERROR: failed to push branch"
          (( failed++ )) || true
          continue
        fi

        # Skip if branch has no diff from base — GitHub rejects PRs with
        # identical head and base (returns Validation Failed).
        compare=$(curl -sf \
          -H "Authorization: token ${GH_TOKEN}" \
          -H "Accept: application/vnd.github+json" \
          "${API}/repos/${UPSTREAM_OWNER}/${repo}/compare/${pr_base}...${pr_branch}" 2>/dev/null) || true
        ahead_by=$(echo "$compare" | jq -r '.ahead_by // 0')
        if [[ "$ahead_by" -eq 0 ]]; then
          echo "  → branch has no diff from ${pr_base} — skipping PR (already merged)"
          (( skipped++ )) || true
          continue
        fi

        # Build upstream PR body
        upstream_body="$(printf 'Upstreamed from %s#%s.\n\n---\n\n%s' "$mirror_org/${repo}" "$pr_number" "$pr_body")"

        if [[ "$DRY_RUN" == "true" ]]; then
          echo "  → [DRY_RUN] would open PR '${pr_title}' in ${UPSTREAM_OWNER}/${repo}"
          (( opened++ )) || true
          continue
        fi

        # Open upstream PR
        echo "  → opening PR in ${UPSTREAM_OWNER}/${repo}..."
        pr_response=$(open_upstream_pr "$repo" "$pr_branch" "$pr_title" "$upstream_body" "$pr_base")
        upstream_pr_number=$(echo "$pr_response" | jq -r '.number // empty')

        if [[ -z "$upstream_pr_number" ]]; then
          echo "  → ERROR: failed to open PR: $(echo "$pr_response" | jq -r '.message // .')"
          (( failed++ )) || true
          continue
        fi

        echo "  → opened ${UPSTREAM_OWNER}/${repo}#${upstream_pr_number}"

        # Enable auto-merge
        echo "  → enabling auto-merge..."
        merge_result=$(enable_auto_merge "$repo" "$upstream_pr_number")
        echo "  → auto-merge: $merge_result"

        (( opened++ )) || true
        pr_lifecycle_done "${mirror_org}/${repo}"

      done < <(get_open_prs "$mirror_org" "$repo")

    done <<< "$repos"
done

pr_lifecycle_report

echo ""
echo "════════════════════════════════════════"
echo "  Upstream PR sync complete"
echo "  PRs opened:  ${opened}"
echo "  PRs skipped: ${skipped}"
echo "  PRs failed:  ${failed}"
if pr_lifecycle_deferred; then
  echo "  Deferred:    yes (re-queued for next quota window)"
fi
echo "════════════════════════════════════════"

pr_lifecycle_deferred && exit 0
[[ "$failed" -gt 0 ]] && exit 1
budget_report
exit 0
