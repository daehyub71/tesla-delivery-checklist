"""저장소 시험. 설정 · 상태 파일은 모두 임시 폴더에 만든다. 값은 지어낸 것이다."""

import json
import stat
from pathlib import Path

import pytest

from morning.store import ConfigError, StateError, home, load_config, load_state, save_state
from morning.types import Fact, Sighting, State

VALID_CONFIG = {
    "review_queries": ["가나 틴팅 후기"],
    "shops": [
        {
            "id": "gana",
            "name": "가나 틴팅",
            "aliases": ["가나"],
            "role": "추천",
            "price_won": 870000,
        },
        {"id": "daera", "name": "다라 필름", "aliases": [], "role": "대안"},
    ],
    "items": [
        {
            "id": "item1",
            "title": "테스트 물건",
            "queries": ["테스트 검색어"],
            "registered": {"k1": "표시 이름"},
        }
    ],
}


def _write_config(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_home_uses_env_when_set(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TDC_HOME", str(tmp_path))
    assert home() == tmp_path


def test_home_default_under_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("TDC_HOME", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert home() == tmp_path / ".cache" / "tesla-delivery-checklist" / "morning"


def test_load_config_valid(tmp_path: Path) -> None:
    cfg = load_config(_write_config(tmp_path / "config.json", VALID_CONFIG))
    assert cfg.review_queries == ("가나 틴팅 후기",)
    assert [s.role for s in cfg.shops] == ["추천", "대안"]
    assert cfg.shops[0].price_won == 870000
    assert cfg.shops[1].price_won is None
    assert cfg.items[0].registered == {"k1": "표시 이름"}


def test_load_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "none.json")


def test_load_config_missing_required_key_names_field(tmp_path: Path) -> None:
    data = {k: v for k, v in VALID_CONFIG.items() if k != "items"}
    with pytest.raises(ConfigError, match="items"):
        load_config(_write_config(tmp_path / "c.json", data))


def test_load_config_bad_role_names_field(tmp_path: Path) -> None:
    data = json.loads(json.dumps(VALID_CONFIG))
    data["shops"][1]["role"] = "보류"
    with pytest.raises(ConfigError, match="role"):
        load_config(_write_config(tmp_path / "c.json", data))


@pytest.mark.parametrize("roles", [[], ["대안", "그 외"], ["추천", "추천"]])
def test_load_config_requires_exactly_one_recommended_shop(
    tmp_path: Path, roles: list[str]
) -> None:
    data = json.loads(json.dumps(VALID_CONFIG))
    data["shops"] = [
        {"id": f"s{i}", "name": f"업체{i}", "aliases": [], "role": r} for i, r in enumerate(roles)
    ]
    with pytest.raises(ConfigError, match="추천|shops"):
        load_config(_write_config(tmp_path / "c.json", data))


def test_load_config_wrong_type_raises(tmp_path: Path) -> None:
    data = json.loads(json.dumps(VALID_CONFIG))
    data["review_queries"] = "문자열이면 안 된다"
    with pytest.raises(ConfigError, match="review_queries"):
        load_config(_write_config(tmp_path / "c.json", data))


def test_load_config_broken_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    path.write_text("{ 깨짐", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_load_state_missing_returns_empty(tmp_path: Path) -> None:
    assert load_state(tmp_path / "state.json") == State()


def test_load_state_broken_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text('{"sent": [', encoding="utf-8")
    with pytest.raises(StateError):
        load_state(path)


def test_save_and_load_state_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "state.json"
    fact = Fact(
        url="https://example.com/1",
        published="2026-12-01",
        shop="gana",
        price_won=870000,
        vat="별도",
        hours=(9, 18),
        ad=False,
        complaint=False,
        closed=False,
    )
    state = State(
        seen_urls=["https://example.com/1"],
        facts=[fact],
        prices={"item1": {"2026-12-24": {"k1": 1200000}}},
        done={"틴팅": "2026-12-24"},
        failed_days={"후기": ["2026-12-23"]},
        failure_mailed=["후기"],
        last_ok={"후기": "2026-12-22"},
        sent=["c1"],
    )
    save_state(path, state)
    loaded = load_state(path)
    assert loaded == state
    assert loaded.facts[0].hours == (9, 18)
    assert isinstance(loaded.facts[0].hours, tuple)


def test_save_state_file_and_folder_permissions(tmp_path: Path) -> None:
    folder = tmp_path / "morning"
    path = folder / "state.json"
    save_state(path, State(sent=["c1"]))
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700


def test_save_state_leaves_no_temp_files(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    save_state(path, State())
    save_state(path, State(done={"틴팅": "2026-12-24"}))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["state.json"]


def test_load_config_naver_optional_and_checked(tmp_path: Path) -> None:
    data = json.loads(json.dumps(VALID_CONFIG))
    data["items"][0]["naver"] = {"1111": "지어낸 검색어"}
    cfg = load_config(_write_config(tmp_path / "c.json", data))
    assert cfg.items[0].naver == {"1111": "지어낸 검색어"}
    assert load_config(_write_config(tmp_path / "d.json", VALID_CONFIG)).items[0].naver == {}


@pytest.mark.parametrize("naver", [{"이름": "검색어"}, {"1111": ""}, ["1111"]])
def test_load_config_bad_naver_raises(tmp_path: Path, naver: object) -> None:
    data = json.loads(json.dumps(VALID_CONFIG))
    data["items"][0]["naver"] = naver
    with pytest.raises(ConfigError, match="naver"):
        load_config(_write_config(tmp_path / "c.json", data))


def _config_with(**extra: object) -> dict[str, object]:
    return {**VALID_CONFIG, **extra}


def _topic(**kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "t1",
        "title": "지어낸 제도",
        "query": "지어낸 제도",
        "must": [["지어낸"], ["공고", "접수"]],
        "skip": ["폐지"],
    }
    base.update(kw)
    return base


def test_config_reads_topics_and_tint_areas(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    data = _config_with(topics=[_topic()], tint_areas=["서울", "경기"])
    path.write_text(json.dumps(data), encoding="utf-8")
    config = load_config(path)
    (topic,) = config.topics
    assert topic.must == (("지어낸",), ("공고", "접수"))
    assert topic.skip == ("폐지",)
    assert config.tint_areas == ("서울", "경기")


def test_config_topics_and_areas_are_optional(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(VALID_CONFIG), encoding="utf-8")
    config = load_config(path)
    assert config.topics == () and config.tint_areas == ()


def test_config_rejects_duplicate_topic_ids(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    data = _config_with(topics=[_topic(), _topic()])
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_config_rejects_empty_must(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_config_with(topics=[_topic(must=[])])), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)
    path.write_text(json.dumps(_config_with(topics=[_topic(must=[[]])])), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_config_rejects_bad_tint_areas(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_config_with(tint_areas="서울")), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_state_sightings_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    sighting = Sighting(
        url="https://example.com/1",
        author="abcd",
        name="가나 틴팅",
        published="2027-01-01",
        ad=False,
        complaint=False,
    )
    save_state(path, State(sightings=[sighting]))
    assert load_state(path).sightings == [sighting]


def test_state_without_sightings_reads_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"seen_urls": []}), encoding="utf-8")
    assert load_state(path).sightings == []


def test_config_topic_every_days(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_config_with(topics=[_topic(every_days=7)])), encoding="utf-8")
    assert load_config(path).topics[0].every_days == 7
    for bad in (0, 32, "7", True):
        path.write_text(json.dumps(_config_with(topics=[_topic(every_days=bad)])), encoding="utf-8")
        with pytest.raises(ConfigError):
            load_config(path)
