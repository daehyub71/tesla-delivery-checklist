"""화면용 결과 파일 latest.json 의 내용을 만들고 읽는다. 메일 발송 결과와 무관하다."""

import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from morning.mark import DELIVERED_KEY, TINT_KEY
from morning.types import Change

KEEP_DAYS = 14  # 이보다 오래된 변화는 화면에서 뺀다
_FIELDS = ("id", "kind", "text", "url", "day")


def _valid(entry: Any) -> bool:
    if not isinstance(entry, dict) or not all(isinstance(entry.get(k), str) for k in _FIELDS):
        return False
    try:
        date.fromisoformat(entry["day"])
    except ValueError:
        return False
    return True


def load_previous(path: Path) -> list[dict[str, str]]:
    """지난 latest.json 의 changes. 없거나 깨졌으면 빈 목록(오류로 멈추지 않는다).

    Args:
        path: latest.json 경로.

    Returns:
        형식이 맞는 변화 항목만.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    changes = raw.get("changes") if isinstance(raw, dict) else None
    if not isinstance(changes, list):
        return []
    return [entry for entry in changes if _valid(entry)]


def change_row(change: Change, today: str) -> dict[str, str]:
    """Change 를 화면용 한 줄로."""
    return {
        "id": change.id,
        "kind": change.kind,
        "text": change.text,
        "url": change.url,
        "day": today,
    }


def _target(change_id: str) -> str | None:
    """변화가 가리키는 추천(「틴팅」) 또는 물건 id. 완료 표시와 맞춰 본다."""
    parts = change_id.split(":")
    if parts[0] == "tint":
        return TINT_KEY
    if parts[0] == "item" and len(parts) > 2:
        return parts[2]
    if parts[0] == "news":
        return DELIVERED_KEY
    return None


def merge_changes(
    previous: Iterable[Mapping[str, str]],
    today_rows: Sequence[Mapping[str, str]],
    today: str,
    done: Iterable[str],
) -> list[dict[str, str]]:
    """지난 14일 안의 변화와 오늘 변화를 id 로 합친다.

    오늘도 다시 찾은 변화는 글은 새것으로, 날짜는 처음 찾은 날로 둔다.

    Args:
        previous: 지난 latest.json 의 changes.
        today_rows: 오늘 찾은 변화(change_row 결과).
        today: 오늘 날짜 (YYYY-MM-DD).
        done: 완료 표시된 추천·물건 id 목록.

    Returns:
        최근 날짜가 먼저 오는 목록.
    """
    now = date.fromisoformat(today)
    finished = set(done)
    merged: dict[str, dict[str, str]] = {}
    first_seen: dict[str, str] = {}
    for entry in previous:
        first_seen[entry["id"]] = entry["day"]
        age = (now - date.fromisoformat(entry["day"])).days
        if 0 <= age <= KEEP_DAYS and _target(entry["id"]) not in finished:
            merged[entry["id"]] = dict(entry)
    for entry in today_rows:
        if _target(entry["id"]) not in finished:
            merged[entry["id"]] = {**entry, "day": first_seen.get(entry["id"], entry["day"])}
    return sorted(merged.values(), key=lambda e: (e["day"], e["id"]), reverse=True)


def build_latest(
    ran_at: datetime,
    last_ok: Mapping[str, str],
    prices: Mapping[str, Mapping[str, int]],
    changes: Sequence[Mapping[str, str]],
    active: Sequence[str],
) -> dict[str, Any]:
    """latest.json 내용. 시각은 한국 시간(+09:00)으로 쓴다.

    Args:
        ran_at: 실행 시각 (시간대 포함).
        last_ok: 마지막으로 읽기에 성공한 날 (후기 · 가격).
        prices: 물건 id → 상품 key → 오늘 읽은 값(배송비 포함).
        changes: merge_changes 결과.
        active: 아직 지켜보는 갈래(후기 · 가격). 예약하거나 산 것은 빠진다.

    Returns:
        JSON 으로 쓸 사전.
    """
    return {
        "ranAt": ran_at.isoformat(timespec="seconds"),
        "active": list(active),
        "lastOk": dict(last_ok),
        "prices": {item: dict(values) for item, values in prices.items()},
        "changes": [dict(c) for c in changes],
    }
