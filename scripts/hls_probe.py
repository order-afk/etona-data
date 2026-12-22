"""Deep HLS check: does this address really deliver live video?

A playlist that answers "200 #EXTM3U" can still be dead: its variants may be gone,
its segments forbidden, or its clock stopped. So this follows the whole way a player
goes: master playlist -> variant -> a segment near the live edge -> first bytes of media, and then
looks again to see whether the playlist moved on.

Standard library only, so that it runs on a bare GitHub runner.
"""
from __future__ import annotations

import re
import ssl
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from urllib.parse import urljoin, urlsplit

DEFAULT_USER_AGENT = "Mozilla/5.0"
PLAYLIST_LIMIT = 1024 * 1024
SEGMENT_BYTES = 16 * 1024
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
    https: bool = False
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
    def __init__(self, reason: str, status: str = BROKEN):
        super().__init__(reason)
        self.status = status


def _get(url: str, headers: dict[str, str], timeout: float, limit: int, what: str) -> tuple[bytes, str]:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(limit), response.geturl()
    except urllib.error.HTTPError as error:
        status = GEO if error.code in (401, 403, 451) else BROKEN
        raise ProbeError(f"{what}: HTTP {error.code}", status) from None
    except ssl.SSLError as error:
        raise ProbeError(f"{what}: TLS ({error.reason})") from None
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise ProbeError(f"{what}: {getattr(error, 'reason', error)}") from None


def _playlist(url: str, headers: dict[str, str], timeout: float, what: str) -> tuple[list[str], str]:
    body, final_url = _get(url, headers, timeout, PLAYLIST_LIMIT, what)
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
    started = time.monotonic()
    try:
        lines, final_url = _playlist(url, headers, timeout, "playlist")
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
            lines, media_url = _playlist(media_url, headers, timeout, "variant")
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
        data, _ = _get(urljoin(media_url, start), headers, timeout, SEGMENT_BYTES, "segment")
        result.container = _container(data, encrypted)
        result.startup_ms = round((time.monotonic() - started) * 1000)

        if check_advancing:
            result.advancing = _advances(media_url, headers, timeout, target, sequence, uris[-1])
            if not result.advancing:
                raise ProbeError("yayın ilerlemiyor (donmuş playlist)")
        result.status = OK
    except ProbeError as error:
        result.status, result.reason = error.status, str(error)
    except Exception as error:  # A checker that crashes on odd input would hide all other results.
        result.reason = f"{type(error).__name__}: {error}"
    return result


def _advances(url: str, headers: dict, timeout: float, target: float, sequence: int, last: str) -> bool:
    # Media3 itself gives up on a playlist after 3.5 target durations without a change.
    deadline = time.monotonic() + min(max(target, 2) * 3.5, 40)
    while time.monotonic() < deadline:
        time.sleep(min(max(target / 2, 1), 5))
        try:
            uris, _, _, newer = _segments(_playlist(url, headers, timeout, "variant")[0])
        except ProbeError:
            continue
        if newer > sequence or (uris and uris[-1] != last):
            return True
    return False
