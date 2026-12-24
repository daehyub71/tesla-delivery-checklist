"""아침 메일 본문 만들기와 Gmail SMTP 보내기. 비밀값과 주소는 예외 · 로그에 남기지 않는다."""

import os
import smtplib
from collections.abc import Mapping, Sequence
from email.message import EmailMessage
from pathlib import Path

from morning.due import DueTask
from morning.types import Change, Offer, Shop, Source

MAIL_HOST = "smtp.gmail.com"
MAIL_PORT = 465
REQUIRED_KEYS: tuple[str, ...] = ("TDC_SMTP_USER", "TDC_SMTP_PASS", "TDC_MAIL_TO")
TITLE_LIMIT = 40
FAIL_PARTICLE: dict[str, str] = {
    "후기": "후기를",
    "가격": "가격을",
    "기록": "기록을",
    "제도": "제도 소식을",
}


def _money(won: int) -> str:
    """금액을 읽기 쉽게. 만 원 단위면 「87만 원」, 아니면 「125,600원」.

    Args:
        won: 금액(원).

    Returns:
        표시 문자열.
    """
    if won >= 10000 and won % 10000 == 0:
        return f"{won // 10000:,}만 원"
    return f"{won:,}원"


def _one_line(text: str) -> str:
    """줄바꿈 · 연속 공백을 한 칸으로 줄인다(제목 헤더 주입 방지)."""
    return " ".join(text.split())


def _subject(changes: Sequence[Change]) -> str:
    """제목을 만든다. 변화가 없으면 실패 제목."""
    if not changes:
        return "아침 확인이 멈췄습니다"
    if len(changes) == 1:
        text = _one_line(changes[0].text)
        if len(text) > TITLE_LIMIT:
            text = text[: TITLE_LIMIT - 1] + "…"
        return text
    return f"달라진 점 {len(changes)}가지"


def _clip(text: str) -> str:
    """제목 길이를 TITLE_LIMIT 안으로 줄인다."""
    text = _one_line(text)
    return text if len(text) <= TITLE_LIMIT else text[: TITLE_LIMIT - 1] + "…"


def _due_label(days_left: int) -> str:
    """기한 문구. 0 이면 「오늘까지」, 음수면 「N일 지남」."""
    if days_left == 0:
        return "오늘까지"
    if days_left > 0:
        return f"{days_left}일 남음"
    return f"{-days_left}일 지남"


def _due_subject(due: Sequence[DueTask]) -> str:
    """기한만 있을 때의 제목. 한 개면 「할 일: N일 남음」, 여러 개면 개수."""
    if len(due) == 1:
        return _clip(f"{due[0].title}: {_due_label(due[0].days_left)}")
    return f"기한이 다가온 할 일 {len(due)}개"


def _due_section(due: Sequence[DueTask]) -> list[str]:
    """기한이 다가온 할 일 목록."""
    lines = ["기한이 다가온 할 일"]
    for number, task in enumerate(due, start=1):
        lines.append(f"{number}. {task.title}: {_due_label(task.days_left)} ({task.due})")
    return lines


def _changes_section(changes: Sequence[Change]) -> list[str]:
    """달라진 점 목록(번호 · 근거 주소)."""
    lines = ["달라진 점"]
    for number, change in enumerate(changes, start=1):
        lines.append(f"{number}. {change.text}")
        if change.url:
            lines.append(f"   근거: {change.url}")
    return lines


def _pick_section(pick: Shop) -> list[str]:
    """지금 추천 한 곳."""
    lines = ["지금 추천 한 곳", pick.name]
    if pick.price_won is not None:
        lines.append(f"가격: {_money(pick.price_won)}")
    return lines


def _list_section(
    lists: Sequence[tuple[str, Sequence[tuple[str, Offer, bool]]]],
) -> list[str]:
    """물건 목록. 물건마다 표시 이름 · 배송비 포함 가격 · 최저가 · 주소."""
    lines = ["물건 목록"]
    for title, offers in lists:
        lines.append(f"[{title}]")
        if not offers:
            lines.append("  찾은 상품이 없습니다.")
        for display, offer, lowest in offers:
            mark = " (최저가)" if lowest else ""
            abroad = " · 해외 배송" if offer.overseas else ""
            lines.append(f"  - {display}: {_money(offer.total_won)}{mark}{abroad}")
            lines.append(f"    {offer.url}")
    return lines


def _failure_section(failures: Sequence[tuple[Source, str | None]]) -> list[str]:
    """수집 실패 안내."""
    lines = ["수집 실패"]
    for source, last_ok in failures:
        particle = FAIL_PARTICLE.get(source, f"{source}를")
        lines.append(f"{particle} 이틀째 읽지 못했습니다. 마지막 성공: {last_ok or '기록 없음'}")
    return lines


def compose(
    today: str,
    changes: Sequence[Change],
    pick: Shop | None,
    lists: Sequence[tuple[str, Sequence[tuple[str, Offer, bool]]]],
    failures: Sequence[tuple[Source, str | None]],
    due: Sequence[DueTask] = (),
) -> tuple[str, str] | None:
    """아침 메일 제목과 본문을 만든다.

    Args:
        today: 오늘 날짜 YYYY-MM-DD.
        changes: 달라진 점 목록.
        pick: 지금 추천 업체. None 이면 추천 절을 뺀다.
        lists: (물건 이름, [(표시 이름, Offer, 최저가 여부)]) 목록.
        failures: (출처, 마지막 성공 날짜 또는 None) 목록.
        due: 기한이 다가온 할 일 목록(기본은 없음).

    Returns:
        (제목, 본문). 변화 · 실패 · 기한이 모두 없으면 None(메일을 보내지 않는다).
    """
    if not changes and not failures and not due:
        return None
    if changes:
        subject = _one_line(_subject(changes))
    elif failures:
        subject = _subject([])
    else:
        subject = _due_subject(due)
    lines = [f"{today} 아침 확인 결과입니다."]
    if changes:
        lines += ["", *_changes_section(changes)]
        # 제도 소식만 있으면 추천 업체와 물건 목록은 붙이지 않는다
        only_news = all(change.kind == "제도" for change in changes)
        if pick is not None and not only_news:
            lines += ["", *_pick_section(pick)]
        if lists and not only_news:
            lines += ["", *_list_section(lists)]
    if due:
        lines += ["", *_due_section(due)]
    if failures:
        lines += ["", *_failure_section(failures)]
    return subject, "\n".join(lines) + "\n"


def send(subject: str, body: str, env: Mapping[str, str]) -> bool:
    """Gmail SMTP(SSL)로 메일을 보낸다.

    Args:
        subject: 제목.
        body: 일반 텍스트 본문.
        env: TDC_SMTP_USER · TDC_SMTP_PASS · TDC_MAIL_TO 가 든 설정.

    Returns:
        보냈으면 True. 설정이 없거나 보내지 못하면 False. 예외 내용은 버린다.
    """
    if any(not env.get(key) for key in REQUIRED_KEYS):
        return False
    user = env["TDC_SMTP_USER"]
    message = EmailMessage()
    try:
        message["Subject"] = subject
        message["From"] = user
        message["To"] = env["TDC_MAIL_TO"]
        message.set_content(body)
        with smtplib.SMTP_SSL(MAIL_HOST, MAIL_PORT, timeout=30) as smtp:
            smtp.login(user, env["TDC_SMTP_PASS"])
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException, ValueError):
        return False
    return True


def load_env(path: Path) -> dict[str, str]:
    """mail.env(KEY=VALUE)를 읽는다. 없으면 빈 dict. 남이 읽을 수 있는 권한이면 0600으로 바꾼다.

    Args:
        path: mail.env 경로.

    Returns:
        키 → 값 dict.
    """
    if not path.exists():
        return {}
    mode = path.stat().st_mode
    if mode & 0o077:
        os.chmod(path, 0o600)
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values
