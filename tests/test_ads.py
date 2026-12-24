"""광고 글 가리기 시험. 글은 모두 지어낸 것이다."""

import pytest

from morning.ads import is_ad
from morning.types import Post


def _post(text: str, title: str = "가나 틴팅 후기") -> Post:
    return Post(url="https://example.com/1", title=title, text=text, published="2026-12-01")


@pytest.mark.parametrize(
    "text",
    [
        "이 글은 업체로부터 협찬을 받아 작성되었습니다.",
        "해당 시공은 제공받아 작성한 후기입니다.",
        "원고료를 받고 작성한 글입니다.",
        "소정의 수수료를 받을 수 있습니다.",
        "체험단으로 참여해서 시공받았어요.",
        "쿠팡 파트너스 활동의 일환으로 링크를 답니다.",
        "추천인 코드: ABC1234 를 입력하면 할인돼요.",
        "레퍼럴 코드 GANA77 입력 시 혜택이 있어요.",
        "저희 매장에서 시공합니다. 예약 문의 010-0000-0000",
        "시공 문의는 아래 번호로 010-0000-0000 주세요.",
        "안녕하세요 가나 틴팅 전문점입니다. 시공 후기 올려요.",
        "협찬 없는 후기입니다. 다만 제휴 수수료를 받습니다.",
        "제품을 무상으로 제공받았습니다. 솔직하게 적었어요.",
    ],
)
def test_is_ad_detects_disclosure(text: str) -> None:
    assert is_ad(_post(text)) is True


@pytest.mark.parametrize(
    "text",
    [
        "협찬 없는 내돈내산 후기입니다.",
        "협찬 아님. 광고 아님.",
        "업체로부터 제공받지 않고 직접 결제했어요.",
        "시공 때 서비스로 제공받았어요. 사은품 수준이에요.",
        "틴팅은 가나 틴팅에서 했고 비용은 직접 냈어요.",
        "저희 집 근처 가게가 아니라 예약은 직접 했어요.",
        "추천인 코드가 없어요. 그냥 전화로 예약했어요.",
        "기포 없이 깔끔하게 끝났어요.",
    ],
)
def test_is_ad_ignores_negated_or_plain_text(text: str) -> None:
    assert is_ad(_post(text)) is False


def test_is_ad_ignores_self_paid_title() -> None:
    post = _post("직접 결제하고 시공받았어요.", title="내돈내산 가나 틴팅 후기")
    assert is_ad(post) is False


def test_is_ad_phone_alone_is_not_enough() -> None:
    assert is_ad(_post("택시 기사님 번호는 010-0000-0000 이었어요.")) is False


def test_is_ad_referral_code_with_words_between() -> None:
    assert is_ad(_post("후기입니다.\n“리퍼럴코드 추천인 공유” AB202700000001"))


def test_is_ad_talking_about_referral_is_not_ad() -> None:
    assert not is_ad(_post("추천인 이벤트가 있다길래 물어봤어요. 2열도 시공했어요."))
