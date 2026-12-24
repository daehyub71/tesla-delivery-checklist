"""네이버 검색 가격 읽기 시험. 이름·가격은 지어낸 값, 브라우저·네트워크를 부르지 않는다."""

import json
import subprocess
from pathlib import Path

import pytest

from morning import prices
from morning.naver_prices import build_naver_script, fetch_naver, parse_naver_offers
from morning.prices import PriceError

_HREF = "https://search.naver.com/x?nv_mid=1111&other=1"


def _card(mid: str, text: str, href: str | None = None) -> dict[str, str]:
    return {"mid": mid, "href": href or f"https://search.naver.com/x?nv_mid={mid}", "text": text}


def _raw(*cards: dict[str, str]) -> str:
    return json.dumps([{"q": "검색", "items": list(cards)}], ensure_ascii=False)


def test_parse_two_prices_takes_second_and_free_shipping() -> None:
    text = (
        "지어낸 매트 풀세트 할인 전 판매가 88,000 원 10% 할인 77,000 원 배송비 무료 4.5 (31) 찜 9"
    )
    (offer,) = parse_naver_offers(_raw(_card("1111", text)))
    assert offer.price_won == 77_000
    assert offer.shipping_won == 0
    assert offer.total_won == 77_000
    assert offer.name == "지어낸 매트 풀세트"


def test_parse_three_prices_takes_middle_not_max_discount() -> None:
    text = (
        "지어낸 매트 할인 전 판매가 250,000 원 19% 할인 210,500 원 205,000 원 최대할인가 "
        "배송비 무료 리뷰 3"
    )
    (offer,) = parse_naver_offers(_raw(_card("1111", text)))
    assert offer.price_won == 210_500
    assert offer.total_won == 210_500


def test_parse_middle_value_with_three_prices_small_numbers() -> None:
    text = (
        "지어낸 매트 할인 전 판매가 50,000 원 16% 할인 42,000 원 "
        "41,000 원 최대할인가 배송비 3,900원"
    )
    (offer,) = parse_naver_offers(_raw(_card("1111", text)))
    assert offer.price_won == 42_000
    assert offer.shipping_won == 3_900
    assert offer.total_won == 45_900


@pytest.mark.parametrize(
    ("text", "price", "shipping"),
    [
        ("지어낸 매트 45,000 원 최대 1,350원 적립 배송비 무료", 45_000, 0),
        ("지어낸 매트 45,000 원 43,000 원 최대할인가 배송비 무료", 45_000, 0),
        ("지어낸 매트 45,000 원 배송비 무료 제주 추가 배송비 5,000원", 45_000, 0),
        ("지어낸 매트 45,000 원 월 3,750원 배송비 2,500원", 45_000, 2_500),
    ],
)
def test_parse_ignores_values_not_everyone_pays(text: str, price: int, shipping: int) -> None:
    (offer,) = parse_naver_offers(_raw(_card("1111", text)))
    assert (offer.price_won, offer.shipping_won) == (price, shipping)


def test_parse_single_price_free_shipping() -> None:
    text = "지어낸 매트 45,000 원 배송비 무료"
    (offer,) = parse_naver_offers(_raw(_card("1111", text)))
    assert offer.price_won == 45_000
    assert offer.name == "지어낸 매트"


def test_parse_shipping_fee_is_added() -> None:
    text = "지어낸 매트 할인 전 판매가 70,000 원 배송비 3,000원"
    (offer,) = parse_naver_offers(_raw(_card("1111", text)))
    assert offer.price_won == 70_000
    assert offer.total_won == 73_000


def test_parse_unknown_shipping_is_dropped() -> None:
    text = "지어낸 매트 45,000 원 리뷰 3"
    assert parse_naver_offers(_raw(_card("1111", text))) == []


def test_parse_key_and_url_from_card() -> None:
    text = "지어낸 매트 45,000 원 배송비 무료"
    (offer,) = parse_naver_offers(_raw(_card("1111", text, href=_HREF)))
    assert offer.key == "naver:1111"
    assert offer.url == _HREF


def test_parse_overseas_prefix() -> None:
    text = "해외 지어낸 매트 45,000 원 배송비 무료"
    (offer,) = parse_naver_offers(_raw(_card("1111", text)))
    assert offer.overseas is True


def test_parse_same_mid_keeps_cheapest() -> None:
    raw = _raw(
        _card("1111", "지어낸 매트 65,000 원 배송비 무료"),
        _card("1111", "지어낸 매트 59,000 원 배송비 3,000원"),
    )
    (offer,) = parse_naver_offers(raw)
    assert offer.total_won == 62_000


def test_build_script_opens_each_query_once_with_gap() -> None:
    searches = [{"q": "모델Y 매트", "mids": ["1111", "2222"]}]
    script = build_naver_script(searches, Path("/tmp/out.json"), "space-n")
    assert script.count("page.goto(") == 1
    assert "search.naver.com/search.naver?query=" in script
    assert "encodeURIComponent(q)" in script
    gap = int(script.split("const GAP_MS = ", 1)[1].split(";", 1)[0])
    assert gap >= 3000
    assert "task.finish({ keep: [] })" in script
    assert "try {" in script and "finally {" in script


def test_fetch_naver_empty_mapping_runs_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("브라우저를 부르면 안 된다")

    monkeypatch.setattr(prices.subprocess, "run", boom)
    assert fetch_naver({}) == []


def test_fetch_naver_success_uses_script_output(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert args == ["ego-browser", "nodejs"]
        script = str(kwargs["input"])
        out = json.loads(script.split("const OUT = ", 1)[1].split(";", 1)[0])
        text = "지어낸 매트 45,000 원 배송비 무료"
        Path(out).write_text(_raw(_card("1111", text)), encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(prices.subprocess, "run", fake_run)
    offers = fetch_naver({"1111": "모델Y 매트"}, timeout=5)
    assert [o.total_won for o in offers] == [45_000]


@pytest.mark.parametrize("fake", ["nonzero", "timeout", "no_rows"])
def test_fetch_naver_failures_raise_price_error(monkeypatch: pytest.MonkeyPatch, fake: str) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if fake == "timeout":
            raise subprocess.TimeoutExpired(args, 1)
        script = str(kwargs["input"])
        out = Path(json.loads(script.split("const OUT = ", 1)[1].split(";", 1)[0]))
        if fake == "no_rows":
            out.write_text(_raw(), encoding="utf-8")
        code = 1 if fake == "nonzero" else 0
        return subprocess.CompletedProcess(args, code, stdout="", stderr="")

    monkeypatch.setattr(prices.subprocess, "run", fake_run)
    with pytest.raises(PriceError):
        fetch_naver({"1111": "모델Y 매트"}, timeout=5)
