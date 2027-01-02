#!/usr/bin/env python3
"""Checks channels.json, every stream in it and the EPG feed.

    python3 scripts/check_streams.py                 everything (about a minute)
    python3 scripts/check_streams.py --schema-only   no network, for pull requests
    python3 scripts/check_streams.py --channel dmax  one channel

Writes stream_report.md (for people, becomes the GitHub issue) and stream_report.json.
Exit code: 0 fine, 1 a channel has no working source or the EPG is down, 2 invalid channels.json.

What a result means depends on where this runs: some broadcasters refuse foreign
countries. Such a source counts as "region", not as broken. So does a relay whose own
playlist loads but leads to a server that does not answer. A relay that is refused is broken
everywhere: it is the shared token that no longer works. In Türkiye nothing is blocked by region, so
there every refusal (401, 403, 451) and a silent relay are outages:

    python3 scripts/check_streams.py --in-turkiye
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hls_probe import BROKEN, GEO, OK, Result, probe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "channels.json"
WORKERS = 32  # They only wait for the network.
RETRY_DELAY_SECONDS = 15
# Playlists here only point to a server elsewhere (KRT: see SOURCES.md), which drops
# connections from abroad instead of answering 403. A 403 from it is no region block: in December
# 2026 it came in Türkiye and abroad alike.
RELAY_HOSTS = {"raw.githubusercontent.com"}
# Ids the app keeps for itself (ChannelConfig.kt); it drops categories that use them.
RESERVED_CATEGORIES = {"harici", "favoriler"}


# ------------------------------------------------------------------ Schema


def schema_errors(data: dict) -> list[str]:
    """What the app's parser would drop or refuse, plus mistakes that are easy to make by hand."""
    errors: list[str] = []
    categories = [c.get("id") for c in data.get("categories", [])]
    for identifier in categories:
        if not identifier or categories.count(identifier) > 1 or identifier in RESERVED_CATEGORIES:
            errors.append(f"kategori `{identifier}`: boş, tekrar eden veya ayrılmış ID")
    for category in data.get("categories", []):
        if not category.get("name"):
            errors.append(f"kategori `{category.get('id')}`: adı yok")

    channels = data.get("channels", [])
    if not channels:
        errors.append("kanal yok")
    ids = [c.get("id") for c in channels]
    orders = [c.get("order") for c in channels]
    for channel in channels:
        name = channel.get("id") or channel.get("name") or "?"
        if not channel.get("id") or ids.count(channel["id"]) > 1:
            errors.append(f"{name}: boş veya tekrar eden ID")
        if not channel.get("name"):
            errors.append(f"{name}: adı yok")
        if channel.get("categoryId") not in categories:
            errors.append(f"{name}: tanımsız kategori `{channel.get('categoryId')}`")
        if not isinstance(channel.get("order"), int) or orders.count(channel["order"]) > 1:
            errors.append(f"{name}: `order` eksik veya tekrar ediyor")
        streams = channel.get("streams") or []
        if not streams:
            errors.append(f"{name}: akış yok")
        urls = [s.get("url", "") for s in streams]
        for stream in streams:
            url = stream.get("url", "")
            if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname or re.search(r"\s", url):
                errors.append(f"{name}: geçersiz adres `{url}`")
            if urls.count(url) > 1:
                errors.append(f"{name}: tekrar eden adres `{url}`")
            unknown = set(stream) - {"url", "userAgent", "referer"}
            if unknown:
                errors.append(f"{name}: uygulamanın bilmediği alan {sorted(unknown)}")
    return list(dict.fromkeys(errors))


# --------------------------------------------------------------------- EPG


def check_epg(url: str, epg_ids: set[str]) -> tuple[str | None, list[str]]:
    """An error or None, and the EPG ids without any program in the feed."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=40) as response:
            raw = response.read(60 * 1024 * 1024)
        text = gzip.open(io.BytesIO(raw)).read() if raw[:2] == b"\x1f\x8b" else raw
    except Exception as error:
        return str(error), []
    if b"<tv" not in text[:4096]:
        return "geçerli XMLTV değil", []
    now = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S").encode()
    upcoming = {
        channel.decode("utf-8", "ignore")
        for attributes in re.findall(rb"<programme ([^>]*)>", text)
        for channel, stop in [(_attribute(attributes, b"channel"), _attribute(attributes, b"stop"))]
        # Offsets are ignored: this only has to notice a feed that ended days ago.
        if stop[:14] > now
    }
    if not upcoming & epg_ids:
        return "kanallarımız için güncel program yok", []
    return None, sorted(epg_ids - upcoming)


def _attribute(attributes: bytes, name: bytes) -> bytes:
    match = re.search(name + rb'="([^"]*)"', attributes)
    return match.group(1) if match else b""


# ----------------------------------------------------------------- Streams


def check_streams(channels: list[dict], in_turkiye: bool = False) -> dict[tuple[str, int], Result]:
    jobs = [(c["id"], i, s) for c in channels for i, s in enumerate(c["streams"])]

    def run(job):
        identifier, index, stream = job
        result = probe(stream["url"], stream.get("userAgent"), stream.get("referer"))
        if result.status == GEO and (in_turkiye or is_relay(result)):
            result.status = BROKEN
        return (identifier, index), result

    with ThreadPoolExecutor(WORKERS) as pool:
        results = dict(pool.map(run, jobs))
        # One bad moment is not an outage: whatever failed gets a second chance a little later.
        failed = [job for job in jobs if results[job[0], job[1]].status == BROKEN]
        if failed:
            time.sleep(RETRY_DELAY_SECONDS)
            results.update(pool.map(run, failed))
    return results


def is_relay(result: Result) -> bool:
    return urlsplit(result.url).hostname in RELAY_HOSTS


def region_blocked_relays(results: dict[tuple[str, int], Result]) -> None:
    """Abroad, silence behind a relay says nothing. A relay that is gone itself stays broken."""
    for result in results.values():
        if result.status == BROKEN and is_relay(result) and result.unreachable_part in ("variant", "segment"):
            result.status = GEO
            result.reason += " (aktarıcı açılıyor, arkasındaki sunucu bu ülkeye yanıt vermiyor)"


def channel_verdict(statuses: list[str]) -> str:
    if OK in statuses:
        return OK
    return GEO if GEO in statuses else BROKEN


# ------------------------------------------------------------------ Report


def _load_epg_policies(channels: list[dict]) -> tuple[set[str], set[str]]:
    """Return (required_epg_ids, optional_epg_ids) from epg-sources.json if present."""
    policy_file = ROOT / "epg-sources.json"
    if not policy_file.is_file():
        return {c["epgId"] for c in channels if c.get("epgId")}, set()
    try:
        cfg = json.loads(policy_file.read_text(encoding="utf-8")).get("channels", {})
    except Exception:
        return {c["epgId"] for c in channels if c.get("epgId")}, set()
    required: set[str] = set()
    optional: set[str] = set()
    for ch in channels:
        epg_id = ch.get("epgId")
        if not epg_id:
            continue
        policy = cfg.get(ch["id"], {}).get("policy", "required")
        if policy == "required":
            required.add(epg_id)
        elif policy == "optional":
            optional.add(epg_id)
    return required, optional


def write_report(
    channels,
    results,
    epg_error,
    epg_missing,
    output: Path,
    required_epg_ids: set[str] | None = None,
) -> bool:
    names = {c["id"]: c.get("name", c["id"]) for c in channels}
    by_channel = {c["id"]: [results[c["id"], i] for i in range(len(c["streams"]))] for c in channels}
    verdicts = {i: channel_verdict([r.status for r in rs]) for i, rs in by_channel.items()}

    def lines_for(wanted):
        for identifier, streams in by_channel.items():
            for index, result in enumerate(streams, start=1):
                if wanted(identifier, index, result):
                    host = urlsplit(result.url).hostname
                    yield f"- **{names[identifier]}** (akış #{index}, `{host}`): {result.reason}"

    dead = [i for i, v in verdicts.items() if v == BROKEN]
    region = [i for i, v in verdicts.items() if v == GEO]
    single = [i for i, rs in by_channel.items() if len(rs) == 1]
    insecure = [f"- **{names[i]}** (akış #{number}): `{r.plain_http}`"
                for i, rs in by_channel.items() for number, r in enumerate(rs, start=1) if r.plain_http]
    alive = sum(r.status == OK for r in results.values())
    if required_epg_ids is None:
        required_missing: list[str] = []
        optional_missing: list[str] = list(epg_missing)
    else:
        required_missing = [i for i in epg_missing if i in required_epg_ids]
        optional_missing = [i for i in epg_missing if i not in required_epg_ids]
    critical = bool(dead or epg_error or required_missing)

    text = [
        "## Etona Günlük Yayın & EPG Kontrolü",
        f"- **Oynatılabilen akış:** {alive} / {len(results)}",
        f"- **Çalışan kaynağı olmayan kanal:** {len(dead)}",
        f"- **Yalnızca bölge kısıtlı kaynağı olan kanal:** {len(region)}",
        f"- **Tek kaynaklı kanal:** {len(single)} / {len(channels)}",
        "",
    ]
    sections = [
        ("### ❌ Kritik: hiçbir kaynağı çalışmıyor", list(lines_for(lambda i, n, r: i in dead))),
        ("### ❌ EPG", [f"- {epg_error}"] if epg_error else []),
        ("### ❌ Kritik: zorunlu kanalda güncel EPG verisi yok", [f"- `{i}`" for i in required_missing]),
        ("### ⚠️ Bozuk kaynak (kanal yedekle çalışıyor)",
         list(lines_for(lambda i, n, r: i not in dead and r.status == BROKEN))),
        ("### 🌍 Uyarı: bu ülkeden doğrulanamadı (bölge kısıtı, arıza sayılmaz)", list(lines_for(lambda i, n, r: r.status == GEO))),
        ("### ℹ️ Güvensiz (http) kaynak", insecure),
        ("### ℹ️ EPG verisi olmayan kanal", [f"- `{i}`" for i in optional_missing]),
    ]
    for title, items in sections:
        if items:
            text += [title, *items, ""]
    report = "\n".join(text)
    (output / "stream_report.md").write_text(report, encoding="utf-8")
    (output / "stream_report.json").write_text(json.dumps({
        "checkedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "critical": critical,
        "epg": {
            "error": epg_error,
            "missing": epg_missing,
            "requiredMissing": required_missing,
            "optionalMissing": optional_missing,
        },
        "channels": {
            i: {"verdict": verdicts[i], "streams": [r.as_dict() for r in rs]} for i, rs in by_channel.items()
        },
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report)
    return critical


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    arguments.add_argument("--schema-only", action="store_true")
    arguments.add_argument("--channel", action="append", default=[])
    arguments.add_argument("--in-turkiye", action="store_true", help="any refusal or silent relay is an outage, not a region block")
    arguments.add_argument("--output", type=Path, default=ROOT)
    options = arguments.parse_args()

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    errors = schema_errors(data)
    if errors:
        print("channels.json geçersiz:\n" + "\n".join(f"- {e}" for e in errors))
        return 2
    print(f"channels.json geçerli: {len(data['channels'])} kanal")
    if options.schema_only:
        return 0

    channels = [c for c in data["channels"] if not options.channel or c["id"] in options.channel]
    if not channels:
        print("Böyle bir kanal yok")
        return 2
    epg_error, epg_missing = None, []
    required_epg_ids: set[str] | None = None
    if data.get("epgUrl") and not options.channel:
        required_epg_ids, optional_epg_ids = _load_epg_policies(channels)
        epg_error, epg_missing = check_epg(data["epgUrl"], required_epg_ids | optional_epg_ids)
    results = check_streams(channels, options.in_turkiye)
    if not options.in_turkiye:
        region_blocked_relays(results)
    return int(write_report(channels, results, epg_error, epg_missing, options.output, required_epg_ids))


if __name__ == "__main__":
    sys.exit(main())
