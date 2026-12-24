"""아침 작업 전체 흐름 시험. 브라우저와 메일은 가짜로 바꾼다. 값은 모두 지어냈다."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from morning import mark, run
from morning.collect import CollectError
from morning.news import NewsError
from morning.prices import PriceError
from morning.site import SiteError
from morning.store import load_state, save_state
from morning.types import Change, Offer, Post, State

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
        self.naver: list[Offer] | None = None
        self.records: dict[str, str | None] | None = {}  # None 이면 읽기 실패
        self.record_calls = 0
        self.puts: list[dict[str, Any]] = []
        self.put_error: SiteError | None = None
        self.news_calls = 0
        self.news_changes: list[Change] = []
        self.news_error: Exception | None = None

    def fetch_naver(self, *args: Any, **kwargs: Any) -> list[Offer]:
        self.calls.append("네이버")
        if self.naver is None:
            raise PriceError("x")
        return self.naver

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

    def read_records(self, *args: Any, **kwargs: Any) -> dict[str, str | None]:
        self.record_calls += 1
        if self.records is None:
            raise SiteError("x")
        return dict(self.records)

    def put_morning(self, site: Any, payload: dict[str, Any]) -> None:
        if self.put_error is not None:
            raise self.put_error
        self.puts.append(payload)

    def fetch_news(
        self, topics: Any, today: str, sent: Any
    ) -> tuple[list[Change], list[Exception], list[str]]:
        self.news_calls += 1
        errors = [self.news_error] if self.news_error is not None else []
        read = [] if errors else [topic.id for topic in topics]
        return list(self.news_changes), errors, read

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
    monkeypatch.setattr(run, "read_records", w.read_records)
    monkeypatch.setattr(run, "put_morning", w.put_morning)
    monkeypatch.setattr(run, "fetch_news", w.fetch_news)
    monkeypatch.setenv("TDC_DATA_DIR", str(tmp_path / "data"))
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


# ---- 네이버 가격 · latest.json ----

NAVER_ITEM = {
    "id": "mat",
    "title": "매트",
    "queries": ["매트"],
    "registered": {"naver:1111": "매트 하나"},
    "naver": {"1111": "지어낸 검색어"},
}


def _naver_offer(price: int) -> Offer:
    return Offer("naver:1111", FULL, price, 0, False, "https://search.naver.com/x?nv_mid=1111")


@pytest.fixture
def naver_world(world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    config = {**CONFIG, "items": [NAVER_ITEM]}
    (tmp_path / "config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    world.naver = [_naver_offer(80_000)]
    monkeypatch.setattr(run, "fetch_naver", world.fetch_naver)
    world.offers = []  # 다나와에는 등록 상품이 없다
    return world


def _latest(tmp_path: Path) -> dict[str, Any]:
    return json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))


def test_run_naver_value_is_compared_and_mailed(naver_world: World, tmp_path: Path) -> None:
    _day(2)
    naver_world.naver = [_naver_offer(70_000)]
    _day(3)
    assert len(naver_world.mails) == 1 and "매트 하나" in naver_world.mails[0][1]
    assert _latest(tmp_path)["prices"] == {"mat": {"naver:1111": 70_000}}


def test_run_danawa_fails_naver_value_still_saved(
    naver_world: World, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    naver_world.offers = None
    assert _day(2) == 1
    state = load_state(tmp_path / "state.json")
    assert state.prices["mat"]["2027-01-02"] == {"naver:1111": 80_000}
    assert "가격 읽기 실패" not in capsys.readouterr().out
    assert _latest(tmp_path)["prices"] == {"mat": {"naver:1111": 80_000}}


def test_run_naver_fails_danawa_value_still_saved(naver_world: World, tmp_path: Path) -> None:
    naver_world.naver = None
    naver_world.offers = [Offer("naver:1111", FULL, 60_000, 0, False, "https://example.com/d")]
    assert _day(2) == 1
    state = load_state(tmp_path / "state.json")
    assert state.prices["mat"]["2027-01-02"] == {"naver:1111": 60_000}


def test_run_both_fail_is_error_without_extra_item_error(naver_world: World) -> None:
    naver_world.offers, naver_world.naver = None, None
    assert _day(2) == 1
    assert naver_world.mails == []


def test_run_writes_latest_json(naver_world: World, tmp_path: Path) -> None:
    _day(2)
    naver_world.naver = [_naver_offer(70_000)]
    _day(3)
    data = _latest(tmp_path)
    assert set(data) == {"ranAt", "active", "lastOk", "prices", "changes"}
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+09:00", data["ranAt"])
    assert data["lastOk"]["가격"] == "2027-01-03"
    assert data["prices"] == {"mat": {"naver:1111": 70_000}}
    (change,) = data["changes"]
    assert change["kind"] == "최저가" and change["day"] == "2027-01-03"
    assert set(change) == {"id", "kind", "text", "url", "day"}


def test_run_latest_written_even_when_mail_fails(naver_world: World, tmp_path: Path) -> None:
    _day(2)
    naver_world.naver, naver_world.mail_ok = [_naver_offer(70_000)], False
    assert _day(3) == 1
    data = _latest(tmp_path)
    assert len(data["changes"]) == 1
    assert data["prices"] == {"mat": {"naver:1111": 70_000}}


def test_run_dry_run_writes_no_latest(naver_world: World, tmp_path: Path) -> None:
    _day(2, "--dry-run")
    assert not (tmp_path / "latest.json").exists()


def test_run_latest_write_failure_does_not_block_mail(
    naver_world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise OSError("디스크")

    _day(2)
    naver_world.naver = [_naver_offer(70_000)]
    monkeypatch.setattr(run, "write_private_json", fail)
    assert _day(3) == 0
    assert len(naver_world.mails) == 1
    assert "매트 하나" in naver_world.mails[0][1]
    assert load_state(tmp_path / "state.json").sent


def test_run_broken_previous_latest_is_treated_as_empty(naver_world: World, tmp_path: Path) -> None:
    (tmp_path / "latest.json").write_text("{깨짐", encoding="utf-8")
    assert _day(2) == 0
    assert _latest(tmp_path)["changes"] == []


def test_run_latest_keeps_recent_changes_and_drops_done(naver_world: World, tmp_path: Path) -> None:
    day = "2027-01-18"
    old = {"id": "item:최저가:mat:old", "kind": "최저가", "text": "옛", "url": "", "day": day}
    done = {"id": "item:최저가:cable:x", "kind": "최저가", "text": "선", "url": "", "day": day}
    (tmp_path / "latest.json").write_text(
        json.dumps({"changes": [old, done]}, ensure_ascii=False), encoding="utf-8"
    )
    done_state = {"done": {"cable": "2027-01-10"}}
    (tmp_path / "state.json").write_text(json.dumps(done_state), encoding="utf-8")
    _day(20)
    ids = [c["id"] for c in _latest(tmp_path)["changes"]]
    assert ids == ["item:최저가:mat:old"]


def test_run_counts_one_missing_registered_offer_as_failure(
    naver_world: World, tmp_path: Path
) -> None:
    config = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    config["items"][0]["registered"]["naver:2222"] = "매트 둘"
    (tmp_path / "config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    assert _day(2) == 1
    assert _latest(tmp_path)["prices"] == {"mat": {"naver:1111": 80_000}}
    assert "가격" not in _latest(tmp_path)["lastOk"]


# ---- 사이트 기록 · 기한 메일 · 올리기 (사이트는 가짜로 바꾼다) ----

SITE = {
    "url": "https://site.example.test",
    "clientId": "fake-id.access",
    "clientSecret": "fake-secret",
}
DUE_ITEM = {
    "id": "mat2",
    "title": "매트 주문하기",
    "stage": "계약 직후",
    "importance": "필수",
    "due": {"base": "contract", "days": 9},
}


def _connect(tmp_path: Path) -> None:
    (tmp_path / "site.json").write_text(json.dumps(SITE), encoding="utf-8")


def _data(tmp_path: Path, items: list[dict[str, Any]]) -> None:
    folder = tmp_path / "data"
    folder.mkdir(exist_ok=True)
    (folder / "checklist.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    profile = {
        "contract": "2027-01-01",
        "trim": "RWD",
        "tradeIn": "no",
        "charging": ["home"],
        "subsidy": "no",
    }
    (folder / "profile.json").write_text(json.dumps(profile), encoding="utf-8")


def _state(tmp_path: Path) -> State:
    return load_state(tmp_path / "state.json")


def test_run_without_site_never_reads_records(world: World) -> None:
    assert _day(2) == 0
    assert world.record_calls == 0 and world.puts == []


def test_run_booked_tint_skips_reviews(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    world.records = {"tint": "1"}
    assert _day(2) == 0
    assert "후기" not in world.calls and "틴팅" in _state(tmp_path).done


def test_run_unbooked_tint_collects_reviews_again(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    world.records = {"tint": "1"}
    _day(2)
    world.records = {"tint": None}
    _day(3)
    assert "후기" in world.calls and "틴팅" not in _state(tmp_path).done


def test_run_hand_mark_survives_when_record_absent(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    _day(2)
    mark.main(["틴팅", "완료"])
    world.records = {}
    _day(3)
    assert "틴팅" in _state(tmp_path).done


def test_run_clear_all_reopens_everything(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    world.records = {"tint": "1", "bought:mat": "x"}
    _day(2)
    world.records = {"cleared": "1"}
    _day(3)
    assert _state(tmp_path).done == {}
    assert "후기" in world.calls and "가격" in world.calls


def test_run_clear_all_keeps_hand_mark(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    world.records = {"cleared": "1"}
    _day(2)
    mark.main(["틴팅", "완료"])
    _day(3)
    _day(4)
    assert "틴팅" in _state(tmp_path).done


def test_run_bought_item_is_not_priced(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    world.records = {"bought:mat": ""}
    _day(2)
    assert "가격" not in world.calls and "mat" in _state(tmp_path).done


def test_run_tint_pick_changes_mail_recommendation(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    _day(2)
    world.offers = [_offer(80_000)]
    world.records = {"tintPick": "b"}
    _day(3)
    subject, body = world.mails[0]
    assert "지금 추천 한 곳\n다라 틴팅" in body
    assert "tintPick" not in (tmp_path / "config.json").read_text(encoding="utf-8")


def test_run_record_failure_two_days_mails_once_with_particle(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    world.records = None
    assert _day(2) == 1 and world.mails == []
    assert _day(3) == 1
    assert len(world.mails) == 1 and "기록을 이틀째 읽지 못했습니다" in world.mails[0][1]


def test_run_failed_day_sends_no_due_mail(world: World, tmp_path: Path) -> None:
    _data(tmp_path, [DUE_ITEM])
    _connect(tmp_path)
    world.records = None
    assert _day(7) == 1
    assert world.mails == []


def test_run_due_mail_three_days_before_then_same_day_once(world: World, tmp_path: Path) -> None:
    _data(tmp_path, [DUE_ITEM])
    _connect(tmp_path)
    assert _day(7) == 0
    assert len(world.mails) == 1
    assert world.mails[0][0] == "매트 주문하기: 3일 남음"
    _day(7)
    _day(8)
    assert len(world.mails) == 1
    _day(10)
    assert len(world.mails) == 2 and world.mails[1][0] == "매트 주문하기: 오늘까지"
    _day(10)
    assert len(world.mails) == 2


def test_run_due_after_machine_off_mails_once(world: World, tmp_path: Path) -> None:
    _data(tmp_path, [DUE_ITEM])
    _connect(tmp_path)
    _day(2)
    assert world.mails == []
    _day(9)
    assert len(world.mails) == 1 and world.mails[0][0] == "매트 주문하기: 1일 남음"


def test_run_due_mail_failure_retries_next_time(world: World, tmp_path: Path) -> None:
    _data(tmp_path, [DUE_ITEM])
    _connect(tmp_path)
    world.mail_ok = False
    assert _day(7) == 1
    world.mail_ok = True
    assert _day(7) == 0
    assert len(world.mails) == 1


def test_run_due_skipped_after_delivery_for_earlier_stage(world: World, tmp_path: Path) -> None:
    _data(tmp_path, [DUE_ITEM])
    _connect(tmp_path)
    world.records = {"date:delivered": "2027-01-07"}
    assert _day(7) == 0
    assert world.mails == []


def test_run_changed_due_date_alerts_again(world: World, tmp_path: Path) -> None:
    _data(tmp_path, [DUE_ITEM])
    _connect(tmp_path)
    _day(7)
    world.records = {"date:contract": "2027-01-02"}
    _day(8)
    assert len(world.mails) == 2 and world.mails[1][0] == "매트 주문하기: 3일 남음"


def test_run_puts_latest_to_site_without_record_in_last_ok(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    _day(2)
    world.offers = [_offer(80_000)]
    _day(3)
    (payload,) = world.puts[-1:]
    assert payload["active"] == ["후기", "가격"]
    assert "기록" not in payload["lastOk"]
    assert _state(tmp_path).last_ok["기록"] == "2027-01-03"


def test_run_dry_run_does_not_put(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    _day(2, "--dry-run")
    assert world.puts == []


def test_run_put_conflict_409_is_not_a_failure(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    world.put_error = SiteError("409", status=409)
    assert _day(2) == 0
    assert "기록" not in _state(tmp_path).failed_days


def test_run_put_failure_is_record_failure_and_saved(world: World, tmp_path: Path) -> None:
    _connect(tmp_path)
    world.put_error = SiteError("500", status=500)
    assert _day(2) == 1
    assert _state(tmp_path).failed_days["기록"] == ["2027-01-02"]


def test_run_broken_site_file_is_record_failure(world: World, tmp_path: Path) -> None:
    (tmp_path / "site.json").write_text("{깨짐", encoding="utf-8")
    assert _day(2) == 1
    assert _day(3) == 1
    assert len(world.mails) == 1 and "기록을 이틀째" in world.mails[0][1]
    assert world.record_calls == 0


# ---- 새 업체 · 제도 소식 ----

CARD_TEXT = "테슬라 모델Y 시공 후기\n지어낸 새 틴팅\n\u200b\n서울특별시 다라구 나라로 1\n"
TOPIC_RAW = {
    "id": "t1",
    "title": "지어낸 제도",
    "query": "지어낸 제도",
    "must": [["지어낸"], ["공고", "접수"]],
    "skip": ["폐지"],
}


def _card_post(n: int) -> Post:
    url = f"https://blog.naver.com/p{n}/12345678{n:02d}"
    return Post(url, "테슬라 시공 후기", CARD_TEXT, "2027-01-01")


def _write_config(tmp_path: Path, **extra: Any) -> None:
    config = {**CONFIG, **extra}
    (tmp_path / "config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")


def test_run_new_shop_seen_by_three_authors_mails_once(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, tint_areas=["서울"])
    world.posts = [_card_post(1), _card_post(2), _card_post(3)]
    _day(2)
    assert len(world.mails) == 1
    assert "지어낸 새 틴팅: 광고가 아닌 차주 3명이" in world.mails[0][1]
    assert len(_state(tmp_path).sightings) == 3
    world.posts = []
    _day(3)
    assert len(world.mails) == 1


def test_run_without_tint_areas_finds_no_new_shop(world: World, tmp_path: Path) -> None:
    world.posts = [_card_post(1), _card_post(2), _card_post(3)]
    _day(2)
    assert world.mails == [] and _state(tmp_path).sightings == []


def test_run_news_change_mails_without_recommendation(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW])
    world.news_changes = [
        Change("news:t1:공고:2027-01-02", "제도", "지어낸 제도: 지어낸 공고", "")
    ]
    assert _day(2) == 0
    body = world.mails[0][1]
    assert "지어낸 제도" in body and "지금 추천" not in body and "물건 목록" not in body
    assert _state(tmp_path).last_ok["제도"] == "2027-01-02"
    _day(3)
    assert len(world.mails) == 1


def test_run_news_not_fetched_without_topics(world: World) -> None:
    assert _day(2) == 0
    assert world.news_calls == 0


def test_run_news_not_fetched_after_delivery(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW])
    _connect(tmp_path)
    world.records = {"date:delivered": "2027-01-01"}
    _day(2)
    assert world.news_calls == 0


def test_run_news_stays_off_when_site_fails_after_delivery(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW])
    _connect(tmp_path)
    world.records = {"date:delivered": "2027-01-01"}
    _day(2)
    (tmp_path / "site.json").write_text("{깨짐", encoding="utf-8")
    _day(3)
    assert world.news_calls == 0


def test_run_weekly_topic_is_read_once_a_week(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW | {"every_days": 7}])
    for day in range(2, 9):
        _day(day)
    assert world.news_calls == 1
    _day(9)
    assert world.news_calls == 2


def test_run_weekly_topic_is_read_again_when_mail_failed(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW | {"every_days": 7}])
    world.news_changes = [Change("news:t1:공고:2027-01-02", "제도", "지어낸 제도: 지어낸 공고", "")]
    world.mail_ok = False
    _day(2)
    _day(3)
    assert world.news_calls == 2


def test_run_news_stops_by_hand_mark_without_site(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW])
    state = _state(tmp_path)
    state.done["인도"] = "2027-01-01"
    save_state(tmp_path / "state.json", state)
    _day(2)
    assert world.news_calls == 0


def test_run_news_partial_failure_still_mails_found(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW])
    world.news_changes = [Change("news:t1:공고:2027-01-02", "제도", "지어낸 제도: 지어낸 공고", "")]
    world.news_error = NewsError("t0: 지어낸 오류")
    assert _day(2) == 1
    assert len(world.mails) == 1 and "지어낸 제도" in world.mails[0][1]
    assert _state(tmp_path).failed_days["제도"] == ["2027-01-02"]


def test_run_news_failure_logs_detail_and_mails_after_two_days(
    world: World, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW])
    world.news_error = NewsError("지어낸 오류")
    assert _day(2) == 1
    assert "제도 읽기 실패 NewsError: 지어낸 오류" in capsys.readouterr().err
    assert world.mails == []
    assert _day(3) == 1
    assert len(world.mails) == 1 and "제도 소식을 이틀째 읽지 못했습니다" in world.mails[0][1]


def test_run_news_failure_does_not_stop_prices(world: World, tmp_path: Path) -> None:
    _write_config(tmp_path, topics=[TOPIC_RAW])
    _day(2)
    world.offers, world.news_error = [_offer(80_000)], NewsError("지어낸 오류")
    assert _day(3) == 1
    assert len(world.mails) == 1 and "매트 하나" in world.mails[0][1]
