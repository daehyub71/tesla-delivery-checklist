"""다나와 검색 결과에서 상품 가격을 읽는다. 상품 링크는 열지 않는다(쿠팡으로 이어진다)."""

import hashlib
import json
import re
import subprocess
import tempfile
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from morning.types import Offer

REQUEST_GAP_MS = 10_500  # 검색 요청 사이 간격 (밀리초)
_PRICE = re.compile(r"\d{1,3}(?:,\d{3})+\s*원")
_SHIPPING_FEE = re.compile(r"배송비\s*(\d[\d,]*)\s*원")
_SHIPPING_ANY = re.compile(r"배송비\s*\d[\d,]*\s*원")
_FREE_SHIPPING = re.compile(r"(?<!유/)무료배송")  # 「유/무료배송」은 낼 값을 알 수 없다
_EXTRA_FEE = re.compile(r"(?:추가|제주|도서산간)\s*배송비\s*[\d,]+\s*원")
_NOT_FOR_ALL = re.compile(  # 정가나 일부만 받는 할인가
    r"(?:정가|(?:카드|회원|쿠폰|멤버십)\s*(?:할인가|할인|가|적용가)?)\s*[\d,]+\s*원"
)

# 브라우저에서 돌릴 스크립트. 값은 모두 json.dumps 로 끼워 넣는다.
_TEMPLATE = """\
const fs = await import("node:fs/promises");
const SPACE = __SPACE__;
const OUT = __OUT__;
const QUERIES = __QUERIES__;
const GAP_MS = __GAP__;
const task = await createTaskSpace(SPACE);
try {
  const page = task.page("p1");
  const results = [];
  for (let i = 0; i < QUERIES.length; i++) {
    if (i > 0) await new Promise((resolve) => setTimeout(resolve, GAP_MS));
    const q = QUERIES[i];
    await page.goto("https://search.danawa.com/?query=" + encodeURIComponent(q) + "&limit=40");
    const hasRow = () => document.querySelector("li.border-b a.font-bold") !== null;
    await page.waitForFunction(hasRow, undefined, { timeout: 15000 }).catch(() => {});
    const items = await page.evaluate(() =>
      [...document.querySelectorAll("li")]
        .filter((li) => li.classList.contains("border-b") && li.querySelector("a.font-bold"))
        .map((li) => {
          const a = li.querySelector("a.font-bold");
          return { name: a.textContent.trim(), href: a.href, text: li.innerText };
        }),
    );
    results.push({ q, items });
  }
  await fs.writeFile(OUT, JSON.stringify(results, null, 2), "utf8");
  const rows = results.reduce((n, r) => n + r.items.length, 0);
  console.log(JSON.stringify({ ok: true, queries: results.length, rows }));
} finally {
  await task.finish({ keep: [] });
}
"""


class PriceError(RuntimeError):
    """가격을 읽지 못했다. 메시지에는 실패 종류만 담는다."""


def build_script(queries: Sequence[str], out_path: Path, space: str) -> str:
    """검색어마다 다나와 검색 결과 상품 줄을 모아 out_path 에 쓰는 JS 를 만든다.

    Args:
        queries: 검색어 목록.
        out_path: 결과 JSON 을 쓸 경로.
        space: ego-browser 작업 공간 이름.

    Returns:
        ``ego-browser nodejs`` 표준 입력으로 넣을 스크립트.
    """
    return (
        _TEMPLATE.replace("__SPACE__", json.dumps(space))
        .replace("__OUT__", json.dumps(str(out_path)))
        .replace("__QUERIES__", json.dumps(list(queries)))
        .replace("__GAP__", str(REQUEST_GAP_MS))
    )


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _price(text: str) -> int | None:
    """배송비 글자를 빼고 첫 가격을 원 단위로 돌려준다."""
    rest = _NOT_FOR_ALL.sub(" ", _SHIPPING_ANY.sub(" ", text))
    match = _PRICE.search(rest)
    if match is None:
        return None
    return int(re.sub(r"\D", "", match.group(0)))


def _shipping(text: str) -> int | None:
    """배송비를 돌려준다. 금액이 적혀 있으면 그 값, 무료배송이면 0, 말이 없으면 None."""
    text = _EXTRA_FEE.sub(" ", text)
    fee = _SHIPPING_FEE.search(text)
    if fee is not None:
        return int(fee.group(1).replace(",", ""))
    if _FREE_SHIPPING.search(text):
        return 0
    return None


def _key(href: str, name: str) -> str | None:
    """판매처·상품 번호·이름 해시로 만든 날마다 같은 상품 키."""
    query = parse_qs(urlsplit(href).query)
    seller = query.get("cmpny_c", [""])[0]
    product = query.get("link_prod_c", [""])[0]
    if not seller or not product:
        return None
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    return f"{seller}:{product}:{digest}"


def _to_offer(item: dict[str, str]) -> Offer | None:
    name = _clean(item.get("name", ""))
    text = item.get("text", "")
    href = item.get("href", "")
    if not name:
        return None
    price = _price(text)
    shipping = _shipping(text)
    key = _key(href, name)
    if price is None or shipping is None or key is None:
        return None
    return Offer(
        key=key,
        name=name,
        price_won=price,
        shipping_won=shipping,
        overseas=name.startswith("[해외]"),
        url=href,
    )


def parse_offers(raw: str) -> list[Offer]:
    """결과 JSON 에서 실제 낼 값이 정해지는 상품만 가려낸다. 같은 key 는 가장 싼 것 하나.

    Args:
        raw: build_script 가 쓴 결과 JSON 문자열.

    Returns:
        처음 나온 순서대로 정리한 상품 목록.
    """
    best: dict[str, Offer] = {}
    for block in json.loads(raw):
        for item in block.get("items", []):
            offer = _to_offer(item)
            if offer is None:
                continue
            current = best.get(offer.key)
            if current is None or offer.total_won < current.total_won:
                best[offer.key] = offer
    return list(best.values())


def _row_count(raw: str) -> int:
    return sum(len(block.get("items", [])) for block in json.loads(raw))


def run_ego_script(build: Callable[[Path, str], str], limit: float, prefix: str) -> str:
    """ego-browser nodejs 로 스크립트를 돌리고 결과 파일 내용을 돌려준다. 임시 폴더는 끝나면 지운다.

    Args:
        build: (결과 파일 경로, 작업 공간 이름) → 스크립트 문자열.
        limit: 전체 제한 시간(초).
        prefix: 작업 공간 이름 앞부분.

    Returns:
        스크립트가 쓴 결과 파일의 글.

    Raises:
        PriceError: 실행 실패, 시간 초과, 결과 파일 없음.
    """
    space = f"{prefix}-{uuid.uuid4().hex[:8]}"
    with tempfile.TemporaryDirectory(prefix="prices-") as tmp:
        out = Path(tmp) / "prices.json"
        script = build(out, space)
        try:
            proc = subprocess.run(
                ["ego-browser", "nodejs"],
                input=script,
                capture_output=True,
                text=True,
                timeout=limit,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise PriceError("가격 읽기 시간 초과") from exc
        except OSError as exc:
            raise PriceError("ego-browser 를 실행하지 못했다") from exc
        if proc.returncode != 0:
            raise PriceError(f"ego-browser 실패 (코드 {proc.returncode})")
        if not out.exists():
            raise PriceError("결과 파일이 없다")
        return out.read_text(encoding="utf-8")


def row_count(raw: str) -> int:
    """결과 JSON 의 상품 줄 수. 모양이 틀리면 PriceError."""
    try:
        return sum(len(block.get("items", [])) for block in json.loads(raw))
    except (json.JSONDecodeError, AttributeError, TypeError) as exc:
        raise PriceError("결과 파일을 읽지 못했다") from exc


def fetch_offers(queries: Sequence[str], timeout: float | None = None) -> list[Offer]:
    """다나와 검색을 돌려 상품 목록을 얻는다.

    Args:
        queries: 검색어 목록.
        timeout: 전체 제한 시간(초). 없으면 검색어 수에 맞춰 잡는다.

    Returns:
        가격을 읽은 상품 목록.

    Raises:
        PriceError: 실행 실패, 시간 초과, 결과 파일 없음, 상품 줄이 0개인 경우.
    """
    if not queries:
        raise PriceError("검색어가 없다")
    limit = timeout if timeout is not None else 90 + 40 * len(queries)
    raw = run_ego_script(
        lambda out, space: build_script(queries, out, space), limit, "tesla-prices"
    )
    if row_count(raw) == 0:
        raise PriceError("상품 줄이 0개")
    return parse_offers(raw)
