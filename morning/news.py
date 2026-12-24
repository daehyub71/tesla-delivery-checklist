"""구글 뉴스 RSS 로 제도 소식을 읽는다.

공고를 대신하지 않는다. 메일은 공식 공고를 확인하라고만 알린다.
"""

import http.client
import re
import ssl
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

from morning.types import Change, Topic

KST = timezone(timedelta(hours=9))
TIMEOUT_SECONDS = 15
MAX_BYTES = 2 * 1024 * 1024
CA_FILE = Path("/etc/ssl/cert.pem")
WINDOW_DAYS = 7  # 이보다 오래된 기사는 세지 않는다
MIN_OUTLETS = 2  # 서로 다른 매체가 이만큼 다뤄야 알린다
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_TITLE_SUFFIX = " - "  # 구글 뉴스 제목 끝의 「 - 매체」


class NewsError(RuntimeError):
    """뉴스를 읽지 못했을 때. 메시지에는 주소나 응답 내용을 넣지 않는다."""


@dataclass(frozen=True)
class Headline:
    """기사 한 줄. published 는 한국 날짜 YYYY-MM-DD 또는 None."""

    title: str
    outlet: str
    published: str | None
    url: str


def news_url(query: str) -> str:
    """검색어를 넣은 구글 뉴스 RSS 주소."""
    return f"https://news.google.com/rss/search?q={quote(query)}&hl=ko&gl=KR&ceid=KR:ko"


def fetch_rss(query: str) -> bytes:
    """RSS 를 내려받는다. 15초 안에 2MB 까지만 읽는다.

    Args:
        query: 검색어.

    Returns:
        응답 본문 바이트.

    Raises:
        NewsError: 연결 · 시간 · 크기 문제가 생겼을 때.
    """
    context = (
        ssl.create_default_context(cafile=str(CA_FILE))
        if CA_FILE.exists()
        else ssl.create_default_context()
    )
    request = urllib.request.Request(news_url(query), headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS, context=context) as response:
            data: bytes = response.read(MAX_BYTES + 1)
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise NewsError(f"구글 뉴스를 읽지 못했습니다: {type(error).__name__}") from error
    if len(data) > MAX_BYTES:
        raise NewsError("구글 뉴스 응답이 2MB 를 넘었습니다")
    return data


def _published(raw: str | None) -> str | None:
    """pubDate 를 한국 날짜로. 못 읽으면 None."""
    if not raw:
        return None
    try:
        return parsedate_to_datetime(raw).astimezone(KST).date().isoformat()
    except (TypeError, ValueError):
        return None


def parse_news(raw: bytes) -> list[Headline]:
    """RSS 바이트를 기사 목록으로. DTD · 엔티티가 있거나 RSS 가 아니면 NewsError.

    Args:
        raw: 응답 본문.

    Returns:
        https 링크가 있는 기사 목록. 기사가 없으면 빈 목록.
    """
    upper = raw.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise NewsError("DTD 나 엔티티가 든 응답은 받지 않습니다")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise NewsError("RSS 를 읽을 수 없습니다") from error
    if root.tag != "rss":
        raise NewsError("RSS 형식이 아닙니다")
    channel = root.find("channel")
    if channel is None:
        return []
    headlines: list[Headline] = []
    for item in channel.findall("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not link.startswith("https://"):
            continue
        head, sep, tail = title.rpartition(_TITLE_SUFFIX)
        clean = head if sep else title
        outlet = (item.findtext("source") or tail or "").strip()
        headlines.append(
            Headline(
                title=clean.strip(),
                outlet=outlet,
                published=_published(item.findtext("pubDate")),
                url=link,
            )
        )
    return headlines


def due_topics(topics: Sequence[Topic], read_days: Mapping[str, str], today: str) -> list[Topic]:
    """오늘 읽을 주제. 마지막으로 읽은 날부터 every_days 가 지났거나 읽은 적이 없으면 고른다.

    Args:
        topics: 지켜볼 주제 목록.
        read_days: 주제 id -> 마지막으로 읽은 날 YYYY-MM-DD.
        today: 오늘 날짜 YYYY-MM-DD.
    """
    now = date.fromisoformat(today)
    return [
        topic
        for topic in topics
        if topic.id not in read_days
        or (now - date.fromisoformat(read_days[topic.id])).days >= topic.every_days
    ]


def _outlet_count(headlines: Sequence[Headline]) -> int:
    """서로 다른 매체 수. 「가나뉴스」와 「가나뉴스TV」처럼 앞이 같은 이름은 한 곳으로 센다."""
    names = {re.sub(r"\s+", "", head.outlet).lower() for head in headlines} - {""}
    kept: list[str] = []
    for name in sorted(names, key=len):
        if not name.startswith(tuple(kept)):
            kept.append(name)
    return len(kept)


def _last_sent(topic: Topic, sent: Sequence[str]) -> dict[str, str]:
    """이 주제를 알린 마지막 날. 낱말 -> YYYY-MM-DD. 날짜가 없는 옛 id 는 버린다."""
    found: dict[str, str] = {}
    prefix = f"news:{topic.id}:"
    for change_id in sent:
        if not change_id.startswith(prefix):
            continue
        word, _, day = change_id[len(prefix) :].rpartition(":")
        if word and _DAY.fullmatch(day):
            found[word] = max(day, found.get(word, ""))
    return found


def _matches(topic: Topic, head: Headline, now: date) -> bool:
    """최근 기사이고 묶음마다 낱말이 있으며 빼는 낱말이 없으면 True.

    매일 읽는 주제는 7일, 드물게 읽는 주제는 하루 늦게 돌아도 빠지지 않게 그만큼 더 본다.
    """
    if head.published is None:
        return False
    window = WINDOW_DAYS + topic.every_days - 1
    if not 0 <= (now - date.fromisoformat(head.published)).days <= window:
        return False
    title = head.title.lower()
    if any(word.lower() in title for word in topic.skip):
        return False
    return all(any(word.lower() in title for word in group) for group in topic.must)


def topic_changes(
    topic: Topic, headlines: Sequence[Headline], today: str, sent: Sequence[str] = ()
) -> list[Change]:
    """최근 기사 가운데 같은 낱말을 매체 2곳 이상이 다룬 것이 있으면 한 줄 변화.

    「확정」을 알린 뒤에도 「접수」는 다시 알려야 하므로 must 마지막 묶음의 낱말별로 센다.
    같은 낱말은 7일에 한 번만 알리고, 이미 알린 날보다 먼저 나온 기사는 다시 세지 않는다.

    Args:
        topic: 지켜보는 주제(must · skip).
        headlines: 읽은 기사 목록.
        today: 오늘 날짜 YYYY-MM-DD.
        sent: 이미 메일로 알린 변화 id.

    Returns:
        변화 0개 또는 1개. id 는 news:주제:낱말:알린 날.
    """
    now = date.fromisoformat(today)
    hits = [head for head in headlines if _matches(topic, head, now)]
    last = _last_sent(topic, sent)
    topic_day = max(last.values(), default="")
    best: tuple[int, str, list[Headline]] | None = None
    for word in topic.must[-1] if topic.must else ():
        word_day = last.get(word, "")
        if word_day and (now - date.fromisoformat(word_day)).days < WINDOW_DAYS:
            continue
        rows = [
            head
            for head in hits
            if word.lower() in head.title.lower()
            and (head.published or "") > word_day
            and (head.published or "") >= topic_day
        ]
        count = _outlet_count(rows)
        if count >= MIN_OUTLETS and (best is None or count > best[0]):
            best = (count, word, rows)
    if best is None:
        return []
    _, word, rows = best
    latest = max(rows, key=lambda head: (head.published or "", head.url))
    return [
        Change(
            id=f"news:{topic.id}:{word}:{today}",
            kind="제도",
            text=f"{topic.title}: {latest.title}. 공식 공고를 확인하세요",
            url=latest.url,
        )
    ]


def fetch_news(
    topics: Sequence[Topic], today: str, sent: Sequence[str] = ()
) -> tuple[list[Change], list[Exception], list[str]]:
    """주제마다 RSS 를 읽어 달라진 점을 낸다. 한 주제가 실패해도 나머지는 계속 읽는다.

    Args:
        topics: 지켜볼 주제 목록.
        today: 오늘 날짜 YYYY-MM-DD.
        sent: 이미 메일로 알린 변화 id.

    Returns:
        (읽은 주제의 변화 목록, 실패한 주제의 오류 목록, 읽은 주제 id).
    """
    changes: list[Change] = []
    errors: list[Exception] = []
    read: list[str] = []
    for topic in topics:
        try:
            headlines = parse_news(fetch_rss(topic.query))
        except NewsError as error:
            errors.append(NewsError(f"{topic.id}: {error}"))
            continue
        read.append(topic.id)
        changes += topic_changes(topic, headlines, today, sent)
    return changes, errors, read
