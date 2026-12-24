"""개인 자료 검사 시험. 낱말과 주소는 모두 지어낸 것이다."""

import subprocess
from pathlib import Path

import pytest

from scripts.check_private import _decode, find_problems, load_terms, main

TERMS = ["가나동", "sampleshop"]
MAIL = "someone" + "@" + "mail-host.net"


def test_find_problems_clean_text() -> None:
    assert find_problems("docs/a.md", "틴팅은 인도장 근처에서 고른다", TERMS) == []


@pytest.mark.parametrize("text", ["가나동 업체", "가 나 동", "SampleShop", "sample\nshop"])
def test_find_problems_term_ignores_space_and_case(text: str) -> None:
    assert find_problems("a.md", text, TERMS)


def test_find_problems_term_in_nfd() -> None:
    import unicodedata

    assert find_problems("a.md", unicodedata.normalize("NFD", "가나동"), TERMS)


@pytest.mark.parametrize(
    "text",
    [
        MAIL,
        "010-" + "1234-5678",
        "https://blog.naver.com/" + "someid/224000000000",
        "https://cafe.naver.com/" + "somecafe/123",
        "/Users/" + "someone/work",
        "5YJ" + "YGDEE0MF000000",
        "ghp_" + "a" * 36,
    ],
)
def test_find_problems_patterns(text: str) -> None:
    assert find_problems("a.md", text, [])


def test_find_problems_allows_noreply() -> None:
    assert find_problems("a.md", "a.b@example.com 010-0000-0000", []) == []
    text = "1+user@" + "users.noreply.github.com noreply@" + "anthropic.com"
    assert find_problems("a.md", text, []) == []


@pytest.mark.parametrize("path", ["private/x.json", ".env", "web/.dev.vars", "a/b.sqlite"])
def test_find_problems_blocked_path(path: str) -> None:
    assert find_problems(path, "", [])


def test_find_problems_term_in_path() -> None:
    assert find_problems("docs/sampleshop.md", "", TERMS)


def test_find_problems_does_not_print_value() -> None:
    assert "가나동" not in " ".join(find_problems("a.md", "가나동", TERMS))


def test_load_terms_missing_or_empty_fails(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        load_terms(tmp_path / "none.txt")
    (tmp_path / "e.txt").write_text("# 설명만\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        load_terms(tmp_path / "e.txt")


def _git(repo: Path, *args: str) -> None:
    ident = ["-c", "user.name=t", "-c", "user.email=t@users.noreply.github.com"]
    subprocess.run(["git", *ident, *args], cwd=repo, check=True, capture_output=True)


def test_main_history_finds_deleted_text(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / ".gitignore").write_text("private/\n", encoding="utf-8")
    (tmp_path / "private").mkdir()
    (tmp_path / "private/blocklist.txt").write_text("가나동\n", encoding="utf-8")
    (tmp_path / "a.md").write_text("가나동", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "one")
    (tmp_path / "a.md").write_text("지움", encoding="utf-8")
    _git(tmp_path, "commit", "-qam", "two")
    assert main([], root=tmp_path) == 0
    assert main(["--history"], root=tmp_path) == 1


def test_main_history_checks_message(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / ".gitignore").write_text("private/\n", encoding="utf-8")
    (tmp_path / "private").mkdir()
    (tmp_path / "private/blocklist.txt").write_text("가나동\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "가나동 추가")
    assert main(["--history"], root=tmp_path) == 1


def test_decode_binary_keeps_embedded_mail() -> None:
    raw = b"\x89PNG\0\0" + b"Author " + MAIL.encode() + b"\0\xff"
    assert find_problems("a.png", _decode(raw), [])


def test_decode_binary_ignores_noise() -> None:
    assert find_problems("a.png", _decode(b"\0\xffab@" + b"b.cd\xfe\0"), []) == []
