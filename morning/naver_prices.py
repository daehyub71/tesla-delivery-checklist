"""네이버 검색 결과에서 상품 가격을 읽는다. 상품 링크는 열지 않는다. 같은 검색어는 한 번만 연다."""

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from morning.prices import PriceError, row_count, run_ego_script
from morning.types import Offer

REQUEST_GAP_MS = 3_000  # 검색 요청 사이 간격 (밀리초), 3초 이상
_WON = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3})+\s*원")
_SHIPPING = re.compile(r"배송비\s*(?:(무료)|(\d[\d,]*)\s*원)")
_EXTRA_FEE = re.compile(
    r"(?:(?:제주|도서\s*산간)\s*)?(?:추가|제주|도서\s*산간)\s*배송비\s*[\d,]+\s*원"
)
_NOT_PRICE = re.compile(  # 일부만 받는 값, 적립금, 할부금은 낼 값이 아니다
    r"[\d,]+\s*원\s*최대\s*할인가|최대\s*[\d,]+\s*원\s*(?:포인트\s*)?(?:적립|할인)"
    r"|[\d,]+\s*원\s*(?:포인트\s*)?적립|월\s*[\d,]+\s*원"
)
_SALE_BEFORE = "할인 전"
_SALE_LABEL = "판매가"

# 브라우저에서 돌릴 스크립트. 값은 모두 json.dumps 로 끼워 넣는다.
_TEMPLATE = """\
const fs = await import("node:fs/promises");
const SPACE = __SPACE__;
const OUT = __OUT__;
const SEARCHES = __SEARCHES__;
const GAP_MS = __GAP__;
const task = await createTaskSpace(SPACE);
try {
  const page = task.page("p1");
  const results = [];
  for (let i = 0; i < SEARCHES.length; i++) {
    if (i > 0) await new Promise((resolve) => setTimeout(resolve, GAP_MS));
    const { q, mids } = SEARCHES[i];
    await page.goto("https://search.naver.com/search.naver?query=" + encodeURIComponent(q));
    const hasLink = () => document.querySelector('a[href*="nv_mid="]') !== null;
    await page.waitForFunction(hasLink, undefined, { timeout: 15000 }).catch(() => {});
    const links = await page.evaluate(() =>
      [...document.querySelectorAll('a[href*="nv_mid="]')].map((a) => {
        const m = /nv_mid=(\\d+)/.exec(a.href);
        const card = a.closest("li") || (a.parentElement && a.parentElement.parentElement);
        const box = card || a.parentElement;
        const mids = new Set(
          [...(box ? box.querySelectorAll('a[href*="nv_mid="]') : [])].map(
            (x) => (/nv_mid=(\\d+)/.exec(x.href) || [])[1],
          ),
        );
        // 여러 상품을 묶은 상자는 어느 값이 이 상품 것인지 알 수 없다
        const text = box && mids.size === 1 ? box.innerText : "";
        return { mid: m ? m[1] : "", href: a.href, text };
      }),
    );
    const items = [];
    for (const mid of mids) {
      const found = links.find((x) => x.mid === mid && x.text);
      if (found) items.push({ mid, href: found.href, text: found.text });
    }
    results.push({ q, items });
  }
  await fs.writeFile(OUT, JSON.stringify(results, null, 2), "utf8");
  const rows = results.reduce((n, r) => n + r.items.length, 0);
  console.log(JSON.stringify({ ok: true, queries: results.length, rows }));
} finally {
  await task.finish({ keep: [] });
}
"""


def _searches(naver: Mapping[str, str]) -> list[dict[str, Any]]:
    """검색어마다 한 번만 열도록 묶는다. 순서는 처음 나온 대로."""
    grouped: dict[str, list[str]] = {}
    for mid, query in naver.items():
        grouped.setdefault(query, []).append(mid)
    return [{"q": q, "mids": mids} for q, mids in grouped.items()]


def build_naver_script(searches: Sequence[Mapping[str, Any]], out_path: Path, space: str) -> str:
    """검색어마다 상품 카드 글을 모아 out_path 에 쓰는 JS 를 만든다.

    Args:
        searches: {"q": 검색어, "mids": [nv_mid, ...]} 목록.
        out_path: 결과 JSON 을 쓸 경로.
        space: ego-browser 작업 공간 이름.

    Returns:
        ``ego-browser nodejs`` 표준 입력으로 넣을 스크립트.
    """
    return (
        _TEMPLATE.replace("__SPACE__", json.dumps(space))
        .replace("__OUT__", json.dumps(str(out_path)))
        .replace("__SEARCHES__", json.dumps(list(searches), ensure_ascii=False))
        .replace("__GAP__", str(REQUEST_GAP_MS))
    )


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _card_offer(mid: str, href: str, text: str) -> Offer | None:
    """카드 글 한 장을 Offer 로. 「할인 전」이 있으면 그 다음 값이 실제 낼 값이다."""
    body = _NOT_PRICE.sub(" ", _EXTRA_FEE.sub(" ", _clean(text)))
    found = _SHIPPING.search(body)
    if found is None:
        return None
    shipping = 0 if found.group(1) else int(found.group(2).replace(",", ""))
    head = body[: found.start()]
    prices = [int(re.sub(r"\D", "", m.group(0))) for m in _WON.finditer(head)]
    if not prices:
        return None
    cuts = [m.start() for m in _WON.finditer(head)]
    cuts += [head.find(label) for label in (_SALE_BEFORE, _SALE_LABEL) if label in head]
    name = head[: min(cuts)].strip() if cuts else head.strip()
    if not name:
        return None
    price = prices[1] if _SALE_BEFORE in head and len(prices) >= 2 else prices[0]
    return Offer(
        key=f"naver:{mid}",
        name=name,
        price_won=price,
        shipping_won=shipping,
        overseas=name.startswith("해외"),
        url=href,
    )


def parse_naver_offers(raw: str) -> list[Offer]:
    """결과 JSON 에서 낼 값이 정해지는 카드만 가려낸다. 같은 key 는 가장 싼 것 하나.

    Args:
        raw: build_naver_script 가 쓴 결과 JSON 문자열.

    Returns:
        처음 나온 순서대로 정리한 상품 목록.
    """
    best: dict[str, Offer] = {}
    for block in json.loads(raw):
        for item in block.get("items", []):
            offer = _card_offer(
                str(item.get("mid", "")), str(item.get("href", "")), str(item.get("text", ""))
            )
            if offer is None:
                continue
            current = best.get(offer.key)
            if current is None or offer.total_won < current.total_won:
                best[offer.key] = offer
    return list(best.values())


def fetch_naver(naver: Mapping[str, str], timeout: float | None = None) -> list[Offer]:
    """네이버 검색을 돌려 등록 상품의 가격을 얻는다. 비어 있으면 브라우저를 열지 않는다.

    Args:
        naver: nv_mid 숫자 → 검색어 사전.
        timeout: 전체 제한 시간(초). 없으면 검색어 수에 맞춰 잡는다.

    Returns:
        가격을 읽은 상품 목록.

    Raises:
        PriceError: 실행 실패, 시간 초과, 결과 파일 없음, 상품 줄이 0개인 경우.
    """
    if not naver:
        return []
    searches = _searches(naver)
    limit = timeout if timeout is not None else 90 + 40 * len(searches)
    raw = run_ego_script(
        lambda out, space: build_naver_script(searches, out, space), limit, "tesla-naver"
    )
    if row_count(raw) == 0:
        raise PriceError("네이버 상품 줄이 0개")
    return parse_naver_offers(raw)
