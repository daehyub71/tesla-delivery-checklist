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
        ("inspect", {"part": "외관"}, "인도 당일"),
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
