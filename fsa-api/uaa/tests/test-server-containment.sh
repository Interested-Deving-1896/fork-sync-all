#!/usr/bin/env bash
# Verify loopback-only containment and that browser routes stay disabled in CGI.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# FSA's independent host guard must reject non-loopback addresses before any
# server backend or provider credential is required.
FSA_API_ROOT="$(cd "$ROOT/.." && pwd)"
source "$FSA_API_ROOT/server/host-guard.sh"
for host in 127.0.0.1 localhost ::1; do
  fsa_validate_host "$host"
done
for host in 0.0.0.0 192.0.2.10 example.invalid; do
  if output="$(fsa_validate_host "$host" 2>&1)"; then
    echo "ERROR: FSA non-loopback host unexpectedly accepted: $host" >&2
    exit 1
  fi
  grep -q "refusing non-loopback bind" <<<"$output"
done

if output="$(bash "$FSA_API_ROOT/server/fsa-start.sh" --host 0.0.0.0 2>&1)"; then
  echo "ERROR: FSA launcher accepted a non-loopback CLI override" >&2
  exit 1
fi
grep -q "refusing non-loopback bind" <<<"$output"

if output="$(FSA_HOST=192.0.2.10 bash "$FSA_API_ROOT/server/fsa-start.sh" 2>&1)"; then
  echo "ERROR: FSA launcher accepted a non-loopback environment bind" >&2
  exit 1
fi
grep -q "refusing non-loopback bind" <<<"$output"

if output="$(bash server/start.sh --host 0.0.0.0 2>&1)"; then
  echo "ERROR: non-loopback bind unexpectedly accepted" >&2
  exit 1
fi
grep -q "refusing non-loopback bind" <<<"$output"

if output="$(UAA_HOST=192.0.2.10 bash server/start.sh 2>&1)"; then
  echo "ERROR: non-loopback environment bind unexpectedly accepted" >&2
  exit 1
fi
grep -q "refusing non-loopback bind" <<<"$output"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
python3 scripts/uaa-merge-routes.py config/toggles.yml "$tmp/filtered-routes.yml" config/routes.yml
bash server/deploy-cgi.sh "$tmp/cgi" "$tmp/filtered-routes.yml"

[[ -L "$tmp/cgi/health.sh" ]]
for name in screenshot.sh scrape.sh automate.sh; do
  if [[ -e "$tmp/cgi/$name" ]]; then
    echo "ERROR: disabled browser CGI route was deployed: $name" >&2
    exit 1
  fi
done

python3 - <<'PY'
import yaml
with open("config/routes.yml", encoding="utf-8") as stream:
    routes = yaml.safe_load(stream)["routes"]
browser = [r for r in routes if r["path"].startswith("/api/browser/")]
assert len(browser) == 3, f"expected 3 browser routes, found {len(browser)}"
assert all(r.get("toggle") == "browser_capture" for r in browser)
with open("config/toggles.yml", encoding="utf-8") as stream:
    toggles = yaml.safe_load(stream)["toggles"]
assert toggles["browser_capture"]["enabled"] is False
print("server containment and CGI filtering: ok")
PY
