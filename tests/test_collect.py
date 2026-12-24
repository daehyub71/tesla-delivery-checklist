"""새 글 읽기 시험. 브라우저·네트워크는 부르지 않는다. 글은 모두 지어낸 것이다."""

import json
import subprocess
from datetime import date
from pathlib import Path

import pytest

from morning import collect as collect_mod
from morning.collect import CollectError, build_script, collect, parse_date, parse_result

TODAY = date(2026, 12, 24)


def _raw(found: dict[str, int], posts: list[dict[str, object]]) -> str:
    return json.dumps({"found": found, "posts": posts}, ensure_ascii=False)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026. 12. 3. 14:22", "2026-12-03"),
        ("2026. 12. 3.", "2026-12-03"),
        ("2026년 12월 3일", "2026-12-03"),
        ("2026-12-03T10:00:00+09:00", "2026-12-03"),
        ("2026-12-03", "2026-12-03"),
        ("Dec 3, 2026", "2026-12-03"),
        ("3시간 전", "2026-12-24"),
        ("방금", "2026-12-24"),
        ("어제", "2026-12-23"),
        ("2일 전", "2026-12-22"),
        ("1주 전", "2026-12-17"),
        ("", None),
        (None, None),
        ("알 수 없음", None),
        ("2026. 13. 40.", None),
    ],
)
def test_parse_date_forms(raw: str | None, expected: str | None) -> None:
    assert parse_date(raw, TODAY) == expected


def test_parse_result_builds_posts_and_counts() -> None:
    raw = _raw(
        {"blog": 4, "web": 2, "youtube": 1},
        [
            {
                "url": "https://blog.naver.com/exampleid/123456789",
                "title": "가나 틴팅 후기",
                "text": "틴팅 가격은 77만 원이었어요.",
                "date": "2026. 12. 3. 14:22",
            },
            {
                "url": "https://www.youtube.com/watch?v=abcdefghijk",
                "title": "틴팅 영상",
                "text": "설명란",
                "date": "2026-12-01",
            },
        ],
    )
    counts, posts = parse_result(raw, TODAY)
    assert counts == {"blog": 4, "web": 2, "youtube": 1}
    assert [p.url for p in posts] == [
        "https://blog.naver.com/exampleid/123456789",
        "https://www.youtube.com/watch?v=abcdefghijk",
    ]
    assert posts[0].published == "2026-12-03"
    assert posts[1].published == "2026-12-01"
    assert posts[0].title == "가나 틴팅 후기"


def test_parse_result_unknown_date_is_none() -> None:
    raw = _raw(
        {"blog": 1, "web": 0, "youtube": 0},
        [{"url": "https://example.com/1", "title": "t", "text": "x", "date": None}],
    )
    _, posts = parse_result(raw, TODAY)
    assert posts[0].published is None


def test_build_script_embeds_values_as_json(tmp_path: Path) -> None:
    out = tmp_path / "out.json"
    script = build_script(
        ['모델Y 주니퍼 "틴팅"', "가나 후기"], ["https://example.com/1"], out, 6, "space A"
    )
    assert json.dumps("space A") in script
    assert json.dumps(str(out)) in script
    assert "모델Y 주니퍼" not in script  # 값은 JSON 이스케이프로 들어간다
    assert json.dumps('모델Y 주니퍼 "틴팅"') in script
    assert "createTaskSpace" in script
    assert "task.finish({ keep: [] })" in script
    assert "search.naver.com/search.naver?ssc=tab.blog.all&nso=so:r,p:6m&query=" in script
    assert "where=web&query=" in script
    assert "https://www.youtube.com/results?search_query=" in script


def test_build_script_never_opens_cafe_or_coupang_targets(tmp_path: Path) -> None:
    script = build_script(["후기"], [], tmp_path / "o.json", 3, "s")
    # 열기 경로는 blog.naver.com 과 외부 글 주소뿐이다. 걸러내는 조건만 남는다.
    assert r"const BANNED = /cafe\.naver\.com|coupang\.com/;" in script
    assert "if (BANNED.test(url) || collected.has(url)) return;" in script


class _Done:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _fake_run(result: object) -> object:
    def run(cmd: list[str], **kwargs: object) -> object:
        if isinstance(result, BaseException):
            raise result
        return result

    return run


def _write_result(monkeypatch: pytest.MonkeyPatch, payload: str) -> None:
    """subprocess 가 결과 파일을 썼다고 가정한다. 경로는 build_script 에 들어간 것을 쓴다."""

    def run(cmd: list[str], **kwargs: object) -> _Done:
        script = str(kwargs["input"])
        out_line = next(line for line in script.splitlines() if line.startswith("const OUT = "))
        path = json.loads(out_line.removeprefix("const OUT = ").rstrip(";"))
        Path(path).write_text(payload, encoding="utf-8")
        return _Done(0)

    monkeypatch.setattr(collect_mod.subprocess, "run", run)


def test_collect_returns_posts_and_removes_temp_files(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _raw(
        {"blog": 1, "web": 0, "youtube": 0},
        [
            {
                "url": "https://blog.naver.com/exampleid/123456789",
                "title": "가나",
                "text": "본문",
                "date": "2026-12-01",
            }
        ],
    )
    seen_paths: list[str] = []

    def run(cmd: list[str], **kwargs: object) -> _Done:
        script = str(kwargs["input"])
        out_line = next(line for line in script.splitlines() if line.startswith("const OUT = "))
        path = json.loads(out_line.removeprefix("const OUT = ").rstrip(";"))
        seen_paths.append(path)
        Path(path).write_text(payload, encoding="utf-8")
        return _Done(0)

    monkeypatch.setattr(collect_mod.subprocess, "run", run)
    posts = collect(["모델Y 틴팅 후기"], [], TODAY, limit=6)
    assert len(posts) == 1
    assert posts[0].published == "2026-12-01"
    assert seen_paths and not Path(seen_paths[0]).exists()


def test_collect_empty_when_no_new_posts(monkeypatch: pytest.MonkeyPatch) -> None:
    _write_result(monkeypatch, _raw({"blog": 3, "web": 1, "youtube": 0}, []))
    assert collect(["후기"], ["https://blog.naver.com/exampleid/123456789"], TODAY) == []


def test_collect_raises_when_no_blog_found(monkeypatch: pytest.MonkeyPatch) -> None:
    _write_result(monkeypatch, _raw({"blog": 0, "web": 5, "youtube": 5}, []))
    with pytest.raises(CollectError):
        collect(["후기"], [], TODAY)


def test_collect_raises_on_nonzero_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(collect_mod.subprocess, "run", _fake_run(_Done(1, "", "boom")))
    with pytest.raises(CollectError):
        collect(["후기"], [], TODAY)


def test_collect_raises_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    exc = subprocess.TimeoutExpired(cmd="ego-browser", timeout=300)
    monkeypatch.setattr(collect_mod.subprocess, "run", _fake_run(exc))
    with pytest.raises(CollectError):
        collect(["후기"], [], TODAY)


def test_collect_raises_when_no_result_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(collect_mod.subprocess, "run", _fake_run(_Done(0)))
    with pytest.raises(CollectError):
        collect(["후기"], [], TODAY)


def test_collect_space_name_differs_per_run(monkeypatch: pytest.MonkeyPatch) -> None:
    scripts: list[str] = []

    def run(cmd: list[str], **kwargs: object) -> _Done:
        scripts.append(str(kwargs["input"]))
        return _Done(1)

    monkeypatch.setattr(collect_mod.subprocess, "run", run)
    for _ in range(2):
        with pytest.raises(CollectError):
            collect(["후기"], [], TODAY)
    spaces = [next(x for x in s.splitlines() if x.startswith("const SPACE")) for s in scripts]
    assert spaces[0] != spaces[1]


def test_collect_script_takes_turns_between_queries_and_skips_shop_pages(tmp_path: Path) -> None:
    script = build_script(["가", "나"], [], tmp_path / "o.json", 15, "s")
    pure = script[script.index("const SHOP_PAGE") : script.index("// 순수 함수 끝")]
    check = (
        pure
        + """
    console.log(JSON.stringify([
      takeTurns([["a1","a2","a3"],["b1"],["c1","c2"]]),
      SHOP_PAGE.test("https://example.com/product/detail.html?product_no=3"),
      SHOP_PAGE.test("https://example.com/goods/12"),
      SHOP_PAGE.test("https://example.com/board/review/12"),
      webUrl("https://example.com/"), webUrl("https://example.com/post/1#a"),
    ]));"""
    )
    done = subprocess.run(["node", "-e", check], capture_output=True, text=True, check=True)
    assert json.loads(done.stdout) == [
        ["a1", "b1", "c1", "a2", "c2", "a3"],
        True,
        True,
        False,
        None,
        "https://example.com/post/1",
    ]


def test_collect_script_reads_outside_pages_as_text_not_in_the_browser(tmp_path: Path) -> None:
    """바깥 사이트가 알림 권한을 물으면 브라우저 작업이 통째로 멈춘다."""
    script = build_script(["가"], [], tmp_path / "o.json", 15, "s")
    pure = script[script.index("const SHOP_PAGE") : script.index("// 순수 함수 끝")]
    page = (
        "<html><head><title>후기 &amp; 가격</title><script>var x='광고';</script>"
        '<meta property="article:published_time" content="2026-11-02T10:00:00+09:00"></head>'
        "<body><p>틴팅 90만원</p><style>p{}</style><div>4시간&nbsp;걸림</div></body></html>"
    )
    check = pure + f"console.log(JSON.stringify(htmlToPost({json.dumps(page)})));"
    done = subprocess.run(["node", "-e", check], capture_output=True, text=True, check=True)
    got = json.loads(done.stdout)
    assert got["title"] == "후기 & 가격"
    assert got["date"].startswith("2026-11-02")
    assert got["text"].split("\n") == ["틴팅 90만원", "4시간 걸림"]
    assert "webGet(url)" in script
