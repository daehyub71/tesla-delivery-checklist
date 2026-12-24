"""사이트 연결: 기록 읽기(GET /api/records)와 아침 결과 올리기(PUT /api/morning).

비밀값(Cloudflare Access 서비스 토큰)은 home()/site.json 에만 둔다.
오류 글과 repr 에는 비밀값 · 주소 · 응답 본문을 넣지 않는다.
"""

import http.client
import json
import os
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit

LOCAL_HOSTS = ("127.0.0.1", "localhost")
TIMEOUT_SECONDS = 20
MAX_BYTES = 1024 * 1024
USER_AGENT = "tdc-morning"
FILE_MODE = 0o600
BAD_URL = "site.json 의 url 은 https 주소여야 합니다(로컬만 http 127.0.0.1 · localhost 허용)"


class SiteError(RuntimeError):
    """사이트와 주고받을 때 실패. status 는 HTTP 응답 코드(없으면 None)다."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Site:
    """연결 정보. 비밀값은 repr 에 나오지 않는다."""

    url: str
    client_id: str = field(repr=False)
    client_secret: str = field(repr=False)


def _check_url(raw: str) -> str:
    """https 주소만 받는다. http 는 로컬 주소일 때만 허용한다.

    Args:
        raw: site.json 의 url 값.

    Returns:
        끝의 / 를 뗀 주소.

    Raises:
        SiteError: 형식이 맞지 않을 때.
    """
    try:
        parts = urlsplit(raw)
        host = parts.hostname
    except ValueError as exc:
        raise SiteError(BAD_URL) from exc
    if not host:
        raise SiteError(BAD_URL)
    if parts.scheme == "https" or (parts.scheme == "http" and host in LOCAL_HOSTS):
        return raw.rstrip("/")
    raise SiteError(BAD_URL)


def _is_local(url: str) -> bool:
    """주소가 이 맥(로컬)을 가리키는지."""
    return urlsplit(url).hostname in LOCAL_HOSTS


def load_site(path: Path) -> Site | None:
    """site.json 을 읽는다. 파일이 없으면 None(연결 전이라 고장이 아니다).

    Args:
        path: site.json 경로.

    Returns:
        연결 정보, 또는 파일이 없으면 None.

    Raises:
        SiteError: 파일이 깨졌거나 값의 형식이 틀렸을 때. 값은 글에 넣지 않는다.
    """
    if not path.exists():
        return None
    if path.stat().st_mode & 0o077:
        os.chmod(path, FILE_MODE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SiteError("site.json 을 읽을 수 없습니다") from exc
    if not isinstance(data, dict):
        raise SiteError("site.json 최상위는 객체여야 합니다")
    for key in ("url", "clientId", "clientSecret"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise SiteError(f"site.json 의 {key} 값이 없거나 글이 아닙니다")
        if key != "url" and not value.isascii():
            raise SiteError(f"site.json 의 {key} 는 영문 · 숫자 글이어야 합니다")
    return Site(
        url=_check_url(data["url"]),
        client_id=data["clientId"],
        client_secret=data["clientSecret"],
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """리다이렉트를 따라가지 않는다. 비밀 헤더가 다른 주소로 가는 것을 막는다."""

    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def _request(site: Site, method: str, path: str, body: bytes | None = None) -> bytes:
    """사이트에 한 번 요청하고 응답 본문을 돌려준다.

    Args:
        site: 연결 정보.
        method: GET 또는 PUT.
        path: 주소 뒤쪽 경로.
        body: 보낼 본문(없으면 None).

    Returns:
        응답 본문 바이트(1MB 까지).

    Raises:
        SiteError: 연결 실패, 2xx 가 아닌 응답(리다이렉트 포함), 응답이 너무 큼.
    """
    headers = {
        "CF-Access-Client-Id": site.client_id,
        "CF-Access-Client-Secret": site.client_secret,
        "User-Agent": USER_AGENT,
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    if _is_local(site.url):
        headers["x-local-role"] = "mac"
    request = urllib.request.Request(f"{site.url}{path}", data=body, method=method, headers=headers)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            status: int = response.status
            data: bytes = response.read(MAX_BYTES + 1)
    except HTTPError as exc:
        exc.close()
        raise SiteError(f"사이트가 HTTP {exc.code} 로 응답했습니다", status=exc.code) from None
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise SiteError(f"사이트에 연결하지 못했습니다 ({type(exc).__name__})") from None
    if not 200 <= status < 300:
        raise SiteError(f"사이트가 HTTP {status} 로 응답했습니다", status=status)
    if len(data) > MAX_BYTES:
        raise SiteError("사이트 응답이 너무 큽니다")
    return data


def _json_body(data: bytes) -> Any:
    """응답 본문을 JSON 으로. 깨졌으면 SiteError(본문은 넣지 않는다)."""
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise SiteError("사이트 응답 형식이 틀렸습니다") from exc


def read_records(site: Site) -> dict[str, str | None]:
    """기록을 읽는다. value 가 None 이면 지운 것이다.

    Args:
        site: 연결 정보.

    Returns:
        {key: value} 사전.

    Raises:
        SiteError: 연결 실패 또는 응답 형식이 틀렸을 때.
    """
    raw = _json_body(_request(site, "GET", "/api/records"))
    entries = raw.get("entries") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        raise SiteError("사이트 응답 형식이 틀렸습니다")
    records: dict[str, str | None] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise SiteError("사이트 응답 형식이 틀렸습니다")
        key, value = entry.get("key"), entry.get("value")
        if not isinstance(key, str) or not key or not (value is None or isinstance(value, str)):
            raise SiteError("사이트 응답 형식이 틀렸습니다")
        records[key] = value
    return records


def put_morning(site: Site, payload: Mapping[str, Any]) -> None:
    """아침 결과(latest.json 내용)를 올린다.

    Args:
        site: 연결 정보.
        payload: JSON 으로 보낼 사전.

    Raises:
        SiteError: 2xx 가 아니면. 409 는 status 가 409 다.
    """
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    _request(site, "PUT", "/api/morning", body)
