"""후기에서 가격과 시간 뽑기 시험. 글은 모두 지어낸 것이다."""

import pytest

from morning.extract import find_hours, find_prices


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("틴팅 가격은 77만 원에 결제했어요.", [77]),
        ("썬팅 비용은 770,000원이었습니다.", [77]),
        ("썬팅은 총 1,100,000원 들었어요.", [110]),
        ("필름 가격(현금가)은 A 필름 97만원, B 필름 83만원입니다.", [97, 83]),
        ("시공 가격\nA 필름 (행사가) : 88만 원\n생활보호 PPF : 41만 원\n하이패스 : 5만 원", [88]),
        ("가격은\n\n가나 필름B / 78만원으로 작업했어요", [78]),
        ("전면 + 측후면: 2,000,000원 → 800,000원", [80]),
        ("틴팅 특가 2,000,000원 → 800,000원", [80]),
    ],
)
def test_find_prices_reads_tint_price(text: str, expected: list[int]) -> None:
    assert [p.won // 10000 for p in find_prices(text)] == expected


@pytest.mark.parametrize(
    "text",
    [
        "차량 가격은 4,990만원이고 옵션은 129만원이에요.",
        "보조금은 220만원 정도 받았어요.",
        "PPF 시공해서 42만 원을 추가했어요.",
        "썬팅 예약금 50만원, 잔금 85만원을 냈어요.",
        "카페를 보면 틴팅에 막 120만원 100만원 이러는데 저는 더 싸게 했어요.",
        "틴팅은 70만원대로 마쳤어요.",
        "틴팅에 하이패스를 추가하여 90만원에 했습니다.",
        "틴팅비 5만원 할인받고 50만원으로 했어요.",
        "썬루프 틴팅: 500,000원",
        "보험료가 95만원 나왔어요.",
    ],
)
def test_find_prices_skips_other_money(text: str) -> None:
    assert find_prices(text) == []


@pytest.mark.parametrize(
    ("text", "vat"), [("틴팅 가격 80만원(부가세 제외)", "별도"), ("틴팅 가격 80만원", "모름")]
)
def test_find_prices_vat(text: str, vat: str) -> None:
    assert find_prices(text)[0].vat == vat


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("작업 시간은 약 3시간 정도 소요되었어요.", (3, 3)),
        ("썬팅 소요시간은 4-5시간 정도 걸려요.", (4, 5)),
        ("틴팅은 3 ~ 4 시간 걸린대서 밥을 먹었다.", (3, 4)),
        ("시공은 4시간이라 안내받았고, 3시간만에 작업이 완료되었다.", (3, 3)),
        ("틴팅은 보통\n4시간 정도 걸린다고 하셨는데", (4, 4)),
        ("출고 24시간 내에 하자를 접수해야 합니다.", None),
        ("사장님이 2시간 동안 설명해 주셨어요.", None),
        ("긴급출동을 불러 1시간 걸렸다.", None),
        ("365일 24시간 시공 문의 가능합니다.", None),
    ],
)
def test_find_hours(text: str, expected: tuple[int, int] | None) -> None:
    assert find_hours(text) == expected


def test_find_prices_skips_partial_work() -> None:
    assert find_prices("측후면만 틴팅 60만원에 했어요") == []


@pytest.mark.parametrize("word", ["언더", " 이하", " 미만"])
def test_find_prices_skips_budget_limit(word: str) -> None:
    assert find_prices(f"업체를 고른 기준은 가격(70만원{word})이었다") == []
