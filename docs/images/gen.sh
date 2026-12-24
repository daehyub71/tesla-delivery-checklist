#!/bin/zsh
# 그림 한 장을 Codex로 만든다: gen.sh <이름>
D=${0:A:h}
codex exec --skip-git-repo-check -s workspace-write -C "$D" "이미지 생성 도구로 아래 프롬프트의 그림을 정확히 1장 만들어 $D/$1.png 로 저장해. 코드로 그리지 말고 다른 파일은 고치지 마.

$(cat "$D/prompts/$1.txt")" < /dev/null > "$D/logs/$1.log" 2>&1
[ -s "$D/$1.png" ] && echo "ok $1" || echo "실패 $1"
