"""저장소에 개인 자료가 섞였는지 검사한다.

사용: python -m scripts.check_private [--history]
기본은 커밋될 파일을, --history 는 모든 커밋의 내용·메시지·작성자까지 본다.
찾은 값은 화면에 찍지 않는다. 그림 속 글자는 검사하지 못하므로 직접 열어 본다.
"""

import re
import subprocess
import sys
import unicodedata
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOCKLIST = "private/blocklist.txt"

PATTERNS: dict[str, re.Pattern[str]] = {
    "메일 주소": re.compile(
        r"[\w.+-]{2,}@(?!users\.noreply\.github\.com|anthropic\.com|example\.(?:com|org)\b)(?:[\w-]+\.)+[a-zA-Z]{2,}\b",
        re.ASCII,
    ),
    "전화번호": re.compile(r"\b01[016789][- ]?(?!0000)\d{3,4}[- ]?\d{4}\b"),
    "네이버 글 주소": re.compile(r"(?:blog|cafe)\.naver\.com/(?!exampleid/)\w+/\d+"),
    "맥 사용자 경로": re.compile(r"/Users/\w+"),
    "차대번호": re.compile(r"\b(?:5YJ|7SA|LRW|XP7)[A-HJ-NPR-Z0-9]{14}\b"),
    "토큰": re.compile(
        r"\b(?:gh[pousr]_\w{30,}|github_pat_\w{30,}|sk-[\w-]{20,}|AIza[\w-]{30,})"
        r"|-----BEGIN [A-Z ]*PRIVATE KEY"
    ),
}
BLOCKED_PATH = re.compile(
    r"(?:^|/)(?:private/|\.dev\.vars|\.env(?!\.example$)(?:\.|$))|\.(?:sqlite|db)$"
)


def _flat(text: str) -> str:
    """띄어쓰기·대소문자·유니코드 정규화 차이를 없앤다."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text)).lower()


def load_terms(path: Path) -> list[str]:
    """금지 낱말을 읽는다. 목록이 없으면 통과시키지 않고 멈춘다."""
    if not path.exists():
        raise SystemExit(f"금지 낱말 목록이 없습니다: {BLOCKLIST}")
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    terms = [line for line in lines if line and not line.startswith("#")]
    if not terms:
        raise SystemExit(f"금지 낱말 목록이 비어 있습니다: {BLOCKLIST}")
    return terms


def find_problems(path: str, text: str, terms: Sequence[str]) -> list[str]:
    """한 파일의 문제를 찾는다. 값 대신 종류만 돌려준다."""
    problems = [f"{path}: 올리면 안 되는 파일"] if BLOCKED_PATH.search(path) else []
    flat = _flat(path + "\n" + text)
    for number, term in enumerate(terms, 1):
        if _flat(term) in flat:
            problems.append(f"{path}: 금지 낱말 {number}번")
    problems += [f"{path}: {name}" for name, rule in PATTERNS.items() if rule.search(text)]
    return problems


def _git(root: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True).stdout


def _decode(raw: bytes) -> str:
    """글로 바꾼다. 그림 같은 이진 파일은 이어진 영문 글자만 뽑아 우연한 일치를 줄인다."""
    if b"\0" in raw:
        return "\n".join(run.decode() for run in re.findall(rb"[ -~]{10,}", raw))
    return raw.decode("utf-8", errors="ignore")


def _working_files(root: Path) -> list[tuple[str, str]]:
    names = _git(root, "ls-files", "-coz", "--exclude-standard").decode().split("\0")
    paths = [(name, root / name) for name in names if name]
    return [(name, _decode(path.read_bytes())) for name, path in paths if path.is_file()]


def _history(root: Path) -> list[tuple[str, str]]:
    found = [("커밋 정보", _decode(_git(root, "log", "--all", "--format=%an %ae %cn %ce%n%B")))]
    for line in _decode(_git(root, "rev-list", "--all", "--objects")).splitlines():
        sha, _, name = line.partition(" ")
        if name and _git(root, "cat-file", "-t", sha).strip() == b"blob":
            found.append((name, _decode(_git(root, "cat-file", "blob", sha))))
    return found


def main(argv: Sequence[str], root: Path = ROOT) -> int:
    """검사하고 문제가 있으면 1을 돌려준다."""
    terms = load_terms(root / BLOCKLIST)
    targets = _working_files(root)
    if "--history" in argv:
        targets += _history(root)
    problems = sorted({p for name, text in targets for p in find_problems(name, text, terms)})
    print("\n".join(problems) if problems else f"개인 자료 없음 ({len(targets)}개 확인)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
