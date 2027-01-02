#!/usr/bin/env python3
"""Multi-source XMLTV EPG aggregator for etona-data (Python stdlib only).

Compiles a compact, filtered, canonical epg.xml.gz containing ONLY Etona's
channels with epgId values matching channels.json verbatim.
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import re
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

VALID_POLICIES = {"required", "optional", "none"}
CUTOFF_HOURS = 3
USER_AGENT = "Mozilla/5.0 (compatible; etona-epg-builder/1.0)"
MAX_FEED_BYTES = 80 * 1024 * 1024  # 80 MiB safety cap per feed


def parse_xmltv_ts(value: str | None) -> datetime | None:
    """Parse an XMLTV timestamp into a timezone-aware UTC datetime."""
    if not value:
        return None
    s = value.strip()
    m = re.match(r"^(\d{8,14})(?:\s*([+-]\d{4}|Z))?$", s)
    if not m:
        return None
    digits, tz = m.group(1), m.group(2)
    digits = digits.ljust(14, "0")[:14]
    try:
        dt = datetime.strptime(digits, "%Y%m%d%H%M%S")
    except ValueError:
        return None
    if tz and tz != "Z":
        sign = 1 if tz[0] == "+" else -1
        hh, mm = int(tz[1:3]), int(tz[3:5])
        if hh > 23 or mm > 59:
            return None
        dt = dt - timedelta(hours=sign * hh, minutes=sign * mm)
    return dt.replace(tzinfo=timezone.utc)


def format_xmltv_ts(dt: datetime) -> str:
    """Format a UTC datetime as canonical XMLTV `YYYYMMDDHHmmss +0000`."""
    return dt.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S +0000")


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _read_xml_bytes(raw: bytes) -> bytes:
    if raw[:2] == b"\x1f\x8b":
        return gzip.decompress(raw)
    return raw


def fetch_feed(url: str, timeout_sec: int = 40) -> tuple[bytes, int]:
    """Download a feed (supports http/https/file) and return (xml_bytes, raw_size)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        raw = resp.read(MAX_FEED_BYTES + 1)
        if len(raw) > MAX_FEED_BYTES:
            raise ValueError(f"feed exceeds {MAX_FEED_BYTES} bytes limit")
    xml_bytes = _read_xml_bytes(raw)
    return xml_bytes, len(raw)


def parse_xmltv_feed(
    xml_bytes: bytes,
    now_utc: datetime,
    wanted_ids: set[str] | None = None,
) -> dict:
    """Parse an XMLTV feed into compact per-channel dicts and health stats.

    If wanted_ids is provided, only elements matching those channel IDs are
    retained in memory while health stats still reflect the full feed.
    """
    cutoff = now_utc - timedelta(hours=CUTOFF_HOURS)
    channel_elems: dict[str, ET.Element] = {}
    programmes: dict[str, list[tuple[datetime, datetime, ET.Element]]] = defaultdict(list)

    all_channels = 0
    total_programmes = 0
    future_by_channel: dict[str, int] = defaultdict(int)
    max_stop: datetime | None = None

    stream = io.BytesIO(xml_bytes)
    for _, elem in ET.iterparse(stream, events=("end",)):
        tag = _local_tag(elem.tag)
        if tag == "channel":
            cid = elem.attrib.get("id", "").strip()
            if cid:
                all_channels += 1
                if wanted_ids is None or cid in wanted_ids:
                    channel_elems[cid] = elem
                    continue
            elem.clear()
        elif tag == "programme":
            total_programmes += 1
            cid = elem.attrib.get("channel", "").strip()
            start_dt = parse_xmltv_ts(elem.attrib.get("start"))
            stop_dt = parse_xmltv_ts(elem.attrib.get("stop"))
            if cid and stop_dt is not None:
                if max_stop is None or stop_dt > max_stop:
                    max_stop = stop_dt
                if stop_dt > now_utc:
                    future_by_channel[cid] += 1
            if (
                cid
                and start_dt is not None
                and stop_dt is not None
                and stop_dt > cutoff
                and (wanted_ids is None or cid in wanted_ids)
            ):
                elem.attrib["start"] = format_xmltv_ts(start_dt)
                elem.attrib["stop"] = format_xmltv_ts(stop_dt)
                programmes[cid].append((start_dt, stop_dt, elem))
                continue
            elem.clear()

    return {
        "channels": channel_elems,
        "programmes": dict(programmes),
        "futureByChannel": dict(future_by_channel),
        "stats": {
            "channelCount": all_channels,
            "programmeCount": total_programmes,
            "channelsWithFuture": sum(1 for v in future_by_channel.values() if v > 0),
            "maxStopUtc": max_stop.strftime("%Y-%m-%dT%H:%M:%SZ") if max_stop else None,
        },
    }


def load_previous_epg(previous_path: Path | None, now_utc: datetime, wanted_epg_ids: set[str]) -> dict | None:
    """Load unexpired programmes from a previous epg.xml.gz for carry-forward."""
    if not previous_path or not previous_path.is_file():
        return None
    try:
        raw = previous_path.read_bytes()
        xml_bytes = _read_xml_bytes(raw)
        return parse_xmltv_feed(xml_bytes, now_utc=now_utc, wanted_ids=wanted_epg_ids)
    except Exception as exc:
        print(f"WARN: failed to load previous EPG {previous_path}: {exc}", file=sys.stderr)
        return None


def _candidate_ids(value: str | list[str]) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def validate_epg_sources(
    channels_data: dict,
    sources_data: dict,
    sources_md_text: str | None = None,
) -> list[str]:
    """Validate epg-sources.json consistency against channels.json and SOURCES.md."""
    errors: list[str] = []

    if not isinstance(sources_data, dict):
        return ["epg-sources.json: root must be a JSON object"]
    if sources_data.get("version") != 1:
        errors.append(f"epg-sources.json: unsupported version {sources_data.get('version')!r}")

    src_list = sources_data.get("sources")
    if not isinstance(src_list, list) or not src_list:
        return errors + ["epg-sources.json: `sources` must be a non-empty list"]

    defined_source_ids: set[str] = set()
    for idx, src in enumerate(src_list):
        if not isinstance(src, dict):
            errors.append(f"sources[{idx}]: must be an object")
            continue
        sid = src.get("id")
        url = src.get("url")
        timeout_sec = src.get("timeoutSec")
        license_note = src.get("licenseNote")
        if not isinstance(sid, str) or not sid or sid != sid.strip():
            errors.append(f"sources[{idx}]: invalid `id` {sid!r}")
        elif sid in defined_source_ids:
            errors.append(f"sources[{idx}]: duplicate source id `{sid}`")
        else:
            defined_source_ids.add(sid)

        if not isinstance(url, str) or not url:
            errors.append(f"sources[{sid}]: missing `url`")
        else:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname:
                errors.append(f"sources[{sid}]: `url` must be HTTPS (`{url}`)")
            if sources_md_text is not None and url not in sources_md_text:
                errors.append(f"sources[{sid}]: URL `{url}` is not documented in SOURCES.md")

        if not isinstance(timeout_sec, int) or isinstance(timeout_sec, bool) or timeout_sec <= 0:
            errors.append(f"sources[{sid}]: `timeoutSec` must be a positive integer")
        if not isinstance(license_note, str) or not license_note.strip():
            errors.append(f"sources[{sid}]: missing `licenseNote`")

    cfg_channels = sources_data.get("channels")
    if not isinstance(cfg_channels, dict):
        return errors + ["epg-sources.json: `channels` must be an object"]

    catalog_channels = {c["id"]: c for c in channels_data.get("channels", [])}
    missing_ids = sorted(set(catalog_channels) - set(cfg_channels))
    extra_ids = sorted(set(cfg_channels) - set(catalog_channels))
    if missing_ids:
        errors.append(f"epg-sources.json: missing channel ids: {', '.join(missing_ids)}")
    if extra_ids:
        errors.append(f"epg-sources.json: unknown channel ids: {', '.join(extra_ids)}")

    for cid, cat_ch in catalog_channels.items():
        entry = cfg_channels.get(cid)
        if not isinstance(entry, dict):
            if cid in cfg_channels:
                errors.append(f"channels.{cid}: must be an object")
            continue
        policy = entry.get("policy")
        if policy not in VALID_POLICIES:
            errors.append(f"channels.{cid}: invalid policy {policy!r}")
            continue
        epg_id = cat_ch.get("epgId")
        if policy in ("required", "optional"):
            if not isinstance(epg_id, str) or not epg_id.strip():
                errors.append(f"channels.{cid}: policy `{policy}` requires non-null epgId in channels.json")
        elif policy == "none":
            if epg_id is not None:
                errors.append(f"channels.{cid}: policy `none` requires epgId == null in channels.json (got {epg_id!r})")

        src_map = entry.get("sources")
        if not isinstance(src_map, dict):
            errors.append(f"channels.{cid}: `sources` must be an object")
            continue
        if policy in ("required", "optional") and not src_map:
            errors.append(f"channels.{cid}: policy `{policy}` must map at least one source")
        if policy == "none" and src_map:
            errors.append(f"channels.{cid}: policy `none` must have empty `sources`")
        for sid, val in src_map.items():
            if sid not in defined_source_ids:
                errors.append(f"channels.{cid}: references unknown source `{sid}`")
            if isinstance(val, str):
                if not val.strip():
                    errors.append(f"channels.{cid}.{sid}: empty channel id string")
            elif isinstance(val, list):
                if not val or any(not isinstance(v, str) or not v.strip() for v in val):
                    errors.append(f"channels.{cid}.{sid}: channel id list must be non-empty strings")
            else:
                errors.append(f"channels.{cid}.{sid}: value must be string or list of strings")

    return errors


def _clone_channel_element(canonical_epg_id: str, fallback_name: str, src_elem: ET.Element | None) -> ET.Element:
    ch = ET.Element("channel", {"id": canonical_epg_id})
    has_display_name = False
    if src_elem is not None:
        for child in src_elem:
            tag = _local_tag(child.tag)
            if tag == "display-name":
                has_display_name = True
            cloned = ET.Element(tag, dict(child.attrib))
            cloned.text = child.text
            ch.append(cloned)
    if not has_display_name:
        dn = ET.SubElement(ch, "display-name")
        dn.text = fallback_name
    return ch


def _clone_programme_element(canonical_epg_id: str, src_elem: ET.Element) -> ET.Element:
    attrib = dict(src_elem.attrib)
    attrib["channel"] = canonical_epg_id
    prog = ET.Element("programme", attrib)
    prog.text = src_elem.text
    for child in src_elem:
        prog.append(_deep_clone_element(child))
    return prog


def _deep_clone_element(elem: ET.Element) -> ET.Element:
    cloned = ET.Element(_local_tag(elem.tag), dict(elem.attrib))
    cloned.text = elem.text
    cloned.tail = elem.tail
    for child in elem:
        cloned.append(_deep_clone_element(child))
    return cloned


def _programme_sort_key(item: tuple[datetime, datetime, ET.Element]) -> tuple[str, str, str]:
    start_dt, stop_dt, elem = item
    title = ""
    for child in elem:
        if _local_tag(child.tag) == "title" and child.text:
            title = child.text
            break
    return (format_xmltv_ts(start_dt), format_xmltv_ts(stop_dt), title)


def build_epg(
    channels_data: dict,
    sources_data: dict,
    now_utc: datetime | None = None,
    previous_path: Path | None = None,
    min_active_channels: int = 35,
    fetcher=fetch_feed,
) -> tuple[bytes, dict, bool]:
    """Build deterministic gzipped XMLTV bytes and a report dict.

    Returns (gzipped_bytes, report, anti_wipe_triggered).
    """
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)

    src_order = [s["id"] for s in sources_data["sources"]]
    cfg_channels = sources_data["channels"]

    # Determine wanted raw channel IDs per source to keep memory low
    wanted_by_source: dict[str, set[str]] = defaultdict(set)
    wanted_epg_ids: set[str] = set()
    for ch in channels_data["channels"]:
        cid = ch["id"]
        entry = cfg_channels[cid]
        if entry["policy"] == "none":
            continue
        if ch.get("epgId"):
            wanted_epg_ids.add(ch["epgId"])
        for sid, raw_val in entry["sources"].items():
            for cand in _candidate_ids(raw_val):
                wanted_by_source[sid].add(cand)

    # Fetch and parse each configured source gracefully
    parsed_sources: dict[str, dict] = {}
    source_reports: list[dict] = []
    for src in sources_data["sources"]:
        sid = src["id"]
        url = src["url"]
        timeout_sec = src.get("timeoutSec", 40)
        entry_rep = {
            "id": sid,
            "url": url,
            "ok": False,
            "error": None,
            "sizeBytes": 0,
            "channelCount": 0,
            "programmeCount": 0,
            "channelsWithFuture": 0,
            "maxStopUtc": None,
        }
        try:
            xml_bytes, raw_size = fetcher(url, timeout_sec)
            entry_rep["sizeBytes"] = raw_size
            parsed = parse_xmltv_feed(xml_bytes, now_utc=now_utc, wanted_ids=wanted_by_source[sid])
            parsed_sources[sid] = parsed
            entry_rep.update(parsed["stats"])
            entry_rep["ok"] = True
        except Exception as exc:
            entry_rep["error"] = str(exc)
        source_reports.append(entry_rep)

    # Load previous output for carry-forward if available
    previous = load_previous_epg(previous_path, now_utc=now_utc, wanted_epg_ids=wanted_epg_ids)

    # Select best source per channel (freshness-aware)
    tv_elem = ET.Element(
        "tv",
        {
            "generator-info-name": "etona-data/scripts/build_epg.py",
            "date": now_utc.strftime("%Y%m%d%H%M%S +0000"),
        },
    )
    channel_nodes: list[ET.Element] = []
    programme_nodes: list[ET.Element] = []
    channel_reports: dict[str, dict] = {}
    missing_required: list[str] = []
    source_breakdown: Counter[str] = Counter()
    active_channels = 0
    required_count = 0

    for ch in channels_data["channels"]:
        cid = ch["id"]
        name = ch["name"]
        epg_id = ch.get("epgId")
        entry = cfg_channels[cid]
        policy = entry["policy"]

        if policy == "none":
            channel_reports[cid] = {
                "policy": "none",
                "epgId": None,
                "chosenSource": None,
                "sourceChannelId": None,
                "futureCount": 0,
                "totalCount": 0,
                "carryForward": False,
            }
            continue

        if policy == "required":
            required_count += 1

        chosen_source: str | None = None
        chosen_raw_id: str | None = None
        chosen_future = 0
        chosen_progs: list[tuple[datetime, datetime, ET.Element]] = []
        chosen_ch_elem: ET.Element | None = None
        carry_forward = False

        # Fallback candidate if we only find a source with 1 future programme
        fallback_choice: tuple[str, str, int, list, ET.Element | None] | None = None

        for sid in src_order:
            if sid not in entry["sources"] or sid not in parsed_sources:
                continue
            parsed = parsed_sources[sid]
            for raw_id in _candidate_ids(entry["sources"][sid]):
                fc = parsed["futureByChannel"].get(raw_id, 0)
                if fc >= 2:
                    chosen_source = sid
                    chosen_raw_id = raw_id
                    chosen_future = fc
                    chosen_progs = parsed["programmes"].get(raw_id, [])
                    chosen_ch_elem = parsed["channels"].get(raw_id)
                    break
                elif fc == 1 and fallback_choice is None:
                    fallback_choice = (
                        sid,
                        raw_id,
                        fc,
                        parsed["programmes"].get(raw_id, []),
                        parsed["channels"].get(raw_id),
                    )
            if chosen_source is not None:
                break

        if chosen_source is None and fallback_choice is not None:
            chosen_source, chosen_raw_id, chosen_future, chosen_progs, chosen_ch_elem = fallback_choice

        # Carry-forward guard: preserve unexpired programmes from --previous
        if chosen_future == 0 and previous is not None and epg_id:
            prev_fc = previous["futureByChannel"].get(epg_id, 0)
            if prev_fc > 0:
                chosen_source = "previous"
                chosen_raw_id = epg_id
                chosen_future = prev_fc
                chosen_progs = [p for p in previous["programmes"].get(epg_id, []) if p[1] > now_utc]
                chosen_ch_elem = previous["channels"].get(epg_id)
                carry_forward = True

        if chosen_future > 0:
            active_channels += 1
            source_breakdown[chosen_source or "unknown"] += 1
        elif policy == "required":
            missing_required.append(cid)

        # Always emit the canonical <channel> entry for non-none channels so players know it exists
        if epg_id:
            channel_nodes.append(_clone_channel_element(epg_id, name, chosen_ch_elem))
            for _, _, pelem in sorted(chosen_progs, key=_programme_sort_key):
                programme_nodes.append(_clone_programme_element(epg_id, pelem))

        channel_reports[cid] = {
            "policy": policy,
            "epgId": epg_id,
            "chosenSource": chosen_source,
            "sourceChannelId": chosen_raw_id,
            "futureCount": chosen_future,
            "totalCount": len(chosen_progs),
            "carryForward": carry_forward,
        }

    for node in channel_nodes:
        tv_elem.append(node)
    for node in programme_nodes:
        tv_elem.append(node)

    ET.indent(tv_elem, space="  ")
    xml_out = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(tv_elem, encoding="utf-8") + b"\n"

    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0) as gz:
        gz.write(xml_out)
    gz_bytes = buf.getvalue()

    anti_wipe = active_channels < min_active_channels
    report = {
        "generatedAt": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "totalChannels": len(channels_data["channels"]),
        "requiredChannels": required_count,
        "activeChannels": active_channels,
        "minActiveChannels": min_active_channels,
        "antiWipeTriggered": anti_wipe,
        "missingRequired": missing_required,
        "sourceBreakdown": dict(source_breakdown.most_common()),
        "sources": source_reports,
        "outputSizeBytes": len(gz_bytes),
        "channels": channel_reports,
    }
    return gz_bytes, report, anti_wipe


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channels", type=Path, required=True)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--previous", type=Path, default=None)
    parser.add_argument("--min-active-channels", type=int, default=35)
    parser.add_argument("--strict-required", action="store_true")
    args = parser.parse_args()

    channels_data = json.loads(args.channels.read_text(encoding="utf-8"))
    sources_data = json.loads(args.sources.read_text(encoding="utf-8"))

    errors = validate_epg_sources(channels_data, sources_data)
    if errors:
        print("epg-sources.json invalid:\n" + "\n".join(f"- {e}" for e in errors), file=sys.stderr)
        return 2

    gz_bytes, report, anti_wipe = build_epg(
        channels_data=channels_data,
        sources_data=sources_data,
        previous_path=args.previous,
        min_active_channels=args.min_active_channels,
    )

    _atomic_write(args.report, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    if anti_wipe:
        print(
            f"ERROR: anti-wipe guard triggered ({report['activeChannels']} active < {args.min_active_channels} min); "
            f"{args.output} was NOT overwritten.",
            file=sys.stderr,
        )
        return 1

    _atomic_write(args.output, gz_bytes)
    print(
        f"OK: wrote {args.output} ({len(gz_bytes)} bytes), "
        f"active={report['activeChannels']}/{report['requiredChannels'] + 2}, "
        f"missingRequired={len(report['missingRequired'])}, "
        f"sources={report['sourceBreakdown']}"
    )

    if args.strict_required and report["missingRequired"]:
        print(f"ERROR: missing required channels: {', '.join(report['missingRequired'])}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
