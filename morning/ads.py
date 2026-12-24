"""광고 글인지 가린다. 고지가 부정문이면 고지로 세지 않는다."""

import re
from collections.abc import Iterator

from morning.types import Post

# 고지 낱말. 바로 뒤 문장이 부정이면 세지 않는다.
_DISCLOSURE = (
    re.compile(r"협찬"),
    re.compile(r"(?<!서비스로 )제공\s?받(?:아|은|았)"),
    re.compile(r"원고료"),
    re.compile(r"소정의\s?수수료"),
    re.compile(r"체험단"),
    re.compile(r"파트너스\s?활동"),
    re.compile(r"제휴\s?(?:수수료|마케팅)"),
    re.compile(r"광고\s?(?:포함|글|게시물)"),
)
_REFERRAL = re.compile(
    r"(?:추천인|레퍼럴|리퍼럴)(?:\s?(?:코드|아이디|ID|번호)?\s*[:：]?\s*[A-Za-z0-9]{3,}"
    r"|[^\n]{0,15}?(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{8,})"
)
# 업체가 직접 쓴 글: 가게 낱말과 전화번호가 함께 있거나, 소개 문장이 있다.
_SHOP_WORDS = re.compile(r"저희\s?(?:매장|\S{0,8}점)|예약\s?문의|시공\s?문의")
_PHONE = re.compile(r"0\d{1,2}[-. ]?\d{3,4}[-. ]?\d{4}")
_SHOP_INTRO = re.compile(r"안녕하세요[^\n]{0,20}전문점입니다")
_NEGATION = re.compile(r"없|아님|아니|않|받지")
_SENTENCE_END = re.compile(r"[.!?\n。]")


def _disclosures(text: str) -> Iterator[bool]:
    """고지 낱말마다, 뒤 문장이 부정이 아니면 True 를 낸다."""
    for pattern in _DISCLOSURE:
        for m in pattern.finditer(text):
            rest = _SENTENCE_END.split(text[m.end() :], maxsplit=1)[0][:12]
            yield not _NEGATION.search(rest)


def is_ad(post: Post) -> bool:
    """협찬·원고료·추천인 코드·업체 직접 글 중 하나라도 있으면 광고로 본다."""
    text = f"{post.title}\n{post.text}"
    if any(_disclosures(text)):
        return True
    if _REFERRAL.search(text):
        return True
    if _SHOP_INTRO.search(text):
        return True
    return bool(_SHOP_WORDS.search(text) and _PHONE.search(text))
