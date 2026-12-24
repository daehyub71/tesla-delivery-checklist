"""매일 아침 한 번: 후기와 가격을 읽고, 달라진 점이 있을 때만 메일을 보낸다.

실행: python -m morning.run [--dry-run] [--date YYYY-MM-DD]
"""

import argparse
import fcntl
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from morning.collect import CollectError, collect
from morning.compare import item_changes, pick_list, tint_changes, today_prices
from morning.facts import to_fact
from morning.latest import build_latest, change_row, load_previous, merge_changes
from morning.mail import compose, load_env, send
from morning.mark import TINT_KEY as TINT
from morning.naver_prices import fetch_naver
from morning.prices import PriceError, fetch_offers
from morning.store import home, load_config, load_state, save_state, write_private_json
from morning.types import Change, Config, Item, Offer, Source, State

KST = timezone(timedelta(hours=9))
FAIL_DAYS = 2
READ_TRIES = 3  # 이만큼 못 읽은 글은 더 고르지 않는다


@contextmanager
def only_one(folder: Path) -> Iterator[bool]:
    """동시에 두 번 돌지 않게 잠근다. 이미 돌고 있으면 False."""
    with (folder / ".lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def _ok(state: State, source: Source, today: str) -> None:
    state.last_ok[source] = today
    state.failed_days.pop(source, None)
    state.failure_mailed = [s for s in state.failure_mailed if s != source]


def _failed(state: State, source: Source, today: str) -> None:
    days = state.failed_days.setdefault(source, [])
    if today not in days:
        days.append(today)


def _log(source: Source, error: Exception) -> None:
    detail = f": {error}" if isinstance(error, CollectError | PriceError) else ""
    print(f"{source} 읽기 실패 {type(error).__name__}{detail}", file=sys.stderr)


def _reviews(config: Config, state: State, today: str) -> list[Change]:
    """새 후기를 읽어 사실만 남기고 달라진 점을 찾는다."""
    posts = collect(config.review_queries, state.seen_urls, date.fromisoformat(today))
    for post in posts:
        if post.url in state.seen_urls:
            continue
        if not post.text:
            state.unread[post.url] = state.unread.get(post.url, 0) + 1
            if state.unread[post.url] < READ_TRIES:
                continue
        state.unread.pop(post.url, None)
        state.seen_urls.append(post.url)
        fact = to_fact(post, config.shops)
        if fact:
            state.facts.append(fact)
    return tint_changes(state.facts, config.shops, today)


ItemList = tuple[str, Sequence[tuple[str, Offer, bool]]]


def _read_sources(item: Item) -> tuple[list[Offer], list[Exception], bool]:
    """다나와와 네이버에서 물건 가격을 읽는다. 한쪽이 실패해도 다른 쪽 값은 살린다.

    Returns:
        (읽은 상품, 실패 오류 목록, 한쪽이라도 읽었는가).
    """
    offers: list[Offer] = []
    errors: list[Exception] = []
    any_ok = False
    readers: list[tuple[str, Callable[[], list[Offer]]]] = [
        ("다나와", lambda: fetch_offers(item.queries)),
    ]
    if item.naver:
        readers.append(("네이버", lambda: fetch_naver(item.naver)))
    for _, read in readers:
        try:
            offers += read()
            any_ok = True
        except Exception as error:  # 어떤 오류든 이 물건의 이번 읽기 실패로 센다
            errors.append(error)
    return offers, errors, any_ok


def _items(
    config: Config, state: State, today: str
) -> tuple[list[Change], list[ItemList], list[Exception]]:
    """아직 사지 않은 물건의 가격을 읽는다. 한 물건이 실패해도 나머지는 계속 본다."""
    changes: list[Change] = []
    lists: list[ItemList] = []
    errors: list[Exception] = []
    for item in config.items:
        if item.id in state.done:
            continue
        offers, read_errors, any_ok = _read_sources(item)
        errors += read_errors
        if not any_ok:
            continue
        prices = today_prices(item, offers)
        if item.registered and not prices:
            errors.append(PriceError(f"{item.id}: 등록한 상품이 하나도 보이지 않는다"))
            continue
        lost = [key for key in item.registered if key not in prices]
        if lost and not read_errors:  # 조용히 빠지면 옛 값이 남은 줄 모른다
            errors.append(PriceError(f"{item.id}: 등록한 상품 {len(lost)}개를 읽지 못했다"))
        history = state.prices.setdefault(item.id, {})
        before = {day: old for day, old in history.items() if day < today}
        changes += item_changes(item, before, offers, today)
        if prices:
            history[today] = prices
        lists.append((item.title, pick_list(item, offers)))
    return changes, lists, errors


def _forget_today(state: State, changes: Sequence[Change], today: str) -> None:
    """알리지 못한 가격은 오늘 기록에서 뺀다. 다음 실행이 다시 달라진 점으로 찾는다."""
    for item_id, history in state.prices.items():
        if any(f":{item_id}:" in change.id for change in changes if change.id.startswith("item:")):
            history.pop(today, None)


def _write_latest(
    folder: Path,
    today: str,
    state: State,
    found: Sequence[Change],
    prices: dict[str, dict[str, int]],
    active: Sequence[Source],
) -> None:
    """화면용 latest.json. 실패해도 메일과 기록에는 영향을 주지 않는다."""
    path = folder / "latest.json"
    try:
        rows = [change_row(change, today) for change in found]
        changes = merge_changes(load_previous(path), rows, today, state.done)
        payload = build_latest(datetime.now(KST), state.last_ok, prices, changes, active)
        write_private_json(path, payload)
    except Exception as error:
        print(f"latest.json 을 쓰지 못했습니다: {type(error).__name__}", file=sys.stderr)


def _work(folder: Path, today: str, dry_run: bool) -> int:
    config, state = load_config(folder / "config.json"), load_state(folder / "state.json")
    changes: list[Change] = []
    lists: list[ItemList] = []
    read_today: dict[str, dict[str, int]] = {}
    broken = False
    if TINT not in state.done:
        try:
            changes += _reviews(config, state, today)
            _ok(state, "후기", today)
        except Exception as error:  # 어떤 오류든 고장으로 세어야 이틀째에 알릴 수 있다
            _log("후기", error)
            _failed(state, "후기", today)
            broken = True
    shopping = any(item.id not in state.done for item in config.items)
    if shopping:
        found, lists, errors = _items(config, state, today)
        changes += found
        # 오늘 읽은 값은 메일 실패로 기록에서 빼기 전에 잡아 둔다
        read_today = {
            item.id: state.prices[item.id][today]
            for item in config.items
            if today in state.prices.get(item.id, {})
        }
        for problem in errors:
            _log("가격", problem)
        if errors:
            _failed(state, "가격", today)
            broken = True
        else:
            _ok(state, "가격", today)

    found = list(changes)
    changes = [change for change in changes if change.id not in state.sent]
    sources: list[tuple[Source, bool]] = [("후기", TINT not in state.done), ("가격", shopping)]
    late: list[Source] = [
        source
        for source, active in sources
        if active
        and len(state.failed_days.get(source, [])) >= FAIL_DAYS
        and source not in state.failure_mailed
    ]
    pick = next((shop for shop in config.shops if shop.role == "추천"), None)
    message = compose(
        today,
        changes,
        None if TINT in state.done else pick,
        lists,
        [(source, state.last_ok.get(source)) for source in late],
    )
    print(f"{today} 달라진 점 {len(changes)}건, 메일 {'있음' if message else '없음'}")
    if dry_run:
        if message:
            print("\n".join(message))
        return int(broken)
    if message:
        if send(*message, load_env(folder / "mail.env")):
            state.sent += [change.id for change in changes]
            state.failure_mailed += late
        else:
            print("메일을 보내지 못했습니다. 다음 실행에서 다시 보냅니다.", file=sys.stderr)
            _forget_today(state, changes, today)
            broken = True
    # 실행하는 동안 손으로 남긴 완료 표시를 덮어쓰지 않는다
    state.done = load_state(folder / "state.json").done
    save_state(folder / "state.json", state)
    _write_latest(folder, today, state, found, read_today, [s for s, on in sources if on])
    return int(broken)


def main(argv: Sequence[str] | None = None) -> int:
    """아침 작업을 실행한다. 읽기나 메일이 하나라도 실패하면 1."""
    parser = argparse.ArgumentParser(description="매일 아침 틴팅 업체와 물건 가격 확인")
    parser.add_argument("--dry-run", action="store_true", help="저장하거나 보내지 않는다")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args(argv)
    folder = home()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with only_one(folder) as mine:
        if not mine:
            print("이미 실행 중입니다.")
            return 0
        stopped = folder / "stopped"
        try:
            result = _work(folder, args.date, args.dry_run)
        except Exception as error:  # 설정이나 기록 파일이 깨진 경우. 한 번만 알린다
            print(f"아침 작업이 멈춤: {type(error).__name__}: {error}", file=sys.stderr)
            if not args.dry_run and not stopped.exists():
                body = f"{args.date} 아침 확인이 설정이나 기록 파일 문제로 멈췄습니다."
                if send("아침 확인이 멈췄습니다", body, load_env(folder / "mail.env")):
                    stopped.touch()
            return 1
        if not args.dry_run:
            stopped.unlink(missing_ok=True)
        return result


if __name__ == "__main__":
    raise SystemExit(main())
