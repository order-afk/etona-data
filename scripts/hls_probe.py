"""Deep HLS check: does this address really deliver live video?

A playlist that answers "200 #EXTM3U" can still be dead: its variants may be gone,
its segments forbidden, or its clock stopped. So this follows the whole way a player
goes: master playlist -> variant -> a segment near the live edge -> first bytes of media, and then
looks again to see whether the playlist moved on. Like a player, it stays connected to
the same server all the way.

Standard library only, so that it runs on a bare GitHub runner.
"""
from __future__ import annotations

import http.client
import re
import ssl
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from urllib.parse import SplitResult, urljoin, urlsplit

DEFAULT_USER_AGENT = "Mozilla/5.0"
PLAYLIST_LIMIT = 1024 * 1024
SEGMENT_BYTES = 16 * 1024
MAX_REDIRECTS = 10
SEGMENTS_BEHIND_LIVE = 3
# The app never plays above this in TV mode, so a taller variant proves nothing.
PREFERRED_MAX_HEIGHT = 1080
# DRM methods. Media3 without a license server cannot play them.
UNPLAYABLE_KEY = re.compile(r"#EXT-X-(?:SESSION-)?KEY:.*METHOD=SAMPLE-AES", re.IGNORECASE)

OK = "ok"
GEO = "geo"  # Refused (401, 403, 451): often only refused for the country of the checker.
BROKEN = "broken"


@dataclass
class Result:
    url: str
    status: str = BROKEN
    reason: str = ""
    unreachable_part: str | None = None  # What got no answer at all: "playlist", "variant" or "segment".
    https: bool = False  # Of the address in the list. What it leads to is in plain_http.
    plain_http: str | None = None  # First server on the way, that was asked without HTTPS.
    redirected_to: str | None = None
    startup_ms: int | None = None
    heights: list[int] = field(default_factory=list)
    max_bitrate: int | None = None
    codecs: list[str] = field(default_factory=list)
    container: str | None = None
    target_duration: float | None = None
    window_seconds: float | None = None
    advancing: bool | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in (None, [], "")}


class ProbeError(Exception):
    def __init__(self, reason: str, status: str = BROKEN, unreachable_part: str | None = None):
        super().__init__(reason)
        self.status, self.unreachable_part = status, unreachable_part


class _Client:
    """Keeps one connection per host open, as players do.

    A name can stand for several servers that number their segments independently (TGRT
    Haber, December 2026). With a new connection per request, the playlist of one would be
    followed by a segment request to the other: 404, although the stream is fine.
    """

    def __init__(self, headers: dict[str, str], timeout: float):
        self.headers, self.timeout = headers, timeout
        self.connections: dict[tuple[str, str], http.client.HTTPConnection] = {}
        self.proxies = urllib.request.getproxies()
        self.plain_http: str | None = None

    def __enter__(self) -> _Client:
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def close(self) -> None:
        for connection in self.connections.values():
            connection.close()  # The next request opens it again.

    def get(self, url: str, what: str, first: int | None = None) -> tuple[bytes, str]:
        """The answer, or only its [first] bytes, and the address after redirects."""
        try:
            for _ in range(MAX_REDIRECTS):
                if urlsplit(url).scheme == "http":
                    self.plain_http = self.plain_http or urlsplit(url).netloc
                code, location, body = self._request(url, first)
                if code in (301, 302, 303, 307, 308) and location:
                    url = urljoin(url, location)
                    # DMAX sends other countries to a clip that says so. It plays, but it is not the channel.
                    if "geoblock" in url.lower():
                        raise ProbeError(f"{what}: bölge engeli yayınına yönlendirildi", GEO)
                elif code < 300:
                    return body, url
                else:
                    raise ProbeError(f"{what}: HTTP {code}", GEO if code in (401, 403, 451) else BROKEN)
        except ssl.SSLError as error:
            self.close()
            raise ProbeError(f"{what}: TLS ({error.reason})") from None
        except OSError as error:
            self.close()
            raise ProbeError(f"{what}: {error or type(error).__name__}", unreachable_part=what) from None
        except (http.client.HTTPException, ValueError) as error:
            self.close()
            raise ProbeError(f"{what}: {error or type(error).__name__}") from None
        raise ProbeError(f"{what}: çok fazla yönlendirme")

    def _request(self, url: str, first: int | None) -> tuple[int, str | None, bytes]:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("geçersiz adres")
        # Asking only for what is read leaves the connection usable afterwards.
        headers = {**self.headers, "Range": f"bytes=0-{first - 1}"} if first else self.headers
        key = (parts.scheme, parts.netloc)
        connection = self.connections.get(key)
        if connection is None:
            connection = self.connections[key] = self._connection(parts)
        idle = connection.sock is not None
        try:
            response = self._send(connection, parts, headers)
        except (ConnectionError, http.client.BadStatusLine, ssl.SSLError):
            if not idle:
                raise
            connection.close()  # The server had ended the idle connection: open another.
            response = self._send(connection, parts, headers)
        body = response.read(first or PLAYLIST_LIMIT)
        if not response.isclosed():
            connection.close()  # The rest of the answer is still on its way.
        return response.status, response.getheader("Location"), body

    def _send(self, connection, parts: SplitResult, headers: dict[str, str]) -> http.client.HTTPResponse:
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        if parts.scheme == "http" and self._proxy(parts):
            target = f"http://{parts.netloc}{target}"
        connection.request("GET", target, headers=headers)
        return connection.getresponse()

    def _proxy(self, parts: SplitResult) -> SplitResult | None:
        proxy = self.proxies.get(parts.scheme)
        return urlsplit(proxy) if proxy and not urllib.request.proxy_bypass(parts.hostname) else None

    def _connection(self, parts: SplitResult) -> http.client.HTTPConnection:
        secure, proxy = parts.scheme == "https", self._proxy(parts)
        kind = http.client.HTTPSConnection if secure else http.client.HTTPConnection
        if not proxy:
            return kind(parts.hostname, parts.port, timeout=self.timeout)
        connection = kind(proxy.hostname, proxy.port, timeout=self.timeout)
        if secure:
            connection.set_tunnel(parts.hostname, parts.port)
        return connection


def _playlist(client: _Client, url: str, what: str) -> tuple[list[str], str]:
    body, final_url = client.get(url, what)
    text = body.decode("utf-8", errors="ignore").lstrip("\ufeff").strip()
    if not text.startswith("#EXTM3U"):
        raise ProbeError(f"{what}: #EXTM3U yok")
    if UNPLAYABLE_KEY.search(text):
        raise ProbeError(f"{what}: DRM (SAMPLE-AES)")
    return [line.strip() for line in text.splitlines() if line.strip()], final_url


def _attribute(line: str, name: str) -> str | None:
    match = re.search(rf'[:,]{name}=(?:"([^"]*)"|([^,]*))', line)
    return (match.group(1) or match.group(2)) if match else None


def _variants(lines: list[str]) -> list[dict]:
    found = []
    for index, line in enumerate(lines):
        if not line.startswith("#EXT-X-STREAM-INF"):
            continue
        uri = next((other for other in lines[index + 1:] if not other.startswith("#")), None)
        if uri is None:
            continue
        resolution = re.search(r"\d+x(\d+)", _attribute(line, "RESOLUTION") or "")
        bandwidth = _attribute(line, "BANDWIDTH") or ""
        found.append({
            "uri": uri,
            "height": int(resolution.group(1)) if resolution else None,
            "bandwidth": int(bandwidth) if bandwidth.isdigit() else None,
            "codecs": _attribute(line, "CODECS"),
        })
    return found


def _segments(lines: list[str]) -> tuple[list[str], float, float, int]:
    """Segment addresses, target duration, length of the window and media sequence number."""
    uris, seconds, target, sequence = [], 0.0, 0.0, 0
    for index, line in enumerate(lines):
        if line.startswith("#EXTINF:"):
            duration = re.match(r"#EXTINF:([\d.]+)", line)
            seconds += float(duration.group(1)) if duration else 0
            uri = next((other for other in lines[index + 1:] if not other.startswith("#")), None)
            if uri:
                uris.append(uri)
        elif line.startswith("#EXT-X-TARGETDURATION:"):
            target = float(line.split(":", 1)[1])
        elif line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            sequence = int(line.split(":", 1)[1])
    return uris, target, seconds, sequence


def _container(data: bytes, encrypted: bool) -> str:
    if encrypted:
        return "aes-128"
    if data[:1] == b"\x47" and (len(data) < 189 or data[188:189] == b"\x47"):
        return "ts"
    if data[4:8] in (b"ftyp", b"styp", b"moof", b"sidx", b"emsg", b"prft"):
        return "fmp4"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xf1", b"\xff\xf9"):
        return "aac"
    raise ProbeError("segment: video verisi değil")


def probe(
    url: str,
    user_agent: str | None = None,
    referer: str | None = None,
    timeout: float = 12,
    check_advancing: bool = True,
) -> Result:
    """Never raises: every problem ends up in the result."""
    result = Result(url=url, https=urlsplit(url).scheme == "https")
    headers = {"User-Agent": user_agent or DEFAULT_USER_AGENT}
    if referer:
        headers["Referer"] = referer
    try:
        with _Client(headers, timeout) as client:
            try:
                _follow(client, result, check_advancing)
            finally:
                result.plain_http = client.plain_http
        result.status = OK
    except ProbeError as error:
        result.status, result.reason = error.status, str(error)
        result.unreachable_part = error.unreachable_part
    except Exception as error:  # A checker that crashes on odd input would hide all other results.
        result.reason = f"{type(error).__name__}: {error}"
    return result


def _follow(client: _Client, result: Result, check_advancing: bool) -> None:
    url, started = result.url, time.monotonic()
    lines, final_url = _playlist(client, url, "playlist")
    if final_url != url:
        result.redirected_to = final_url

    variants = _variants(lines)
    if variants:
        result.heights = sorted({v["height"] for v in variants if v["height"]})
        result.max_bitrate = max((v["bandwidth"] or 0 for v in variants), default=0) or None
        result.codecs = sorted({v["codecs"] for v in variants if v["codecs"]})
        fitting = [v for v in variants if (v["height"] or 0) <= PREFERRED_MAX_HEIGHT] or variants
        best = max(fitting, key=lambda v: (v["height"] or 0, v["bandwidth"] or 0))
        media_url = urljoin(final_url, best["uri"])
        lines, media_url = _playlist(client, media_url, "variant")
    else:
        media_url = final_url

    uris, target, window, sequence = _segments(lines)
    if not uris:
        raise ProbeError("variant: segment yok")
    result.target_duration, result.window_seconds = target, round(window, 1)
    if "#EXT-X-ENDLIST" in lines:
        raise ProbeError("canlı değil (ENDLIST)")

    encrypted = any(line.startswith("#EXT-X-KEY:") and "METHOD=NONE" not in line for line in lines)
    # Where players start. The newest segment may be listed a moment before it is served.
    start = uris[-min(SEGMENTS_BEHIND_LIVE, len(uris))]
    data, _ = client.get(urljoin(media_url, start), "segment", SEGMENT_BYTES)
    result.container = _container(data, encrypted)
    result.startup_ms = round((time.monotonic() - started) * 1000)

    if check_advancing:
        result.advancing = _advances(client, media_url, target, sequence, uris[-1])
        if not result.advancing:
            raise ProbeError("yayın ilerlemiyor (donmuş playlist)")


def _advances(client: _Client, url: str, target: float, sequence: int, last: str) -> bool:
    # Media3 itself gives up on a playlist after 3.5 target durations without a change.
    deadline = time.monotonic() + min(max(target, 2) * 3.5, 40)
    while time.monotonic() < deadline:
        time.sleep(min(max(target / 2, 1), 5))
        try:
            uris, _, _, newer = _segments(_playlist(client, url, "variant")[0])
        except ProbeError:
            continue
        if newer > sequence or (uris and uris[-1] != last):
            return True
    return False
