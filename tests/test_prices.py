"""다나와 가격 읽기 시험. 상품 이름·판매처는 지어낸 값이다. 브라우저·네트워크를 부르지 않는다."""

import json
import subprocess
from pathlib import Path

import pytest

from morning import prices
from morning.prices import PriceError, build_script, fetch_offers, parse_offers

_HREF = "https://prod.example.com/item?cmpny_c=1001&link_prod_c=555"


def _row(name: str, text: str, href: str = _HREF) -> dict[str, str]:
    return {"name": name, "href": href, "text": text}


def _raw(*items: dict[str, str]) -> str:
    return json.dumps([{"q": "검색", "items": list(items)}], ensure_ascii=False)


def test_parse_offers_free_shipping_and_split_price() -> None:
    raw = _raw(_row("가나 TPE 매트", "가나 TPE 매트\n93,920\n원\n무료배송"))
    (offer,) = parse_offers(raw)
    assert offer.price_won == 93920
    assert offer.shipping_won == 0
    assert offer.total_won == 93920


def test_parse_offers_shipping_fee_is_not_price() -> None:
    raw = _raw(_row("가나 TPE 매트", "가나 TPE 매트 50,000원 배송비 7,000원"))
    (offer,) = parse_offers(raw)
    assert offer.price_won == 50000
    assert offer.shipping_won == 7000
    assert offer.total_won == 57000


def test_parse_offers_shipping_fee_split_across_lines() -> None:
    raw = _raw(_row("가나 TPE 매트", "가나 TPE 매트\n50,000원\n배송비\n7,000\n원"))
    (offer,) = parse_offers(raw)
    assert offer.price_won == 50000
    assert offer.shipping_won == 7000


def test_parse_offers_unclear_shipping_is_dropped() -> None:
    assert parse_offers(_raw(_row("가나 TPE 매트", "가나 TPE 매트 61,000원 유/무료배송"))) == []


@pytest.mark.parametrize(
    ("text", "total"),
    [
        ("61,000원 배송비 3000원 5만원 이상 무료배송", 64_000),
        ("61,000원 무료배송 (제주 추가 배송비 5,000원)", 61_000),
        ("정가 120,000원 61,000원 무료배송", 61_000),
        ("카드할인가 55,000원 61,000원 무료배송", 61_000),
    ],
)
def test_parse_offers_reads_what_everyone_pays(text: str, total: int) -> None:
    (offer,) = parse_offers(_raw(_row("가나 TPE 매트", text)))
    assert offer.total_won == total


def test_parse_offers_drops_row_without_shipping_words() -> None:
    raw = _raw(_row("가나 TPE 매트", "가나 TPE 매트 61,000원"))
    assert parse_offers(raw) == []


def test_parse_offers_drops_row_without_price() -> None:
    raw = _raw(_row("가나 TPE 매트", "가나 TPE 매트 품절 무료배송"))
    assert parse_offers(raw) == []


def test_parse_offers_drops_row_without_seller_or_product_id() -> None:
    no_seller = "https://prod.example.com/item?link_prod_c=555"
    no_product = "https://prod.example.com/item?cmpny_c=1001"
    raw = _raw(
        _row("가나 TPE 매트", "61,000원 무료배송", href=no_seller),
        _row("가나 TPE 매트", "61,000원 무료배송", href=no_product),
    )
    assert parse_offers(raw) == []


def test_parse_offers_key_has_seller_product_and_name_hash() -> None:
    raw = _raw(_row("  가나   TPE 매트 ", "61,000원 무료배송"))
    (offer,) = parse_offers(raw)
    # 이름은 공백을 정리한 뒤 sha1 앞 8자
    import hashlib

    digest = hashlib.sha1("가나 TPE 매트".encode()).hexdigest()[:8]
    assert offer.key == f"1001:555:{digest}"


def test_parse_offers_same_product_options_are_separate_keys() -> None:
    raw = _raw(
        _row("가나 TPE 매트 풀세트", "61,000원 무료배송"),
        _row("가나 TPE 매트 트렁크만", "21,000원 무료배송"),
    )
    offers = parse_offers(raw)
    assert len({o.key for o in offers}) == 2


def test_parse_offers_duplicate_key_keeps_cheapest() -> None:
    raw = _raw(
        _row("가나 TPE 매트", "65,000원 무료배송"),
        _row("가나 TPE 매트", "59,000원 배송비 3,000원"),
    )
    (offer,) = parse_offers(raw)
    assert offer.price_won == 59000
    assert offer.total_won == 62000


def test_parse_offers_overseas_prefix() -> None:
    raw = _raw(
        _row("[해외] 가나 TPE 매트", "52,000원 무료배송"),
        _row("나다 TPE 매트 [해외배송]", "52,000원 무료배송", href=_HREF.replace("555", "556")),
    )
    overseas = [o.overseas for o in parse_offers(raw)]
    assert overseas == [True, False]


def test_build_script_embeds_values_as_json_and_keeps_gap_and_finish() -> None:
    out = Path("/tmp/out.json")
    script = build_script(['모델Y "주니퍼" 매트', "둘째"], out, "space-a")
    assert json.dumps("space-a") in script
    assert json.dumps(str(out)) in script
    assert json.dumps('모델Y "주니퍼" 매트') in script
    assert "10500" in script
    assert "task.finish({ keep: [] })" in script
    assert "try {" in script and "finally {" in script
    # 상품 링크를 열지 않는다: goto 대상은 검색 주소뿐
    assert "page.goto(" in script
    assert "encodeURIComponent(q)" in script
    assert "&limit=40" in script


def test_fetch_offers_success_uses_script_output(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert args == ["ego-browser", "nodejs"]
        script = str(kwargs["input"])
        out = json.loads(script.split("const OUT = ", 1)[1].split(";", 1)[0])
        Path(out).write_text(_raw(_row("가나 TPE 매트", "61,000원 무료배송")), encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(prices.subprocess, "run", fake_run)
    offers = fetch_offers(["검색어"])
    assert [o.price_won for o in offers] == [61000]


@pytest.mark.parametrize(
    "fake",
    [
        "nonzero",
        "timeout",
        "no_rows",
        "no_file",
    ],
)
def test_fetch_offers_failures_raise_price_error(
    monkeypatch: pytest.MonkeyPatch, fake: str
) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if fake == "timeout":
            raise subprocess.TimeoutExpired(args, 1)
        script = str(kwargs["input"])
        out = Path(json.loads(script.split("const OUT = ", 1)[1].split(";", 1)[0]))
        if fake == "no_rows":
            out.write_text(_raw(), encoding="utf-8")
        elif fake == "no_file":
            pass
        code = 1 if fake == "nonzero" else 0
        return subprocess.CompletedProcess(args, code, stdout="", stderr="")

    monkeypatch.setattr(prices.subprocess, "run", fake_run)
    with pytest.raises(PriceError):
        fetch_offers(["검색어"], timeout=5)
