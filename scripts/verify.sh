#!/usr/bin/env bash
# 검증을 한 번에 돌리고 단계마다 한 줄로 알린다. 자세한 출력은 .verify/ 에 남는다.
set -u
cd "$(dirname "$0")/.." || exit 1
[ -x venv/bin/python ] || { echo "FAIL venv 없음"; exit 1; }
mkdir -p .verify
fail=0
step() {
    local name="$1"; shift
    if "$@" >".verify/$name.log" 2>&1; then echo "PASS $name"; else echo "FAIL $name (.verify/$name.log)"; fail=1; fi
}
step ruff venv/bin/ruff check .
step mypy venv/bin/mypy
step pytest venv/bin/pytest -q
step data venv/bin/python -m scripts.check_data
step private venv/bin/python -m scripts.check_private
[ -f web/package.json ] && step web npm --prefix web run verify
exit $fail
