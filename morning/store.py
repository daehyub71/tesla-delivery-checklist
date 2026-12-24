"""설정 · 상태 파일 읽기와 쓰기. 두 파일 모두 저장소 밖(home())에 둔다."""

import dataclasses
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from morning.types import Config, Fact, Item, Shop, Sighting, State, Topic

ROLES = ("추천", "대안", "그 외")
FILE_MODE = 0o600
FOLDER_MODE = 0o700


class ConfigError(ValueError):
    """config.json 의 값이 없거나 형식이 틀렸을 때."""


class StateError(RuntimeError):
    """state.json 을 읽을 수 없을 때. 조용히 새로 시작하지 않는다."""


def home() -> Path:
    """개인 자료 폴더를 돌려준다.

    Returns:
        TDC_HOME 이 있으면 그 경로, 없으면 ~/.cache/tesla-delivery-checklist/morning.
    """
    env = os.environ.get("TDC_HOME")
    if env:
        return Path(env)
    return Path.home() / ".cache" / "tesla-delivery-checklist" / "morning"


def _require_str(data: dict[str, Any], key: str, where: str) -> str:
    """문자열 값을 꺼낸다. 아니면 ConfigError."""
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}.{key} 은(는) 빈 문자열이 아닌 글이어야 합니다")
    return value


def _require_str_list(data: dict[str, Any], key: str, where: str) -> tuple[str, ...]:
    """문자열 목록을 꺼낸다. 비어 있으면 ConfigError."""
    value = data.get(key)
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(v, str) and v.strip() for v in value)
    ):
        raise ConfigError(f"{where}.{key} 은(는) 한 개 이상의 글 목록이어야 합니다")
    return tuple(value)


def _parse_shop(raw: Any, index: int) -> Shop:
    """업체 한 줄을 Shop 으로. 형식이 틀리면 ConfigError."""
    where = f"shops[{index}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} 은(는) 객체여야 합니다")
    role = raw.get("role")
    if role not in ROLES:
        raise ConfigError(f"{where}.role 은 {', '.join(ROLES)} 중 하나여야 합니다")
    aliases = raw.get("aliases", [])
    if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
        raise ConfigError(f"{where}.aliases 은(는) 글 목록이어야 합니다")
    price = raw.get("price_won")
    if price is not None and (not isinstance(price, int) or isinstance(price, bool)):
        raise ConfigError(f"{where}.price_won 은(는) 정수 또는 null 이어야 합니다")
    vat = raw.get("vat", "모름")
    if vat not in ("별도", "모름"):
        raise ConfigError(f"{where}.vat 은(는) 별도 또는 모름이어야 합니다")
    return Shop(
        id=_require_str(raw, "id", where),
        name=_require_str(raw, "name", where),
        aliases=tuple(aliases),
        role=role,
        price_won=price,
        vat=vat,
    )


def _parse_item(raw: Any, index: int) -> Item:
    """물건 한 줄을 Item 으로. 형식이 틀리면 ConfigError."""
    where = f"items[{index}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} 은(는) 객체여야 합니다")
    registered = raw.get("registered", {})
    if not isinstance(registered, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in registered.items()
    ):
        raise ConfigError(f"{where}.registered 은(는) 글 사전이어야 합니다")
    naver = raw.get("naver", {})
    if not isinstance(naver, dict) or not all(
        isinstance(k, str) and k.isdigit() and isinstance(v, str) and v.strip()
        for k, v in naver.items()
    ):
        raise ConfigError(f"{where}.naver 은(는) 상품 번호(숫자): 검색어 사전이어야 합니다")
    return Item(
        id=_require_str(raw, "id", where),
        title=_require_str(raw, "title", where),
        queries=_require_str_list(raw, "queries", where),
        registered=dict(registered),
        naver=dict(naver),
    )


def _words(value: Any, where: str, *, allow_empty: bool) -> tuple[str, ...]:
    """글 목록. 빈 목록을 허용할지는 allow_empty 로 정한다."""
    if (
        not isinstance(value, list)
        or (not value and not allow_empty)
        or not all(isinstance(v, str) and v.strip() for v in value)
    ):
        raise ConfigError(f"{where} 은(는) 글 목록이어야 합니다")
    return tuple(value)


def _parse_topic(raw: Any, index: int) -> Topic:
    """제도 소식 주제 한 줄을 Topic 으로. must 는 묶음마다 낱말이 한 개 이상이어야 한다."""
    where = f"topics[{index}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} 은(는) 객체여야 합니다")
    must_raw = raw.get("must")
    if not isinstance(must_raw, list) or not must_raw:
        raise ConfigError(f"{where}.must 은(는) 한 개 이상의 묶음이어야 합니다")
    every = raw.get("every_days", 1)
    if type(every) is not int or not 1 <= every <= 31:
        raise ConfigError(f"{where}.every_days 은(는) 1~31 이어야 합니다")
    return Topic(
        id=_require_str(raw, "id", where),
        title=_require_str(raw, "title", where),
        query=_require_str(raw, "query", where),
        must=tuple(_words(group, f"{where}.must", allow_empty=False) for group in must_raw),
        skip=_words(raw.get("skip", []), f"{where}.skip", allow_empty=True),
        every_days=every,
    )


def load_config(path: Path) -> Config:
    """config.json 을 읽어 Config 로 만든다.

    Args:
        path: config.json 경로.

    Returns:
        검증을 마친 Config.

    Raises:
        ConfigError: 파일이 없거나, JSON 이 깨졌거나, 값이 빠지거나 형식이 틀렸을 때.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"설정 파일이 없습니다: {path.name}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"설정 파일 JSON 이 깨졌습니다: {path.name}") from exc
    if not isinstance(data, dict):
        raise ConfigError("설정 파일 최상위는 객체여야 합니다")

    review_queries = _require_str_list(data, "review_queries", "config")
    raw_shops = data.get("shops")
    if not isinstance(raw_shops, list) or not raw_shops:
        raise ConfigError("config.shops 은(는) 한 개 이상의 업체 목록이어야 합니다")
    shops = tuple(_parse_shop(raw, i) for i, raw in enumerate(raw_shops))
    recommended = [s for s in shops if s.role == "추천"]
    if len(recommended) != 1:
        raise ConfigError("config.shops 에서 추천 역할 업체는 정확히 하나여야 합니다")
    if len({s.id for s in shops}) != len(shops):
        raise ConfigError("config.shops 의 id 가 겹칩니다")

    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ConfigError("config.items 은(는) 한 개 이상의 물건 목록이어야 합니다")
    items = tuple(_parse_item(raw, i) for i, raw in enumerate(raw_items))
    if len({it.id for it in items}) != len(items):
        raise ConfigError("config.items 의 id 가 겹칩니다")

    raw_topics = data.get("topics", [])
    if not isinstance(raw_topics, list):
        raise ConfigError("config.topics 은(는) 목록이어야 합니다")
    topics = tuple(_parse_topic(raw, i) for i, raw in enumerate(raw_topics))
    if len({t.id for t in topics}) != len(topics):
        raise ConfigError("config.topics 의 id 가 겹칩니다")
    tint_areas = _words(data.get("tint_areas", []), "config.tint_areas", allow_empty=True)

    return Config(
        review_queries=review_queries,
        shops=shops,
        items=items,
        topics=topics,
        tint_areas=tint_areas,
    )


def _parse_fact(raw: Any) -> Fact:
    """저장된 사실 한 줄을 Fact 로. hours 는 다시 tuple 로 바꾼다."""
    if not isinstance(raw, dict):
        raise StateError("state.json 의 facts 형식이 틀렸습니다")
    values = dict(raw)
    if values.get("hours") is not None:
        values["hours"] = tuple(values["hours"])
    try:
        return Fact(**values)
    except TypeError as exc:
        raise StateError("state.json 의 facts 형식이 틀렸습니다") from exc


def _parse_sighting(raw: Any) -> Sighting:
    """저장된 업체 카드 한 줄을 Sighting 으로."""
    if not isinstance(raw, dict):
        raise StateError("state.json 의 sightings 형식이 틀렸습니다")
    try:
        return Sighting(**raw)
    except TypeError as exc:
        raise StateError("state.json 의 sightings 형식이 틀렸습니다") from exc


def load_state(path: Path) -> State:
    """state.json 을 읽는다. 파일이 없으면 빈 State.

    Args:
        path: state.json 경로.

    Returns:
        저장된 State 또는 빈 State.

    Raises:
        StateError: 파일이 깨져 읽을 수 없을 때. 새로 시작하면 보낸 메일을 또 보내므로 멈춘다.
    """
    if not path.exists():
        return State()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StateError(f"state.json 을 읽을 수 없습니다: {path.name}") from exc
    if not isinstance(raw, dict):
        raise StateError("state.json 최상위는 객체여야 합니다")
    try:
        return State(
            seen_urls=list(raw.get("seen_urls", [])),
            facts=[_parse_fact(f) for f in raw.get("facts", [])],
            prices=dict(raw.get("prices", {})),
            done=dict(raw.get("done", {})),
            done_site=list(raw.get("done_site", [])),
            failed_days=dict(raw.get("failed_days", {})),
            failure_mailed=list(raw.get("failure_mailed", [])),
            last_ok=dict(raw.get("last_ok", {})),
            unread=dict(raw.get("unread", {})),
            topic_ok=dict(raw.get("topic_ok", {})),
            sent=list(raw.get("sent", [])),
            sightings=[_parse_sighting(s) for s in raw.get("sightings", [])],
        )
    except (TypeError, ValueError) as exc:
        raise StateError("state.json 형식이 틀렸습니다") from exc


def save_state(path: Path, state: State) -> None:
    """state 를 저장한다. 권한과 원자적 쓰기는 write_private_json 을 따른다.

    Args:
        path: state.json 경로.
        state: 저장할 상태.
    """
    write_private_json(path, dataclasses.asdict(state))


def write_private_json(path: Path, data: object) -> None:
    """JSON 을 같은 폴더의 임시 파일에 쓴 뒤 원자적으로 바꾼다. 권한은 0600.

    Args:
        path: 쓸 파일 경로.
        data: JSON 으로 바꿀 값.
    """
    folder = path.parent
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, FOLDER_MODE)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(dir=folder, prefix=f".{path.stem}-", suffix=".tmp")
    try:
        os.fchmod(fd, FILE_MODE)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
