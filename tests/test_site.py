"""사이트 연결 시험. 바깥으로 나가지 않고 127.0.0.1 임시 서버만 쓴다. 값은 모두 지어냈다."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from morning import site as site_mod
from morning.site import Site, SiteError, load_site, put_morning, read_records

SECRET = "fake-secret-value-123"
CLIENT = "fake-client-id.access"


class Fake:
    """서버가 받은 요청을 모으고, 다음 응답을 정해 둔다."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.reply: tuple[int, bytes, dict[str, str]] = (200, b"{}", {})


@pytest.fixture
def fake() -> Iterator[tuple[Fake, str]]:
    box = Fake()

    class Handler(BaseHTTPRequestHandler):
        def _serve(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            headers = {k.lower(): v for k, v in self.headers.items()}
            box.requests.append(
                {"method": self.command, "path": self.path, "headers": headers, "body": body}
            )
            status, data, extra = box.reply
            self.send_response(status)
            for key, value in extra.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = _serve
        do_PUT = _serve

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield box, f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def _site(url: str) -> Site:
    return Site(url=url, client_id=CLIENT, client_secret=SECRET)


def _write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


GOOD = {"url": "https://site.example.test/", "clientId": CLIENT, "clientSecret": SECRET}


def test_site_missing_file_is_none(tmp_path: Path) -> None:
    assert load_site(tmp_path / "site.json") is None


def test_site_https_url_is_kept_without_trailing_slash(tmp_path: Path) -> None:
    site = load_site(_write(tmp_path / "site.json", GOOD))
    assert site is not None and site.url == "https://site.example.test"


def test_site_http_remote_is_rejected(tmp_path: Path) -> None:
    bad = {**GOOD, "url": "http://site.example.test"}
    with pytest.raises(SiteError):
        load_site(_write(tmp_path / "site.json", bad))


def test_site_http_localhost_is_allowed(tmp_path: Path) -> None:
    for url in ("http://127.0.0.1:8787", "http://localhost:8787"):
        site = load_site(_write(tmp_path / "site.json", {**GOOD, "url": url}))
        assert site is not None and site.url == url


def test_site_broken_format_raises_without_secret(tmp_path: Path) -> None:
    path = tmp_path / "site.json"
    path.write_text('{"clientSecret": "' + SECRET + '", 깨짐', encoding="utf-8")
    with pytest.raises(SiteError) as caught:
        load_site(path)
    assert SECRET not in str(caught.value)
    missing = {"url": "https://site.example.test", "clientId": CLIENT}
    with pytest.raises(SiteError):
        load_site(_write(tmp_path / "site.json", missing))


def test_site_group_readable_file_is_made_private(tmp_path: Path) -> None:
    path = _write(tmp_path / "site.json", GOOD)
    path.chmod(0o644)
    load_site(path)
    assert path.stat().st_mode & 0o077 == 0


def test_site_repr_hides_secrets() -> None:
    text = repr(_site("https://site.example.test"))
    assert SECRET not in text and CLIENT not in text


def test_site_read_records_maps_values_and_nulls(fake: tuple[Fake, str]) -> None:
    box, url = fake
    box.reply = (
        200,
        json.dumps(
            {
                "entries": [
                    {"key": "tint", "value": "1", "at": 1},
                    {"key": "bought:mat", "value": None, "at": 2},
                ]
            }
        ).encode(),
        {},
    )
    records = read_records(_site(url))
    assert records == {"tint": "1", "bought:mat": None}
    request = box.requests[0]
    assert request["method"] == "GET" and request["path"] == "/api/records"
    assert request["headers"]["cf-access-client-id"] == CLIENT
    assert request["headers"]["cf-access-client-secret"] == SECRET
    assert request["headers"]["user-agent"] == "tdc-morning"
    assert "x-local-role" in request["headers"]


def test_site_local_role_is_only_for_local_url() -> None:
    assert site_mod._is_local("http://127.0.0.1:8787") is True
    assert site_mod._is_local("https://site.example.test") is False


def test_site_read_records_bad_shape_raises(fake: tuple[Fake, str]) -> None:
    box, url = fake
    box.reply = (200, '{"entries": "아님"}'.encode(), {})
    with pytest.raises(SiteError):
        read_records(_site(url))
    box.reply = (200, b'{"entries": [{"key": 3, "value": "1"}]}', {})
    with pytest.raises(SiteError):
        read_records(_site(url))


def test_site_redirect_is_failure_and_not_followed(fake: tuple[Fake, str]) -> None:
    box, url = fake
    box.reply = (302, b"", {"Location": f"{url}/login"})
    with pytest.raises(SiteError) as caught:
        read_records(_site(url))
    assert caught.value.status == 302
    assert len(box.requests) == 1


def test_site_error_text_hides_secret_url_and_body(fake: tuple[Fake, str]) -> None:
    box, url = fake
    box.reply = (500, f"{SECRET} {url}".encode(), {})
    with pytest.raises(SiteError) as caught:
        put_morning(_site(url), {"a": 1})
    text = str(caught.value) + repr(caught.value)
    assert SECRET not in text and url not in text and "500" in str(caught.value)


def test_site_put_conflict_has_status_409(fake: tuple[Fake, str]) -> None:
    box, url = fake
    box.reply = (409, b"{}", {})
    with pytest.raises(SiteError) as caught:
        put_morning(_site(url), {"a": 1})
    assert caught.value.status == 409


def test_site_put_sends_json_body(fake: tuple[Fake, str]) -> None:
    box, url = fake
    put_morning(_site(url), {"ranAt": "2027-01-02T07:00:00+09:00", "changes": []})
    request = box.requests[0]
    assert request["method"] == "PUT" and request["path"] == "/api/morning"
    assert json.loads(request["body"].decode("utf-8"))["changes"] == []


def test_site_oversized_response_is_refused(fake: tuple[Fake, str]) -> None:
    box, url = fake
    box.reply = (200, b"x" * (site_mod.MAX_BYTES + 10), {})
    with pytest.raises(SiteError):
        read_records(_site(url))
