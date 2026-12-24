"""완료 표시 시험. TDC_HOME 을 임시 폴더로 바꿔 실제 설정·상태를 건드리지 않는다.

값은 모두 지어낸 것이다.
"""

import json
from pathlib import Path

import pytest

from morning import mark
from morning.store import load_state, save_state
from morning.types import State

CONFIG = {
    "review_queries": ["가나 틴팅 후기"],
    "shops": [{"id": "gana", "name": "가나 틴팅", "aliases": [], "role": "추천"}],
    "items": [{"id": "item1", "title": "테스트 물건", "queries": ["검색어"]}],
}


@pytest.fixture
def home_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("TDC_HOME", str(tmp_path))
    (tmp_path / "config.json").write_text(json.dumps(CONFIG, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(mark, "_today", lambda: "2026-12-24")
    return tmp_path


def test_mark_done_tinting(home_dir: Path) -> None:
    assert mark.main(["틴팅", "완료"]) == 0
    assert load_state(home_dir / "state.json").done == {"틴팅": "2026-12-24"}


def test_mark_done_item_by_title_uses_id_key(home_dir: Path) -> None:
    assert mark.main(["테스트 물건", "완료"]) == 0
    assert load_state(home_dir / "state.json").done == {"item1": "2026-12-24"}


def test_mark_done_item_by_id(home_dir: Path) -> None:
    assert mark.main(["item1", "완료"]) == 0
    assert load_state(home_dir / "state.json").done == {"item1": "2026-12-24"}


def test_mark_again_removes_done(home_dir: Path) -> None:
    mark.main(["틴팅", "완료"])
    assert mark.main(["틴팅", "다시"]) == 0
    assert load_state(home_dir / "state.json").done == {}


def test_mark_again_when_not_done_is_ok(home_dir: Path) -> None:
    assert mark.main(["틴팅", "다시"]) == 0
    assert load_state(home_dir / "state.json").done == {}


def test_mark_keeps_other_state(home_dir: Path) -> None:
    save_state(home_dir / "state.json", State(sent=["c1"]))
    mark.main(["틴팅", "완료"])
    loaded = load_state(home_dir / "state.json")
    assert loaded.sent == ["c1"]
    assert loaded.done == {"틴팅": "2026-12-24"}


def test_mark_unknown_target_lists_valid_targets(
    home_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert mark.main(["없는 것", "완료"]) == 2
    err = capsys.readouterr().err
    assert "틴팅" in err and "테스트 물건" in err
    assert not (home_dir / "state.json").exists()


def test_mark_bad_action_returns_2(home_dir: Path) -> None:
    assert mark.main(["틴팅", "잘못"]) == 2


def test_mark_no_args_shows_status(home_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mark.main(["틴팅", "완료"])
    capsys.readouterr()
    assert mark.main([]) == 0
    out = capsys.readouterr().out
    assert "틴팅" in out and "2026-12-24" in out
    assert "테스트 물건" in out


def test_mark_missing_config_returns_1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TDC_HOME", str(tmp_path))
    assert mark.main(["틴팅", "완료"]) == 1
    assert "config.json" in capsys.readouterr().err


def test_mark_delivered(home_dir: Path) -> None:
    assert mark.main(["인도", "완료"]) == 0
    assert load_state(home_dir / "state.json").done == {"인도": "2026-12-24"}
