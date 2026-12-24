"""morning.watch 시험: 정상 · 다시 돌려 고쳐짐 · 고장 알림 · 멈춤 · 메일 고장."""

import json
from pathlib import Path

import pytest

from morning import watch as w
from morning.run import RUN_RECORD, main, only_one
from morning.store import load_state, save_state
from morning.types import State

TODAY = "2027-01-05"


class Fake:
    """메일 · 맥 알림 · 다시 돌리기를 대신 받는다."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, mail_ok: bool = True) -> None:
        self.mails: list[str] = []
        self.notes: list[str] = []
        self.runs = 0
        self.mail_ok = mail_ok
        monkeypatch.setattr(w, "send", self._send)

    def _send(self, subject: str, body: str, env: object) -> bool:
        if self.mail_ok:
            self.mails.append(body)
        return self.mail_ok

    def again(self) -> None:
        self.runs += 1


def _record(folder: Path, day: str = TODAY, done: bool = True, ok: bool = True) -> None:
    (folder / RUN_RECORD).write_text(json.dumps({"date": day, "done": done, "ok": ok}))


def _watch(folder: Path, fake: Fake) -> None:
    w.watch(folder, TODAY, fake.again, fake.notes.append, wait=0)


def test_watch_good_morning_is_silent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Fake(monkeypatch)
    _record(tmp_path)
    _watch(tmp_path, fake)
    assert (fake.runs, fake.mails, fake.notes) == (0, [], [])


def test_watch_second_try_success_is_silent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Fake(monkeypatch)
    _record(tmp_path, ok=False)
    w.watch(tmp_path, TODAY, lambda: _record(tmp_path), fake.notes.append, wait=0)
    assert fake.mails == []


def test_watch_never_started_mails_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Fake(monkeypatch)
    _record(tmp_path, day="2027-01-04")  # 어제 것은 오늘 결과가 아니다
    _watch(tmp_path, fake)
    _watch(tmp_path, fake)
    assert fake.runs == 2 and len(fake.mails) == 1 and "끝까지" in fake.mails[0]
    _record(tmp_path)  # 고쳐졌다가 또 고장 나면 다시 알린다
    _watch(tmp_path, fake)
    _record(tmp_path, day="2027-01-04")
    _watch(tmp_path, fake)
    assert len(fake.mails) == 2


def test_watch_failed_source_mails_same_day_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Fake(monkeypatch)
    _record(tmp_path, ok=False)
    state = State(failed_days={"가격": [TODAY]}, last_ok={"가격": "2027-01-04"})
    save_state(tmp_path / "state.json", state)
    _watch(tmp_path, fake)
    _watch(tmp_path, fake)
    assert len(fake.mails) == 1 and "가격을" in fake.mails[0] and "2027-01-04" in fake.mails[0]
    assert load_state(tmp_path / "state.json").failure_mailed == ["가격"]


def test_watch_stuck_run_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Fake(monkeypatch)
    with only_one(tmp_path) as mine:
        assert mine
        _watch(tmp_path, fake)
    assert fake.runs == 0 and "멈춰" in fake.mails[0]


def test_watch_mail_broken_shows_mac_note(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Fake(monkeypatch, mail_ok=False)
    _record(tmp_path, ok=False)  # 읽기 실패는 없음 = 아침 메일을 못 보냄
    _watch(tmp_path, fake)
    assert len(fake.notes) == 1
    assert not (tmp_path / "watch_mailed").exists()


def test_watch_crash_already_mailed_by_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Fake(monkeypatch)
    _record(tmp_path, done=False, ok=False)
    (tmp_path / "stopped").touch()
    _watch(tmp_path, fake)
    assert fake.mails == []


def test_run_leaves_result_for_watch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TDC_HOME", str(tmp_path))
    monkeypatch.setattr("morning.run._work", lambda *_: 0)
    assert main(["--date", TODAY]) == 0
    assert w.read_result(tmp_path, TODAY) == w.Result(True, True)
    monkeypatch.setattr("morning.run._work", lambda *_: 1)
    main(["--date", TODAY])
    assert w.read_result(tmp_path, TODAY) == w.Result(True, False)
    main(["--date", "2027-01-06", "--dry-run"])
    assert w.read_result(tmp_path, TODAY).done  # 시험 실행은 결과를 바꾸지 않는다
