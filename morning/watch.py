"""아침 작업이 제대로 끝났는지 확인하고, 고장이면 그날 바로 메일로 알린다.

실행: python -m morning.watch   (매일 07:30, 아침 작업과 다른 예약)
안 끝났거나 실패한 것이 있으면 한 번 다시 돌려 보고, 그래도 안 되면 한 번만 알린다.
메일도 못 보내면 맥 알림을 띄운다. 이 작업까지 죽으면 scripts/watch.sh 가 맥 알림을 띄운다.
"""

import json
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from morning.mail import FAIL_PARTICLE, load_env, send
from morning.run import RUN_RECORD, only_one
from morning.store import home, load_state, save_state

WAIT_SECONDS = 30 * 60  # 돌고 있는 작업을 기다리는 시간. 넘으면 멈춘 것으로 본다
POLL_SECONDS = 15
SUBJECT = "아침 확인이 고장 났습니다"
HELP = (
    "내일 아침 7시에 다시 시도합니다. "
    "이어지면 Claude에게 「아침 작업 고장을 봐 달라」고 말하세요."
)


@dataclass(frozen=True)
class Result:
    """오늘 실행 결과. done 은 끝까지 갔는지, ok 는 실패 없이 끝났는지."""

    done: bool
    ok: bool


def read_result(folder: Path, today: str) -> Result:
    """아침 작업이 남긴 결과를 읽는다. 없거나 깨졌거나 오늘 것이 아니면 안 끝난 것이다."""
    try:
        raw = json.loads((folder / RUN_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Result(False, False)
    if not isinstance(raw, dict) or raw.get("date") != today:
        return Result(False, False)
    return Result(raw.get("done") is True, raw.get("ok") is True)


def wait_free(folder: Path, seconds: float = WAIT_SECONDS) -> bool:
    """돌고 있는 아침 작업이 끝날 때까지 기다린다. 시간 안에 안 끝나면 False."""
    until = time.monotonic() + seconds
    while True:
        with only_one(folder) as free:
            if free:
                return True
        if time.monotonic() >= until:
            return False
        time.sleep(POLL_SECONDS)


def run_again() -> None:
    """아침 작업을 한 번 더 돌린다. 결과는 파일로 확인하므로 돌려주지 않는다."""
    try:
        subprocess.run([sys.executable, "-m", "morning.run"], timeout=WAIT_SECONDS, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"다시 돌리지 못했습니다: {type(error).__name__}", file=sys.stderr)


def notify_mac(text: str) -> None:
    """맥 알림. 메일을 보낼 수 없을 때만 쓴다."""
    show = "display notification (item 1 of argv) with title (item 2 of argv)"
    script = f"on run argv\n{show}\nend run"
    try:
        subprocess.run(["/usr/bin/osascript", "-e", script, text, SUBJECT], timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"맥 알림을 띄우지 못했습니다: {type(error).__name__}", file=sys.stderr)


def _tell(folder: Path, body: str, notify: Callable[[str], None]) -> bool:
    """메일로 알린다. 못 보내면 맥 알림을 띄우고 False."""
    if send(SUBJECT, body, load_env(folder / "mail.env")):
        return True
    print("고장 메일을 보내지 못했습니다.", file=sys.stderr)
    notify("고장 메일도 보내지 못했습니다. 메일 비밀번호가 바뀌었는지 확인하세요.")
    return False


def _tell_unfinished(folder: Path, today: str, why: str, notify: Callable[[str], None]) -> None:
    """작업이 끝나지 않은 고장. 고쳐질 때까지 한 번만 알린다."""
    marker = folder / "watch_mailed"
    # 설정이나 기록 파일이 깨진 경우는 아침 작업이 이미 알렸다
    if marker.exists() or (folder / "stopped").exists():
        return
    if _tell(folder, f"{today} {why}\n{HELP}\n", notify):
        marker.touch()


def _tell_failed(folder: Path, today: str, notify: Callable[[str], None]) -> None:
    """읽지 못한 것이 있는 고장. 갈래마다 고쳐질 때까지 한 번만 알린다."""
    with only_one(folder) as mine:
        if not mine:
            return
        state = load_state(folder / "state.json")
        failed = [source for source, days in state.failed_days.items() if today in days]
        if not failed:  # 읽기는 됐는데 실패로 끝났다면 아침 메일을 못 보낸 것이다
            _tell(folder, f"{today} 아침 소식 메일을 보내지 못했습니다.\n{HELP}\n", notify)
            return
        new = [source for source in failed if source not in state.failure_mailed]
        if not new:
            return
        lines = [f"{today} 아침 확인에서 두 번 시도해도 읽지 못한 것이 있습니다.", ""]
        for source in new:
            particle = FAIL_PARTICLE.get(source, f"{source}를")
            lines.append(
                f"- {particle} 읽지 못했습니다. 마지막 성공: {state.last_ok.get(source) or '없음'}"
            )
        lines += ["", HELP]
        if _tell(folder, "\n".join(lines) + "\n", notify):
            state.failure_mailed += new
            save_state(folder / "state.json", state)


def watch(
    folder: Path,
    today: str,
    again: Callable[[], None] = run_again,
    notify: Callable[[str], None] = notify_mac,
    wait: float = WAIT_SECONDS,
) -> None:
    """오늘 아침 작업을 확인한다. 고장이면 한 번 다시 돌리고, 그래도 고장이면 알린다."""
    if not wait_free(folder, wait):
        _tell_unfinished(folder, today, "아침 확인이 시작됐지만 끝나지 않고 멈춰 있습니다.", notify)
        return
    if not read_result(folder, today).ok:
        print(f"{today} 아침 작업이 정상으로 끝나지 않아 다시 돌립니다.")
        again()
    result = read_result(folder, today)
    if not result.done:
        _tell_unfinished(folder, today, "아침 확인이 끝까지 돌지 못했습니다.", notify)
        return
    (folder / "watch_mailed").unlink(missing_ok=True)
    if result.ok:
        print(f"{today} 아침 작업 정상")
    else:
        _tell_failed(folder, today, notify)


def main() -> int:
    """확인을 마치면 0. 알림까지 처리했으면 고장이어도 0 이다."""
    folder = home()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    watch(folder, date.today().isoformat())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
