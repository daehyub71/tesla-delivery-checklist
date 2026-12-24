"""상품 이름으로 매트 풀세트인지 가린다. 확인할 수 없으면 「모름」으로 둔다."""

import re
from dataclasses import dataclass
from typing import Literal

Verdict = Literal["맞음", "아님", "모름"]

_JUNIPER = re.compile(r"[주쥬]니퍼|juniper", re.I)
_LONG_BODY = re.compile(r"(?:모델|model)\s?Y\s?L\b|롱바디|[67]인승\s?(?:전용|용)", re.I)
_PARTS = {
    "바닥": re.compile(r"바닥\s?매트|발\s?매트|카\s?매트|플로어\s?매트|floor", re.I),
    "트렁크": re.compile(r"트렁크|카고|trunk", re.I),
    "프렁크": re.compile(r"프렁크|(?:프론트|앞뒤)\s?(?:리어\s)?트렁크|frunk", re.I),
}
# 쇼핑몰은 고른 옵션을 이름 맨 끝에 붙인다. 앞의 「풀세트」보다 이것이 실제 상품이다.
_SINGLE_TAIL = re.compile(
    r"(?:(?:프렁크|트렁크|등받이)\s?매트\s?(?:하단|하부)?|매트\s?\d\s?개|1P\S*(?:\s\S+){0,2}"
    r"|\b\d{1,2}\s(?:Trunk|Frunk|Floor|Backrest|Rear)\b.*|\d{1,2}\sTesla\s.*|\b6PCS\sTrunk.*)$",
    re.I,
)
_FULL_TAIL = re.compile(r"(?:full\s?s\w*|풀\s?세트)$", re.I)
_CUT_TAIL = re.compile(r"\s\d{1,2}(?:\sFor)?$|\sFor$")


@dataclass(frozen=True)
class Judgement:
    """판정과 이유."""

    verdict: Verdict
    reason: str


def judge_mat(name: str) -> Judgement:
    """신형 모델 Y용 바닥·트렁크·프렁크 풀세트인지 판정한다."""
    text = re.sub(r"\s+", " ", name).strip()
    if "중고" in text:
        return Judgement("아님", "중고")
    if not _JUNIPER.search(text):
        return Judgement("아님", "신형 모델 Y용이라는 말이 없음")
    if _LONG_BODY.search(text):
        return Judgement("아님", "모델 Y L용")
    if re.search(r"모델\s?3\S*(?:\s\S+)?$", text):
        return Judgement("아님", "모델 3 옵션")
    if re.search(r"\bRHD", text):
        return Judgement("아님", "오른쪽 운전석용")
    body = re.sub(r"(?:4종\s)?풀세트\s4종\s풀세트\s매트$", "", text)
    missing = [part for part, rule in _PARTS.items() if not rule.search(body)]
    tail = _SINGLE_TAIL.search(text)
    if tail and not _FULL_TAIL.search(text):
        # 끝의 부위가 이름에 한 번만 나오면 옵션이 아니라 구성을 나열한 것이다
        part = next((p for p in ("프렁크", "트렁크") if tail[0].startswith(p)), "")
        if not part or text.count(part) > 1:
            return Judgement("아님", "끝에 붙은 옵션이 한 부위")
    if "바닥" in missing and len(missing) == 1:
        return Judgement("아님", "바닥 매트가 없음")
    if missing:
        return Judgement("모름", f"{', '.join(missing)} 확인 안 됨")
    if _CUT_TAIL.search(text):
        return Judgement("모름", "옵션 이름이 잘림")
    return Judgement("맞음", "세 부위 모두 이름에 있음")
