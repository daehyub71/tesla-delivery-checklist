#!/usr/bin/env bash
# 아침 작업 확인. 파이썬이 아예 뜨지 않아 메일도 못 보내는 고장이면 맥 알림을 띄운다.
cd "$(dirname "$0")/.." || exit 1
if ! venv/bin/python -m morning.watch; then
    /usr/bin/osascript -e 'display notification "확인 작업이 실행되지 않습니다. Claude에게 봐 달라고 하세요." with title "아침 확인이 고장 났습니다"'
fi
