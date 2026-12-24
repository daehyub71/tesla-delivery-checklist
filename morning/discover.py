"""후기 본문의 네이버 지도 카드에서 등록하지 않은 틴팅 업체를 찾는다. 판정은 모두 규칙으로 한다."""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from urllib.parse import urlsplit

from morning.ads import is_ad
from morning.facts import _norm, is_complaint
from morning.types import Change, Post, Shop, Sighting

WINDOW_DAYS = 180  # 이보다 오래된 후기 카드는 세지 않는다
MIN_AUTHORS = 3  # 서로 다른 차주가 이 명 이상이어야 알린다
MIN_COMPLAINTS = 2  # 불만을 적은 글쓴이가 이 명 이상이면 알리지 않는다
AD_SHOPS = 3  # 한 글에 이보다 많은 업체가 나오면 업체 광고 글로 본다
MAX_NAME = 40
_ADDRESS = re.compile(r"^(?:경기도|서울특별시|인천광역시|경기|서울|인천)\s+.*[시구].*\d")
_MAP_LINK = re.compile(r"^(?:https?://)?map\.naver\.com\S*$")  # 주소 없이 링크만 보이는 카드
_KEYWORD = re.compile(
    r"틴팅|썬팅|선팅|윈도우필름|3M|레이노|루마|후퍼옵틱|솔라가드|카케어|신차패키지|오토"
)
_BAD_NAME = ("이 장소의 다른 글", "이 블로그의 체크인", "© NAVER Corp.")
_ZERO_WIDTH = "\u200b"
_BLOG_AUTHOR = re.compile(r"blog\.naver\.com/([^/?#]+)/")


def _sha8(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


def _author(url: str) -> str:
    """블로그 아이디. 블로그가 아니면 호스트 이름."""
    found = _BLOG_AUTHOR.search(url)
    if found:
        return found.group(1)
    return urlsplit(url).hostname or ""


def _lines(text: str) -> list[str]:
    """빈 줄과 zero-width space 만 있는 줄을 뺀 줄 목록."""
    cleaned = (line.replace(_ZERO_WIDTH, "").strip() for line in text.splitlines())
    return [line for line in cleaned if line]


def _bad_name(name: str) -> bool:
    return (
        len(name) > MAX_NAME
        or name.endswith(("…", "..."))
        or any(phrase in name for phrase in _BAD_NAME)
    )


def _registered(name: str, shops: Sequence[Shop]) -> bool:
    """이미 등록한 업체인지. 이름이나 별칭이 서로 포함되면 같은 곳으로 본다."""
    key = _norm(name)
    known = [_norm(n) for shop in shops for n in (shop.name, *shop.aliases)]
    return any(k in key or key in k for k in known if k)


def _complains(post: Post, lines: Sequence[str], key: str, card: int) -> bool:
    """이 업체를 두고 한 불만이 있는지.

    카드보다 앞에서 업체를 소개했으면 그 앞은 다른 업체 이야기로 보고 뺀다.
    """
    first = next((i for i, line in enumerate(lines[:card]) if key in _norm(line)), None)
    if first is None or key in _norm(post.title):
        return is_complaint(post)
    return is_complaint(replace(post, text="\n".join(lines[first:])))


def keep_sightings(
    sightings: Sequence[Sighting], shops: Sequence[Shop], today: str
) -> list[Sighting]:
    """그 뒤에 등록한 업체와 180일이 지난 기록을 버린다. 검토한 곳을 다시 알리지 않는다."""
    now = date.fromisoformat(today)
    return [
        s
        for s in sightings
        if s.published is not None
        and (now - date.fromisoformat(s.published)).days <= WINDOW_DAYS
        and not _registered(s.name, shops)
    ]


def find_sightings(post: Post, areas: Sequence[str], shops: Sequence[Shop]) -> list[Sighting]:
    """글의 지도 카드(상호 줄 다음 주소 줄 또는 지도 링크 줄)에서 등록하지 않은 업체를 찾는다.

    Args:
        post: 읽은 후기 한 편.
        areas: 주소에 들어가야 하는 지역 낱말(하나라도 있으면 된다).
            주소가 없는 카드는 상호에 있어야 한다.
        shops: 이미 등록한 업체. 이름이나 별칭이 겹치면 뺀다.

    Returns:
        찾은 업체 목록. 한 글에서 같은 업체는 한 번만 낸다.
    """
    if "테슬라" not in post.title and "테슬라" not in post.text:
        return []
    lines = _lines(post.text)
    found: dict[str, tuple[str, int]] = {}  # 정규화 이름 -> (원래 이름, 카드 줄)
    for index, (name, address) in enumerate(zip(lines, lines[1:], strict=False)):
        if _ADDRESS.match(address):
            place = address
        elif _MAP_LINK.match(address):
            place = name
        else:
            continue
        if not any(area in place for area in areas):
            continue
        if not (_KEYWORD.search(name) or _KEYWORD.search(address)):
            continue
        if _bad_name(name):
            continue
        key = _norm(name)
        if not key or _registered(name, shops):
            continue
        found.setdefault(key, (name, index))
    ad = is_ad(post) or len(found) >= AD_SHOPS
    author = _author(post.url)
    return [
        Sighting(
            url=post.url,
            author=author,
            name=name,
            published=post.published,
            ad=ad,
            complaint=_complains(post, lines, key, card),
        )
        for key, (name, card) in found.items()
    ]


def new_shop_changes(sightings: Sequence[Sighting], today: str) -> list[Change]:
    """최근 180일 안에서 광고가 아닌 차주 3명 이상이 같은 업체를 쓰면 알린다.

    불만을 적은 글쓴이가 2명 이상이면 알리지 않고, 1명이면 그 사실을 함께 적는다.

    Args:
        sightings: 지금까지 찾은 업체 카드.
        today: 오늘 날짜 YYYY-MM-DD.

    Returns:
        새 업체 변화 목록. id 는 업체 이름으로 정해져 글이 늘어도 한 번만 알린다.
    """
    now = date.fromisoformat(today)
    groups: dict[str, list[Sighting]] = {}
    for sighting in sightings:
        if sighting.ad or sighting.published is None:
            continue
        age = (now - date.fromisoformat(sighting.published)).days
        if not 0 <= age <= WINDOW_DAYS:
            continue
        groups.setdefault(_norm(sighting.name), []).append(sighting)
    changes: list[Change] = []
    for key, rows in groups.items():
        authors = {row.author for row in rows}
        unhappy = {row.author for row in rows if row.complaint}
        if len(authors) < MIN_AUTHORS or len(unhappy) >= MIN_COMPLAINTS:
            continue
        note = " 불만 글도 1편 있습니다." if unhappy else ""
        latest = max(rows, key=lambda row: (row.published or "", row.url))
        changes.append(
            Change(
                id=f"tint:새업체:{_sha8(key)}",
                kind="새 업체",
                text=(
                    f"{latest.name}: 광고가 아닌 차주 {len(authors)}명이 후기를 남겼습니다.{note} "
                    "지금 추천과 견줘 보세요"
                ),
                url=latest.url,
            )
        )
    return changes
