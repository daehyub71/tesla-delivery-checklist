"""제도 소식 시험. 기사와 매체는 모두 지어낸 것이다. 네트워크는 가짜로 바꾼다."""

from dataclasses import replace
from typing import Any

import pytest

from morning import news
from morning.news import Headline, NewsError, fetch_news, news_url, parse_news, topic_changes
from morning.types import Topic

TODAY = "2026-12-24"
TOPIC = Topic(
    id="t1",
    title="지어낸 제도",
    query="지어낸 제도",
    must=(("지어낸",), ("공고", "접수")),
    skip=("폐지",),
)


def _item(
    title: str,
    source: str = "지어낸일보",
    link: str = "https://news.example.com/a",
    pub: str = "Wed, 23 Dec 2026 20:00:00 GMT",
) -> str:
    return (
        f"<item><title>{title} - {source}</title><link>{link}</link>"
        f'<pubDate>{pub}</pubDate><source url="https://news.example.com">{source}</source>'
        "</item>"
    )


def _rss(*items: str) -> bytes:
    body = "".join(items)
    head = '<?xml version="1.0" encoding="UTF-8"?>'
    text = f'{head}<rss version="2.0"><channel>{body}</channel></rss>'
    return text.encode("utf-8")


def _head(title: str, outlet: str = "지어낸일보", day: str | None = "2026-12-20") -> Headline:
    return Headline(
        title=title, outlet=outlet, published=day, url=f"https://news.example.com/{title}"
    )


# ---- 읽기 ----


def test_parse_news_strips_suffix_and_converts_to_kst_date() -> None:
    (found,) = parse_news(_rss(_item("지어낸 제도 공고")))
    assert found.title == "지어낸 제도 공고"
    assert found.outlet == "지어낸일보"
    assert found.published == "2026-12-24"  # 20:00 GMT = 다음 날 05:00 KST
    assert found.url == "https://news.example.com/a"


def test_parse_news_drops_non_https_links() -> None:
    raw = _rss(_item("지어낸 공고", link="http://news.example.com/a"), _item("지어낸 공고 2"))
    (found,) = parse_news(raw)
    assert found.title == "지어낸 공고 2"


def test_parse_news_unknown_date_is_none() -> None:
    (found,) = parse_news(_rss(_item("지어낸 공고", pub="이상한 날짜")))
    assert found.published is None


def test_parse_news_rejects_doctype_and_entity() -> None:
    bomb = b'<!DOCTYPE rss [<!ENTITY x "y">]><rss><channel></channel></rss>'
    entity = b'<!ENTITY x "y"><rss><channel></channel></rss>'
    with pytest.raises(NewsError):
        parse_news(bomb)
    with pytest.raises(NewsError):
        parse_news(entity)


def test_parse_news_rejects_non_rss_root() -> None:
    with pytest.raises(NewsError):
        parse_news(b"<html><body>x</body></html>")


def test_parse_news_empty_feed_is_not_an_error() -> None:
    assert parse_news(_rss()) == []


def test_parse_news_broken_xml_is_news_error() -> None:
    with pytest.raises(NewsError):
        parse_news(b"<rss><channel>")


def test_news_url_encodes_query_and_keeps_fixed_parameters() -> None:
    url = news_url("지어낸 제도")
    assert url.startswith("https://news.google.com/rss/search?q=")
    assert "%20" in url or "%EC" in url
    assert url.endswith("&hl=ko&gl=KR&ceid=KR:ko")


class _Resp:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def __enter__(self) -> "_Resp":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self._data if size < 0 else self._data[:size]


def test_fetch_rss_refuses_response_over_2mb(monkeypatch: pytest.MonkeyPatch) -> None:
    big = b"x" * (2 * 1024 * 1024 + 1)
    monkeypatch.setattr(news.urllib.request, "urlopen", lambda *a, **k: _Resp(big))
    with pytest.raises(NewsError):
        news.fetch_rss("지어낸 제도")


def test_fetch_rss_wraps_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def down(*args: Any, **kwargs: Any) -> None:
        raise TimeoutError("지어낸 시간 초과")

    monkeypatch.setattr(news.urllib.request, "urlopen", down)
    with pytest.raises(NewsError):
        news.fetch_rss("지어낸 제도")


# ---- 달라진 점 ----


def test_topic_two_outlets_in_week_makes_change() -> None:
    heads = [_head("지어낸 공고 A", "가 매체"), _head("지어낸 공고 B", "나 매체", "2026-12-23")]
    (change,) = topic_changes(TOPIC, heads, TODAY)
    assert change.kind == "제도"
    assert change.id == "news:t1:공고:2026-12-24"
    assert change.text == "지어낸 제도: 지어낸 공고 B. 공식 공고를 확인하세요"
    assert change.url == "https://news.example.com/지어낸 공고 B"


def test_topic_one_outlet_is_not_enough() -> None:
    heads = [_head("지어낸 공고 A", "가 매체"), _head("지어낸 공고 B", "가 매체")]
    assert topic_changes(TOPIC, heads, TODAY) == []


def test_topic_seven_days_counts_eight_days_does_not() -> None:
    ok = [_head("지어낸 공고 A", "가", "2026-12-17"), _head("지어낸 공고 B", "나", "2026-12-17")]
    old = [_head("지어낸 공고 A", "가", "2026-12-16"), _head("지어낸 공고 B", "나", "2026-12-16")]
    assert len(topic_changes(TOPIC, ok, TODAY)) == 1
    assert topic_changes(TOPIC, old, TODAY) == []


def test_topic_weekly_looks_back_far_enough_for_a_late_run() -> None:
    weekly = replace(TOPIC, every_days=7)
    old = [_head("지어낸 공고 A", "가", "2026-12-11"), _head("지어낸 공고 B", "나", "2026-12-11")]
    assert len(topic_changes(weekly, old, TODAY)) == 1


def test_topic_future_article_is_excluded() -> None:
    heads = [_head("지어낸 공고 A", "가", "2026-12-25"), _head("지어낸 공고 B", "나", "2026-12-25")]
    assert topic_changes(TOPIC, heads, TODAY) == []


def test_topic_skip_word_excludes_article() -> None:
    heads = [_head("지어낸 공고 폐지", "가"), _head("지어낸 공고 폐지 2", "나")]
    assert topic_changes(TOPIC, heads, TODAY) == []


def test_topic_each_must_group_needs_a_word() -> None:
    heads = [_head("지어낸 안내 A", "가"), _head("지어낸 안내 B", "나")]
    assert topic_changes(TOPIC, heads, TODAY) == []  # 「공고·접수」 묶음이 없다


def _pair(word: str, day: str) -> list[Headline]:
    return [_head(f"지어낸 {word} A", "가", day), _head(f"지어낸 {word} B", "나", day)]


def test_topic_new_month_does_not_repeat_old_news() -> None:
    sent = ["news:t1:공고:2026-12-30"]
    heads = _pair("공고", "2026-12-29")
    assert topic_changes(TOPIC, heads, "2027-01-01", sent) == []


def test_topic_other_word_alerts_soon_after() -> None:
    sent = ["news:t1:공고:2027-01-01"]
    (change,) = topic_changes(TOPIC, _pair("접수", "2027-01-03"), "2027-01-04", sent)
    assert change.id == "news:t1:접수:2027-01-04"


def test_topic_other_word_in_old_articles_is_not_news() -> None:
    sent = ["news:t1:공고:2027-01-03"]
    assert topic_changes(TOPIC, _pair("접수", "2027-01-02"), "2027-01-04", sent) == []


def test_topic_same_word_waits_seven_days_and_counts_only_newer() -> None:
    sent = ["news:t1:공고:2027-01-01"]
    fresh = _pair("공고", "2027-01-05")
    assert topic_changes(TOPIC, fresh, "2027-01-07", sent) == []
    assert len(topic_changes(TOPIC, fresh, "2027-01-08", sent)) == 1
    assert topic_changes(TOPIC, _pair("공고", "2027-01-01"), "2027-01-08", sent) == []


def test_topic_ignores_other_topic_and_undated_ids() -> None:
    sent = ["news:t10:공고:2026-12-24", "news:t1:2026-12"]
    assert len(topic_changes(TOPIC, _pair("공고", "2026-12-23"), TODAY, sent)) == 1


def test_topic_sister_outlets_count_once() -> None:
    heads = [_head("지어낸 공고 A", "가나뉴스"), _head("지어낸 공고 B", "가나뉴스 TV")]
    assert topic_changes(TOPIC, heads, TODAY) == []


def test_topic_different_words_do_not_add_up() -> None:
    heads = [_head("지어낸 공고 A", "가"), _head("지어낸 접수 B", "나")]
    assert topic_changes(TOPIC, heads, TODAY) == []


def test_topic_no_date_article_is_ignored() -> None:
    heads = [_head("지어낸 공고 A", "가", None), _head("지어낸 공고 B", "나", None)]
    assert topic_changes(TOPIC, heads, TODAY) == []


# ---- 주제 묶음 ----


def test_fetch_news_collects_changes_per_topic(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _rss(
        _item("지어낸 공고 A", "가", pub="Wed, 23 Dec 2026 01:00:00 GMT"),
        _item("지어낸 공고 B", "나", pub="Wed, 23 Dec 2026 01:00:00 GMT"),
    )
    monkeypatch.setattr(news, "fetch_rss", lambda query: raw)
    (change,), errors, read = fetch_news([TOPIC], TODAY)
    assert errors == [] and read == ["t1"]
    assert change.kind == "제도"


def test_fetch_news_empty_feed_is_fine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(news, "fetch_rss", lambda query: _rss())
    assert fetch_news([TOPIC], TODAY) == ([], [], ["t1"])


def test_fetch_news_failing_topic_keeps_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _rss(
        _item("지어낸 공고 A", "가", pub="Wed, 23 Dec 2026 01:00:00 GMT"),
        _item("지어낸 공고 B", "나", pub="Wed, 23 Dec 2026 01:00:00 GMT"),
    )

    def read(query: str) -> bytes:
        if query == "실패":
            raise NewsError("지어낸 실패")
        return raw

    monkeypatch.setattr(news, "fetch_rss", read)
    bad = Topic(id="t0", title="지어낸 둘째", query="실패", must=(("지어낸",),))
    changes, errors, read = fetch_news([bad, TOPIC], TODAY)
    assert read == ["t1"]
    assert [c.id for c in changes] == ["news:t1:공고:2026-12-24"]
    assert [str(e) for e in errors] == ["t0: 지어낸 실패"]
