#!/usr/bin/env bash
#
# Merges multiple git repositories into a single monorepo, preserving full
# commit history, tags, and Git LFS objects.
#
# Inspired by:
#   helpmatteo/multirepos-to-monorepo  — filter-repo + LFS + tag prefixing
#   sebmellen/monorepo-importer        — sequential merge approach
#   chrisdothtml/monorepo-import       — commit-replay for clean history
#   swingbit/mergeGitRepos             — YAML branch mapping
#   robinst/git-merge-repos            — N-parent merge commit (native bash impl)
#
# Strategy
# ────────
# For each source repo:
#   1. Clone it into a temp directory.
#   2. Run git filter-repo --to-subdirectory-filter <subdir> to rewrite all
#      commits so every file lives under <subdir>/.
#   3. Add it as a remote in the monorepo and fetch.
#   4. Merge with --allow-unrelated-histories into the target branch.
#
# N-parent merge (--nparent mode):
#   Instead of sequential merges, all source repos are fetched first, then
#   a single merge commit is created with N parents — one per source repo.
#   This produces a cleaner history graph but requires git 2.9+.
#
# Branch mapping:
#   BRANCH_MAP env var (JSON) controls which source branch maps to which
#   destination branch. Default: source default branch → MONOREPO_BRANCH.
#   Example: '{"develop":"main","release/1.0":"release-1.0"}'
#
# Required env vars:
#   GH_TOKEN          — GitHub PAT (repo + workflow scopes)
#   REPOS             — newline or space separated list of "url subdir" pairs
#                       e.g. "https://github.com/org/repo-a.git services/a"
#   MONOREPO_URL      — target monorepo clone URL (https)
#                       leave blank to auto-create in MONOREPO_OWNER
#
# Optional env vars:
#   MONOREPO_OWNER    — GitHub org for auto-create (default: Interested-Deving-1896)
#   MONOREPO_NAME     — repo name for auto-create
#   MONOREPO_BRANCH   — target branch in monorepo (default: main)
#   MONOREPO_PRIVATE  — true | false (default: false)
#   PREFIX_TAGS       — true | false — prefix tags with subdir name (default: true)
#   USE_GIT_LFS       — true | false — fetch and preserve LFS objects (default: false)
#   NPARENT           — true | false — single N-parent merge commit (default: false)
#   BRANCH_MAP        — JSON object mapping source branch → dest branch
#   SOURCE_TOKEN      — PAT for private source repos

set -uo pipefail

: "${GH_TOKEN:?GH_TOKEN is required}"
: "${REPOS:?REPOS is required — newline/space separated 'url subdir' pairs}"

MONOREPO_URL="${MONOREPO_URL:-}"
MONOREPO_OWNER="${MONOREPO_OWNER:-Interested-Deving-1896}"
MONOREPO_NAME="${MONOREPO_NAME:-monorepo}"
MONOREPO_BRANCH="${MONOREPO_BRANCH:-main}"
MONOREPO_PRIVATE="${MONOREPO_PRIVATE:-false}"
PREFIX_TAGS="${PREFIX_TAGS:-true}"
USE_GIT_LFS="${USE_GIT_LFS:-false}"
NPARENT="${NPARENT:-false}"
BRANCH_MAP="${BRANCH_MAP:-{}}"
SOURCE_TOKEN="${SOURCE_TOKEN:-}"
# When true, registers the monorepo in OSP mirror chain via add-mirror-repo.yml
MIRROR_MONOREPO="${MIRROR_MONOREPO:-false}"

GH_API="https://api.github.com"


# ── Budget guard ─────────────────────────────────────────────────────────────
# shellcheck source=includes/budget.sh
source "$(dirname "${BASH_SOURCE[0]}")/includes/budget.sh"
budget_init

info()  { echo "[merge-to-monorepo] $*" >&2; }
warn()  { echo "[merge-to-monorepo][warn] $*" >&2; }
error() { echo "[merge-to-monorepo][error] $*" >&2; exit 1; }

sanitize() {
  sed "s/${GH_TOKEN}/***TOKEN***/g" \
  | sed "s/${SOURCE_TOKEN:-NOTOKEN}/***TOKEN***/g"
}

# Use canonical gh_api with rate-limit retry, reset-aware backoff, 5xx retry.
source "$(dirname "${BASH_SOURCE[0]}")/includes/gh-api.sh"

# ── Dependency check ──────────────────────────────────────────────────────────

check_deps() {
  local missing=()
  command -v git          >/dev/null || missing+=(git)
  command -v git-filter-repo >/dev/null || missing+=(git-filter-repo)
  command -v python3      >/dev/null || missing+=(python3)
  if [[ ${#missing[@]} -gt 0 ]]; then
    error "Missing dependencies: ${missing[*]}"
  fi
  if [[ "$USE_GIT_LFS" == "true" ]]; then
    command -v git-lfs >/dev/null || error "git-lfs required when USE_GIT_LFS=true"
  fi
  info "git $(git --version | awk '{print $3}')"
  info "git-filter-repo $(git filter-repo --version 2>/dev/null || echo 'ok')"
}

# ── Branch resolution ─────────────────────────────────────────────────────────

# Returns the default branch of a cloned repo
detect_default_branch() {
  local repo_dir="$1"
  # Try symbolic-ref first (works on non-bare clones)
  git -C "$repo_dir" symbolic-ref refs/remotes/origin/HEAD 2>/dev/null \
    | sed 's|refs/remotes/origin/||' \
    || git -C "$repo_dir" remote show origin 2>/dev/null \
       | grep 'HEAD branch' | awk '{print $NF}' \
    || echo "main"
}

# Map a source branch name to a destination branch using BRANCH_MAP JSON
map_branch() {
  local src="$1"
  python3 -c "
import json, sys
m = json.loads('${BRANCH_MAP}')
print(m.get('${src}', '${MONOREPO_BRANCH}'))
" 2>/dev/null || echo "$MONOREPO_BRANCH"
}

# ── Monorepo setup ────────────────────────────────────────────────────────────

setup_monorepo() {
  local mono_dir="$1"
  local expected_format="\${SOURCE_OBJECT_FORMAT:?source object-format preflight is required}"
  local target_repo_exists=0 target_format auth_url target_owner target_name

  if [[ -n "$MONOREPO_URL" ]]; then
    read -r target_owner target_name < <(python3 - "$MONOREPO_URL" <<'PY'
import sys
from urllib.parse import urlsplit
u = urlsplit(sys.argv[1])
parts = [p for p in u.path.strip("/").removesuffix(".git").split("/") if p]
if u.scheme != "https" or u.hostname != "github.com" or len(parts) != 2 or u.username or u.password:
    raise SystemExit(1)
print(parts[0], parts[1])
PY
    ) || error "MONOREPO_URL must identify an HTTPS GitHub.com owner/repository; unsupported target provider"
    target_format=$(gh_repo_hash_algorithm "\${target_owner}/\${target_name}") ||
      error "Cannot verify destination Git object format; refusing monorepo import"
    [[ "$target_format" == "$expected_format" ]] ||
      error "Git object-format mismatch: sources=$expected_format destination=$target_format"
    info "Cloning existing monorepo \${target_owner}/\${target_name} ..."
    auth_url="\${MONOREPO_URL/https:\\/\\//https://\${GH_TOKEN}@}"
    git clone "$auth_url" "$mono_dir" 2>&1 | sanitize ||
      error "Could not clone existing monorepo destination"
  else
    info "Preparing monorepo \${MONOREPO_OWNER}/\${MONOREPO_NAME} (\${expected_format}) ..."
    gh_repo_exists "\${MONOREPO_OWNER}/\${MONOREPO_NAME}" || target_repo_exists=$?
    case "$target_repo_exists" in
      0)
        target_format=$(gh_repo_hash_algorithm "\${MONOREPO_OWNER}/\${MONOREPO_NAME}") ||
          error "Cannot verify existing destination Git object format"
        [[ "$target_format" == "$expected_format" ]] ||
          error "Git object-format mismatch: sources=$expected_format destination=$target_format"
        ;;
      1)
        gh_create_repo "$MONOREPO_OWNER" "$MONOREPO_NAME" "$expected_format" >/dev/null ||
          error "Failed to create \${MONOREPO_OWNER}/\${MONOREPO_NAME} with \${expected_format}"
        target_format=$(gh_repo_hash_algorithm "\${MONOREPO_OWNER}/\${MONOREPO_NAME}") ||
          error "Created destination but could not verify its Git object format; refusing clone/push"
        [[ "$target_format" == "$expected_format" ]] ||
          error "Created destination format mismatch: expected=$expected_format actual=$target_format"
        ;;
      *)
        error "Destination existence is unknown (lookup status=$target_repo_exists); refusing create"
        ;;
    esac
    MONOREPO_URL="https://github.com/\${MONOREPO_OWNER}/\${MONOREPO_NAME}.git"
    auth_url="https://\${GH_TOKEN}@github.com/\${MONOREPO_OWNER}/\${MONOREPO_NAME}.git"
    git clone "$auth_url" "$mono_dir" 2>&1 | sanitize ||
      error "Could not clone verified monorepo destination"
  fi

  local cloned_format
  cloned_format=$(git_repo_object_format "$mono_dir") ||
    error "Cannot determine cloned monorepo's native Git object format"
  [[ "$cloned_format" == "$expected_format" ]] ||
    error "Cloned destination format mismatch: sources=$expected_format destination=$cloned_format"

  if ! git -C "$mono_dir" rev-parse --verify "$MONOREPO_BRANCH" >/dev/null 2>&1; then
    git -C "$mono_dir" checkout -b "$MONOREPO_BRANCH" || error "Could not create target branch $MONOREPO_BRANCH"
  else
    git -C "$mono_dir" checkout "$MONOREPO_BRANCH" || error "Could not checkout target branch $MONOREPO_BRANCH"
  fi

  if ! git -C "$mono_dir" rev-parse HEAD >/dev/null 2>&1; then
    git -C "$mono_dir" commit --allow-empty -m "chore: initialise monorepo" || error "Could not initialise empty destination"
  fi
}

# ── Single repo preparation ───────────────────────────────────────────────────

prepare_source_repo() {
  local url="$1" subdir="$2" work_dir="$3"

  # Validate subdir (prevent path traversal)
  if [[ "$subdir" == ".." || "$subdir" == /* || "$subdir" == *..* ]]; then
    warn "Unsafe subdir '${subdir}' — skipping"
    return 1
  fi

  info "  Cloning ${url} ..."
  local auth_url="$url"
  if [[ -n "$SOURCE_TOKEN" && "$url" == https://* ]]; then
    auth_url="${url/https:\/\//https://oauth2:${SOURCE_TOKEN}@}"
  elif [[ "$url" == https://github.com/* ]]; then
    auth_url="${url/https:\/\//https://${GH_TOKEN}@}"
  fi

  if ! git clone "$auth_url" "$work_dir" 2>&1 | sanitize; then
    warn "  Clone failed for ${url}"
    return 1
  fi

  # Skip empty repos
  if ! git -C "$work_dir" rev-parse HEAD >/dev/null 2>&1; then
    warn "  Empty repo — skipping ${url}"
    return 1
  fi

  if [[ "$USE_GIT_LFS" == "true" ]]; then
    info "  Fetching LFS objects ..."
    git -C "$work_dir" lfs fetch --all 2>/dev/null || { warn "  LFS transfer failed for ${url}"; return 1; }
    git -C "$work_dir" lfs fsck || { warn "  LFS integrity check failed for ${url}"; return 1; }
  fi

  # Capture native storage format before any history rewriting.
  local source_object_format
  source_object_format=$(git_repo_object_format "$work_dir") || {
    warn "  Cannot determine native Git object format for \${url}; refusing import"
    return 1
  }
  printf '%s\n' "$source_object_format" > "\${work_dir}.object-format" || {
    warn "  Could not persist source object-format metadata for \${url}"
    return 1
  }

  # Capture the actual default branch before git-filter-repo removes origin metadata.
  local source_default_branch
  source_default_branch=$(git -C "$work_dir" symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null | sed 's|^origin/||' || true)
  if [[ -z "$source_default_branch" ]]; then
    source_default_branch=$(git -C "$work_dir" branch --show-current 2>/dev/null || true)
  fi
  [[ -n "$source_default_branch" ]] || { warn "  Could not determine default branch for ${url}"; return 1; }
  printf '%s\n' "$source_default_branch" > "${work_dir}.default-branch" || { warn "  Could not persist source branch metadata for ${url}"; return 1; }

  # Prefix tags to avoid collisions
  if [[ "$PREFIX_TAGS" == "true" ]]; then
    local safe_subdir="${subdir//\//-}"
    while IFS= read -r tag; do
      [[ -z "$tag" ]] && continue
      git -C "$work_dir" tag "${safe_subdir}-${tag}" "$tag" || { warn "  Could not prefix tag ${tag}"; return 1; }
      git -C "$work_dir" tag -d "$tag" || { warn "  Could not remove local source tag ${tag}"; return 1; }
    done < <(git -C "$work_dir" tag -l)
  fi

  # Rewrite history: move all files under subdir/
  info "  Rewriting history into ${subdir}/ ..."
  if ! git -C "$work_dir" filter-repo \
    --to-subdirectory-filter "$subdir" \
    --force \
    2>&1 | tail -3; then
    warn "  History rewrite failed for ${url}; refusing to use an unfiltered source tree"
    return 1
  fi

  return 0
}

# ── N-parent merge ────────────────────────────────────────────────────────────

# Creates a single merge commit with N parents — one per source repo.
# All source trees are merged into the monorepo in one commit.
nparent_merge() {
  local mono_dir="$1"
  shift
  local -a source_dirs=("$@")
  # shellcheck disable=SC2034
  local -a source_subdirs=("$@")  # parallel array — populated below from global subdirs[]

  info "Building N-parent merge commit (${#source_dirs[@]} parents) ..."

  # Fetch all source repos as remotes so their objects are available in the
  # monorepo's object store (needed for commit-tree parent resolution).
  local parent_shas=()
  local remote_idx=0
  for src_dir in "${source_dirs[@]}"; do
    budget_check "$src_dir" || break
    local remote_name="source-${remote_idx}"
    git -C "$mono_dir" remote add "$remote_name" "$src_dir" 2>/dev/null || git -C "$mono_dir" remote set-url "$remote_name" "$src_dir" || return 1
    git -C "$mono_dir" fetch "$remote_name" --tags || { warn "Could not fetch source history for ${src_dir}"; return 1; }
    local src_head
    src_head=$(git -C "$src_dir" rev-parse HEAD 2>/dev/null || echo "")
    [[ -n "$src_head" ]] && parent_shas+=("$src_head")
    (( remote_idx++ ))
  done

  if [[ ${#parent_shas[@]} -eq 0 ]]; then
    warn "No valid source commits found for N-parent merge"
    return 1
  fi

  [[ "$remote_idx" -eq "${#source_dirs[@]}" ]] || { warn "N-parent preflight did not fetch every source; refusing incomplete composition"; return 1; }

  local mono_head
  mono_head=$(git -C "$mono_dir" rev-parse HEAD 2>/dev/null || echo "")

  # Build the merged tree in a temporary index file so we never touch the
  # monorepo's working index during construction.
  #
  # Strategy:
  #   1. Start with the monorepo's current tree (preserves any existing files).
  #   2. For each source repo, read its already-rewritten tree (filter-repo has
  #      already placed all files under <subdir>/) using --prefix="" into the
  #      temp index. Because each source lives in its own subdirectory, there
  #      are no path collisions between sources. The only possible collision is
  #      with an existing monorepo file at the same subdir path — detected and
  #      reported below rather than silently overwritten.
  local tmp_index
  tmp_index=$(mktemp)
  trap 'rm -f "${tmp_index}"' RETURN

  # Seed the temp index from the monorepo's current tree
  GIT_INDEX_FILE="$tmp_index" git -C "$mono_dir" read-tree HEAD 2>/dev/null || { warn "Could not read target tree"; return 1; }

  for (( i=0; i<${#source_dirs[@]}; i++ )); do
    local src_dir="${source_dirs[$i]}"
    local subdir="${subdirs[$i]}"  # from the global subdirs[] array in main

    local src_tree
    src_tree=$(git -C "$src_dir" rev-parse 'HEAD^{tree}' 2>/dev/null || echo "")
    [[ -n "$src_tree" ]] || { warn "Could not resolve source tree for ${subdir}"; return 1; }

    # Check for path collisions before writing: list files in the source tree
    # and see if any already exist in the temp index under the same path.
    # filter-repo has already prefixed everything with <subdir>/, so we check
    # for <subdir>/ entries in the current index.
    local existing_at_subdir
    existing_at_subdir=$(GIT_INDEX_FILE="$tmp_index" git -C "$mono_dir" \
      ls-files --cached -- "${subdir}/" 2>/dev/null | head -1)

    if [[ -n "$existing_at_subdir" ]]; then
      warn "  Path collision: ${subdir}/ already exists in monorepo index; stopping for review."
      return 1
    fi

    # No collision — read the source tree into the temp index.
    # --prefix="" is correct here because filter-repo already placed all files
    # under <subdir>/, so the tree's root IS the monorepo root for this source.
    GIT_INDEX_FILE="$tmp_index" git -C "$mono_dir" \
      read-tree --prefix="" -i "$src_tree" 2>/dev/null \
      || { warn "  read-tree failed for ${subdir}"; return 1; }

    info "  Added ${subdir}/ to N-parent tree."
  done

  # Re-index parent_shas (remove gaps from unset)
  local -a valid_parents=()
  for sha in "${parent_shas[@]+"${parent_shas[@]}"}"; do
    valid_parents+=("$sha")
  done

  # Write the merged tree from the temp index
  local new_tree
  new_tree=$(GIT_INDEX_FILE="$tmp_index" git -C "$mono_dir" write-tree) || { warn "Could not write composed tree"; return 1; }

  # Build parent list: current monorepo HEAD + all valid source HEADs
  local parent_args=()
  [[ -n "$mono_head" ]] && parent_args+=(-p "$mono_head")
  for sha in "${valid_parents[@]}"; do
    parent_args+=(-p "$sha")
  done

  # Create the N-parent merge commit
  local commit_sha
  commit_sha=$(git -C "$mono_dir" commit-tree "$new_tree" \
    "${parent_args[@]}" \
    -m "chore: merge ${#valid_parents[@]} repos into monorepo (N-parent)") \
    || { warn "Could not create N-parent merge commit"; return 1; }

  git -C "$mono_dir" update-ref "refs/heads/${MONOREPO_BRANCH}" "$commit_sha" \
    || { warn "Could not update target branch ref"; return 1; }
  git -C "$mono_dir" checkout "$MONOREPO_BRANCH" -- 2>/dev/null \
    || { warn "Could not checkout composed target branch"; return 1; }

  info "N-parent merge commit: ${commit_sha} (${#valid_parents[@]} parents)"

}

# ── Sequential merge ──────────────────────────────────────────────────────────

sequential_merge() {
  local mono_dir="$1" src_dir="$2" subdir="$3" url="$4" src_branch="$5"

  local remote_name
  remote_name="src-$(echo "$subdir" | tr '/' '-')"

  git -C "$mono_dir" remote add "$remote_name" "$src_dir" 2>/dev/null \
    || git -C "$mono_dir" remote set-url "$remote_name" "$src_dir"
  git -C "$mono_dir" fetch "$remote_name" --tags || { warn "  Fetch failed for ${url}"; return 1; }

  [[ -n "$src_branch" ]] || { warn "  Missing captured source default branch for ${url}"; return 1; }
  local dest_branch
  dest_branch=$(map_branch "$src_branch")

  # Ensure dest branch exists
  if ! git -C "$mono_dir" rev-parse --verify "$dest_branch" >/dev/null 2>&1; then
    git -C "$mono_dir" checkout -b "$dest_branch" || { warn "  Could not create destination branch ${dest_branch}"; return 1; }
  else
    git -C "$mono_dir" checkout "$dest_branch" || { warn "  Could not checkout destination branch ${dest_branch}"; return 1; }
  fi

  info "  Merging ${subdir} (${src_branch} → ${dest_branch}) ..."
  if ! git -C "$mono_dir" merge \
    --allow-unrelated-histories \
    --no-edit \
    -m "chore: merge ${url} into ${subdir}/" \
    "${remote_name}/${src_branch}" 2>&1 | tail -5; then
    warn "  Merge conflict in ${subdir}; refusing an implicit ours-strategy merge"
    git -C "$mono_dir" merge --abort 2>/dev/null || true
    git -C "$mono_dir" remote remove "$remote_name" 2>/dev/null || true
    return 1
  fi

  git -C "$mono_dir" remote remove "$remote_name" 2>/dev/null || true
}

# ── Main ──────────────────────────────────────────────────────────────────────

check_deps

workspace=$(mktemp -d)
trap 'rm -rf "${workspace}"' EXIT

mono_dir="${workspace}/monorepo"
mkdir -p "$mono_dir"

# Parse REPOS input: each entry is "url subdir" (one per line or space-separated)
declare -a repo_entries=()
while IFS= read -r line; do
  line="${line//  / }"  # normalise multiple spaces
  line="${line#"${line%%[![:space:]]*}"}"  # ltrim
  [[ -z "$line" || "$line" == \#* ]] && continue
  repo_entries+=("$line")
done < <(echo "$REPOS" | tr ' ' '\n' | paste - - 2>/dev/null || echo "$REPOS")

# Re-parse as pairs
declare -a urls=()
declare -a subdirs=()
i=0
while IFS= read -r line; do
  [[ -z "$line" || "$line" == \#* ]] && continue
  url=$(echo "$line" | awk '{print $1}')
  subdir=$(echo "$line" | awk '{print $2}')
  [[ -z "$url" || -z "$subdir" ]] && continue
  urls+=("$url")
  subdirs+=("$subdir")
  (( i++ ))
done < <(echo "$REPOS")

total=${#urls[@]}
(( total > 0 )) || error "No valid source repository entries were supplied; refusing destination creation"

# Prepare every source and prove a single compatible native object format
# before destination creation/cloning or any target-side mutation.
info "Preparing and preflighting \${total} source repositories ..."
echo ""

merged=0
failed=0
src_dirs=()

for (( idx=0; idx<total; idx++ )); do
  url="\${urls[$idx]}"
  subdir="\${subdirs[$idx]}"
  src_dir="\${workspace}/src-\${idx}"
  mkdir -p "$src_dir"

  info "── [$(( idx+1 ))/\${total}] \${url} → \${subdir}/ ──"
  if ! prepare_source_repo "$url" "$subdir" "$src_dir"; then
    (( failed++ ))
    continue
  fi
  src_dirs+=("$src_dir")
done

(( failed == 0 && \${#src_dirs[@]} == total )) ||
  error "Source preparation incomplete — prepared: \${#src_dirs[@]} | failed: \${failed} | expected: \${total}; destination was not created or cloned"

SOURCE_OBJECT_FORMAT=""
for src_dir in "\${src_dirs[@]}"; do
  source_format=$(cat "\${src_dir}.object-format" 2>/dev/null) ||
    error "Missing source object-format evidence for \${src_dir}; destination was not created"
  case "$source_format" in
    sha1|sha256) ;;
    *) error "Unknown source object format '$source_format'; destination was not created" ;;
  esac
  if [[ -z "$SOURCE_OBJECT_FORMAT" ]]; then
    SOURCE_OBJECT_FORMAT="$source_format"
  elif [[ "$source_format" != "$SOURCE_OBJECT_FORMAT" ]]; then
    error "Source repositories use incompatible native Git object formats (\${SOURCE_OBJECT_FORMAT} vs \${source_format}); destination was not created"
  fi
done
info "Source-set preflight passed: \${#src_dirs[@]} repositories use \${SOURCE_OBJECT_FORMAT}"

setup_monorepo "$mono_dir"
info "Merging \${total} compatible repositories into monorepo ..."
echo ""

if [[ "$NPARENT" == "true" ]]; then
  if nparent_merge "$mono_dir" "\${src_dirs[@]}"; then
    merged="\${#src_dirs[@]}"
    info "N-parent merge complete."
  else
    failed=1
    warn "N-parent merge failed; no alternate merge strategy will be attempted"
  fi
else
  for (( idx=0; idx<total; idx++ )); do
    url="\${urls[$idx]}"
    subdir="\${subdirs[$idx]}"
    src_dir="\${src_dirs[$idx]}"
    if sequential_merge "$mono_dir" "$src_dir" "$subdir" "$url" "$(cat "\${src_dir}.default-branch")"; then
      (( merged++ ))
    else
      (( failed++ ))
    fi
  done
fi

if (( failed > 0 || merged != total )); then
  error "Import incomplete — merged: \${merged} | failed: \${failed} | expected: \${total}; destination was not pushed"
fi
# Ordinary fast-forward push only. No force-push fallback is permitted.
info "Pushing monorepo to GitHub ..."
local_mono_url="${MONOREPO_URL/https:\/\//https://${GH_TOKEN}@}"
git -C "$mono_dir" push "$local_mono_url" \
  "refs/heads/${MONOREPO_BRANCH}:refs/heads/${MONOREPO_BRANCH}" \
  --tags 2>&1 | sanitize \
  || error "Fast-forward push rejected; destination changed or diverged. Re-plan against the new target head."

echo ""
info "Complete — merged: ${merged} | failed: ${failed}"
# ── Optionally register monorepo in OSP mirror chain ─────────────────────────
if [[ "$MIRROR_MONOREPO" == "true" && "$failed" -eq 0 ]]; then
  info "Dispatching add-mirror-repo for ${MONOREPO_NAME}..."
  _mono_url="https://github.com/${MONOREPO_OWNER}/${MONOREPO_NAME}"
  _dispatch_body=$(printf '{"ref":"main","inputs":{"repo_url":"%s"}}' "$_mono_url")
  _dispatch_http=$(curl -sf -w "%{http_code}" -o /dev/null \
    -X POST \
    -H "Authorization: token ${GH_TOKEN}" \
    -H "Accept: application/vnd.github+json" \
    -H "Content-Type: application/json" \
    "${GH_API}/repos/${MONOREPO_OWNER}/fork-sync-all/actions/workflows/add-mirror-repo.yml/dispatches" \
    -d "$_dispatch_body" || echo "000")
  if [[ "$_dispatch_http" == "204" ]]; then
    info "  add-mirror-repo dispatched — monorepo will enter OSP mirror chain."
  else
    warn "  Could not dispatch add-mirror-repo (HTTP ${_dispatch_http}) — register manually."
  fi
fi

budget_report
[[ "$failed" -eq 0 ]] || exit 1
