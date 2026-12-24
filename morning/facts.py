"""후기 한 편에서 업체·가격·시간·불만·폐업 사실을 뽑는다. 애매하면 비워 둔다."""

import re
from collections.abc import Sequence
from dataclasses import replace

from morning.ads import is_ad
from morning.extract import find_hours, find_prices
from morning.types import Fact, Post, Shop

# 불만은 문장 단위로 본다. 부정·칭찬 문장은 불만으로 세지 않는다.
_COMPLAINT = re.compile(
    r"기포(?:가|이|도|은|는)?\s?(?:생|남|있|올라|발생|보)|들뜸|들떴|들떠|"
    r"재시공\s?(?:을|이|받|요청|해야|해\s?달라|했|하게|해서)|"
    r"환불|불친절|불만|실망|짜증|"
    r"연락(?:이)?\s?(?:두절|안\s?(?:돼|되|받)|끊)"
)
# 차나 테슬라에 대한 불만을 업체 불만으로 세지 않는다. 기포와 들뜸은 그 자체로 필름 이야기다.
_ABOUT_TINT = re.compile(r"틴팅|썬팅|선팅|필름|시공|업체|사장|매장|기포|들뜸|들떴|들떠")
_ABOUT_CAR = re.compile(r"테슬라|도장|단차|고객센터|인도장|보조금")
_NEGATION = re.compile(r"없|않|아니|아님")
# 생길 수 있다는 안내, 보증 약속, 다른 업체 이야기는 이 업체에 대한 불만이 아니다.
_NOT_HAPPENED = re.compile(
    r"수\s?(?:도\s?)?있|(?:생기|있으|나|되|하)면|무상|보증|안내|걱정|혹시|"
    r"다른\s?(?:업체|곳|데|매장)|예전|지난번|이전\s?차"
)
_ELSEWHERE = re.compile(r"가려던|가려고\s?했던|다른\s?(?:업체|곳|데|매장)")
_SOME_DAYS = re.compile(r"[월화수목금토일]요일|주말|평일|공휴일|당일|오늘|내일|이번\s?주|소문")
_SENTENCE_SPLIT = re.compile(r"[.!?\n。,]+")
_CLOSED = re.compile(r"폐업|영업\s?종료|예약을?\s?받지\s?않|예약\s?불가")


def _norm(text: str) -> str:
    """대소문자와 띄어쓰기를 무시하는 비교용 문자열."""
    return re.sub(r"\s+", "", text).lower()


def _mention_count(hay: str, shop: Shop) -> int:
    """업체 이름과 별칭이 글에 나온 횟수. 긴 이름을 먼저 맞춘다."""
    names = sorted(
        {_norm(n) for n in (shop.name, *shop.aliases) if _norm(n)}, key=len, reverse=True
    )
    if not names:
        return 0
    return len(re.findall("|".join(re.escape(n) for n in names), hay))


def _pick_shop(post: Post, shops: Sequence[Shop]) -> Shop | None:
    """제목에 나온 업체가 우선이고, 없으면 글에서 가장 많이 나온 업체. 동률이면 None."""
    title, whole = _norm(post.title), _norm(f"{post.title}\n{post.text}")
    in_title = [s for s in shops if _mention_count(title, s) > 0]
    pool = in_title or [s for s in shops if _mention_count(whole, s) > 0]
    if not pool:
        return None
    scores = {s.id: _mention_count(whole, s) for s in pool}
    top = max(scores.values())
    winners = [s for s in pool if scores[s.id] == top]
    return winners[0] if len(winners) == 1 else None


def _own_post(post: Post, shop: Shop) -> bool:
    """업체가 「저희 ○○」이라고 자기 이름을 부르며 쓴 글이면 True."""
    text = _norm(f"{post.title}\n{post.text}")
    return any(f"저희{_norm(n)}" in text for n in (shop.name, *shop.aliases) if _norm(n))


def is_complaint(post: Post) -> bool:
    """불만 낱말이 부정이 아닌 문장에 있으면 True."""
    for sentence in _SENTENCE_SPLIT.split(f"{post.title}\n{post.text}"):
        if (
            _COMPLAINT.search(sentence)
            and _ABOUT_TINT.search(sentence)
            and not _ABOUT_CAR.search(sentence)
            and not _NEGATION.search(sentence)
            and not _NOT_HAPPENED.search(sentence)
        ):
            return True
    return False


def _from_shop(post: Post, shop: Shop) -> Post:
    """제목에 업체가 없으면 업체가 처음 나온 줄부터만 남긴다. 그 앞은 다른 업체 이야기일 수 있다."""
    if _mention_count(_norm(post.title), shop):
        return post
    lines = post.text.splitlines()
    first = next((i for i, line in enumerate(lines) if _mention_count(_norm(line), shop)), 0)
    return replace(post, text="\n".join(lines[first:]))


def _closed(post: Post, shop: Shop) -> bool:
    """이 업체 이름과 폐업·예약 중단이 한 문장에 있을 때만 True."""
    for sentence in _SENTENCE_SPLIT.split(f"{post.title}\n{post.text}"):
        if not _CLOSED.search(sentence) or not _mention_count(_norm(sentence), shop):
            continue
        rest = _CLOSED.sub(" ", sentence)
        if not any(p.search(rest) for p in (_NEGATION, _SOME_DAYS, _ELSEWHERE)):
            return True
    return False


def to_fact(post: Post, shops: Sequence[Shop]) -> Fact | None:
    """업체가 정해지지 않으면 None. 나머지 값은 글에서 확인된 것만 채운다."""
    shop = _pick_shop(post, shops)
    if shop is None:
        return None
    prices = find_prices(post.text)
    single = prices[0] if len(prices) == 1 else None
    return Fact(
        url=post.url,
        published=post.published,
        shop=shop.id,
        price_won=single.won if single else None,
        vat=single.vat if single else "모름",
        hours=find_hours(post.text),
        ad=is_ad(post) or _own_post(post, shop),
        complaint=is_complaint(_from_shop(post, shop)),
        closed=_closed(post, shop),
    )
