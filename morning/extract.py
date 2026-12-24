"""후기 글에서 틴팅 가격과 걸린 시간을 뽑는다. 애매하면 뽑지 않는다."""

import re
from dataclasses import dataclass
from typing import Literal

MIN_WON, MAX_WON = 400_000, 2_500_000

_MONEY = re.compile(r"(?<![\d,.])(?:(\d{2,3})\s?만(?:\s?원)?|((?:\d,)?\d{3},000)\s?원)(대)?")
_TINT = re.compile(r"틴팅|썬팅|선팅|필름|시공|가격|비용|IR|측후면")
_OTHER = re.compile(
    r"PPF|랩핑|하이패스|보조금|지원금|차량|차값|계약금|예약금|잔금|할인받|할인\s?받|옵션|보험|"
    r"[측후전]면만|썬루프|루프|유리막|코팅|블랙박스|충전|휠|취등록|취득세|등록세|매트|대출|할부|월\s"
)
_HEARSAY = re.compile(r"^[^.\n]{0,14}(?:이러는데|하던데|한다는데|라던데|다는데)")
_LIMIT = re.compile(r"^\s?(?:언더|이하|미만|이내|안쪽|아래)")  # 예산 조건이지 낸 값이 아니다
_REPLACED = re.compile(r"^\s*(?:→|->|➡|에서\s)")
_VAT = re.compile(r"부가세\s?(?:별도|제외|미포함)|VAT\s?별도", re.I)

_HOURS = re.compile(r"(?<!\d)(\d)(?:\s?[-~]\s?(\d))?\s?시간")
_WORK = re.compile(r"틴팅|썬팅|선팅|작업|시공|소요")
_NOT_WORK = re.compile(r"설명|긴급|하자|접수|이내|문의|주행|운전|충전|도로|대기")
_DONE = re.compile(r"^\s?만에|^[^.\n]{0,8}(?:걸렸|소요되었|소요됐)")


@dataclass(frozen=True)
class Price:
    """틴팅 가격 하나."""

    won: int
    vat: Literal["별도", "모름"]


def _before(text: str, start: int) -> str:
    """바로 앞 조각. 줄과 문장, 앞선 금액을 넘지 않는다."""
    return re.split(r"[\n!?。]|(?<=[다요음])\.", text[max(0, start - 45) : start])[-1]


def _line_above(text: str, start: int) -> str:
    """바로 위의 빈 줄이 아닌 줄. 화면에서 한 문장이 여러 줄로 나뉠 때 쓴다."""
    lines = [x.strip("\u200b ") for x in text[max(0, start - 90) : start].split("\n")[:-1]]
    return next((x for x in reversed(lines) if x), "")


def find_prices(text: str) -> list[Price]:
    """틴팅 값으로 볼 수 있는 금액만 나온 순서대로 돌려준다."""
    vat: Literal["별도", "모름"] = "별도" if _VAT.search(text) else "모름"
    found: list[Price] = []
    seen_tint = False
    for m in _MONEY.finditer(text):
        won = int(m[1]) * 10_000 if m[1] else int(m[2].replace(",", ""))
        before, after = _before(text, m.start()), text[m.end() : m.end() + 30]
        near = re.split(r"만\s?원?|,000\s?원?", before)[-1]
        line_ok = (
            bool(_TINT.search(before))
            or (seen_tint and near != before)
            or bool(re.search(r"(?:가격|비용)\S{0,2}$", _line_above(text, m.start())))
        )
        if m[3] or not MIN_WON <= won <= MAX_WON or not line_ok:
            continue
        if _OTHER.search(before) or _HEARSAY.search(after) or _REPLACED.search(after):
            continue
        if _LIMIT.search(after):
            continue
        seen_tint = True
        price = Price(won, vat)
        if price not in found:
            found.append(price)
    return found


def find_hours(text: str) -> tuple[int, int] | None:
    """시공에 걸린 시간. 실제로 걸린 시간이 안내받은 시간보다 먼저다."""
    first: tuple[int, int] | None = None
    for m in _HOURS.finditer(text):
        before, after = _before(text, m.start()), text[m.end() : m.end() + 15]
        above = _line_above(text, m.start())[-15:] if re.search("걸|소요", after) else ""
        if not _WORK.search(above + before[-30:] + after) or _NOT_WORK.search(before[-20:] + after):
            continue
        hours = (int(m[1]), int(m[2] or m[1]))
        if _DONE.search(after):
            return hours
        first = first or hours
    return first
