"""아침 작업 전체 흐름 시험. 브라우저와 메일은 가짜로 바꾼다. 값은 모두 지어냈다."""

import json
from pathlib import Path
from typing import Any

import pytest

from morning import mark, run
from morning.collect import CollectError
from morning.prices import PriceError
from morning.store import load_state
from morning.types import Offer, Post

FULL = "모델Y 주니퍼 바닥매트 트렁크 프렁크 풀세트"
CONFIG = {
    "review_queries": ["틴팅 후기"],
    "shops": [
        {"id": "a", "name": "가나 틴팅", "aliases": [], "role": "추천", "price_won": 800000},
        {"id": "b", "name": "다라 틴팅", "aliases": [], "role": "대안", "price_won": 700000},
    ],
    "items": [
        {"id": "mat", "title": "매트", "queries": ["매트"], "registered": {"k1": "매트 하나"}}
    ],
}


def _offer(price: int) -> Offer:
    return Offer("k1", FULL, price, 0, False, "https://example.com/m")


def _post(n: int, man: int) -> Post:
    text = f"가나 틴팅 후기입니다.\n틴팅 가격은 {man}만원이었습니다."
    return Post(f"https://example.com/{n}", "가나 틴팅 후기", text, "2027-01-01")


class World:
    """가짜 바깥세상."""

    def __init__(self) -> None:
        self.posts: list[Post] | None = []
        self.offers: list[Offer] | None = [_offer(100_000)]
        self.mails: list[tuple[str, str]] = []
        self.mail_ok = True
        self.calls: list[str] = []

    def collect(self, *args: Any, **kwargs: Any) -> list[Post]:
        self.calls.append("후기")
        if self.posts is None:
            raise CollectError("x")
        return self.posts

    def fetch(self, *args: Any, **kwargs: Any) -> list[Offer]:
        self.calls.append("가격")
        if self.offers is None:
            raise PriceError("x")
        return self.offers

    def send(self, subject: str, body: str, env: Any) -> bool:
        if self.mail_ok:
            self.mails.append((subject, body))
        return self.mail_ok


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    w = World()
    monkeypatch.setenv("TDC_HOME", str(tmp_path))
    (tmp_path / "config.json").write_text(json.dumps(CONFIG), encoding="utf-8")
    monkeypatch.setattr(run, "collect", w.collect)
    monkeypatch.setattr(run, "fetch_offers", w.fetch)
    monkeypatch.setattr(run, "send", w.send)
    return w


def _day(day: int, *extra: str) -> int:
    return run.main(["--date", f"2027-01-{day:02d}", *extra])


def test_run_quiet_day_sends_nothing(world: World) -> None:
    assert _day(2) == 0 and _day(3) == 0
    assert world.mails == []


def test_run_price_drop_mails_once(world: World) -> None:
    _day(2)
    world.offers = [_offer(80_000)]
    _day(3)
    _day(3)
    _day(4)
    assert len(world.mails) == 1
    assert "매트 하나" in world.mails[0][1]


def test_run_two_reviews_suggest_change(world: World) -> None:
    world.posts = [_post(1, 95), _post(2, 96)]
    _day(2)
    assert len(world.mails) == 1
    assert "바꿀까요" in world.mails[0][1] and "다라 틴팅" in world.mails[0][1]


def test_run_one_failure_is_silent_two_days_mail_once(world: World) -> None:
    world.posts = None
    assert _day(2) == 1
    assert world.mails == []
    _day(2)
    assert world.mails == []
    _day(3)
    _day(4)
    assert len(world.mails) == 1
    world.posts = []
    _day(5)
    world.posts = None
    _day(6)
    _day(7)
    assert len(world.mails) == 2


def test_run_other_source_continues_when_one_fails(world: World) -> None:
    _day(2)
    world.posts, world.offers = None, [_offer(80_000)]
    _day(3)
    assert len(world.mails) == 1


def test_run_mail_failure_retries_next_time(world: World) -> None:
    _day(2)
    world.offers, world.mail_ok = [_offer(80_000)], False
    assert _day(3) == 1
    world.mail_ok = True
    _day(3)
    assert len(world.mails) == 1


def test_run_done_stops_collecting(world: World, tmp_path: Path) -> None:
    (tmp_path / "state.json").write_text(
        json.dumps({"done": {"틴팅": "2027-01-01", "mat": "2027-01-01"}}), encoding="utf-8"
    )
    assert _day(2) == 0
    assert world.calls == []


def test_run_dry_run_changes_nothing(world: World, tmp_path: Path) -> None:
    world.posts = [_post(1, 95), _post(2, 96)]
    _day(2, "--dry-run")
    assert world.mails == [] and not (tmp_path / "state.json").exists()


def test_run_does_not_store_review_text(world: World, tmp_path: Path) -> None:
    world.posts = [_post(1, 80)]
    _day(2)
    raw = (tmp_path / "state.json").read_text(encoding="utf-8")
    assert "후기입니다" not in raw
    assert load_state(tmp_path / "state.json").seen_urls == ["https://example.com/1"]


def test_run_skips_when_already_running(world: World, tmp_path: Path) -> None:
    with run.only_one(tmp_path) as mine:
        assert mine
        assert _day(2) == 0
    assert world.calls == []


def test_run_registered_items_gone_counts_as_failure(world: World) -> None:
    world.offers = [Offer("other", FULL, 50_000, 0, False, "https://example.com/o")]
    assert _day(2) == 1
    _day(3)
    assert len(world.mails) == 1 and "가격" in world.mails[0][1]


def test_run_unexpected_error_in_source_counts_as_failure(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any, **kwargs: Any) -> list[Post]:
        raise KeyError("x")

    monkeypatch.setattr(run, "collect", broken)
    assert _day(2) == 1
    _day(3)
    assert len(world.mails) == 1


def test_run_broken_state_mails_once_and_keeps_file(world: World, tmp_path: Path) -> None:
    (tmp_path / "state.json").write_text("{깨짐", encoding="utf-8")
    assert _day(2) == 1
    assert _day(3) == 1
    assert len(world.mails) == 1
    assert (tmp_path / "state.json").read_text(encoding="utf-8") == "{깨짐"
    (tmp_path / "state.json").unlink()
    assert _day(4) == 0
    assert not (tmp_path / "stopped").exists()


def _two_items(tmp_path: Path) -> None:
    second = {"id": "cable", "title": "선", "queries": ["선"], "registered": {"k2": "선 하나"}}
    config = {**CONFIG, "items": [*CONFIG["items"], second]}  # type: ignore[misc]
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")


def test_run_one_missing_item_does_not_hide_the_other(world: World, tmp_path: Path) -> None:
    _two_items(tmp_path)
    world.offers = [Offer("k2", "선", 50_000, 0, False, "https://example.com/c")]
    assert _day(2) == 1
    world.offers = [Offer("k2", "선", 30_000, 0, False, "https://example.com/c")]
    _day(3)
    assert len(world.mails) == 1 and "3만 원" in world.mails[0][1]


def test_run_new_low_is_retried_after_mail_failure(world: World) -> None:
    _day(2)
    world.offers, world.mail_ok = [_offer(95_000)], False
    _day(3)
    world.mail_ok = True
    _day(4)
    assert len(world.mails) == 1


def test_run_keeps_done_marked_while_running(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def slow(*args: Any, **kwargs: Any) -> list[Offer]:
        mark.main(["틴팅", "완료"])
        return [_offer(100_000)]

    monkeypatch.setattr(run, "fetch_offers", slow)
    _day(2)
    assert "틴팅" in load_state(tmp_path / "state.json").done


def test_run_unreadable_post_is_dropped_after_three_tries(world: World, tmp_path: Path) -> None:
    world.posts = [Post("https://example.com/x", "", "", None)]
    for day in (2, 3):
        _day(day)
        assert load_state(tmp_path / "state.json").seen_urls == []
    _day(4)
    state = load_state(tmp_path / "state.json")
    assert state.seen_urls == ["https://example.com/x"] and state.unread == {}


def test_run_done_source_does_not_report_old_failure(world: World) -> None:
    world.posts, world.mail_ok = None, False
    _day(2)
    _day(3)
    mark.main(["틴팅", "완료"])
    world.mail_ok = True
    _day(4)
    assert world.mails == []
