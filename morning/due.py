"""기한 메일(SPEC D34): 기한 3일 전에 한 번(3), 당일이나 지난 날 한 번(0) 알린다.

규칙은 web/src/lib/plan.ts 의 visibleItems · baseDates · dueDate · isDone 을 옮긴 것이다.
자료(checklist.json · profile.json)는 private/data 에서 읽는다.
"""

import json
import sys
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, NamedTuple

STAGES: tuple[str, ...] = (
    "계약 직후",
    "차량 배정",
    "인도 준비",
    "결제·보험·등록",
    "인도 당일",
    "첫 주",
    "첫 달",
    "1년",
)
DELIVERY = STAGES.index("인도 당일")
WARN_DAYS = 3


@dataclass(frozen=True)
class DueTask:
    """메일에 실을 기한 할 일 한 줄. stamp 를 보낸 기록으로 남긴다."""

    id: str
    title: str
    due: str  # YYYY-MM-DD
    days_left: int  # 0 이면 오늘, 음수면 지남
    stamp: str  # "due:<id>:<기한>:<3 또는 0>"


class Tasks(NamedTuple):
    """자료 파일 두 개를 읽은 결과."""

    items: list[Any]
    profile: dict[str, Any]


def _stage_index(stage: Any) -> int:
    """단계의 순서. 모르는 값이면 -1(plan.ts 의 indexOf 와 같다)."""
    return STAGES.index(stage) if stage in STAGES else -1


def _visible(item: Mapping[str, Any], profile: Mapping[str, Any]) -> bool:
    """프로필 조건에 맞는 항목인지. 조건 목록 중 하나라도 맞으면 그 조건은 맞다."""
    cond = item.get("conditions")
    if cond is None:
        return True
    trim = cond.get("trim")
    if trim and profile.get("trim") not in trim:
        return False
    trade_in = cond.get("tradeIn")
    if trade_in and profile.get("tradeIn") not in trade_in:
        return False
    charging = cond.get("charging")
    if charging and not any(x in profile.get("charging", []) for x in charging):
        return False
    subsidy = cond.get("subsidy")
    if subsidy and profile.get("subsidy") not in subsidy:
        return False
    return True


def _base_dates(profile: Mapping[str, Any], records: Mapping[str, str | None]) -> dict[str, str]:
    """기준일. 계약일은 기록이 없으면 프로필 값, 예상·인도일은 기록에 있을 때만."""
    dates: dict[str, str] = {}
    contract = records.get("date:contract") or profile.get("contract")
    if contract:
        dates["contract"] = str(contract)
    for key in ("expected", "delivered"):
        value = records.get(f"date:{key}")
        if value:
            dates[key] = value
    return dates


def _due_date(item: Mapping[str, Any], dates: Mapping[str, str]) -> str | None:
    """항목의 기한 날짜. 기준일이 없으면 None."""
    due = item.get("due")
    if not due:
        return None
    base = dates.get(due["base"])
    if not base:
        return None
    return (date.fromisoformat(base) + timedelta(days=int(due["days"]))).isoformat()


def _done(item: Mapping[str, Any], records: Mapping[str, str | None]) -> bool:
    """완료 여부. 인도 전의 예약·구매 항목은 기록의 tint · bought 로 본다(plan.ts isDone)."""
    link = item.get("link")
    if link is not None and _stage_index(item.get("stage")) < DELIVERY:
        key = "tint" if link == "tint" else f"bought:{link}"
        return records.get(key) is not None
    return records.get(f"check:{item['id']}") is not None


def due_tasks(
    items: Sequence[Mapping[str, Any]],
    profile: Mapping[str, Any],
    records: Mapping[str, str | None],
    today: str,
    sent: Collection[str],
) -> list[DueTask]:
    """이번에 알릴 기한 할 일을 찾는다.

    Args:
        items: checklist.json 의 항목 목록.
        profile: profile.json 내용.
        records: 사이트 기록({key: value}). None 값은 지운 것이다.
        today: 오늘 날짜 YYYY-MM-DD.
        sent: 이미 보낸 stamp 목록(state.sent).

    Returns:
        기한 순, 같으면 필수 먼저. 이미 보낸 stamp 와 기준일이 없는 항목은 뺀다.
    """
    dates = _base_dates(profile, records)
    now = date.fromisoformat(today)
    delivered = dates.get("delivered")
    after_delivery = delivered is not None and now >= date.fromisoformat(delivered)
    seen = set(sent)
    found: list[tuple[DueTask, int]] = []
    for item in items:
        if item.get("inspect") is not None or not _visible(item, profile) or _done(item, records):
            continue
        if after_delivery and _stage_index(item.get("stage")) < DELIVERY:
            continue
        due = _due_date(item, dates)
        if due is None:
            continue
        days_left = (date.fromisoformat(due) - now).days
        if days_left > WARN_DAYS:
            continue
        level = 0 if days_left <= 0 else WARN_DAYS
        stamp = f"due:{item['id']}:{due}:{level}"
        if stamp in seen:
            continue
        rank = 0 if item.get("importance") == "필수" else 1
        task = DueTask(
            id=str(item["id"]),
            title=str(item["title"]),
            due=due,
            days_left=days_left,
            stamp=stamp,
        )
        found.append((task, rank))
    found.sort(key=lambda pair: (pair[0].due, pair[1]))
    return [task for task, _ in found]


def load_tasks(folder: Path) -> Tasks | None:
    """folder 의 checklist.json 과 profile.json 을 읽는다.

    Args:
        folder: 자료 폴더.

    Returns:
        두 파일을 읽은 결과. 없거나 깨졌으면 None(기한 메일만 건너뛴다, stderr 한 줄).
    """
    try:
        items = json.loads((folder / "checklist.json").read_text(encoding="utf-8"))
        profile = json.loads((folder / "profile.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        kind = type(error).__name__
        print(f"기한 메일을 건너뜁니다: 자료 파일을 읽지 못했습니다 ({kind})", file=sys.stderr)
        return None
    if not isinstance(items, list) or not isinstance(profile, dict):
        print("기한 메일을 건너뜁니다: 자료 파일 형식이 틀렸습니다", file=sys.stderr)
        return None
    return Tasks(items=items, profile=profile)
