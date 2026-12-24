"""후기 한 편에서 사실 뽑기 시험. 업체·글은 모두 지어낸 것이다."""

import pytest

from morning.facts import to_fact
from morning.types import Post, Shop

GANA = Shop(id="gana", name="가나 틴팅", aliases=("GANA film",), role="추천")
NADA = Shop(id="nada", name="나다 필름", aliases=(), role="대안", price_won=None)


def _post(text: str, title: str = "후기", published: str | None = "2026-12-01") -> Post:
    return Post(url="https://example.com/1", title=title, text=text, published=published)


def test_to_fact_picks_shop_named_in_title() -> None:
    post = _post("나다 필름이 훨씬 좋았어요. 나다 필름 나다 필름.", title="가나 틴팅 후기")
    fact = to_fact(post, [GANA, NADA])
    assert fact is not None
    assert fact.shop == "gana"


def test_to_fact_picks_most_mentioned_shop_without_title_match() -> None:
    post = _post(
        "가나틴팅에서 했어요. 가나 틴팅이 친절했고 gana film 도 괜찮았어요. 나다 필름도 봤어요."
    )
    fact = to_fact(post, [GANA, NADA])
    assert fact is not None
    assert fact.shop == "gana"


def test_to_fact_matches_ignoring_case_and_spaces() -> None:
    post = _post("GANA FILM 으로 시공했어요.", title="시공 후기")
    fact = to_fact(post, [GANA])
    assert fact is not None
    assert fact.shop == "gana"


def test_to_fact_none_when_no_shop_mentioned() -> None:
    assert to_fact(_post("다른 곳에서 시공했어요."), [GANA, NADA]) is None


def test_to_fact_none_on_tie_without_title_match() -> None:
    post = _post("가나 틴팅과 나다 필름을 한 번씩 봤어요.", title="비교")
    assert to_fact(post, [GANA, NADA]) is None


def test_to_fact_reads_single_price_and_vat() -> None:
    post = _post("가나 틴팅 가격은 77만 원이었고 부가세 별도예요.")
    fact = to_fact(post, [GANA])
    assert fact is not None
    assert fact.price_won == 770_000
    assert fact.vat == "별도"


def test_to_fact_price_none_when_several_prices() -> None:
    post = _post("가나 틴팅 가격 77만 원, 다른 필름은 83만 원이었어요.")
    fact = to_fact(post, [GANA])
    assert fact is not None
    assert fact.price_won is None
    assert fact.vat == "모름"


def test_to_fact_reads_hours_and_keeps_published() -> None:
    post = _post("가나 틴팅 작업은 2시간 걸렸어요.", published="2026-11-30")
    fact = to_fact(post, [GANA])
    assert fact is not None
    assert fact.hours == (2, 2)
    assert fact.published == "2026-11-30"
    assert fact.url == "https://example.com/1"


@pytest.mark.parametrize(
    "text",
    [
        "가나 틴팅 시공 후 기포가 생겨서 재시공을 받았어요.",
        "가나 틴팅 틴팅 들떠서 다시 붙였어요.",
        "가나 틴팅 환불 요청했어요.",
        "가나 틴팅 사장님이 불친절했어요.",
        "가나 틴팅 연락이 안 돼요.",
    ],
)
def test_to_fact_complaint_true(text: str) -> None:
    fact = to_fact(_post(text), [GANA])
    assert fact is not None
    assert fact.complaint is True


@pytest.mark.parametrize(
    "text",
    [
        "가나 틴팅 다녀왔어요. 차량 도장 하자 접수는 24시간 안에 해야 해요.",
        "가나 틴팅 후기. 테슬라 고객센터 연락이 안 돼서 짜증났어요.",
        "가나 틴팅 기포 없이 깔끔해요.",
        "가나 틴팅 재시공 없이 한 번에 끝났어요.",
        "가나 틴팅 불만 없었어요.",
        "가나 틴팅 완벽주의라 재시공하신다고 하더라고요.",
    ],
)
def test_to_fact_complaint_false_for_negation_or_praise(text: str) -> None:
    fact = to_fact(_post(text), [GANA])
    assert fact is not None
    assert fact.complaint is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("가나 틴팅 해당 업체는 폐업했어요.", True),
        ("가나 틴팅 주말에는 예약을 받지 않는다고 해요.", False),
        ("가나 틴팅 영업 종료 안내문이 붙어 있었어요.", True),
        ("가나 틴팅 그날은 예약이 찼다고 해서 다음 주에 했어요.", False),
    ],
)
def test_to_fact_closed(text: str, expected: bool) -> None:
    fact = to_fact(_post(text), [GANA])
    assert fact is not None
    assert fact.closed is expected


def test_to_fact_marks_ad_post() -> None:
    fact = to_fact(_post("가나 틴팅 협찬을 받아 작성했습니다."), [GANA])
    assert fact is not None
    assert fact.ad is True


def test_facts_shop_writing_about_itself_is_an_ad() -> None:
    shop = Shop(id="x", name="가나 틴팅 역전점", aliases=["가나틴팅"], role="추천", price_won=1)
    for text, ad in (
        ("오늘 저희 가나틴팅에서는 모델Y를 시공했습니다", True),
        ("저희 가나 틴팅 역전점을 찾아주셔서 감사합니다", True),
        ("저희는 가나틴팅에서 시공을 받았어요", False),
    ):
        fact = to_fact(Post(url="u", title="", text=text, published=None), [shop])
        assert fact is not None and fact.ad is ad, text


@pytest.mark.parametrize(
    "text",
    [
        "며칠은 기포가 생길 수 있다고 안내받았어요",
        "기포가 생기면 무상으로 재시공 해 준다고 해요",
        "예전 차는 다른 업체에서 시공했다가 기포가 생겨서 고생했어요",
    ],
)
def test_facts_notice_warranty_and_other_shops_are_not_complaints(text: str) -> None:
    fact = to_fact(_post(f"가나 틴팅에서 했어요.\n{text}"), [GANA])
    assert fact is not None and not fact.complaint


@pytest.mark.parametrize(
    ("text", "closed"),
    [
        ("원래 가려던 곳이 폐업해서 가나 틴팅으로 왔는데", False),
        ("가나 틴팅은 토요일은 예약 불가라 평일에 갔어요", False),
        ("가나 틴팅이 폐업했다는 소문은 사실이 아니고 정상 영업 중", False),
        ("어제 갔더니 가나 틴팅 폐업했네요", True),
        ("가나 틴팅은 이제 예약을 받지 않는대요", True),
    ],
)
def test_facts_closed_only_when_about_this_shop(text: str, closed: bool) -> None:
    fact = to_fact(_post(text), [GANA])
    assert fact is not None and fact.closed is closed


def test_complaint_about_earlier_shop_is_not_counted() -> None:
    """먼저 예약했던 다른 업체에 대한 불만은 뒤에 나온 업체의 불만이 아니다."""
    bad = "소개받은 샵이 당일에 연락이 두절이라 시공을 못 했다."
    post = _post(f"{bad}\n그래서 다시 찾았다.\n가나 틴팅으로 결정! 만족합니다.")
    fact = to_fact(post, [GANA])
    assert fact is not None and not fact.complaint


def test_complaint_after_shop_name_is_counted() -> None:
    post = _post("가나 틴팅에 맡겼다.\n기포가 생겨서 실망했다.")
    fact = to_fact(post, [GANA])
    assert fact is not None and fact.complaint
