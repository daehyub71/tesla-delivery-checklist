"""매일 아침 한 번: 후기와 가격을 읽고, 달라진 점이 있을 때만 메일을 보낸다.

실행: python -m morning.run [--dry-run] [--date YYYY-MM-DD]
"""

import argparse
import fcntl
import os
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from morning.collect import CollectError, collect
from morning.compare import item_changes, pick_list, tint_changes, today_prices
from morning.discover import find_sightings, keep_sightings, new_shop_changes
from morning.due import DueTask, due_tasks, load_tasks
from morning.facts import to_fact
from morning.latest import build_latest, change_row, load_previous, merge_changes
from morning.mail import compose, load_env, send
from morning.mark import DELIVERED_KEY as DELIVERED
from morning.mark import TINT_KEY as TINT
from morning.naver_prices import fetch_naver
from morning.news import NewsError, due_topics, fetch_news
from morning.prices import PriceError, fetch_offers
from morning.site import Site, SiteError, load_site, put_morning, read_records
from morning.store import home, load_config, load_state, save_state, write_private_json
from morning.types import Change, Config, Item, Offer, Shop, Source, State

KST = timezone(timedelta(hours=9))
REPO_ROOT = Path(__file__).resolve().parent.parent
FAIL_DAYS = 2
RUN_RECORD = "last_run.json"  # 확인 작업(morning.watch)이 읽는 오늘 결과
READ_TRIES = 3  # 이만큼 못 읽은 글은 더 고르지 않는다


def _record(folder: Path, today: str, *, done: bool, ok: bool) -> None:
    """오늘 결과를 남긴다. 못 남기면 확인 작업이 안 끝난 것으로 보고 다시 돌린다."""
    try:
        write_private_json(folder / RUN_RECORD, {"date": today, "done": done, "ok": ok})
    except OSError as error:
        print(f"결과를 남기지 못했습니다: {type(error).__name__}", file=sys.stderr)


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
    known = CollectError | PriceError | SiteError | NewsError
    detail = f": {error}" if isinstance(error, known) else ""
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
        if config.tint_areas:
            state.sightings += find_sightings(post, config.tint_areas, config.shops)
        fact = to_fact(post, config.shops)
        if fact:
            state.facts.append(fact)
    state.sightings = keep_sightings(state.sightings, config.shops, today)
    shop_changes = new_shop_changes(state.sightings, today)
    return tint_changes(state.facts, config.shops, today) + shop_changes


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
) -> dict[str, Any] | None:
    """화면용 latest.json. 실패해도 메일과 기록에는 영향을 주지 않는다.

    Returns:
        쓴 내용(사이트에 그대로 올린다). 못 쓰면 None.
    """
    path = folder / "latest.json"
    try:
        rows = [change_row(change, today) for change in found]
        changes = merge_changes(load_previous(path), rows, today, state.done)
        # 「기록」은 화면 형식에 들어가지 않는다
        last_ok = {key: day for key, day in state.last_ok.items() if key != "기록"}
        payload = build_latest(datetime.now(KST), last_ok, prices, changes, active)
        write_private_json(path, payload)
    except Exception as error:
        print(f"latest.json 을 쓰지 못했습니다: {type(error).__name__}", file=sys.stderr)
        return None
    return payload


def data_dir() -> Path:
    """checklist.json · profile.json 이 있는 자료 폴더. TDC_DATA_DIR 로 바꾼다."""
    env = os.environ.get("TDC_DATA_DIR")
    return Path(env) if env else REPO_ROOT / "private" / "data"


def _read_site(
    path: Path, state: State, today: str
) -> tuple[Site | None, dict[str, str | None] | None, bool]:
    """사이트 기록을 읽는다.

    Returns:
        (연결 정보, 기록, 이번에 실패했는가). 연결 전(site.json 없음)이면 (None, None, False).
        파일이 깨졌거나 읽기에 실패하면 「기록」 실패로 세고 True.
    """
    try:
        site = load_site(path)
    except SiteError as error:
        _log("기록", error)
        _failed(state, "기록", today)
        return None, None, True
    if site is None:
        return None, None, False
    try:
        return site, read_records(site), False
    except SiteError as error:
        _log("기록", error)
        _failed(state, "기록", today)
        return site, None, True


def apply_records(
    state: State, config: Config, records: Mapping[str, str | None], today: str
) -> Config:
    """사이트 기록을 상태와 설정에 반영한다.

    틴팅 · 물건 · 인도의 완료는 기록에 이름이 있을 때만 넣거나 뺀다.
    이미 완료면 날짜를 바꾸지 않는다.
    추천 업체 선택(tintPick)은 설정 파일을 고치지 않고 돌려주는 Config 에만 반영한다.

    Args:
        state: 고칠 상태(state.done).
        config: 지금 설정.
        records: 사이트 기록({key: value}). None 값은 지운 것이다.
        today: 오늘 날짜 YYYY-MM-DD.

    Returns:
        추천 업체가 바뀐 Config(바뀐 게 없으면 같은 객체).
    """
    # 전부 지운 뒤에는 이름이 남지 않는다. 사이트에서 온 완료만 풀고 손 표시는 둔다
    cleared = "cleared" in records
    fixed = {"tint": TINT, "date:delivered": DELIVERED}
    names = fixed | {f"bought:{item.id}": item.id for item in config.items}
    for key, name in names.items():
        if key in records or (cleared and name in state.done_site):
            _set_done(state, name, records.get(key), today)
    picked = records.get("tintPick")
    return _pick_shop(config, picked) if picked else config


def _set_done(state: State, name: str, value: str | None, today: str) -> None:
    """완료 표시를 넣거나(값이 있으면) 뺀다(값이 None 이면). 이미 있으면 날짜를 그대로 둔다."""
    if value is None:
        state.done.pop(name, None)
        if name in state.done_site:
            state.done_site.remove(name)
        return
    if name not in state.done:
        state.done[name] = today
        if name not in state.done_site:
            state.done_site.append(name)


def _pick_shop(config: Config, shop_id: str) -> Config:
    """고른 업체를 추천으로, 원래 추천을 대안으로 바꾼 Config. 모르는 id 면 그대로."""
    if not any(shop.id == shop_id for shop in config.shops):
        return config
    shops: list[Shop] = []
    for shop in config.shops:
        if shop.id == shop_id:
            shops.append(replace(shop, role="추천"))
        elif shop.role == "추천":
            shops.append(replace(shop, role="대안"))
        else:
            shops.append(shop)
    return replace(config, shops=tuple(shops))


def _due(
    records: Mapping[str, str | None] | None, state: State, today: str
) -> list[DueTask]:
    """기한 메일 후보. 기록을 못 읽었거나 자료가 없으면 없다."""
    if records is None:
        return []
    loaded = load_tasks(data_dir())
    if loaded is None:
        return []
    try:
        return due_tasks(loaded.items, loaded.profile, records, today, state.sent)
    except Exception as error:  # 자료 형식이 틀려도 다른 메일은 보낸다
        print(f"기한 메일을 건너뜁니다: {type(error).__name__}", file=sys.stderr)
        return []


def _work(folder: Path, today: str, dry_run: bool) -> int:
    base = load_config(folder / "config.json")
    state = load_state(folder / "state.json")
    site, records, record_failed = _read_site(folder / "site.json", state, today)
    broken = record_failed
    config = base if records is None else apply_records(state, base, records, today)
    changes: list[Change] = []
    lists: list[ItemList] = []
    read_today: dict[str, dict[str, int]] = {}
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

    news_on = bool(config.topics) and DELIVERED not in state.done
    topics = due_topics(config.topics, state.topic_ok, today) if news_on else []
    if topics:
        try:
            news, news_errors, read = fetch_news(topics, today, state.sent)
            state.topic_ok |= dict.fromkeys(read, today)
            changes += news
            for problem in news_errors:
                _log("제도", problem)
            if news_errors:
                _failed(state, "제도", today)
                broken = True
            else:
                _ok(state, "제도", today)
        except Exception as error:  # 한 갈래의 실패가 다른 갈래를 막지 않는다
            _log("제도", error)
            _failed(state, "제도", today)
            broken = True

    due = _due(records, state, today)
    found = list(changes)
    changes = [change for change in changes if change.id not in state.sent]
    sources: list[tuple[Source, bool]] = [
        ("후기", TINT not in state.done),
        ("가격", shopping),
        ("기록", (folder / "site.json").exists()),
        ("제도", news_on),
    ]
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
        due=due,
    )
    print(f"{today} 달라진 점 {len(changes)}건, 메일 {'있음' if message else '없음'}")
    if dry_run:
        if message:
            print("\n".join(message))
        return int(broken)
    if message:
        if send(*message, load_env(folder / "mail.env")):
            state.sent += [change.id for change in changes]
            state.sent += [task.stamp for task in due]
            state.failure_mailed += late
        else:
            print("메일을 보내지 못했습니다. 다음 실행에서 다시 보냅니다.", file=sys.stderr)
            _forget_today(state, changes, today)
            for change in changes:  # 알리지 못한 주제는 내일 다시 읽는다
                if change.id.startswith("news:"):
                    state.topic_ok.pop(change.id.split(":")[1], None)
            broken = True
    # 실행하는 동안 손으로 남긴 완료 표시를 덮어쓰지 않는다. 기록에서 온 완료는 다시 넣는다
    saved = load_state(folder / "state.json")
    state.done, state.done_site = saved.done, saved.done_site
    if records is not None:
        apply_records(state, base, records, today)
    active = [source for source, on in sources if on and source != "기록"]
    latest = _write_latest(folder, today, state, found, read_today, active)
    put_failed = False
    if site is not None and latest is not None and records is not None:
        try:
            put_morning(site, latest)
        except SiteError as error:
            if error.status != 409:  # 409 는 이미 더 새 결과가 올라가 있다는 뜻
                print(f"사이트에 올리지 못했습니다: {error}", file=sys.stderr)
                put_failed = True
    if put_failed:
        _failed(state, "기록", today)
        broken = True
    elif site is not None and not record_failed:
        _ok(state, "기록", today)
    save_state(folder / "state.json", state)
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
            if not args.dry_run:
                _record(folder, args.date, done=False, ok=False)
            if not args.dry_run and not stopped.exists():
                body = f"{args.date} 아침 확인이 설정이나 기록 파일 문제로 멈췄습니다."
                if send("아침 확인이 멈췄습니다", body, load_env(folder / "mail.env")):
                    stopped.touch()
            return 1
        if not args.dry_run:
            stopped.unlink(missing_ok=True)
            _record(folder, args.date, done=True, ok=result == 0)
        return result


if __name__ == "__main__":
    raise SystemExit(main())
