#!/usr/bin/env bash
# Read-only inventory of native Git object formats for repositories owned by
# one or more GitHub users/organizations. Never creates, converts, or pushes.
set -euo pipefail

: "${GH_TOKEN:?GH_TOKEN is required}"
OWNERS="${OWNERS:-Interested-Deving-1896}"
OUTPUT_FILE="${OUTPUT_FILE:-git-object-format-inventory.csv}"
PER_PAGE="${PER_PAGE:-100}"
SLEEP_SECONDS="${SLEEP_SECONDS:-0.2}"
MAX_REPOS="${MAX_REPOS:-0}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/includes/gh-api.sh"

tmp_file="$(mktemp)"
trap 'rm -f "$tmp_file"' EXIT
printf 'repository,object_format,status\n' > "$OUTPUT_FILE"

for owner in $OWNERS; do
  owner_json="$(gh_api GET "https://api.github.com/users/${owner}")" || {
    echo "[object-format-inventory] cannot resolve owner ${owner}" >&2
    exit 1
  }
  owner_type="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("type",""))' <<< "$owner_json")"
  case "$owner_type" in
    Organization) endpoint="https://api.github.com/orgs/${owner}/repos" ;;
    User) endpoint="https://api.github.com/users/${owner}/repos" ;;
    *) echo "[object-format-inventory] unsupported or unknown owner type for ${owner}" >&2; exit 1 ;;
  esac

  page=1
  while :; do
    response="$(gh_api GET "${endpoint}?type=all&per_page=${PER_PAGE}&page=${page}")" || {
      echo "[object-format-inventory] failed listing ${owner} page ${page}" >&2
      exit 1
    }
    count="$(python3 -c 'import json,sys; print(len(json.load(sys.stdin)))' <<< "$response")"
    [[ "$count" -gt 0 ]] || break

    python3 -c '
import json,sys
for item in json.load(sys.stdin):
    name=item.get("full_name")
    if name:
        print(name)
' <<< "$response" >> "$tmp_file"

    (( page += 1 ))
  done
done

total=0
while IFS= read -r repository; do
  [[ -n "$repository" ]] || continue
  if [[ "$MAX_REPOS" =~ ^[0-9]+$ && "$MAX_REPOS" -gt 0 && "$total" -ge "$MAX_REPOS" ]]; then
    echo "[object-format-inventory] MAX_REPOS reached; remaining repositories not scanned" >&2
    break
  fi

  if object_format="$(gh_repo_hash_algorithm "$repository" 2>/dev/null)"; then
    status="verified"
  else
    object_format="unknown"
    status="unavailable"
  fi

  python3 -c '
import csv,sys
with open(sys.argv[1], "a", newline="", encoding="utf-8") as handle:
    csv.writer(handle).writerow(sys.argv[2:5])
' "$OUTPUT_FILE" "$repository" "$object_format" "$status"

  (( total += 1 ))
  [[ "$SLEEP_SECONDS" == "0" ]] || sleep "$SLEEP_SECONDS"
done < "$tmp_file"

echo "[object-format-inventory] scanned ${total} repositories; report: ${OUTPUT_FILE}" >&2
echo "[object-format-inventory] read-only: no repository mutations were performed" >&2
