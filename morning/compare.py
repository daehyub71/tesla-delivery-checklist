"""어제와 비교해 달라진 점을 가려낸다. 날짜는 인자로 받는 순수 함수."""

import hashlib
from collections.abc import Sequence
from datetime import date

from morning.match import judge_mat
from morning.types import Change, Fact, Item, Offer, Shop

WINDOW_DAYS = 90  # 이보다 오래된 후기는 세지 않는다
_MIN_DIFF_PERCENT_TENTHS = 10  # 10% 넘게 다르다 (정수 계산: 차이 × 10 > 기준)


def _sha8(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


def _won(value: int) -> str:
    """사람이 읽는 가격 표기. 만 원 단위로 떨어지면 「35만 원」."""
    if value % 10_000 == 0:
        return f"{value // 10_000:,}만 원"
    return f"{value:,}원"


def _recent(facts: Sequence[Fact], today: str) -> list[Fact]:
    now = date.fromisoformat(today)
    recent: list[Fact] = []
    for fact in facts:
        if fact.ad or fact.published is None:
            continue
        if (now - date.fromisoformat(fact.published)).days <= WINDOW_DAYS:
            recent.append(fact)
    return recent


def _differs(price: int, base: int) -> bool:
    """기준값과 10% 넘게 다른지. 정확히 10%는 다르지 않다."""
    return abs(price - base) * 10 > base


def _deviating(shop: Shop, mine: Sequence[Fact]) -> list[Fact]:
    if shop.price_won is None:
        return []
    return [f for f in mine if f.price_won is not None and _far(f, shop, shop.price_won)]


def _far(fact: Fact, shop: Shop, base: int) -> bool:
    """기준가와 10% 넘게 다른지. 부가세 표기가 서로 다르면 더해 봐도 다를 때만 센다."""
    price = fact.price_won or 0
    if fact.vat == shop.vat:
        return _differs(price, base)
    if fact.vat == "별도":
        with_vat = (price * 11 // 10, base)
    else:
        with_vat = (price, base * 11 // 10)
    return _differs(price, base) and _differs(*with_vat)


def _latest(facts: Sequence[Fact]) -> Fact:
    return max(facts, key=lambda f: (f.published or "", f.url))


def _clearly_higher(devs: Sequence[Fact], base: int) -> bool:
    """기준보다 비싼 글이 2편 이상이고 값끼리 3% 이내인가."""
    if len({f.url for f in devs}) < 2:
        return False
    prices = [f.price_won for f in devs if f.price_won is not None]
    if len(prices) != len(devs):
        return False
    if not all(p > base for p in prices):  # 싸진 것은 바꿀 이유가 아니다
        return False
    lo, hi = min(prices), max(prices)
    return (hi - lo) * 100 <= 3 * lo


def _price_change(shop: Shop, devs: Sequence[Fact]) -> Change:
    latest = _latest(devs)
    fmt = _won(latest.price_won or 0)
    distinct = len({f.url for f in devs})
    if distinct == 1:
        text = f"{shop.name}: 후기 한 편에서 {fmt}, 확인 필요"
    else:
        text = f"{shop.name}: 후기 {distinct}편의 가격이 기준과 다름, 최근 글은 {fmt}, 확인 필요"
    return Change(
        id=f"tint:가격:{shop.id}:{_sha8(latest.url)}",
        kind="가격",
        text=text,
        url=latest.url,
    )


def _recommend_changes(
    shop: Shop, mine: Sequence[Fact], alt: Shop | None, raised: bool, devs: Sequence[Fact]
) -> list[Change]:
    """추천 업체를 바꿀 근거를 이유별로 낸다. 추천을 스스로 바꾸지는 않는다."""
    reasons: list[tuple[str, str, list[Fact]]] = []  # (id 이유, 문장, 근거 글)
    if raised:
        reasons.append(
            (
                "가격",
                f"후기 {len({f.url for f in devs})}편이 기준가보다 10% 넘게 위",
                list(devs),
            )
        )
    complaints = [f for f in mine if f.complaint]
    if len({f.url for f in complaints}) >= 2:
        reasons.append(("불만", "불만 후기가 여러 편", complaints))
    closed = [f for f in mine if f.closed]
    if closed:
        reasons.append(("폐업", "폐업 후기가 있음", closed))

    changes: list[Change] = []
    for tag, reason, evidence in reasons:
        question = f"{shop.name}: {reason}. 바꿀까요?"
        if alt is not None:
            question += f" 대안은 {alt.name}"
        changes.append(
            Change(
                id=f"tint:바꾸기:{shop.id}:{tag}:{_sha8(_latest(evidence).url)}",
                kind="추천 바꾸기",
                text=question,
                url=_latest(evidence).url,
            )
        )
    return changes


def tint_changes(facts: Sequence[Fact], shops: Sequence[Shop], today: str) -> list[Change]:
    """틴팅 업체의 가격·후기 변화를 가려낸다.

    Args:
        facts: 후기에서 뽑은 사실 목록.
        shops: 지켜보는 업체 목록.
        today: 오늘 날짜 (YYYY-MM-DD).

    Returns:
        메일로 알릴 변화 목록.
    """
    recent = _recent(facts, today)
    alt = next((s for s in shops if s.role == "대안"), None)
    changes: list[Change] = []
    for shop in shops:
        mine = [f for f in recent if f.shop == shop.id]
        if not mine:
            continue
        devs = _deviating(shop, mine)
        raised = shop.role == "추천" and _clearly_higher(devs, shop.price_won or 0)
        if devs and not raised:
            changes.append(_price_change(shop, devs))
        if shop.role == "추천":
            changes.extend(_recommend_changes(shop, mine, alt, raised, devs))
    return changes


def _much_cheaper(price: int, first: int) -> bool:
    return 10 * (first - price) > first


def _registered_history(
    item: Item, history: dict[str, dict[str, int]], today: str
) -> list[tuple[str, int]]:
    """등록 상품의 날짜별 최저가(오늘 이전만), 날짜 오름차순."""
    rows: list[tuple[str, int]] = []
    for day in sorted(history):
        if day >= today:
            continue
        values = [history[day][k] for k in item.registered if k in history[day]]
        if values:
            rows.append((day, min(values)))
    return rows


def item_changes(
    item: Item, history: dict[str, dict[str, int]], offers: Sequence[Offer], today: str
) -> list[Change]:
    """물건 가격의 최저가 변화와 새 후보를 가려낸다.

    Args:
        item: 사려는 물건.
        history: history[날짜][상품 key] = 배송비 포함 가격 (오늘 값은 없다).
        offers: 오늘 읽은 상품 목록.
        today: 오늘 날짜 (YYYY-MM-DD).

    Returns:
        메일로 알릴 변화 목록.
    """
    if not item.registered:
        return []
    registered_now = [o for o in offers if o.key in item.registered]
    if not registered_now:
        return []
    cheapest = min(registered_now, key=lambda o: (o.total_won, o.key))
    today_min = cheapest.total_won
    changes: list[Change] = []

    past = _registered_history(item, history, today)
    if past:
        first_min = past[0][1]
        all_min = min(value for _, value in past)
        # 처음 기록보다 10% 넘게 싸진 첫날에만. 싼 값이 이어지는 동안은 다시 알리지 않는다
        below_first = _much_cheaper(today_min, first_min) and not _much_cheaper(
            past[-1][1], first_min
        )
        below_all = today_min < all_min and 100 * (all_min - today_min) >= all_min  # 1% 이상
        if below_first or below_all:
            changes.append(
                Change(
                    id=f"item:최저가:{item.id}:{today_min}",
                    kind="최저가",
                    text=f"{item.title}: 등록 상품 최저가 {_won(today_min)}",
                    url=cheapest.url,
                )
            )

    if item.id == "mat":
        candidates = [
            o
            for o in offers
            if o.key not in item.registered
            and o.total_won < today_min
            and judge_mat(o.name).verdict == "맞음"
        ]
        if candidates:
            best = min(candidates, key=lambda o: (o.total_won, o.key))
            changes.append(
                Change(
                    id=f"item:후보:{item.id}:{best.key}",
                    kind="새 후보",
                    text=f"{best.name}: {_won(best.total_won)}, 구성은 아직 확인하지 않았습니다",
                    url=best.url,
                )
            )
    return changes


def today_prices(item: Item, offers: Sequence[Offer]) -> dict[str, int]:
    """등록 상품만 key → 배송비 포함 가격."""
    prices: dict[str, int] = {}
    for offer in offers:
        if offer.key in item.registered:
            prices[offer.key] = min(offer.total_won, prices.get(offer.key, offer.total_won))
    return prices


def pick_list(item: Item, offers: Sequence[Offer]) -> list[tuple[str, Offer, bool]]:
    """등록 상품을 싼 순서로 최대 5개. (표시 이름, 상품, 최저가인지)."""
    best: dict[str, Offer] = {}
    for offer in offers:
        if offer.key not in item.registered:
            continue
        current = best.get(offer.key)
        if current is None or offer.total_won < current.total_won:
            best[offer.key] = offer
    ordered = sorted(best.values(), key=lambda o: (o.total_won, o.key))[:5]
    return [(item.registered[o.key], o, index == 0) for index, o in enumerate(ordered)]
