#!/usr/bin/env bash
#
# Syncs all KDE group mirror repos under
# openos-project/kde-ecosystem-deving/kde-groups from invent.kde.org.
#
# For each GitLab project in the kde-groups hierarchy, derives the upstream
# KDE Invent URL from the project path and pushes branches + tags.
# Skips refs/merge-requests/* which GitLab rejects as hidden refs.
#
# Required CI variable: GITLAB_TOKEN — PAT with api + write_repository scope
#
# This script is designed to be resumable: it processes all projects in
# alphabetical order and continues on individual failures.

set -uo pipefail

KDE_BASE="https://invent.kde.org"
KDE_GROUPS_GL_ID="130743027"  # openos-project/kde-ecosystem-deving/kde-groups
DRY_RUN="${DRY_RUN:-false}"

: "${GITLAB_TOKEN:?GITLAB_TOKEN is required}"

info()  { echo "[kde-groups] $*" >&2; }
warn()  { echo "[kde-groups][warn] $*" >&2; }

SYNCED=0
FAILED=0
SKIPPED=0

info "Fetching all projects under kde-groups (id=${KDE_GROUPS_GL_ID})..."

# Collect all projects across all pages. Keep the token in the environment
# rather than interpolating it into the Python source.
projects_json=$(python3 - <<'PYEOF'
import json
import os
import urllib.request

API = "https://gitlab.com/api/v4"
GROUP_ID = "130743027"
TOKEN = os.environ["GITLAB_TOKEN"]
projects = []
page = 1

while True:
    req = urllib.request.Request(
        f"{API}/groups/{GROUP_ID}/projects?include_subgroups=true&per_page=100&page={page}&archived=false",
        headers={"PRIVATE-TOKEN": TOKEN},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        batch = json.load(response)
        next_page = response.headers.get("X-Next-Page", "")
    if not isinstance(batch, list):
        raise RuntimeError("GitLab returned a non-list project page")
    projects.extend(batch)
    if next_page:
        page = int(next_page)
    elif len(batch) == 100:
        page += 1
    else:
        break

prefix = "openos-project/kde-ecosystem-deving/kde-groups/"
for project in sorted(projects, key=lambda item: item["path_with_namespace"]):
    full_path = project["path_with_namespace"]
    if not full_path.startswith(prefix):
        raise RuntimeError(f"Project outside expected KDE Groups prefix: {full_path}")
    kde_path = full_path[len(prefix):]
    if not kde_path or ".." in kde_path.split("/"):
        raise RuntimeError(f"Invalid KDE Groups relative path: {kde_path}")
    print(f"{project['http_url_to_repo']}\t{kde_path}\t{project.get('default_branch') or 'master'}")
PYEOF
)

total=$(printf '%s\n' "$projects_json" | awk 'NF { count++ } END { print count+0 }')
info "Found ${total} projects to sync"

 # shellcheck disable=SC2034
while IFS=
    [ -z "${gl_url:-}" ] && continue

    kde_url="${KDE_BASE}/${kde_path}.git"
    gl_auth_url="${gl_url/https:\/\//https://oauth2:${GITLAB_TOKEN}@}"

    info "Inspecting ${kde_path} ..."
    work_dir=$(mktemp -d)

    if git clone --bare --depth=50 --no-tags \
            --config remote.origin.fetch='+refs/heads/*:refs/heads/*' \
            "${kde_url}" "${work_dir}" 2>/dev/null; then
        git -C "${work_dir}" fetch --depth=1 --tags origin 2>/dev/null || true
        if [[ "${DRY_RUN,,}" == "true" ]]; then
            ref_count=$(git -C "${work_dir}" for-each-ref --format='%(refname)' refs/heads refs/tags | wc -l)
            info "  DRY RUN: would push ${kde_path} to GitLab (${ref_count} branch/tag refs); no push performed"
            SKIPPED=$((SKIPPED + 1))
        elif git -C "${work_dir}" push "${gl_auth_url}" \
            "+refs/heads/*:refs/heads/*" \
            "+refs/tags/*:refs/tags/*" 2>/dev/null; then
            info "  ✅ ${kde_path}"
            SYNCED=$((SYNCED + 1))
        else
            warn "  ❌ ${kde_path} — push failed"
            FAILED=$((FAILED + 1))
        fi
    else
        warn "  ❌ ${kde_path} — clone from invent.kde.org failed (repo may be empty or moved)"
        FAILED=$((FAILED + 1))
    fi

    rm -rf "${work_dir}"
done <<< "$projects_json"

echo ""
info "Done — synced=${SYNCED} | failed=${FAILED} | skipped=${SKIPPED}"
[ "${FAILED}" -eq 0 ] || exit 1
\t' read -r gl_url kde_path default_branch; do
    [ -z "${gl_url:-}" ] && continue

    kde_url="${KDE_BASE}/${kde_path}.git"
    gl_auth_url="${gl_url/https:\/\//https://oauth2:${GITLAB_TOKEN}@}"

    info "Inspecting ${kde_path} ..."
    work_dir=$(mktemp -d)

    if git clone --bare --depth=50 --no-tags \
            --config remote.origin.fetch='+refs/heads/*:refs/heads/*' \
            "${kde_url}" "${work_dir}" 2>/dev/null; then
        git -C "${work_dir}" fetch --depth=1 --tags origin 2>/dev/null || true
        if [[ "${DRY_RUN,,}" == "true" ]]; then
            ref_count=$(git -C "${work_dir}" for-each-ref --format='%(refname)' refs/heads refs/tags | wc -l)
            info "  DRY RUN: would push ${kde_path} to GitLab (${ref_count} branch/tag refs); no push performed"
            SKIPPED=$((SKIPPED + 1))
        elif git -C "${work_dir}" push "${gl_auth_url}" \
            "+refs/heads/*:refs/heads/*" \
            "+refs/tags/*:refs/tags/*" 2>/dev/null; then
            info "  ✅ ${kde_path}"
            SYNCED=$((SYNCED + 1))
        else
            warn "  ❌ ${kde_path} — push failed"
            FAILED=$((FAILED + 1))
        fi
    else
        warn "  ❌ ${kde_path} — clone from invent.kde.org failed (repo may be empty or moved)"
        FAILED=$((FAILED + 1))
    fi

    rm -rf "${work_dir}"
done <<< "$projects_json"

echo ""
info "Done — synced=${SYNCED} | failed=${FAILED} | skipped=${SKIPPED}"
[ "${FAILED}" -eq 0 ] || exit 1
