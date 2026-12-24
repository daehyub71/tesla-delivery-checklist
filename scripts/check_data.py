"""체크리스트 자료 검사: 형식, 근거, 확인 날짜, 단계가 맞는지 본다.

실행: python -m scripts.check_data [폴더]   (기본은 data/sample, 있으면 private/data 도)
"""

import json
import re
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
STAGES = tuple("계약 직후,차량 배정,인도 준비,결제·보험·등록,인도 당일,첫 주,첫 달,1년".split(","))
BASES = ("contract", "expected", "delivered")
CONDITIONS = {
    "trim": {"RWD", "Long Range"},
    "tradeIn": {"yes", "no", "undecided"},
    "charging": {"home", "work", "public"},
    "subsidy": {"yes", "no"},
}
BUY_ID = re.compile(r"[A-Za-z0-9_-]{1,60}")  # 기록 서버가 받는 이름과 같다
IMAGE_NAME = re.compile(r"[a-z0-9-]+\.webp")
PARTS = ("인도장", "업체")
# 카페 글과 제휴·단축 주소는 근거로 쓰지 않는다
BAD_HOSTS = ("cafe.naver.com", "naver.me", "link.coupang.com", "coupa.ng")


def _text(row: dict[str, Any], key: str, where: str, errors: list[str]) -> None:
    if not isinstance(row.get(key), str) or not row[key].strip():
        errors.append(f"{where}: {key} 가 비어 있음")


def _sources(rows: Any, where: str, today: date, errors: list[str]) -> None:
    if not isinstance(rows, list) or not rows:
        errors.append(f"{where}: 근거가 없음")
        return
    for row in rows:
        _text(row, "name", where, errors)
        url = urlsplit(str(row.get("url", "")))
        if url.scheme != "https" or not url.hostname:
            errors.append(f"{where}: 근거 주소가 https 가 아님")
        elif any(url.hostname == bad or url.hostname.endswith("." + bad) for bad in BAD_HOSTS):
            errors.append(f"{where}: 근거로 쓰지 않는 곳 {url.hostname}")
        try:
            if date.fromisoformat(str(row.get("checkedAt"))) > today:
                errors.append(f"{where}: 확인 날짜가 미래")
        except ValueError:
            errors.append(f"{where}: 확인 날짜 형식이 틀림")


def check_checklist(items: Any, today: date) -> list[str]:
    """할 일 목록의 잘못을 모두 모은다."""
    errors: list[str] = []
    if not isinstance(items, list) or not items:
        return ["checklist: 항목이 없음"]
    ids = [row.get("id") for row in items]
    errors += [f"{i}: id 가 겹침" for i in sorted({str(i) for i in ids if ids.count(i) > 1})]
    for row in items:
        where = str(row.get("id") or "id 없음")
        for key in ("id", "title", "why"):
            _text(row, key, where, errors)
        if row.get("stage") not in STAGES:
            errors.append(f"{where}: 모르는 단계 {row.get('stage')}")
        if not isinstance(row.get("how"), list) or not row["how"]:
            errors.append(f"{where}: 하는 방법이 없음")
        if row.get("importance") not in ("필수", "권장"):
            errors.append(f"{where}: 중요도가 틀림")
        if row.get("basis") not in ("공식", "차주 경험"):
            errors.append(f"{where}: 근거 종류가 틀림")
        due = row.get("due")
        if due is not None and (due.get("base") not in BASES or type(due.get("days")) is not int):
            errors.append(f"{where}: 기한 형식이 틀림")
        for key, allowed in (row.get("conditions") or {}).items():
            if key not in CONDITIONS or not allowed or not set(allowed) <= CONDITIONS[key]:
                errors.append(f"{where}: 모르는 조건 {key}")
        spot = row.get("inspect")
        if spot is not None and (spot.get("part") not in PARTS or row.get("stage") != "인도 당일"):
            errors.append(f"{where}: 인도 당일 확인 항목 형식이 틀림")
        _sources(row.get("sources"), where, today, errors)
        for photo in row.get("photos") or []:
            _text(photo, "caption", f"{where} 사진", errors)
            _text(photo, "image", f"{where} 사진", errors)
            _sources([photo.get("source") or {}], f"{where} 사진", today, errors)
    missing = [s for s in STAGES if s not in {row.get("stage") for row in items}]
    errors += [f"checklist: {stage} 단계가 비어 있음" for stage in missing]
    return errors


def check_rules(rules: Any, today: date) -> list[str]:
    """제도 값의 잘못을 모두 모은다."""
    errors: list[str] = []
    for row in rules if isinstance(rules, list) else []:
        where = str(row.get("id") or "id 없음")
        for key in ("id", "title", "now", "next", "note", "basisDate", "effective"):
            _text(row, key, where, errors)
        if row.get("status") not in ("확정", "예고"):
            errors.append(f"{where}: 상태는 확정 또는 예고")
        _sources(row.get("sources"), where, today, errors)
    return errors or ([] if rules else ["rules: 항목이 없음"])


def check_picks(picks: Any, today: date) -> list[str]:
    """추천 자료의 잘못을 모두 모은다."""
    errors: list[str] = []
    tint = picks.get("tint") or {}
    for key in ("id", "name", "area", "distance", "time", "caution", "ask"):
        _text(tint, key, "tint", errors)
    if type(tint.get("priceWon")) is not int or not tint.get("reasons"):
        errors.append("tint: 값이나 고른 이유가 없음")
    _sources(tint.get("sources"), "tint", today, errors)
    for item in picks.get("items") or []:
        where = str(item.get("id") or "id 없음")
        for key in ("id", "title", "must"):
            _text(item, key, where, errors)
        options = item.get("options") or []
        if len(options) > 5:
            errors.append(f"{where}: 고를 물건이 5개를 넘음")
        if options and sum(o.get("verdict") == "추천" for o in options) != 1:
            errors.append(f"{where}: 추천은 하나여야 함")
        for option in options:
            _text(option, "name", where, errors)
            if type(option.get("priceWon")) is not int or option["priceWon"] <= 0:
                errors.append(f"{where}: 값이 없음")
            _sources([option.get("source") or {}], where, today, errors)
    item_ids = {str(item.get("id")) for item in picks.get("items") or []}
    errors += check_buys(picks.get("buys") or [], item_ids)
    return errors


BUY_LEVELS = ("꼭", "확인 후", "있으면 좋음")


def check_buys(buys: Any, item_ids: set[str]) -> list[str]:
    """살 것 목록의 잘못을 모두 모은다. link 는 "tint" 또는 물건 id 여야 한다."""
    errors: list[str] = []
    for row in buys if isinstance(buys, list) else []:
        where = str(row.get("id") or "buys id 없음")
        for key in ("id", "title", "when", "note"):
            _text(row, key, where, errors)
        if row.get("level") not in BUY_LEVELS:
            errors.append(f"{where}: 모르는 단계 {row.get('level')}")
        if row.get("id") and not BUY_ID.fullmatch(str(row["id"])):
            errors.append(f"{where}: id 는 영문·숫자·_·- 60자 안")
        if row.get("id") in item_ids:
            errors.append(f"{where}: 물건 id 와 겹침")
        link = row.get("link")
        if link is not None and link != "tint" and link not in item_ids:
            errors.append(f"{where}: link 는 tint 또는 물건 id 여야 함")
    ids = [row.get("id") for row in buys if isinstance(row, dict)]
    errors += [f"{i}: buys id 가 겹침" for i in sorted({str(i) for i in ids if ids.count(i) > 1})]
    if sum(isinstance(row, dict) and row.get("level") == "있으면 좋음" for row in buys) > 3:
        errors.append("buys: 있으면 좋음은 최대 3개")
    return errors


def check_images(rows: Sequence[dict[str, Any]], folder: Path) -> list[str]:
    """그림을 적은 항목은 img 폴더에 그 파일이 있어야 한다."""
    errors: list[str] = []
    named = [(row, row.get("image")) for row in rows]
    named += [(row, photo.get("image")) for row in rows for photo in row.get("photos") or []]
    for row, name in named:
        if name is None:
            continue
        where = str(row.get("id") or "id 없음")
        if not isinstance(name, str) or not IMAGE_NAME.fullmatch(name):
            errors.append(f"{where}: 그림 이름은 영문 소문자·숫자·-의 webp")
        elif not (folder / "img" / name).is_file():
            errors.append(f"{where}: 그림 파일이 없음 {name}")
    return errors


def check_folder(folder: Path, today: date) -> list[str]:
    """폴더의 자료 파일을 읽어 검사한다."""
    loaded: dict[str, Any] = {}
    for name in ("checklist", "rules", "picks"):
        try:
            loaded[name] = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            return [f"{name}.json 을 읽지 못함: {type(error).__name__}"]
    return (
        check_checklist(loaded["checklist"], today)
        + check_rules(loaded["rules"], today)
        + check_picks(loaded["picks"], today)
        + check_images(loaded["checklist"], folder)
        + check_images([o for i in loaded["picks"]["items"] for o in i["options"]], folder)
    )


def main(argv: Sequence[str]) -> int:
    """검사 결과를 출력하고 잘못이 있으면 1."""
    folders = [Path(a) for a in argv] or [
        f for f in (ROOT / "data/sample", ROOT / "private/data") if (f / "checklist.json").exists()
    ]
    failed = not folders
    for folder in folders:
        errors = check_folder(folder, date.today())
        print(f"{folder.name}: {'이상 없음' if not errors else f'잘못 {len(errors)}개'}")
        for error in errors:
            print(f"  {error}", file=sys.stderr)
        failed = failed or bool(errors)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
