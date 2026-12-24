"""새 후기 글을 모은다. 브라우저(ego-browser)가 검색하고 글을 읽은 결과를 받아 Post 로 바꾼다.

결과 파일은 임시 폴더에 두고 바로 지운다. 후기 본문을 저장소·저장 폴더에 남기지 않는다.
"""

import json
import re
import secrets
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

from morning.types import Post

_ABS = re.compile(r"(\d{4})\s*[.년\-/]\s*(\d{1,2})\s*[.월\-/]\s*(\d{1,2})")
_EN = re.compile(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})")
_AGO = re.compile(r"(\d+)\s*(분|시간|일|주)\s*전")
_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}
_MINUTE_UNITS = ("분", "시간")

_JS_BODY = r"""
const fs = await import("node:fs/promises");
const BLOG_RE = /blog\.naver\.com\/([A-Za-z0-9_-]+)\/(\d{9,})/;
const YT_RE = /[?&]v=([A-Za-z0-9_-]{11})/;
const BANNED = /cafe\.naver\.com|coupang\.com/;
const KINDS = ["blog", "web", "youtube"];
// 한 바퀴에 블로그를 두 편 읽는다. 업체를 직접 써 본 글이 대부분 블로그에 있다.
const ORDER = ["blog", "web", "blog", "youtube"];
const SHOP_PAGE = /\/(product|products|goods|shop|item|items)(\/|\.|_|\?|$)|product_no=|goodsno=/i;

// 검색어별 목록에서 하나씩 번갈아 꺼낸다. 첫 검색어가 읽을 몫을 다 차지하지 않게 한다.
function takeTurns(lists) {
  const out = [];
  const longest = Math.max(0, ...lists.map((l) => l.length));
  for (let i = 0; i < longest; i += 1) {
    for (const l of lists) if (i < l.length) out.push(l[i]);
  }
  return out;
}

function decode(s) {
  const named = { amp: "&", lt: "<", gt: ">", quot: '"', nbsp: " " };
  return s
    .replace(/&#(\d+);/g, (_, n) => (Number(n) < 0x110000 ? String.fromCodePoint(Number(n)) : ""))
    .replace(/&(amp|lt|gt|quot|nbsp);/g, (_, n) => named[n]);
}

// 바깥 글은 화면 없이 글자만 꺼낸다.
function htmlToPost(html) {
  const title = html.match(/<title[^>]*>([^<]*)/i);
  const meta = html.match(/<meta[^>]*article:published_time[^>]*>/i);
  const day = meta && meta[0].match(/content=["']([^"']+)/i);
  const time = html.match(/<time[^>]*datetime=["']([^"']+)/i);
  const text = decode(
    html
      .replace(/<head[\s\S]*?<\/head>/i, "")
      .replace(/<(script|style|noscript|nav|header|footer)\b[\s\S]*?<\/\1>/gi, "")
      .replace(/<(br|\/p|\/div|\/li|\/h\d|\/tr)\b[^>]*>/gi, "\n")
      .replace(/<[^>]+>/g, " "),
  )
    .split("\n")
    .map((l) => l.replace(/\s+/g, " ").trim())
    .filter(Boolean)
    .join("\n");
  return {
    title: title ? decode(title[1]).trim() : "",
    text,
    date: day ? day[1] : time ? time[1] : "",
  };
}

// 네이버 웹에서 후기일 수 있는 바깥 글만 남긴다.
function webUrl(h) {
  let u;
  try {
    u = new URL(h);
  } catch (e) {
    return null;
  }
  if (!/^https?:$/.test(u.protocol)) return null;
  const host = u.hostname;
  if (host === "naver.com" || host.endsWith(".naver.com")) return null;
  if (host.endsWith("youtube.com") || host.endsWith("youtu.be")) return null;
  if (u.pathname === "/" && !u.search) return null;
  if (SHOP_PAGE.test(u.pathname + u.search)) return null;
  u.hash = "";
  return u.href;
}
// 순수 함수 끝

const cands = { blog: [], web: [], youtube: [] };
const found = { blog: 0, web: 0, youtube: 0 };
const known = new Set(SEEN);
const collected = new Set();
const errors = [];

function addCand(kind, url) {
  if (BANNED.test(url) || collected.has(url)) return;
  collected.add(url);
  cands[kind].at(-1).push(url);
  found[kind] += 1;
}

async function links(page, url, readyCount) {
  await page.goto(url);
  try {
    await page.waitForFunction(
      (n) => document.querySelectorAll("a[href]").length > n,
      readyCount,
      { timeout: 10000 },
    );
  } catch (e) {
    // 결과가 적게 뜨면 있는 만큼만 읽는다.
  }
  return await page.evaluate(() => [...document.querySelectorAll("a[href]")].map((a) => a.href));
}

function trim(s) {
  return (s || "").slice(0, 20000);
}

async function readPost(reader, kind, url) {
  if (kind === "blog") {
    const m = url.match(BLOG_RE);
    await reader.goto(`https://m.blog.naver.com/${m[1]}/${m[2]}`);
    await reader.waitForSelector(".se-main-container", { timeout: 10000 });
    return await reader.evaluate(() => {
      const body = document.querySelector(".se-main-container");
      const title = document.querySelector(".se-title-text");
      const date = document.querySelector(".blog_date");
      return {
        title: title ? title.innerText : document.title,
        text: body ? body.innerText : "",
        date: date ? date.innerText : "",
      };
    });
  }
  if (kind === "youtube") {
    await reader.goto(url);
    // #description 은 아이콘의 SVG 에도 있으므로 시청 정보 안의 설명란을 기다린다.
    await reader.waitForFunction(
      () => !!document.querySelector("ytd-watch-metadata ytd-text-inline-expander"),
      undefined,
      { timeout: 15000 },
    );
    return await reader.evaluate(() => {
      const desc = document.querySelector("ytd-watch-metadata ytd-text-inline-expander");
      const day = document.querySelector('meta[itemprop="datePublished"]');
      return {
        title: document.title.replace(/ - YouTube$/, ""),
        text: desc ? (desc.textContent || "").trim() : "",
        date: day ? day.content : "",
      };
    });
  }
  return await webGet(url);
}

// 모르는 사이트는 로그인된 브라우저로 열지 않는다. 알림 권한을 묻는 창이 뜨면 작업도 멈춘다.
async function webGet(url) {
  const res = await fetch(url, { signal: AbortSignal.timeout(10000) });
  if (BANNED.test(res.url)) throw new Error("읽지 않는 곳으로 넘어감");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const type = res.headers.get("content-type") || "";
  if (!type.includes("html")) throw new Error("글이 아님");
  const bytes = new Uint8Array(await res.arrayBuffer());
  const head = new TextDecoder("latin1").decode(bytes.slice(0, 2000));
  const charset = (type + head).match(/charset=["']?([\w-]+)/i);
  return htmlToPost(new TextDecoder(charset ? charset[1] : "utf-8").decode(bytes));
}

const SEARCH = {
  blog: {
    url: (q) => `https://search.naver.com/search.naver?ssc=tab.blog.all&nso=so:r,p:6m&query=${q}`,
    ready: 20,
    pick: (h) => {
      const m = h.match(BLOG_RE);
      return m ? `https://blog.naver.com/${m[1]}/${m[2]}` : null;
    },
  },
  web: {
    url: (q) => `https://search.naver.com/search.naver?where=web&query=${q}`,
    ready: 20,
    pick: webUrl,
  },
  youtube: {
    url: (q) => `https://www.youtube.com/results?search_query=${q}`,
    ready: 5,
    pick: (h) => {
      const m = h.includes("/watch?v=") ? h.match(YT_RE) : null;
      return m ? `https://www.youtube.com/watch?v=${m[1]}` : null;
    },
  },
};

// 검색 화면이 잠깐 안 열리면 한 번만 더 해 본다. 그래도 안 되면 이유를 남기고 넘어간다.
async function searchAll(page, kind) {
  const { url, ready, pick } = SEARCH[kind];
  for (const q of QUERIES) {
    cands[kind].push([]);
    for (let attempt = 1; attempt <= 2; attempt += 1) {
      try {
        for (const h of await links(page, url(encodeURIComponent(q)), ready)) {
          const found = pick(h);
          if (found) addCand(kind, found);
        }
        break;
      } catch (e) {
        errors.push(`${kind} 검색 ${attempt}번째: ${String(e.message || e).slice(0, 120)}`);
      }
    }
  }
}

const task = await createTaskSpace(SPACE);
const posts = [];
try {
  // 출처마다 창 하나씩. 같은 사이트에 한꺼번에 여러 번 묻지 않는다.
  const pages = { blog: task.page("p1"), web: await task.newPage(), youtube: await task.newPage() };
  await Promise.all(KINDS.map((k) => searchAll(pages[k], k)));

  const fresh = {};
  for (const k of KINDS) fresh[k] = takeTurns(cands[k].map((l) => l.filter((u) => !known.has(u))));
  const picked = { blog: [], web: [], youtube: [] };
  let count = 0;
  let moved = true;
  while (count < LIMIT && moved) {
    moved = false;
    for (const k of ORDER) {
      if (count >= LIMIT) break;
      if (picked[k].length < fresh[k].length) {
        picked[k].push(fresh[k][picked[k].length]);
        count += 1;
        moved = true;
      }
    }
  }

  await Promise.all(
    KINDS.map(async (kind) => {
      for (const url of picked[kind]) {
        try {
          const got = await readPost(pages[kind], kind, url);
          const text = trim(got.text);
          posts.push({ url, title: got.title || "", text, date: got.date || null });
        } catch (e) {
          // 한 편이 실패해도 나머지는 계속 읽는다. 빈 본문으로 남겨 몇 번 실패했는지 센다.
          posts.push({ url, title: "", text: "", date: null });
          errors.push(`${kind} 글: ${String(e.message || e).slice(0, 120)}`);
        }
      }
    }),
  );

  await fs.writeFile(OUT, JSON.stringify({ found, posts, errors }), "utf-8");
} finally {
  await task.finish({ keep: [] });
}
"""


class CollectError(Exception):
    """수집이 실패했다. 새 글이 없는 것과 다르다."""


def build_script(
    queries: Sequence[str], seen: Sequence[str], out_path: Path, limit: int, space: str
) -> str:
    """ego-browser nodejs 에 넣을 JS. 값은 전부 json.dumps 로 끼워 넣는다."""
    head = "\n".join(
        [
            f"const QUERIES = {json.dumps(list(queries))};",
            f"const SEEN = {json.dumps(list(seen))};",
            f"const OUT = {json.dumps(str(out_path))};",
            f"const LIMIT = {int(limit)};",
            f"const SPACE = {json.dumps(space)};",
        ]
    )
    return head + "\n" + _JS_BODY


def _iso(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def parse_date(raw: str | None, today: date) -> str | None:
    """「2026. 12. 3. 14:22」「3시간 전」「어제」「Dec 3, 2026」 등을 YYYY-MM-DD 로. 모르면 None."""
    if not raw:
        return None
    text = raw.strip()
    m = _ABS.search(text)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    m = _EN.search(text)
    if m and m[1][:3].lower() in _MONTHS:
        return _iso(int(m[3]), _MONTHS[m[1][:3].lower()], int(m[2]))
    if "방금" in text or "오늘" in text:
        return today.isoformat()
    if "어제" in text:
        return (today - timedelta(days=1)).isoformat()
    m = _AGO.search(text)
    if m:
        if m[2] in _MINUTE_UNITS:
            return today.isoformat()
        days = int(m[1]) if m[2] == "일" else 7 * int(m[1])
        return (today - timedelta(days=days)).isoformat()
    return None


def parse_result(raw: str, today: date) -> tuple[dict[str, int], list[Post]]:
    """결과 JSON 을 출처별 개수와 Post 목록으로 바꾼다."""
    data = json.loads(raw)
    found = {k: int(v) for k, v in data.get("found", {}).items()}
    posts = [
        Post(
            url=str(item.get("url", "")),
            title=str(item.get("title") or ""),
            text=str(item.get("text") or ""),
            published=parse_date(item.get("date"), today),
        )
        for item in data.get("posts", [])
    ]
    return found, posts


def collect(
    queries: Sequence[str],
    seen: Sequence[str],
    today: date,
    limit: int = 15,
    timeout: int = 300,
) -> list[Post]:
    """검색어로 새 글을 모은다. 실패하면 CollectError, 새 글이 없으면 빈 목록."""
    space = f"tesla morning reviews {datetime.now():%Y-%m-%d %H:%M:%S} {secrets.token_hex(2)}"
    with tempfile.TemporaryDirectory(prefix="tesla-morning-") as tmp:
        out = Path(tmp) / "result.json"
        script = build_script(queries, seen, out, limit, space)
        try:
            proc = subprocess.run(
                ["ego-browser", "nodejs"],
                input=script,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise CollectError("수집 시간 초과") from exc
        except OSError as exc:
            raise CollectError("ego-browser 를 실행하지 못했다") from exc
        if proc.returncode != 0:
            reason = proc.stderr.strip()[:300]
            raise CollectError(f"ego-browser 종료 코드 {proc.returncode} {reason}".strip())
        if not out.exists():
            raise CollectError("수집 결과 파일이 없다")
        raw = out.read_text(encoding="utf-8")
        counts, posts = parse_result(raw, today)
        for line in json.loads(raw).get("errors", []):
            print(f"후기 {line}", file=sys.stderr)
    if counts.get("blog", 0) == 0:
        raise CollectError("블로그 검색 결과가 0건이다 (화면이 바뀌었을 수 있다)")
    if posts and not any(post.text for post in posts):
        raise CollectError("고른 글을 한 편도 읽지 못했다")
    return posts
