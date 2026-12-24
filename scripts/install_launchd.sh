#!/usr/bin/env bash
# 아침 작업 예약을 만든다. --load 를 줄 때만 실제로 등록한다.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL=com.tesla-delivery-checklist.morning
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
EGO="$(command -v ego-browser)" || { echo "ego-browser를 찾지 못했습니다" >&2; exit 1; }
mkdir -p "$HOME/.cache/tesla-delivery-checklist/morning" "$HOME/Library/LaunchAgents"
chmod 700 "$HOME/.cache/tesla-delivery-checklist/morning"
esc() { printf '%s' "$1" | sed -e 's/[\\&|]/\\&/g'; }
sed -e "s|__ROOT__|$(esc "$ROOT")|g" -e "s|__HOME__|$(esc "$HOME")|g" \
    -e "s|__EGO_DIR__|$(esc "$(dirname "$EGO")")|g" "$ROOT/scripts/launchd/$LABEL.plist" > "$TARGET"
plutil -lint "$TARGET" >/dev/null
echo "예약 파일을 만들었습니다: $LABEL"
if [ "${1:-}" = "--load" ]; then
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$TARGET"
    echo "등록했습니다. 매일 07:00에 실행됩니다."
fi
