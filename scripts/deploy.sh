#!/bin/bash
# 실제 자료로 화면을 만들어 올린다. 로그인 보호가 꺼져 있으면 올리지 않는다.
set -euo pipefail
cd "$(dirname "$0")/.."

SITE_FILE="$HOME/.cache/tesla-delivery-checklist/morning/site.json"
[ -f "$SITE_FILE" ] || SITE_FILE="${SITE_FILE%.json}.pending.json"
field() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]].rstrip("/"))' "$SITE_FILE" "$1"; }
URL=$(field url)
TEAM=$(field team)
NAME=$(sed -nE 's/^  "name": "([^"]+)".*/\1/p' web/wrangler.jsonc)

# 확인하는 주소와 실제로 올리는 Worker 가 같아야 한다.
case "$URL" in
  "https://$NAME."*".workers.dev") ;;
  *) echo "site 파일의 주소가 이 Worker($NAME)가 아닙니다" >&2; exit 1 ;;
esac

# 안쪽 자물쇠(비밀 네 가지)가 모두 있어야 한다. 이름만 본다.
SECRETS=$(cd web && npx --no-install wrangler secret list)
for key in ACCESS_TEAM ACCESS_AUD ACCESS_EMAIL ACCESS_MAC_ID; do
  grep -q "\"$key\"" <<<"$SECRETS" || { echo "비밀 $key 가 없습니다" >&2; exit 1; }
done

# 로그인하지 않은 요청이 모두 Cloudflare 로그인 화면으로 넘어가는지 본다.
check_locked() {
  local path result
  for path in / /index.html /day/ /_next/ /img/ /sw.js /api/records /api/morning; do
    result=$(curl -s -o /dev/null -m 20 -A "tdc-deploy" -w '%{http_code} %{redirect_url}' "$URL$path")
    case "$result" in
      "302 https://$TEAM.cloudflareaccess.com/"*) ;;
      *) echo "잠겨 있지 않음: $path (${result%% *})" >&2; return 1 ;;
    esac
  done
  echo "잠김 확인"
}

check_locked || { echo "로그인 보호를 확인하지 못해 올리지 않습니다" >&2; exit 1; }
(cd web && npm run build:mine)
(cd web && npx --no-install wrangler deploy)
sleep 5
check_locked || { echo "올린 뒤 잠김 확인 실패. 바로 살펴보세요" >&2; exit 1; }
