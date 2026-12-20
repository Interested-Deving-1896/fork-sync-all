#!/usr/bin/env bash
#
# Syncs the three pieroproietti GitLab forks from their GitHub upstreams.
# Mirrors all branches, tags, and creates GitLab Releases for any new tags.
#
# Repos synced:
#   github.com/pieroproietti/penguins-eggs      → openos-project/penguins-eggs_deving/penguins-eggs
#   github.com/pieroproietti/penguins-eggs-book → openos-project/penguins-eggs_deving/penguins-eggs-book
#   github.com/pieroproietti/oa-tools           → openos-project/penguins-eggs_deving/oa-tools
#
# Required CI variable:
#   GITLAB_TOKEN — PAT with api + write_repository scope
#
# Our local commits (CI files, docs) sit on branches that don't exist upstream
# (all-features, lts, feat/*, etc.) and are never touched by this script.
# Upstream branches (master, develop, main, devel) are updated only by fast-forward.
# Divergent refs are preserved and reported for manual review. Tags are additive.

set -uo pipefail

: "${GITLAB_TOKEN:?GITLAB_TOKEN is required}"

GL_API="https://gitlab.com/api/v4"

# Source gh_get for GitHub API calls (retry + rate-limit backoff).
# GH_TOKEN is optional here — only used for fetching GitHub release notes.
GH_TOKEN="${GH_TOKEN:-}"
if [[ -n "$GH_TOKEN" ]]; then
  source "$(dirname "${BASH_SOURCE[0]}")/includes/gh-api.sh"
fi

info()  { echo "[sync] $*" >&2; }
warn()  { echo "[warn] $*" >&2; }

# Redact credentials from provider command output without treating the token as
# a sed regular expression or replacement string.
redact_push_output() {
  GITLAB_TOKEN="$GITLAB_TOKEN" python3 -c '
import os, sys
token = os.environ.get("GITLAB_TOKEN", "")
content = sys.stdin.read()
sys.stdout.write(content.replace(token, "***TOKEN***") if token else content)
'
}

# gl_get <url> — GitLab REST GET with simple retry on transient errors (5xx/429).
gl_get() {
  local url="$1"
  local attempt max_retries=3
  for (( attempt=1; attempt<=max_retries; attempt++ )); do
    local out http_code
    out=$(curl -sf -w "\n__HTTP_CODE__:%{http_code}" \
      --header "PRIVATE-TOKEN: ${GITLAB_TOKEN}" "$url" 2>/dev/null) || true
    http_code=$(echo "$out" | grep -o '__HTTP_CODE__:[0-9]*' | cut -d: -f2)
    local body
    body=$(echo "$out" | grep -v '__HTTP_CODE__')
    if [[ "$http_code" == "429" ]]; then
      warn "GitLab rate limited — sleeping 60s (attempt ${attempt}/${max_retries})"
      sleep 60
      continue
    fi
    if [[ "$http_code" =~ ^5 ]]; then
      warn "GitLab server error ${http_code} — retrying in 10s (attempt ${attempt}/${max_retries})"
      sleep 10
      continue
    fi
    echo "$body"
    return 0
  done
  warn "gl_get failed after ${max_retries} attempts: ${url}"
  return 1
}

# Repos: "github_path|gitlab_project_id|upstream_branches"
# Note: penguins-eggs-book upstream has been inactive since 2024-07-12.
# It is kept as a read-only snapshot; sync is disabled to avoid noise.
# Active docs live in penguins-eggs/docs/ instead.
# Note: oa-tools main is a clean upstream mirror; CI lives on openos/ci branch.
REPOS=(
  "pieroproietti/penguins-eggs|81413430|master develop"
  "pieroproietti/oa-tools|81412997|main devel"
)

SYNCED=0
FAILED=0

for entry in "${REPOS[@]}"; do
  gh_path="${entry%%|*}"; rest="${entry#*|}"
  gl_pid="${rest%%|*}"; upstream_branches="${rest##*|}"
  gl_repo_name="${gh_path##*/}"

  info "──────────────────────────────────────────"
  info "Syncing ${gh_path} → project ${gl_pid}"

  # Get GitLab repo URL
  gl_url=$(gl_get "${GL_API}/projects/${gl_pid}" \
    | python3 -c "import sys,json; print(json.load(sys.stdin)['http_url_to_repo'])" 2>/dev/null)

  if [ -z "$gl_url" ]; then
    warn "Could not fetch GitLab URL for project ${gl_pid} — skipping"
    FAILED=$((FAILED + 1))
    continue
  fi

  gl_auth_url="${gl_url/https:\/\//https://oauth2:${GITLAB_TOKEN}@}"
  gh_url="https://github.com/${gh_path}.git"

  work_dir=$(mktemp -d)
  trap 'rm -rf "$work_dir"' RETURN

  # Clone mirror from GitHub
  info "Cloning ${gh_url} ..."
  if ! git clone --mirror "$gh_url" "$work_dir/mirror" 2>&1 | grep -v "^$"; then
    warn "Clone failed for ${gh_path}"
    FAILED=$((FAILED + 1))
    rm -rf "$work_dir"
    continue
  fi

  cd "$work_dir/mirror" || exit 1

  # Push all refs (branches + tags) to GitLab
  # --prune would delete our local-only branches, so we push selectively:
  # 1. All tags (safe — additive only)
  info "Pushing tags (additive; existing tag conflicts are rejected) ..."
  tag_push_output=$(git push "$gl_auth_url" --tags 2>&1)
  tag_push_status=$?
  if [[ "$tag_push_status" -ne 0 ]]; then
    warn "Tag push failed for ${gh_path}; stopping this repository sync without overwriting refs"
    printf '%s\n' "$tag_push_output" | redact_push_output | grep -v "^$" || true
    FAILED=$((FAILED + 1))
    cd /
    rm -rf "$work_dir"
    trap - RETURN
    continue
  fi
  [[ -n "$tag_push_output" ]] && printf '%s\n' "$tag_push_output" | redact_push_output | grep -v "^$" || true

  # 2. Upstream branches only. Ordinary pushes are fast-forward-only:
  # divergent GitLab branches are preserved and reported for manual review.
  branch_push_failed=false
  for branch in $upstream_branches; do
    ref="refs/heads/${branch}"
    if git show-ref --verify --quiet "$ref" 2>/dev/null; then
      info "Pushing branch ${branch} (fast-forward only) ..."
      branch_push_output=$(git push "$gl_auth_url" "${ref}:${ref}" 2>&1)
      branch_push_status=$?
      [[ -n "$branch_push_output" ]] && printf '%s\n' "$branch_push_output" | redact_push_output | grep -v "^$" || true
      if [[ "$branch_push_status" -ne 0 ]]; then
        warn "Fast-forward push rejected for ${gh_path}:${branch}; preserving the GitLab ref for manual review"
        branch_push_failed=true
        break
      fi
    else
      info "Branch ${branch} not found in upstream — skipping"
    fi
  done

  if [[ "$branch_push_failed" == "true" ]]; then
    FAILED=$((FAILED + 1))
    cd /
    rm -rf "$work_dir"
    trap - RETURN
    continue
  fi

  # 3. Create GitLab Releases for any new tags that have GitHub release notes
  info "Syncing releases ..."
  if [[ -n "$GH_TOKEN" ]]; then
    gh_releases=$(gh_get "https://api.github.com/repos/${gh_path}/releases?per_page=100" 2>/dev/null || echo "[]")
  else
    gh_releases=$(curl -sf "https://api.github.com/repos/${gh_path}/releases?per_page=100" 2>/dev/null || echo "[]")
  fi
  gl_releases=$(gl_get "${GL_API}/projects/${gl_pid}/releases?per_page=100" || echo "[]")

  # shellcheck disable=SC2034
  existing_tags=$(echo "$gl_releases" | python3 -c \
    "import sys,json; [print(r['tag_name']) for r in json.load(sys.stdin)]" 2>/dev/null || true)

  GH_RELEASES_JSON="$gh_releases" python3 - << 'PYEOF'
import sys, json, os, urllib.request, urllib.error

releases = json.loads(os.environ.get("GH_RELEASES_JSON", "[]"))
token = os.environ.get("GITLAB_TOKEN", "")
api = os.environ.get("GL_API", "")
pid = os.environ.get("GL_PID", "")
gh_path = os.environ.get("GH_PATH", "")
existing = set(os.environ.get("EXISTING_TAGS", "").splitlines())

for r in releases:
    tag = r["tag_name"]
    if tag in existing:
        print(f"  release {tag} already exists — skip")
        continue
    name = r.get("name") or tag
    body = r.get("body") or ""
    published = r["published_at"]
    desc = (
        f"> Mirrored from [{gh_path} {tag}]"
        f"(https://github.com/{gh_path}/releases/tag/{tag})\n\n{body}"
    )
    payload = json.dumps({
        "name": name, "tag_name": tag,
        "description": desc, "released_at": published,
    }).encode()
    req = urllib.request.Request(
        f"{api}/projects/{pid}/releases",
        data=payload,
        headers={"PRIVATE-TOKEN": token, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            d = json.load(resp)
            print(f"  ✅ release {tag}")
    except urllib.error.HTTPError as e:
        body_err = e.read().decode()
        if "already exists" in body_err or "already been taken" in body_err:
            print(f"  release {tag} already exists — skip")
        else:
            print(f"  ⚠️  release {tag}: HTTP {e.code} {body_err[:100]}")
PYEOF

  cd /
  rm -rf "$work_dir"
  trap - RETURN

  info "✅ ${gl_repo_name} done"
  SYNCED=$((SYNCED + 1))
done

echo ""
info "Complete — synced: ${SYNCED} | failed: ${FAILED}"
[ "$FAILED" -eq 0 ] || exit 1
