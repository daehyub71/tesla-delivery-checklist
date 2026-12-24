"""체크리스트 자료 검사 시험."""

import copy
import json
from datetime import date
from pathlib import Path
from typing import Any

from scripts.check_data import (
    ROOT,
    STAGES,
    check_checklist,
    check_folder,
    check_images,
    check_picks,
    check_rules,
)

TODAY = date(2026, 12, 24)
SOURCE = {"name": "안내", "url": "https://example.com/a", "checkedAt": "2026-12-24"}


def _item(n: int, stage: str) -> dict[str, Any]:
    return {
        "id": f"t{n}",
        "stage": stage,
        "title": "할 일",
        "why": "이유",
        "how": ["방법"],
        "importance": "필수",
        "basis": "공식",
        "due": {"base": "expected", "days": -7},
        "sources": [dict(SOURCE)],
    }


def _items() -> list[dict[str, Any]]:
    return [_item(n, stage) for n, stage in enumerate(STAGES)]


def test_check_data_good_list_passes() -> None:
    assert check_checklist(_items(), TODAY) == []


def test_check_data_finds_each_mistake() -> None:
    cases: list[tuple[str, Any, str]] = [
        ("sources", [], "근거가 없음"),
        ("sources", [{**SOURCE, "url": "https://cafe.naver.com/"}], "쓰지 않는 곳"),
        ("sources", [{**SOURCE, "url": "https://naver.me/abc"}], "쓰지 않는 곳"),
        ("sources", [{**SOURCE, "checkedAt": "2027-01-01"}], "미래"),
        ("sources", [{**SOURCE, "checkedAt": "어제"}], "형식"),
        ("due", {"base": "언젠가", "days": 1}, "기한"),
        ("conditions", {"color": ["red"]}, "조건"),
        ("how", [], "방법"),
        ("inspect", {"part": "인도장"}, "인도 당일"),
        ("importance", "선택", "중요도"),
    ]
    for key, value, message in cases:
        items = _items()
        items[0][key] = copy.deepcopy(value)
        assert any(message in e for e in check_checklist(items, TODAY)), key


def test_check_data_same_id_and_empty_stage() -> None:
    items = _items()[:-1]
    items[1]["id"] = "t0"
    errors = check_checklist(items, TODAY)
    assert any("겹침" in e for e in errors) and any("1년 단계가 비어" in e for e in errors)


def test_check_data_rule_status() -> None:
    rule = {k: "x" for k in ("id", "title", "now", "next", "note", "basisDate", "effective")}
    good = {**rule, "status": "예고", "sources": [SOURCE]}
    assert check_rules([good], TODAY) == []
    assert check_rules([{**good, "status": "아마"}], TODAY)
    assert check_rules([], TODAY)


def test_check_data_sample_folder_is_valid() -> None:
    assert check_folder(ROOT / "data/sample", date.today()) == []


def test_check_data_picks_need_one_recommendation() -> None:
    picks = json.loads((ROOT / "data/sample/picks.json").read_text(encoding="utf-8"))
    assert check_picks(picks, TODAY) == []
    picks["items"][0]["options"][1]["verdict"] = "추천"
    picks["tint"]["reasons"] = []
    errors = check_picks(picks, TODAY)
    assert any("하나여야" in e for e in errors) and any("이유" in e for e in errors)


def test_check_data_missing_file(tmp_path: Path) -> None:
    assert "읽지 못함" in check_folder(tmp_path, TODAY)[0]


def test_check_data_image_file_must_exist(tmp_path: Path) -> None:
    (tmp_path / "img").mkdir()
    (tmp_path / "img/a.webp").write_bytes(b"x")
    rows = [
        {"id": "none"},
        {"id": "ok", "image": "a.webp"},
        {"id": "gone", "image": "b.webp"},
        {"id": "path", "image": "../a.webp"},
    ]
    errors = check_images(rows, tmp_path)
    assert len(errors) == 2
    assert errors[0].startswith("gone: 그림 파일이 없음")
    assert errors[1].startswith("path: 그림 이름")


def _buy(n: int, level: str, **over: Any) -> dict[str, Any]:
    """시험용 살 것 한 줄. 값은 지어낸 예시다."""
    row: dict[str, Any] = {"id": f"buy{n}", "title": "예시 물건", "level": level}
    row |= {"when": "예시 시기", "note": "예시 설명"}
    row.update(over)
    return row


def _picks_with(buys: list[dict[str, Any]]) -> dict[str, Any]:
    picks = json.loads((ROOT / "data/sample/picks.json").read_text(encoding="utf-8"))
    picks["buys"] = buys
    return picks


def test_check_data_buys_good_list_passes() -> None:
    buys = [_buy(1, "꼭"), _buy(2, "확인 후", link="mat"), _buy(3, "있으면 좋음", link="tint")]
    assert check_picks(_picks_with(buys), TODAY) == []


def test_check_data_buys_finds_each_mistake() -> None:
    cases: list[tuple[list[dict[str, Any]], str]] = [
        ([_buy(1, "꼭", title="")], "title"),
        ([_buy(1, "꼭", when=" ")], "when"),
        ([_buy(1, "꼭", note="")], "note"),
        ([_buy(1, "나중에")], "모르는 단계"),
        ([_buy(1, "꼭"), _buy(1, "꼭")], "겹침"),
        ([_buy(1, "꼭", link="없는물건")], "link"),
        ([_buy(n, "있으면 좋음") for n in range(4)], "최대 3개"),
    ]
    for buys, message in cases:
        errors = check_picks(_picks_with(buys), TODAY)
        assert any(message in e for e in errors), message


def test_check_data_buys_rejects_bad_id_and_item_clash() -> None:
    bad = _buy(1, "꼭") | {"id": "한글 이름"}
    clash = _buy(2, "꼭") | {"id": "mat"}
    errors = check_picks(_picks_with([bad, clash]), TODAY)
    assert any("영문·숫자" in e for e in errors)
    assert any("물건 id 와 겹침" in e for e in errors)


def test_check_data_photo_needs_caption_source_and_file(tmp_path: Path) -> None:
    items = _items()
    items[0]["photos"] = [{"image": "a.webp", "caption": "", "source": {}}]
    errors = check_checklist(items, TODAY)
    assert any("사진: caption" in e for e in errors) and any("사진: 근거 주소" in e for e in errors)
    assert any("a.webp" in e for e in check_images(items, tmp_path))
