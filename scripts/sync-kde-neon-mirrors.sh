#!/usr/bin/env bash
#
# Syncs all KDE Neon mirror repos in openos-project/kde-ecosystem-deving/neon-deving
# from their upstream sources at https://invent.kde.org/neon/.
#
# Required CI variable: GITLAB_TOKEN — PAT with api + write_repository scope

set -euo pipefail

NEON_GROUP_ID="130739746"  # openos-project/kde-ecosystem-deving/neon-deving
KDE_BASE="https://invent.kde.org"
DRY_RUN="${DRY_RUN:-false}"

info()  { echo "[kde-neon] $*" >&2; }
warn()  { echo "[kde-neon][warn] $*" >&2; }

: "${GITLAB_TOKEN:?GITLAB_TOKEN is required}"

# Enumerate every project page. GitLab's X-Next-Page header is authoritative;
# the page-size fallback also avoids truncation if a proxy strips that header.
info "Fetching all projects from neon-deving (id=${NEON_GROUP_ID})..."
projects=$(python3 - <<'PY'
import json
import os
import urllib.request

api = "https://gitlab.com/api/v4"
group_id = "130739746"
token = os.environ["GITLAB_TOKEN"]
page = 1
while True:
    url = (
        f"{api}/groups/{group_id}/projects"
        f"?per_page=100&page={page}&include_subgroups=false"
    )
    request = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    with urllib.request.urlopen(request, timeout=30) as response:
        batch = json.load(response)
        next_page = response.headers.get("X-Next-Page", "")
    if not isinstance(batch, list):
        raise RuntimeError("GitLab returned a non-list project page")
    for project in batch:
        name = project.get("name", "")
        clone_url = project.get("http_url_to_repo", "")
        if not name or "/" in name or not clone_url:
            raise RuntimeError(f"Invalid Neon project record: {project.get('id')}")
        print(f"{project['id']}\t{name}\t{clone_url}")
    if next_page:
        page = int(next_page)
    elif len(batch) == 100:
        page += 1
    else:
        break
PY
)

total=$(printf '%s\n' "$projects" | awk 'NF { count++ } END { print count+0 }')
info "Found ${total} projects"

SYNCED=0
FAILED=0
SKIPPED=0

 # shellcheck disable=SC2034
while IFS=
  [ -z "${pid:-}" ] && continue
  kde_url="${KDE_BASE}/${name}.git"
  gl_auth_url="${gl_url/https:\/\//https://oauth2:${GITLAB_TOKEN}@}"

  info "Inspecting ${name} ← ${kde_url} ..."
  work_dir=$(mktemp -d)

  # Shallow clone (--depth=50) and explicit tag fetch retain the existing
  # bounded-history mirror behavior.
  if git clone --bare --depth=50 --no-tags \
        --config remote.origin.fetch='+refs/heads/*:refs/heads/*' \
        "${kde_url}" "${work_dir}" 2>&1 | tail -1; then
    git -C "${work_dir}" fetch --depth=1 --tags origin 2>/dev/null || true
    if [[ "${DRY_RUN,,}" == "true" ]]; then
      ref_count=$(git -C "${work_dir}" for-each-ref --format='%(refname)' refs/heads refs/tags | wc -l)
      info "  DRY RUN: would push ${name} to GitLab (${ref_count} branch/tag refs); no push performed"
      SKIPPED=$((SKIPPED + 1))
    elif git -C "${work_dir}" push "${gl_auth_url}" \
        "+refs/heads/*:refs/heads/*" \
        "+refs/tags/*:refs/tags/*" 2>&1 | tail -3; then
      info "  ✅ ${name} synced"
      SYNCED=$((SYNCED + 1))
    else
      warn "  ❌ ${name} push to GitLab failed"
      FAILED=$((FAILED + 1))
    fi
  else
    warn "  ❌ ${name} clone from invent.kde.org failed"
    FAILED=$((FAILED + 1))
  fi

  rm -rf "${work_dir}"
done <<< "$projects"

echo ""
info "Done — synced=${SYNCED} | failed=${FAILED} | skipped=${SKIPPED}"
[ "${FAILED}" -eq 0 ] || exit 1
\t' read -r pid name gl_url; do
  [ -z "${pid:-}" ] && continue
  kde_url="${KDE_BASE}/${name}.git"
  gl_auth_url="${gl_url/https:\/\//https://oauth2:${GITLAB_TOKEN}@}"

  info "Inspecting ${name} ← ${kde_url} ..."
  work_dir=$(mktemp -d)

  # Shallow clone (--depth=50) and explicit tag fetch retain the existing
  # bounded-history mirror behavior.
  if git clone --bare --depth=50 --no-tags \
        --config remote.origin.fetch='+refs/heads/*:refs/heads/*' \
        "${kde_url}" "${work_dir}" 2>&1 | tail -1; then
    git -C "${work_dir}" fetch --depth=1 --tags origin 2>/dev/null || true
    if [[ "${DRY_RUN,,}" == "true" ]]; then
      ref_count=$(git -C "${work_dir}" for-each-ref --format='%(refname)' refs/heads refs/tags | wc -l)
      info "  DRY RUN: would push ${name} to GitLab (${ref_count} branch/tag refs); no push performed"
      SKIPPED=$((SKIPPED + 1))
    elif git -C "${work_dir}" push "${gl_auth_url}" \
        "+refs/heads/*:refs/heads/*" \
        "+refs/tags/*:refs/tags/*" 2>&1 | tail -3; then
      info "  ✅ ${name} synced"
      SYNCED=$((SYNCED + 1))
    else
      warn "  ❌ ${name} push to GitLab failed"
      FAILED=$((FAILED + 1))
    fi
  else
    warn "  ❌ ${name} clone from invent.kde.org failed"
    FAILED=$((FAILED + 1))
  fi

  rm -rf "${work_dir}"
done <<< "$projects"

echo ""
info "Done — synced=${SYNCED} | failed=${FAILED} | skipped=${SKIPPED}"
[ "${FAILED}" -eq 0 ] || exit 1
