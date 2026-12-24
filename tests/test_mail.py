"""메일 시험. 실제로 메일을 보내지 않고 SMTP 를 가짜로 바꾼다. 값은 지어낸 것이다."""

import smtplib
import stat
from pathlib import Path

import pytest

from morning import mail
from morning.due import DueTask
from morning.mail import compose, load_env, send
from morning.types import Change, Offer, Shop

SHOP = Shop(id="gana", name="가나 틴팅", aliases=(), role="추천", price_won=870000)
OFFER = Offer(
    key="shop-1:100",
    name="테스트 상품",
    price_won=120000,
    shipping_won=5600,
    overseas=False,
    url="https://example.com/offer/1",
)
CHANGE = Change(
    id="c1", kind="가격", text="가나 틴팅 가격이 바뀌었습니다", url="https://example.com/1"
)


def test_compose_nothing_returns_none() -> None:
    assert compose("2026-12-24", [], SHOP, [], []) is None


def test_compose_one_change_subject_uses_change_text() -> None:
    result = compose("2026-12-24", [CHANGE], None, [], [])
    assert result is not None
    subject, body = result
    assert "가나 틴팅 가격이 바뀌었습니다" in subject
    assert "1. 가나 틴팅 가격이 바뀌었습니다" in body
    assert "https://example.com/1" in body


def test_compose_many_changes_subject_counts() -> None:
    changes = [
        Change(id=f"c{i}", kind="가격", text=f"변화 {i}", url="https://example.com/x")
        for i in range(3)
    ]
    result = compose("2026-12-24", changes, None, [], [])
    assert result is not None
    assert result[0] == "달라진 점 3가지"


def test_compose_subject_has_no_newlines() -> None:
    change = Change(id="c1", kind="새 후보", text="첫 줄\n둘째 줄\r\n셋째", url="")
    result = compose("2026-12-24", [change], None, [], [])
    assert result is not None
    assert "\n" not in result[0] and "\r" not in result[0]
    assert "둘째 줄" in result[0]


def test_compose_body_order_and_contents() -> None:
    result = compose(
        "2026-12-24",
        [CHANGE],
        SHOP,
        [("물건 A", [("표시 이름", OFFER, True)])],
        [("후기", "2026-12-20")],
    )
    assert result is not None
    body = result[1]
    order = [
        body.index("달라진 점"),
        body.index("가나 틴팅"),
        body.index("물건 A"),
        body.index("수집 실패"),
    ]
    assert order == sorted(order)
    assert "87만 원" in body
    assert "125,600원" in body
    assert "최저가" in body
    assert "https://example.com/offer/1" in body
    assert "후기를 이틀째 읽지 못했습니다. 마지막 성공: 2026-12-20" in body


def test_compose_pick_none_omits_recommendation() -> None:
    result = compose("2026-12-24", [CHANGE], None, [], [])
    assert result is not None
    assert "추천" not in result[1]


def test_compose_failures_only_omits_recommendation_and_lists() -> None:
    result = compose(
        "2026-12-24",
        [],
        SHOP,
        [("물건 A", [("표시 이름", OFFER, False)])],
        [("가격", None)],
    )
    assert result is not None
    subject, body = result
    assert subject == "아침 확인이 멈췄습니다"
    assert "가나 틴팅" not in body
    assert "물건 A" not in body
    assert "가격을 이틀째 읽지 못했습니다" in body
    assert "기록 없음" in body


def test_compose_non_lowest_offer_has_no_lowest_mark() -> None:
    result = compose("2026-12-24", [CHANGE], None, [("물건 A", [("표시", OFFER, False)])], [])
    assert result is not None
    assert "최저가" not in result[1]


class FakeSMTP:
    """SMTP_SSL 대역. 보낸 메시지를 모아 둔다."""

    sent: list[object] = []
    fail: bool = False

    def __init__(self, host: str, port: int, timeout: int) -> None:
        self.host = host
        self.port = port

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def login(self, user: str, password: str) -> None:
        if FakeSMTP.fail:
            raise smtplib.SMTPAuthenticationError(535, b"bad")

    def send_message(self, message: object) -> None:
        FakeSMTP.sent.append(message)


@pytest.fixture
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSMTP]:
    FakeSMTP.sent = []
    FakeSMTP.fail = False
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


ENV = {
    "TDC_SMTP_USER": "sender@example.com",
    "TDC_SMTP_PASS": "secret-pass",
    "TDC_MAIL_TO": "receiver@example.com",
}


def test_send_success(fake_smtp: type[FakeSMTP]) -> None:
    assert send("제목", "본문", ENV) is True
    assert len(fake_smtp.sent) == 1


@pytest.mark.parametrize("missing", list(ENV))
def test_send_missing_key_returns_false_without_connecting(
    fake_smtp: type[FakeSMTP], missing: str
) -> None:
    env = {k: v for k, v in ENV.items() if k != missing}
    assert send("제목", "본문", env) is False
    assert fake_smtp.sent == []


def test_send_failure_returns_false_and_hides_secret(
    fake_smtp: type[FakeSMTP], capsys: pytest.CaptureFixture[str]
) -> None:
    fake_smtp.fail = True
    assert send("제목", "본문", ENV) is False
    captured = capsys.readouterr()
    assert "secret-pass" not in captured.out + captured.err


def test_send_header_injection_returns_false(fake_smtp: type[FakeSMTP]) -> None:
    assert send("제목\r\nBcc: x@example.com", "본문", ENV) is False


def test_load_env_missing_returns_empty(tmp_path: Path) -> None:
    assert load_env(tmp_path / "mail.env") == {}


def test_load_env_parses_and_skips_comments(tmp_path: Path) -> None:
    path = tmp_path / "mail.env"
    path.write_text(
        "# 설명\n\nTDC_SMTP_USER=sender@example.com\nTDC_SMTP_PASS='p w'\n"
        'TDC_MAIL_TO="receiver@example.com"\nno-equals-line\n',
        encoding="utf-8",
    )
    path.chmod(0o600)
    env = load_env(path)
    assert env == {
        "TDC_SMTP_USER": "sender@example.com",
        "TDC_SMTP_PASS": "p w",
        "TDC_MAIL_TO": "receiver@example.com",
    }


def test_load_env_tightens_loose_permissions(tmp_path: Path) -> None:
    path = tmp_path / "mail.env"
    path.write_text("TDC_MAIL_TO=receiver@example.com\n", encoding="utf-8")
    path.chmod(0o644)
    load_env(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_mail_marks_overseas_shipping() -> None:
    offer = Offer("k", "[해외] 매트", 50_000, 0, True, "https://example.com/1")
    mail = compose(
        "2026-12-24", [Change("i", "최저가", "싸짐")], None, [("매트", [("하나", offer, True)])], []
    )
    assert mail is not None and "해외 배송" in mail[1]


def _task(task_id: str, title: str, days_left: int, due: str = "2027-01-10") -> DueTask:
    return DueTask(id=task_id, title=title, due=due, days_left=days_left, stamp=f"due:{task_id}")


def test_compose_due_only_single_subject_and_section() -> None:
    result = compose("2027-01-07", [], None, [], [], due=[_task("m", "매트 주문하기", 3)])
    assert result is not None
    subject, body = result
    assert subject == "매트 주문하기: 3일 남음"
    assert "기한이 다가온 할 일" in body
    assert "1. 매트 주문하기: 3일 남음 (2027-01-10)" in body


def test_compose_due_only_many_subject_counts() -> None:
    due = [_task("a", "가", 3), _task("b", "나", 0)]
    result = compose("2027-01-07", [], None, [], [], due=due)
    assert result is not None
    assert result[0] == "기한이 다가온 할 일 2개"
    assert "2. 나: 오늘까지 (2027-01-10)" in result[1]


def test_compose_past_due_says_days_passed() -> None:
    result = compose("2027-01-12", [], None, [], [], due=[_task("a", "가", -2)])
    assert result is not None and "2일 지남" in result[1]


def test_compose_changes_keep_change_subject_with_due() -> None:
    result = compose("2027-01-07", [CHANGE], SHOP, [], [], due=[_task("a", "가", 3)])
    assert result is not None
    assert result[0] == CHANGE.text
    assert "기한이 다가온 할 일" in result[1]


def test_compose_failure_only_keeps_failure_subject_and_particle() -> None:
    result = compose("2027-01-07", [], None, [], [("기록", "2027-01-05")])
    assert result is not None
    assert result[0] == "아침 확인이 멈췄습니다"
    assert "기록을 이틀째" in result[1]


def test_compose_no_due_no_change_still_none() -> None:
    assert compose("2027-01-07", [], None, [], [], due=[]) is None


def test_compose_news_only_omits_recommendation_and_lists() -> None:
    news = Change(id="news:t1:2027-01", kind="제도", text="지어낸 제도: 공고. 확인", url="")
    pick = Shop(id="a", name="가나 틴팅", aliases=(), role="추천", price_won=800_000)
    offer = Offer("k1", "지어낸 매트", 90_000, 0, False, "https://example.com/m")
    result = compose("2027-01-03", [news], pick, [("매트", [("매트 하나", offer, True)])], [])
    assert result is not None
    subject, body = result
    assert subject == "지어낸 제도: 공고. 확인"
    assert "지금 추천" not in body and "물건 목록" not in body
    assert "지어낸 제도: 공고. 확인" in body


def test_compose_news_with_price_change_keeps_recommendation() -> None:
    news = Change(id="news:t1:2027-01", kind="제도", text="지어낸 제도: 공고", url="")
    price = Change(id="item:최저가:mat:1", kind="최저가", text="매트: 최저가", url="")
    pick = Shop(id="a", name="가나 틴팅", aliases=(), role="추천", price_won=None)
    result = compose("2027-01-03", [news, price], pick, [], [])
    assert result is not None and "지금 추천 한 곳" in result[1]


def test_compose_failure_particle_for_news() -> None:
    result = compose("2027-01-03", [], None, [], [("제도", "2027-01-01")])
    assert result is not None and "제도 소식을 이틀째 읽지 못했습니다" in result[1]
