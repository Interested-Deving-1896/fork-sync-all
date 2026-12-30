#!/usr/bin/env bash
# Publish generated repository content through a reviewable PR.
# Usage: publish-generated-pr.sh "<commit message>" "<PR title>" "<PR body>" <path>...
set -euo pipefail

if [[ $# -lt 4 ]]; then
  echo "Usage: $0 <commit-message> <pr-title> <pr-body> <path>..." >&2
  exit 2
fi

commit_message="$1"; shift
pr_title="$1"; shift
pr_body="$1"; shift

git config user.name "github-actions[bot]"
git config user.email "github-actions[bot]@users.noreply.github.com"
git add -- "$@"

if git diff --cached --quiet; then
  echo "No generated changes; no commit or PR needed."
  exit 0
fi

: "${GITHUB_RUN_ID:?GITHUB_RUN_ID is required}"
: "${GITHUB_RUN_ATTEMPT:?GITHUB_RUN_ATTEMPT is required}"
: "${GITHUB_WORKFLOW:?GITHUB_WORKFLOW is required}"
: "${GH_TOKEN:?GH_TOKEN is required for authenticated git push and gh pr create}"

# Checkout deliberately uses persist-credentials:false. Configure Git to obtain
# HTTPS credentials from the already-scoped GH_TOKEN without embedding the token
# in the remote URL or writing it into repository configuration.
gh auth setup-git

slug="$(printf '%s' "$GITHUB_WORKFLOW" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-|-$//g')"
branch="automation/generated-${slug}-${GITHUB_RUN_ID}-attempt-${GITHUB_RUN_ATTEMPT}"

git switch -c "$branch"
git commit -m "$commit_message"
git push origin "HEAD:refs/heads/$branch"

gh pr create \
  --base main \
  --head "$branch" \
  --title "$pr_title" \
  --body "$pr_body"

echo "Created reviewable PR from $branch; main was not modified."
