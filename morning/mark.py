"""완료 표시. 「틴팅」, 「인도」 또는 물건을 손으로 끝냈다고 기록하거나 다시 연다.

사용법: python -m morning.mark <대상> <완료|다시>   (인자가 없으면 지금 상태를 보여 준다)
"""

import sys
from collections.abc import Sequence
from datetime import date

from morning.store import ConfigError, StateError, home, load_config, load_state, save_state
from morning.types import Config, State

TINT_KEY = "틴팅"
DELIVERED_KEY = "인도"  # 차를 받으면 제도 소식을 멈춘다
FIXED = (TINT_KEY, DELIVERED_KEY)
ACTIONS = ("완료", "다시")


def _today() -> str:
    """오늘 날짜 YYYY-MM-DD."""
    return date.today().isoformat()


def _resolve_key(config: Config, target: str) -> str | None:
    """대상 이름을 state.done 키로 바꾼다. 모르면 None.

    Args:
        config: 설정.
        target: 「틴팅」, 「인도」 또는 물건 id · title.

    Returns:
        「틴팅」, 「인도」 또는 물건 id. 맞는 것이 없으면 None.
    """
    if target in FIXED:
        return target
    for item in config.items:
        if target in (item.id, item.title):
            return item.id
    return None


def _valid_targets(config: Config) -> str:
    """가능한 대상 목록 문자열."""
    names = [*FIXED, *(item.title for item in config.items)]
    return ", ".join(names)


def _status(config: Config, state: State) -> list[str]:
    """대상별 지금 상태 줄."""
    lines = []
    for key, label in [*((key, key) for key in FIXED), *((it.id, it.title) for it in config.items)]:
        done_day = state.done.get(key)
        status = f"완료 ({done_day})" if done_day else "미완료"
        lines.append(f"{label}: {status}")
    return lines


def main(argv: Sequence[str]) -> int:
    """완료 표시 명령.

    Args:
        argv: 명령행 인자(대상, 행동). 비면 상태 출력.

    Returns:
        0 성공, 1 설정 · 상태 파일 오류, 2 잘못된 인자 또는 모르는 대상.
    """
    folder = home()
    try:
        config = load_config(folder / "config.json")
        state_path = folder / "state.json"
        state = load_state(state_path)
    except (ConfigError, StateError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1

    if not argv:
        print("\n".join(_status(config, state)))
        return 0
    if len(argv) != 2 or argv[1] not in ACTIONS:
        print("사용법: python -m morning.mark <대상> <완료|다시>", file=sys.stderr)
        return 2

    target, action = argv
    key = _resolve_key(config, target)
    if key is None:
        print(f"모르는 대상입니다: {target}", file=sys.stderr)
        print(f"가능한 대상: {_valid_targets(config)}", file=sys.stderr)
        return 2

    if action == "완료":
        state.done[key] = _today()
    else:
        state.done.pop(key, None)
    save_state(state_path, state)
    print(f"{target}: {'완료' if action == '완료' else '다시 열었습니다'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
