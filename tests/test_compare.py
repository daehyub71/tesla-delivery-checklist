"""어제와 비교 시험. 업체·상품 이름과 값은 지어낸 것이다. 날짜는 인자로 넣는다."""

from morning.compare import item_changes, pick_list, tint_changes, today_prices
from morning.types import Change, Fact, Item, Offer, Shop

TODAY = "2026-12-24"
RECOMMEND = Shop("s1", "가나 틴팅", (), "추천", price_won=100_000)
ALT = Shop("s2", "나다 틴팅", (), "대안", price_won=100_000)
OTHER = Shop("s3", "다라 틴팅", (), "그 외", price_won=100_000)


def _fact(
    url: str,
    shop: str = "s1",
    price: int | None = 100_000,
    published: str | None = "2026-12-01",
    ad: bool = False,
    complaint: bool = False,
    closed: bool = False,
    vat: str = "모름",
) -> Fact:
    return Fact(
        url=url,
        published=published,
        shop=shop,
        price_won=price,
        vat=vat,
        hours=None,
        ad=ad,
        complaint=complaint,
        closed=closed,
    )


def _kinds(changes: list[Change]) -> list[str]:
    return [c.kind for c in changes]


# --- 가격 차이 (tint_changes) ---


def test_tint_single_post_over_10_percent_reports_price() -> None:
    facts = [_fact("https://example.com/1", price=120_000)]
    changes = tint_changes(facts, [RECOMMEND], TODAY)
    assert _kinds(changes) == ["가격"]
    assert changes[0].id.startswith("tint:가격:s1:")
    assert "확인 필요" in changes[0].text


def test_tint_exactly_10_percent_is_not_counted() -> None:
    facts = [_fact("https://example.com/1", price=110_000)]
    assert tint_changes(facts, [RECOMMEND], TODAY) == []
    facts = [_fact("https://example.com/1", price=90_000)]
    assert tint_changes(facts, [RECOMMEND], TODAY) == []


def test_tint_just_over_10_percent_is_counted() -> None:
    assert _kinds(
        tint_changes([_fact("https://example.com/1", price=110_100)], [RECOMMEND], TODAY)
    ) == ["가격"]
    assert _kinds(
        tint_changes([_fact("https://example.com/1", price=89_900)], [RECOMMEND], TODAY)
    ) == ["가격"]


def test_tint_ad_post_is_ignored() -> None:
    facts = [_fact("https://example.com/1", price=150_000, ad=True)]
    assert tint_changes(facts, [RECOMMEND], TODAY) == []


def test_tint_missing_or_old_date_is_ignored() -> None:
    facts = [_fact("https://example.com/1", price=150_000, published=None)]
    assert tint_changes(facts, [RECOMMEND], TODAY) == []


def test_tint_90_day_boundary() -> None:
    # 2026-12-24 에서 90일 전은 2026-09-25
    inside = [_fact("https://example.com/1", price=150_000, published="2026-09-25")]
    outside = [_fact("https://example.com/2", price=150_000, published="2026-09-24")]
    assert _kinds(tint_changes(inside, [RECOMMEND], TODAY)) == ["가격"]
    assert tint_changes(outside, [RECOMMEND], TODAY) == []


def test_tint_shop_without_price_skips_price_check() -> None:
    no_price = Shop("s1", "가나 틴팅", (), "추천", price_won=None)
    facts = [_fact("https://example.com/1", price=150_000)]
    assert tint_changes(facts, [no_price], TODAY) == []


def test_tint_alternative_with_two_posts_gives_one_price_change() -> None:
    facts = [
        _fact("https://example.com/1", shop="s2", price=130_000, published="2026-12-10"),
        _fact("https://example.com/2", shop="s2", price=140_000, published="2026-12-20"),
    ]
    changes = tint_changes(facts, [ALT], TODAY)
    assert _kinds(changes) == ["가격"]
    assert changes[0].url == "https://example.com/2"


def test_tint_other_role_with_two_posts_gives_one_price_change() -> None:
    facts = [
        _fact("https://example.com/1", shop="s3", price=130_000),
        _fact("https://example.com/2", shop="s3", price=70_000),
    ]
    assert _kinds(tint_changes(facts, [OTHER], TODAY)) == ["가격"]


# --- 추천 바꾸기 ---


def test_recommend_two_close_same_direction_posts_is_change_not_price() -> None:
    facts = [
        _fact("https://example.com/1", price=120_000, published="2026-12-01"),
        _fact("https://example.com/2", price=122_000, published="2026-12-02"),
    ]
    changes = tint_changes(facts, [RECOMMEND, ALT], TODAY)
    assert _kinds(changes) == ["추천 바꾸기"]
    assert "대안은 나다 틴팅" in changes[0].text
    assert changes[0].id.startswith("tint:바꾸기:s1:")


def test_recommend_3_percent_boundary_is_close() -> None:
    # 120,000 과 123,600 은 정확히 3% 차이 → 이내
    facts = [
        _fact("https://example.com/1", price=120_000),
        _fact("https://example.com/2", price=123_600),
    ]
    assert _kinds(tint_changes(facts, [RECOMMEND], TODAY)) == ["추천 바꾸기"]


def test_recommend_over_3_percent_falls_back_to_price() -> None:
    facts = [
        _fact("https://example.com/1", price=120_000),
        _fact("https://example.com/2", price=123_700),
    ]
    assert _kinds(tint_changes(facts, [RECOMMEND], TODAY)) == ["가격"]


def test_recommend_mixed_direction_is_not_bargain() -> None:
    facts = [
        _fact("https://example.com/1", price=120_000),
        _fact("https://example.com/2", price=80_000),
    ]
    assert _kinds(tint_changes(facts, [RECOMMEND], TODAY)) == ["가격"]


def test_recommend_two_complaints_is_change() -> None:
    facts = [
        _fact("https://example.com/1", complaint=True),
        _fact("https://example.com/2", complaint=True, published="2026-12-05"),
    ]
    changes = tint_changes(facts, [RECOMMEND, ALT], TODAY)
    assert _kinds(changes) == ["추천 바꾸기"]
    assert "대안은 나다 틴팅" in changes[0].text
    assert changes[0].url == "https://example.com/2"


def test_recommend_one_complaint_is_nothing() -> None:
    facts = [_fact("https://example.com/1", complaint=True, price=100_000)]
    assert tint_changes(facts, [RECOMMEND, ALT], TODAY) == []


def test_recommend_closed_one_post_is_change() -> None:
    facts = [_fact("https://example.com/1", closed=True, price=100_000)]
    changes = tint_changes(facts, [RECOMMEND], TODAY)
    assert _kinds(changes) == ["추천 바꾸기"]
    assert "바꿀까요?" in changes[0].text and "대안은" not in changes[0].text


def test_recommend_change_does_not_depend_on_price_none() -> None:
    no_price = Shop("s1", "가나 틴팅", (), "추천", price_won=None)
    facts = [_fact("https://example.com/1", closed=True, price=None)]
    assert _kinds(tint_changes(facts, [no_price], TODAY)) == ["추천 바꾸기"]


def test_tint_ids_are_stable_for_same_evidence() -> None:
    facts = [
        _fact("https://example.com/1", closed=True),
        _fact("https://example.com/2", complaint=True),
        _fact("https://example.com/3", complaint=True, published="2026-12-03"),
    ]
    first = tint_changes(facts, [RECOMMEND, ALT], TODAY)
    second = tint_changes(list(facts), [RECOMMEND, ALT], TODAY)
    assert [c.id for c in first] == [c.id for c in second]
    assert len({c.id for c in first}) == len(first)


# --- 물건 가격 (item_changes, pick_list, today_prices) ---


def _offer(key: str, total: int, name: str = "가나 TPE 매트", url: str = "") -> Offer:
    return Offer(key=key, name=name, price_won=total, shipping_won=0, overseas=False, url=url)


_FULL = "가나 모델Y 주니퍼 TPE 바닥매트 트렁크 프렁크 풀세트"


def _item(item_id: str = "other", registered: dict[str, str] | None = None) -> Item:
    return Item(
        id=item_id,
        title="매트",
        queries=("검색",),
        registered={"k1": "등록 A", "k2": "등록 B"} if registered is None else registered,
    )


def test_item_no_history_on_first_day_is_silent() -> None:
    offers = [_offer("k1", 80_000)]
    assert item_changes(_item(), {}, offers, TODAY) == []


def test_item_first_day_rule_exact_10_percent_not_counted() -> None:
    # 처음 10만, 중간 8만, 오늘 9만: 처음 대비 정확히 10%라 최저가 아님, 중간 8만보다도 비싸다
    history = {"2026-12-01": {"k1": 100_000}, "2026-12-02": {"k1": 80_000}}
    assert item_changes(_item(), history, [_offer("k1", 90_000)], TODAY) == []


def test_item_first_day_rule_just_over_10_percent() -> None:
    history = {"2026-12-01": {"k1": 100_000}, "2026-12-02": {"k1": 90_000}}
    (change,) = item_changes(_item(), history, [_offer("k1", 89_999)], TODAY)
    assert change.kind == "최저가"
    assert change.id == "item:최저가:other:89999"


def test_item_staying_cheap_does_not_mail_every_day() -> None:
    history = {"2026-12-01": {"k1": 100_000}, "2026-12-02": {"k1": 80_000}}
    for price in (85_000, 86_000, 89_000):
        assert item_changes(_item(), history, [_offer("k1", price)], TODAY) == []


def test_item_history_low_1_percent_boundary() -> None:
    history = {"2026-12-01": {"k1": 100_000}}
    # 정확히 1% 싸다 → 최저가
    (change,) = item_changes(_item(), history, [_offer("k1", 99_000)], TODAY)
    assert change.kind == "최저가"
    # 1% 미만 → 없음
    assert item_changes(_item(), history, [_offer("k1", 99_001)], TODAY) == []


def test_item_cheapest_one_change_when_both_rules_apply() -> None:
    history = {"2026-12-01": {"k1": 100_000}}
    changes = item_changes(_item(), history, [_offer("k1", 80_000), _offer("k2", 79_000)], TODAY)
    assert [c.kind for c in changes] == ["최저가"]
    assert changes[0].id == "item:최저가:other:79000"


def test_item_ignores_today_key_in_history() -> None:
    # 오늘 날짜가 history 에 있어도 기준으로 쓰지 않는다
    history = {"2026-12-24": {"k1": 50_000}}
    assert item_changes(_item(), history, [_offer("k1", 80_000)], TODAY) == []


def test_item_registered_not_visible_today_gives_nothing() -> None:
    history = {"2026-12-01": {"k1": 100_000}}
    offers = [_offer("other-key", 10_000)]
    assert item_changes(_item("mat", {"k1": "등록 A"}), history, offers, TODAY) == []


def test_item_no_registered_gives_nothing() -> None:
    history = {"2026-12-01": {"k1": 100_000}}
    offers = [_offer("k1", 10_000)]
    assert item_changes(_item("mat", {}), history, offers, TODAY) == []


def test_mat_candidate_cheaper_full_set() -> None:
    item = _item("mat", {"k1": "등록 A"})
    offers = [
        _offer("k1", 90_000),
        _offer("k9", 70_000, name=_FULL, url="https://example.com/9"),
        _offer("k8", 60_000, name="[중고] " + _FULL, url="https://example.com/8"),
        _offer("k7", 95_000, name=_FULL),
    ]
    changes = item_changes(item, {}, offers, TODAY)
    assert [c.kind for c in changes] == ["새 후보"]
    assert changes[0].id == "item:후보:mat:k9"
    assert changes[0].url == "https://example.com/9"
    assert "구성은 아직 확인하지 않았습니다" in changes[0].text


def test_mat_candidate_must_be_cheaper_than_today_registered() -> None:
    item = _item("mat", {"k1": "등록 A"})
    offers = [_offer("k1", 90_000), _offer("k9", 90_000, name=_FULL)]
    assert item_changes(item, {}, offers, TODAY) == []


def test_non_mat_item_has_no_candidate() -> None:
    item = _item("other", {"k1": "등록 A"})
    offers = [_offer("k1", 90_000), _offer("k9", 10_000, name=_FULL)]
    assert item_changes(item, {}, offers, TODAY) == []


def test_today_prices_only_registered_cheapest_total() -> None:
    item = _item("mat", {"k1": "등록 A"})
    offers = [_offer("k1", 90_000), _offer("k1", 85_000), _offer("k2", 1_000)]
    assert today_prices(item, offers) == {"k1": 85_000}


def test_pick_list_sorted_capped_and_flags_cheapest() -> None:
    registered = {f"k{i}": f"등록 {i}" for i in range(1, 8)}
    item = _item("mat", registered)
    offers = [_offer(f"k{i}", 100_000 - i * 1_000) for i in range(1, 8)]
    offers.append(_offer("not-registered", 1))
    picked = pick_list(item, offers)
    assert len(picked) == 5
    assert [name for name, _, _ in picked] == ["등록 7", "등록 6", "등록 5", "등록 4", "등록 3"]
    assert [flag for _, _, flag in picked] == [True, False, False, False, False]


def test_pick_list_uses_registered_display_name() -> None:
    item = _item("mat", {"k1": "표시 이름"})
    (entry,) = pick_list(item, [_offer("k1", 50_000, name="쇼핑몰 이름")])
    assert entry[0] == "표시 이름"
    assert entry[2] is True


def test_tint_vat_is_added_before_comparing() -> None:
    facts = [_fact(f"https://example.com/{n}", price=88_000, vat="별도") for n in (1, 2)]
    assert tint_changes(facts, [RECOMMEND, ALT], TODAY) == []
    # 기준가도 부가세 별도면 그대로 비교한다
    plain = Shop("s1", "가나 틴팅", (), "추천", price_won=100_000, vat="별도")
    assert _kinds(tint_changes(facts, [plain, ALT], TODAY)) == ["가격"]


def test_recommend_getting_cheaper_does_not_ask_to_change() -> None:
    facts = [_fact(f"https://example.com/{n}", price=85_000) for n in (1, 2)]
    assert _kinds(tint_changes(facts, [RECOMMEND, ALT], TODAY)) == ["가격"]


def test_recommend_id_stays_when_old_evidence_leaves_the_window() -> None:
    facts = [
        _fact("https://example.com/1", complaint=True, published="2026-09-25"),
        _fact("https://example.com/2", complaint=True, published="2026-12-01"),
        _fact("https://example.com/3", complaint=True, published="2026-12-02"),
    ]
    now = tint_changes(facts, [RECOMMEND], TODAY)
    later = tint_changes(facts, [RECOMMEND], "2026-12-26")
    assert [c.id for c in now] == [c.id for c in later]
