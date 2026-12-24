"""기한 메일 규칙 시험. 자료는 모두 지어낸 값이다."""

import json
from pathlib import Path
from typing import Any

from morning.due import due_tasks, load_tasks

PROFILE: dict[str, Any] = {
    "contract": "2027-01-01",
    "trim": "RWD",
    "tradeIn": "no",
    "charging": ["home"],
    "subsidy": "no",
}


def _item(
    item_id: str,
    *,
    due_days: int = 9,
    base: str = "contract",
    stage: str = "계약 직후",
    importance: str = "필수",
    **extra: Any,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": item_id,
        "title": f"할 일 {item_id}",
        "stage": stage,
        "importance": importance,
        "due": {"base": base, "days": due_days},
    }
    item.update(extra)
    return item


def _run(
    items: list[dict[str, Any]],
    today: str,
    records: dict[str, str | None] | None = None,
    sent: list[str] | None = None,
) -> list[Any]:
    return due_tasks(items, PROFILE, records or {}, today, sent or [])


def test_due_three_days_before_mails_once_stamp_three() -> None:
    # 계약 2027-01-01 + 9일 = 01-10. 01-07 이 3일 전
    found = _run([_item("a")], "2027-01-07")
    assert [t.stamp for t in found] == ["due:a:2027-01-10:3"]
    assert found[0].days_left == 3 and found[0].due == "2027-01-10"


def test_due_not_yet_within_three_days_is_quiet() -> None:
    assert _run([_item("a")], "2027-01-06") == []


def test_due_same_day_sends_zero_stamp() -> None:
    found = _run([_item("a")], "2027-01-10")
    assert [t.stamp for t in found] == ["due:a:2027-01-10:0"]


def test_due_already_sent_is_skipped() -> None:
    assert _run([_item("a")], "2027-01-07", sent=["due:a:2027-01-10:3"]) == []


def test_due_same_day_after_three_day_mail_sends_zero_once() -> None:
    sent = ["due:a:2027-01-10:3"]
    found = _run([_item("a")], "2027-01-10", sent=sent)
    assert [t.stamp for t in found] == ["due:a:2027-01-10:0"]
    assert _run([_item("a")], "2027-01-10", sent=[*sent, found[0].stamp]) == []


def test_due_machine_off_for_days_sends_one_mail_for_past_due() -> None:
    found = _run([_item("a")], "2027-01-14")
    assert len(found) == 1 and found[0].days_left == -4 and found[0].stamp.endswith(":0")


def test_due_changed_due_date_gives_new_stamp() -> None:
    sent = ["due:a:2027-01-10:3"]
    contract_changed = {"date:contract": "2027-01-03"}  # 기록의 계약일이 우선이다
    found = _run([_item("a")], "2027-01-10", records=contract_changed, sent=sent)
    assert [t.stamp for t in found] == ["due:a:2027-01-12:3"]


def test_due_done_item_is_excluded() -> None:
    assert _run([_item("a")], "2027-01-07", records={"check:a": "2027-01-02"}) == []


def test_due_pick_task_uses_tint_or_bought_record() -> None:
    tint = _item("t", stage="인도 준비", link="tint")
    mat = _item("m", stage="인도 준비", link="mat")
    found = _run([tint, mat], "2027-01-07", records={"tint": "1"})
    assert [t.id for t in found] == ["m"]
    found = _run([mat], "2027-01-07", records={"bought:mat": ""})
    assert found == []


def test_due_pick_after_delivery_stage_uses_check_record() -> None:
    late = _item("m", stage="첫 주", link="mat")
    assert _run([late], "2027-01-07", records={"check:m": "2027-01-02"}) == []
    assert len(_run([late], "2027-01-07")) == 1


def test_due_inspect_item_is_excluded() -> None:
    inspect = _item("i", inspect={"part": "인도장", "order": 1, "look": "앞"})
    assert _run([inspect], "2027-01-07") == []


def test_due_no_base_date_is_excluded() -> None:
    item = _item("a", base="expected", due_days=2)
    assert _run([item], "2027-01-07") == []
    found = _run([item], "2027-01-07", records={"date:expected": "2027-01-07"})
    assert [t.due for t in found] == ["2027-01-09"]


def test_due_hidden_by_profile_conditions() -> None:
    hidden = _item("a", conditions={"tradeIn": ["yes"]})
    assert _run([hidden], "2027-01-07") == []
    shown = _item("b", conditions={"tradeIn": ["no", "undecided"]})
    assert len(_run([shown], "2027-01-07")) == 1


def test_due_after_delivery_drops_earlier_stages() -> None:
    early = _item("e", stage="계약 직후")
    later = _item("l", stage="첫 주")
    records = {"date:delivered": "2027-01-05"}
    found = _run([early, later], "2027-01-07", records=records)
    assert [t.id for t in found] == ["l"]


def test_due_before_delivery_day_keeps_earlier_stages() -> None:
    early = _item("e", stage="계약 직후")
    found = _run([early], "2027-01-08", records={"date:delivered": "2027-01-09"})
    assert len(found) == 1


def test_due_sorted_by_date_then_required_first() -> None:
    a = _item("a", due_days=10, importance="권장")
    b = _item("b", due_days=10, importance="필수")
    c = _item("c", due_days=9)
    found = _run([a, b, c], "2027-01-08")
    assert [t.id for t in found] == ["c", "b", "a"]


def test_load_tasks_reads_two_files(tmp_path: Path) -> None:
    (tmp_path / "checklist.json").write_text(
        json.dumps([_item("a")], ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "profile.json").write_text(
        json.dumps(PROFILE, ensure_ascii=False), encoding="utf-8"
    )
    loaded = load_tasks(tmp_path)
    assert loaded is not None and loaded.items[0]["id"] == "a" and loaded.profile["trim"] == "RWD"


def test_load_tasks_missing_or_broken_is_none(tmp_path: Path, capsys: Any) -> None:
    assert load_tasks(tmp_path) is None
    assert "건너뜁니다" in capsys.readouterr().err
    (tmp_path / "checklist.json").write_text("{깨짐", encoding="utf-8")
    (tmp_path / "profile.json").write_text("{}", encoding="utf-8")
    assert load_tasks(tmp_path) is None
