#!/usr/bin/env bash
# Verify loopback-only containment and that browser routes stay disabled in CGI.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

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

python3 - "$tmp/filtered-routes.yml" <<'PY'
import yaml, sys
with open("config/routes.yml", encoding="utf-8") as stream:
    routes = yaml.safe_load(stream)["routes"]
browser = [r for r in routes if r["path"].startswith("/api/browser/")]
assert len(browser) == 3, f"expected 3 browser routes, found {len(browser)}"
assert all(r.get("toggle") == "browser_capture" for r in browser)
with open("config/toggles.yml", encoding="utf-8") as stream:
    toggles = yaml.safe_load(stream)["toggles"]
assert toggles["browser_capture"]["enabled"] is False
with open(sys.argv[1], encoding="utf-8") as stream:
    merged = yaml.safe_load(stream)["routes"]
assert any(r["path"] == "/health" for r in merged)
assert not any(r.get("auth") is True for r in merged), "protected routes must not be registered on any backend"
assert not any(r["path"] == "/api/filesystem/write" for r in merged), "write route must remain withheld"
print("server containment, protected-route withholding, and CGI filtering: ok")
PY

# Adapter-level auth helper must fail closed for missing and incorrect secrets.
AUTH_LIB="$ROOT/lib/http.sh"
missing="$(env -u UAA_AUTH UAA_BACKEND=cgi AUTH_LIB="$AUTH_LIB" bash -c 'source "$AUTH_LIB"; auth_check; echo SHOULD_NOT_RUN' 2>&1)"
grep -q 'Status: 503' <<<"$missing"
! grep -q 'SHOULD_NOT_RUN' <<<"$missing"

wrong_token="$(printf 'x%.0s' {1..48})"
wrong="$(UAA_AUTH="$wrong_token" HTTP_AUTHORIZATION='Bearer incorrect' UAA_BACKEND=cgi AUTH_LIB="$AUTH_LIB" bash -c 'source "$AUTH_LIB"; auth_check; echo SHOULD_NOT_RUN' 2>&1)"
grep -q 'Status: 401' <<<"$wrong"
! grep -q 'SHOULD_NOT_RUN' <<<"$wrong"

correct="$(UAA_AUTH="$wrong_token" HTTP_AUTHORIZATION="Bearer $wrong_token" UAA_BACKEND=cgi AUTH_LIB="$AUTH_LIB" bash -c 'source "$AUTH_LIB"; auth_check; echo AUTHORIZED' 2>&1)"
grep -q 'AUTHORIZED' <<<"$correct"
