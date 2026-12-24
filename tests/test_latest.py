"""화면용 latest.json 시험. 날짜와 값은 모두 지어낸 것이다."""

import json
from pathlib import Path

from morning.latest import build_latest, load_previous, merge_changes

TODAY = "2027-01-20"


def _row(change_id: str, day: str, kind: str = "최저가") -> dict[str, str]:
    return {"id": change_id, "kind": kind, "text": "글", "url": "https://example.com/u", "day": day}


def test_load_previous_missing_file_is_empty(tmp_path: Path) -> None:
    assert load_previous(tmp_path / "latest.json") == []


def test_load_previous_broken_json_is_empty(tmp_path: Path) -> None:
    path = tmp_path / "latest.json"
    path.write_text('{"changes": [', encoding="utf-8")
    assert load_previous(path) == []


def test_load_previous_wrong_shape_is_empty(tmp_path: Path) -> None:
    path = tmp_path / "latest.json"
    path.write_text(json.dumps({"changes": "글"}), encoding="utf-8")
    assert load_previous(path) == []
    path.write_text(json.dumps([1, 2]), encoding="utf-8")
    assert load_previous(path) == []


def test_load_previous_skips_malformed_entries(tmp_path: Path) -> None:
    path = tmp_path / "latest.json"
    good = _row("item:최저가:mat:1", "2027-01-19")
    bad_day = _row("item:최저가:mat:2", "어제")
    missing = {"id": "x", "day": "2027-01-19"}
    path.write_text(json.dumps({"changes": [good, bad_day, missing, "글"]}), encoding="utf-8")
    assert load_previous(path) == [good]


def test_merge_keeps_fourteen_days_and_drops_older() -> None:
    previous = [
        _row("item:최저가:mat:a", "2027-01-06"),  # 14일 전: 남는다
        _row("item:최저가:mat:b", "2027-01-05"),  # 15일 전: 빠진다
    ]
    merged = merge_changes(previous, [], TODAY, set())
    assert [c["id"] for c in merged] == ["item:최저가:mat:a"]


def test_merge_same_id_keeps_first_day_and_sorts_newest_first() -> None:
    previous = [
        _row("item:최저가:mat:a", "2027-01-10"),
        _row("item:최저가:mat:b", "2027-01-18"),
    ]
    today = [_row("item:최저가:mat:a", TODAY)]
    merged = merge_changes(previous, today, TODAY, set())
    assert [(c["id"], c["day"]) for c in merged] == [
        ("item:최저가:mat:b", "2027-01-18"),
        ("item:최저가:mat:a", "2027-01-10"),
    ]


def test_merge_drops_done_targets() -> None:
    previous = [
        _row("tint:가격:gana:1", "2027-01-18", "가격"),
        _row("item:최저가:mat:2", "2027-01-18"),
        _row("item:후보:cable:3", "2027-01-18", "새 후보"),
    ]
    merged = merge_changes(previous, [], TODAY, {"틴팅", "mat"})
    assert [c["id"] for c in merged] == ["item:후보:cable:3"]


def test_build_latest_shape() -> None:
    payload = build_latest(
        ran_at=_ran_at(),
        last_ok={"후기": "2027-01-20", "가격": "2027-01-19"},
        prices={"mat": {"naver:1111": 80000}},
        changes=[_row("item:최저가:mat:1", TODAY)],
        active=["가격"],
    )
    assert set(payload) == {"ranAt", "active", "lastOk", "prices", "changes"}
    assert payload["ranAt"] == "2027-01-20T07:00:12+09:00"
    assert payload["prices"] == {"mat": {"naver:1111": 80000}}
    assert payload["changes"][0]["day"] == TODAY


def test_build_latest_empty_prices_is_empty_mapping() -> None:
    payload = build_latest(ran_at=_ran_at(), last_ok={}, prices={}, changes=[], active=[])
    assert payload["prices"] == {} and payload["changes"] == [] and payload["lastOk"] == {}


def _ran_at():  # type: ignore[no-untyped-def]
    from datetime import datetime, timedelta, timezone

    return datetime(2027, 1, 20, 7, 0, 12, tzinfo=timezone(timedelta(hours=9)))


def test_merge_new_shop_change_drops_when_tint_done() -> None:
    shop = _row("tint:새업체:abcd1234", "2027-01-18", "새 업체")
    kept = merge_changes([shop], [], TODAY, done=[])
    assert [c["id"] for c in kept] == ["tint:새업체:abcd1234"]
    assert merge_changes([shop], [], TODAY, done=["틴팅"]) == []
