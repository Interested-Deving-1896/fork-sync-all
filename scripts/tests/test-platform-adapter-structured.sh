#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../includes" && pwd)/platform-adapter.sh"
curl() {
  local headers="" body="" status="200"
  while (($#)); do
    case "$1" in
      -D) headers="$2"; shift 2 ;;
      -o) body="$2"; shift 2 ;;
      -w) shift 2 ;;
      -H) shift 2 ;;
      *) shift ;;
    esac
  done
  printf 'HTTP/1.1 %s fixture\r\nX-RateLimit-Remaining: 17\r\n\r\n' "$status" >"$headers"
  printf '{"fixture":true}' >"$body"
  printf '%s' "$status"
}
PA_AUTH_HEADER="Authorization: token fixture"
response=$(pa_api_get_response "https://example.invalid/api")
python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["ok"] and d["http_status"]==200 and d["headers"]["x-ratelimit-remaining"]==["17"] and json.loads(d["body"])["fixture"]' <<<"$response"

page=0
pa_api_get_response() {
  page=$((page+1))
  if (( page == 1 )); then
    printf '%s\n' '{"ok":true,"http_status":200,"curl_exit":0,"headers":{"link":["<https://example.invalid/items?page=2>; rel=\"next\""]},"body":"[{\"id\":1}]"}'
  else
    printf '%s\n' '{"ok":true,"http_status":200,"curl_exit":0,"headers":{},"body":"[{\"id\":2}]"}'
  fi
}
result=$(pa_api_get_pages "https://example.invalid/items?page=1")
python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["complete"] and d["pages"]==2 and [x["id"] for x in d["items"]]==[1,2] and not d["errors"]' <<<"$result"

page=0
pa_api_get_response() {
  page=$((page+1))
  if (( page == 1 )); then
    printf '%s\n' '{"ok":true,"http_status":200,"curl_exit":0,"headers":{"link":["<https://example.invalid/items?page=2>; rel=\"next\""]},"body":"[{\"id\":1}]"}'
  else
    printf '%s\n' '{"ok":false,"http_status":503,"curl_exit":0,"headers":{},"body":"unavailable"}'
  fi
}
result=$(pa_api_get_pages "https://example.invalid/items?page=1")
python3 -c 'import json,sys; d=json.load(sys.stdin); assert not d["complete"] and d["pages"]==1 and d["items"]==[{"id":1}] and d["errors"]' <<<"$result"

pa_api_get_response() {
  printf '%s\n' '{"ok":true,"http_status":200,"curl_exit":0,"headers":{"x-next-page":["2"]},"body":"[{\"id\":1}]"}'
}
result=$(pa_api_get_pages "https://example.invalid/items?page=1" 1)
python3 -c 'import json,sys; d=json.load(sys.stdin); assert not d["complete"] and d["pages"]==1 and "safety cap" in d["errors"][0]' <<<"$result"
echo "platform-adapter structured transport: ok"
