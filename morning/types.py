"""아침 작업 모듈이 주고받는 자료 형식."""

from dataclasses import dataclass, field
from typing import Literal

Source = Literal["후기", "가격", "기록", "제도"]
ChangeKind = Literal["가격", "최저가", "추천 바꾸기", "새 후보", "새 업체", "제도"]


@dataclass(frozen=True)
class Post:
    """읽은 후기 한 편. 본문은 메모리에만 두고 저장하지 않는다."""

    url: str
    title: str
    text: str
    published: str | None  # YYYY-MM-DD, 모르면 None


@dataclass(frozen=True)
class Fact:
    """후기 한 편에서 뽑아 저장하는 사실."""

    url: str
    published: str | None
    shop: str  # Shop.id
    price_won: int | None
    vat: str  # 별도 · 모름
    hours: tuple[int, int] | None
    ad: bool
    complaint: bool
    closed: bool


@dataclass(frozen=True)
class Offer:
    """가격 비교 목록의 상품 한 줄."""

    key: str  # 판매처와 상품 번호. 날마다 같은 상품을 알아보는 값
    name: str
    price_won: int
    shipping_won: int
    overseas: bool
    url: str

    @property
    def total_won(self) -> int:
        """배송비를 더한 실제 낼 값."""
        return self.price_won + self.shipping_won


@dataclass(frozen=True)
class Shop:
    """지켜보는 업체. 실제 값은 저장소 밖 설정에만 있다."""

    id: str
    name: str
    aliases: tuple[str, ...]
    role: Literal["추천", "대안", "그 외"]
    price_won: int | None = None
    vat: Literal["별도", "모름"] = "모름"


@dataclass(frozen=True)
class Item:
    """사려는 물건. registered 는 구성을 확인한 상품의 key 와 표시 이름."""

    id: str
    title: str
    queries: tuple[str, ...]
    registered: dict[str, str] = field(default_factory=dict)
    naver: dict[str, str] = field(default_factory=dict)  # 네이버 nv_mid -> 검색어


@dataclass(frozen=True)
class Topic:
    """지켜보는 제도 소식 하나. must 는 묶음마다 낱말이 하나씩 제목에 있어야 한다."""

    id: str
    title: str
    query: str
    must: tuple[tuple[str, ...], ...]
    skip: tuple[str, ...] = ()  # 제목에 하나라도 있으면 뺀다
    every_days: int = 1  # 며칠마다 읽는지. 법령처럼 천천히 바뀌는 것은 7


@dataclass(frozen=True)
class Sighting:
    """후기에 붙은 지도에서 본 업체. 등록하지 않은 업체를 찾는 데 쓴다."""

    url: str
    author: str
    name: str
    published: str | None
    ad: bool
    complaint: bool


@dataclass(frozen=True)
class Change:
    """메일로 알릴 달라진 점. id 가 같으면 다시 보내지 않는다."""

    id: str
    kind: ChangeKind
    text: str
    url: str = ""


@dataclass(frozen=True)
class Config:
    """저장소 밖 config.json."""

    review_queries: tuple[str, ...]
    shops: tuple[Shop, ...]
    items: tuple[Item, ...]
    topics: tuple[Topic, ...] = ()
    tint_areas: tuple[str, ...] = ()  # 새 업체를 찾을 주소 낱말. 비면 찾지 않는다


@dataclass
class State:
    """저장소 밖 state.json. 날짜는 모두 YYYY-MM-DD."""

    seen_urls: list[str] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    prices: dict[str, dict[str, dict[str, int]]] = field(default_factory=dict)
    # prices[물건 id][날짜][상품 key] = 배송비 포함 가격
    done: dict[str, str] = field(default_factory=dict)  # "틴팅" 또는 물건 id -> 멈춘 날
    done_site: list[str] = field(default_factory=list)  # done 가운데 내 사이트 기록에서 온 것
    failed_days: dict[str, list[str]] = field(default_factory=dict)  # Source -> 이어서 실패한 날
    failure_mailed: list[str] = field(default_factory=list)  # 이번 고장을 이미 알린 Source
    last_ok: dict[str, str] = field(default_factory=dict)
    sightings: list[Sighting] = field(default_factory=list)
    unread: dict[str, int] = field(default_factory=dict)  # 본문을 못 읽은 주소 -> 횟수
    topic_ok: dict[str, str] = field(default_factory=dict)  # 제도 주제 id -> 마지막으로 읽은 날
    sent: list[str] = field(default_factory=list)  # 보낸 Change.id
