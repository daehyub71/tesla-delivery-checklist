"""새 업체 찾기 시험. 상호와 업체 이름은 모두 지어낸 것이다."""

from morning.discover import find_sightings, keep_sightings, new_shop_changes
from morning.types import Change, Post, Shop, Sighting

AREAS = ("서울", "경기")
ZWSP = "\u200b"
BLOG = "https://blog." + "naver.com/abcd/1"
ADDRESS = "서울특별시 다라구 나라로 1"


def _post(
    text: str,
    url: str = BLOG,
    title: str = "테슬라 시공 후기",
    published: str | None = "2026-12-20",
) -> Post:
    return Post(url=url, title=title, text=text, published=published)


def _card(name: str, address: str = ADDRESS) -> str:
    return f"{name}\n{address}\n"


REGISTERED = Shop(id="a", name="가나 틴팅", aliases=("가나",), role="추천", price_won=800_000)


def test_find_sightings_reads_card_with_author_and_date() -> None:
    post = _post("시공 후기입니다.\n" + _card("가나 틴팅 본점"))
    (found,) = find_sightings(post, AREAS, [])
    assert found == Sighting(
        url=BLOG,
        author="abcd",
        name="가나 틴팅 본점",
        published="2026-12-20",
        ad=False,
        complaint=False,
    )


def test_find_sightings_ignores_blank_and_zero_width_lines() -> None:
    post = _post(f"가나 틴팅\n\n{ZWSP}\n{ADDRESS}\n")
    (found,) = find_sightings(post, AREAS, [])
    assert found.name == "가나 틴팅"


def test_find_sightings_needs_address_prefix_and_area_word() -> None:
    assert find_sightings(_post(_card("가나 틴팅", "부산광역시 다라구 1")), AREAS, []) == []
    assert find_sightings(_post(_card("가나 틴팅", "경기도 다라시 1")), ("서울",), []) == []


def test_find_sightings_needs_address_number() -> None:
    assert find_sightings(_post(_card("가나 틴팅", "서울특별시 다라구")), AREAS, []) == []


def test_find_sightings_needs_keyword_in_name_or_address() -> None:
    assert find_sightings(_post(_card("가나 카페")), AREAS, []) == []
    (found,) = find_sightings(_post(_card("가나 카페", "서울특별시 다라구 틴팅 1")), AREAS, [])
    assert found.name == "가나 카페"


def test_find_sightings_needs_tesla_in_title_or_text() -> None:
    post = _post(_card("가나 틴팅"), title="시공 후기")
    assert find_sightings(post, AREAS, []) == []
    text_post = _post("테슬라 후기\n" + _card("가나 틴팅"), title="시공 후기")
    assert len(find_sightings(text_post, AREAS, [])) == 1


def test_find_sightings_skips_registered_shops_by_containment() -> None:
    assert find_sightings(_post(_card("가나 틴팅")), AREAS, [REGISTERED]) == []
    assert find_sightings(_post(_card("가나틴팅 본점")), AREAS, [REGISTERED]) == []


def test_find_sightings_rejects_bad_names() -> None:
    names = [
        "가" * 41 + " 틴팅",
        "가나 틴팅 상세 보기…",
        "가나 틴팅...",
        "이 장소의 다른 글 틴팅",
        "이 블로그의 체크인 틴팅",
        "© NAVER Corp. 틴팅",
    ]
    for name in names:
        assert find_sightings(_post(_card(name)), AREAS, []) == [], name


def test_find_sightings_same_shop_once_per_post() -> None:
    post = _post(_card("가나 틴팅") + _card("가나 틴팅"))
    assert len(find_sightings(post, AREAS, [])) == 1


def test_find_sightings_three_shops_all_marked_ad() -> None:
    post = _post(_card("가나 틴팅") + _card("다라 틴팅") + _card("마바 틴팅"))
    found = find_sightings(post, AREAS, [])
    assert len(found) == 3 and all(s.ad for s in found)


def test_find_sightings_two_shops_not_ad_by_count() -> None:
    post = _post(_card("가나 틴팅") + _card("다라 틴팅"))
    found = find_sightings(post, AREAS, [])
    assert len(found) == 2 and not any(s.ad for s in found)


def test_find_sightings_marks_disclosed_ad() -> None:
    post = _post("이 글은 업체로부터 협찬을 받았습니다.\n" + _card("가나 틴팅"))
    (found,) = find_sightings(post, AREAS, [])
    assert found.ad is True


def test_find_sightings_complaint_from_post() -> None:
    post = _post("틴팅 시공 후 기포가 생겼습니다.\n" + _card("가나 틴팅"))
    (found,) = find_sightings(post, AREAS, [])
    assert found.complaint is True


def test_find_sightings_author_host_when_not_blog() -> None:
    post = _post(_card("가나 틴팅"), url="https://example.com/review/1")
    (found,) = find_sightings(post, AREAS, [])
    assert found.author == "example.com"


def _sighting(author: str, name: str = "가나 틴팅", **kw: object) -> Sighting:
    base: dict[str, object] = {
        "url": "https://blog." + f"naver.com/{author}/1",
        "author": author,
        "name": name,
        "published": "2026-12-20",
        "ad": False,
        "complaint": False,
    }
    base.update(kw)
    return Sighting(**base)  # type: ignore[arg-type]


def test_new_shop_three_authors_makes_change() -> None:
    rows = [_sighting("p1"), _sighting("p2"), _sighting("p3", published="2026-12-22")]
    (change,) = new_shop_changes(rows, "2026-12-24")
    assert change.kind == "새 업체"
    assert change.id.startswith("tint:새업체:") and len(change.id) == len("tint:새업체:") + 8
    assert change.text == (
        "가나 틴팅: 광고가 아닌 차주 3명이 후기를 남겼습니다. 지금 추천과 견줘 보세요"
    )
    assert change.url == "https://blog." + "naver.com/p3/1"


def test_new_shop_two_authors_is_not_enough() -> None:
    rows = [_sighting("p1"), _sighting("p2"), _sighting("p2", published="2026-12-21")]
    assert new_shop_changes(rows, "2026-12-24") == []


def test_new_shop_same_author_counts_once() -> None:
    rows = [_sighting("p1"), _sighting("p1"), _sighting("p1")]
    assert new_shop_changes(rows, "2026-12-24") == []


def test_new_shop_one_complaint_is_noted() -> None:
    rows = [_sighting("p1"), _sighting("p2"), _sighting("p3", complaint=True)]
    (change,) = new_shop_changes(rows, "2026-12-24")
    assert "차주 3명" in change.text and "불만 글도 1편" in change.text


def test_new_shop_two_unhappy_authors_block() -> None:
    rows = [_sighting("p1"), _sighting("p2", complaint=True), _sighting("p3", complaint=True)]
    assert new_shop_changes(rows, "2026-12-24") == []


def test_find_sightings_complaint_about_earlier_shop_is_not_counted() -> None:
    text = "다른 곳은 틴팅에 기포가 생겼습니다.\n그래서 가나 틴팅에 맡겼습니다.\n"
    (found,) = find_sightings(_post(text + _card("가나 틴팅")), AREAS, [])
    assert found.complaint is False


def test_find_sightings_reads_link_card_when_name_has_area() -> None:
    for link in ("map.naver.com", "https://map.naver.com"):
        (found,) = find_sightings(_post(f"가나 틴팅 서울점\n{ZWSP}\n{link}\n"), AREAS, [])
        assert found.name == "가나 틴팅 서울점"
    assert find_sightings(_post("가나 틴팅\nmap.naver.com\n"), AREAS, []) == []


def test_new_shop_ads_do_not_count() -> None:
    rows = [_sighting("p1"), _sighting("p2"), _sighting("p3", ad=True)]
    assert new_shop_changes(rows, "2026-12-24") == []


def test_new_shop_window_is_180_days() -> None:
    edge = [_sighting(f"p{i}", published="2026-06-27") for i in (1, 2, 3)]  # 180일 전: 센다
    old = [_sighting(f"q{i}", name="다라 틴팅", published="2026-06-26") for i in (1, 2, 3)]
    changes = new_shop_changes(edge + old, "2026-12-24")
    assert [c.text.split(":")[0] for c in changes] == ["가나 틴팅"]


def test_new_shop_without_date_is_skipped() -> None:
    rows = [_sighting(f"p{i}", published=None) for i in (1, 2, 3)]
    assert new_shop_changes(rows, "2026-12-24") == []


def test_new_shop_registered_name_variants_are_one_group() -> None:
    rows = [_sighting("p1", name="가나 틴팅"), _sighting("p2", name="가나틴팅"), _sighting("p3")]
    (change,) = new_shop_changes(rows, "2026-12-24")
    assert change.text.startswith("가나 틴팅:") and change.id.startswith("tint:새업체:")


def test_new_shop_id_stays_when_more_posts_arrive() -> None:
    three = [_sighting("p1"), _sighting("p2"), _sighting("p3")]
    four = [*three, _sighting("p4", published="2026-12-23")]
    (first,) = new_shop_changes(three, "2026-12-24")
    (second,) = new_shop_changes(four, "2026-12-24")
    assert isinstance(first, Change) and first.id == second.id


def test_keep_sightings_drops_registered_and_old() -> None:
    """나중에 등록한 업체와 오래된 기록은 버린다."""

    def seen(name: str, day: str | None) -> Sighting:
        return Sighting("https://example.com/1", "a", name, day, False, False)

    rows = [
        seen("가나 틴팅 다라점", "2027-01-01"),
        seen("마바 틴팅", "2027-01-01"),
        seen("마바 틴팅", "2026-01-01"),
        seen("마바 틴팅", None),
    ]
    shops = [Shop("a", "가나 틴팅", (), "그 외")]
    assert keep_sightings(rows, shops, "2027-01-02") == [rows[1]]
