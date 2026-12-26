#!/usr/bin/env python3
"""Checks the channel list, its sources and logos, and looks for the repository's old name.
No network, no Pillow.

    python3 scripts/check_repo.py catalog
    python3 scripts/check_repo.py provenance
    python3 scripts/check_repo.py logos
    python3 scripts/check_repo.py old-name

Exit code: 0 fine, 1 a problem was found.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
# Both as in sync_logos.py, which cannot be imported without Pillow.
RAW_BASE = "https://raw.githubusercontent.com/order-afk/etona-data/main/logos/"
MAX_SIDE = 160
OLD_NAME = re.compile(r"sade[-_ ]?tv", re.IGNORECASE)
HEADING = re.compile(r"(#{1,6})\s+(.*)")
HISTORICAL = re.compile(r"\b(history|historical|geçmiş|tarihçe)\b", re.IGNORECASE)

# The only addresses that may do without HTTPS. SOURCES.md says why, under "Known weak spots".
HTTP_ALLOWED = {("cnnturk", "http://85.117.61.84/cnnturk/index.m3u8")}

# Field -> (type, required). Older apps read this file too: add optional fields, never
# rename, remove or require one.
ROOT_FIELDS = {"version": (int, True), "updatedAt": (str, True), "epgUrl": (str, True),
               "categories": (list, True), "channels": (list, True)}
CATEGORY_FIELDS = {"id": (str, True), "name": (str, True), "order": (int, True)}
CHANNEL_FIELDS = {"id": (str, True), "name": (str, True), "categoryId": (str, True), "order": (int, True),
                  "isDefaultFavorite": (bool, True), "streams": (list, True), "logo": (str, True),
                  "epgId": (str, False), "aliases": (list, False)}
STREAM_FIELDS = {"url": (str, True), "userAgent": (str, False), "referer": (str, False)}
PROVENANCE_HEADING = "## Provenance of every stream"
PROVENANCE_ROW = re.compile(r"\| `([^`]+)` \| (\d+) \| `([^`]+)` \| (.*?) \|")


# ----------------------------------------------------------------- Catalog


def field_errors(where: str, item: object, fields: dict) -> list[str]:
    if not isinstance(item, dict):
        return [f"{where}: not an object"]
    errors = [f"{where}: unknown field `{key}`" for key in item if key not in fields]
    for key, (kind, required) in fields.items():
        if key not in item:
            if required:
                errors.append(f"{where}: `{key}` is missing")
        elif type(item[key]) is not kind:  # Not isinstance: True is an int, too.
            errors.append(f"{where}: `{key}` is not of type {kind.__name__}")
        elif kind is str and (not item[key] or item[key] != item[key].strip()):
            errors.append(f"{where}: `{key}` is empty or has spaces around it")
    return errors


def search_key(text: str) -> str:
    """Upper and lower case are the same, also for the Turkish İ and I."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def catalog_errors(data: dict) -> list[str]:
    errors = field_errors("channels.json", data, ROOT_FIELDS)
    if errors:
        return errors
    for index, category in enumerate(data["categories"]):
        errors += field_errors(f"category {index + 1}", category, CATEGORY_FIELDS)
    for index, channel in enumerate(data["channels"]):
        name = channel.get("id") if isinstance(channel, dict) else None
        found = field_errors(name or f"channel {index + 1}", channel, CHANNEL_FIELDS)
        if not found:
            for number, stream in enumerate(channel["streams"], start=1):
                found += field_errors(f"{name}: stream {number}", stream, STREAM_FIELDS)
        errors += found
    if errors:
        return errors  # The rest relies on the types.
    if urlsplit(data["epgUrl"]).scheme != "https":
        errors.append("epgUrl: not https")

    for field in ("id", "order"):
        values = [category[field] for category in data["categories"]]
        errors += [f"category {field} `{value}` is used twice" for value in sorted(set(values)) if values.count(value) > 1]
    categories = {category["id"] for category in data["categories"]}
    for field in ("id", "name", "order", "epgId"):
        values = [channel[field] for channel in data["channels"] if field in channel]
        errors += [f"channel {field} `{value}` is used twice" for value in sorted(set(values)) if values.count(value) > 1]

    owners = {search_key(channel["name"]): channel["id"] for channel in data["channels"]}
    unused = set(HTTP_ALLOWED)
    for channel in data["channels"]:
        name = channel["id"]
        if not re.fullmatch(r"[a-z0-9]+", name):
            errors.append(f"{name}: id may only have a-z and 0-9")
        if channel["categoryId"] not in categories:
            errors.append(f"{name}: unknown category `{channel['categoryId']}`")
        if not channel["streams"]:
            errors.append(f"{name}: no stream")
        if channel.get("aliases") == []:
            errors.append(f"{name}: `aliases` is empty, leave it out")
        for alias in channel.get("aliases", []):
            if not isinstance(alias, str) or not alias or alias != " ".join(alias.split()):
                errors.append(f"{name}: alias {alias!r} is not text, is empty or has extra spaces")
                continue
            owner = owners.setdefault(search_key(alias), name)
            if owner != name:
                errors.append(f"{name}: alias `{alias}` already belongs to {owner}")
            elif [search_key(other) for other in [channel["name"], *channel["aliases"]]
                  if isinstance(other, str)].count(search_key(alias)) > 1:
                errors.append(f"{name}: alias `{alias}` repeats the name or another alias")

        hosts: set[str] = set()
        for stream in channel["streams"]:
            url = stream["url"]
            try:
                parts = urlsplit(url)
                parts.port  # Raises, if it is not a number.
            except ValueError:
                errors.append(f"{name}: not a valid address: {url}")
                continue
            host = (parts.hostname or "").rstrip(".")
            if not host or re.search(r"\s", url) or parts.username is not None:
                errors.append(f"{name}: not a valid address: {url}")
                continue
            if (name, url) in HTTP_ALLOWED:
                unused.discard((name, url))
            elif parts.scheme != "https":
                errors.append(f"{name}: not https: {url}")
            if host in hosts:
                errors.append(f"{name}: two streams on {host}: they fail together")
            hosts.add(host)
    # An exception that is no longer needed must not wait for the next plain address.
    errors += [f"{name}: HTTP_ALLOWED names an address that is not in use: {url}" for name, url in sorted(unused)]
    return list(dict.fromkeys(errors))


# -------------------------------------------------------------- Provenance


def provenance_errors(data: dict, sources: str) -> list[str]:
    """The table in SOURCES.md must list exactly the streams of channels.json, each with its origin."""
    if PROVENANCE_HEADING not in sources.splitlines():
        return [f"SOURCES.md: no section `{PROVENANCE_HEADING}`"]
    section = sources.split(PROVENANCE_HEADING + "\n", 1)[1].split("\n## ", 1)[0]
    errors, listed = [], {}
    for line in section.splitlines():
        if not line.startswith("| `"):
            continue
        row = PROVENANCE_ROW.fullmatch(line.rstrip())
        if not row or not row[4].strip(" -–?"):
            errors.append(f"SOURCES.md: row without address or origin: {line}")
            continue
        key = row[1], int(row[2])
        if key in listed:
            errors.append(f"SOURCES.md: {key[0]} #{key[1]} is listed twice")
        listed[key] = row[3]
    streams = {(channel["id"], number): stream["url"] for channel in data["channels"]
               for number, stream in enumerate(channel["streams"], start=1)}
    for key in sorted(streams.keys() | listed.keys()):
        if streams.get(key) != listed.get(key):
            errors.append(f"SOURCES.md: {key[0]} #{key[1]} is {listed.get(key, 'not listed')}, "
                          f"in channels.json {streams.get(key, 'not there')}")
    return errors


# ------------------------------------------------------------------- Logos


def webp_size(raw: bytes) -> tuple[int, int]:
    """Width and height; ValueError if this is not a complete WebP file with a picture in it."""
    if not raw:
        raise ValueError("empty file")
    if raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
        raise ValueError("not a WebP file")
    if int.from_bytes(raw[4:8], "little") + 8 != len(raw):
        raise ValueError("truncated, or data after the end")
    position, canvas, picture = 12, None, None
    while position < len(raw):
        kind = raw[position:position + 4]
        length = int.from_bytes(raw[position + 4:position + 8], "little")
        body = raw[position + 8:position + 8 + length]
        if len(raw) < position + 8 or len(body) < length:
            raise ValueError("truncated chunk")
        if kind == b"VP8X" and length >= 10:
            canvas = 1 + int.from_bytes(body[4:7], "little"), 1 + int.from_bytes(body[7:10], "little")
        elif kind == b"VP8 " and body[3:6] == b"\x9d\x01\x2a" and length >= 10:
            picture = int.from_bytes(body[6:8], "little") & 0x3FFF, int.from_bytes(body[8:10], "little") & 0x3FFF
        elif kind == b"VP8L" and body[:1] == b"\x2f" and length >= 5:
            bits = int.from_bytes(body[1:5], "little")
            picture = 1 + (bits & 0x3FFF), 1 + (bits >> 14 & 0x3FFF)
        elif kind == b"ANMF" and length > 16:
            picture = 1 + int.from_bytes(body[6:9], "little"), 1 + int.from_bytes(body[9:12], "little")
        position += 8 + length + length % 2
    if not picture or 0 in picture:
        raise ValueError("no picture in the file")
    return canvas or picture


def logo_errors(data: dict, folder: Path) -> list[str]:
    """Every channel has the logo logos/<id>.webp, and every file there belongs to a channel."""
    errors: list[str] = []
    files = {path.name for path in folder.iterdir()}  # Exact case, also on a Mac.
    for channel in data.get("channels", []):
        name, url = channel.get("id"), channel.get("logo")
        file = f"{name}.webp"
        if url != RAW_BASE + file:
            errors.append(f"{name}: logo address is not {RAW_BASE}{file}: {url}")
        if file not in files:
            errors.append(f"{name}: logos/{file} does not exist")
            continue
        try:
            width, height = webp_size((folder / file).read_bytes())
        except ValueError as error:
            errors.append(f"{name}: logos/{file}: {error}")
        else:
            if max(width, height) > MAX_SIDE:
                errors.append(f"{name}: logos/{file} is {width}x{height}, more than {MAX_SIDE}x{MAX_SIDE}")
    used = {f"{channel.get('id')}.webp" for channel in data.get("channels", [])}
    return errors + [f"logos/{file}: no channel uses it" for file in sorted(files - used)]


# ---------------------------------------------------------------- Old name


def old_name_lines(text: str, markdown: bool) -> list[int]:
    """Line numbers with the old name. In Markdown, sections with a "History" heading may keep it."""
    found, historical, fenced = [], 0, False
    for number, line in enumerate(text.splitlines(), start=1):
        if markdown and line.lstrip().startswith("```"):
            fenced = not fenced
        heading = HEADING.match(line) if markdown and not fenced else None
        if heading:
            level = len(heading[1])
            if historical and level <= historical:
                historical = 0
            if not historical and HISTORICAL.search(heading[2]):
                historical = level
        if not historical and OLD_NAME.search(line):
            found.append(number)
    return found


def old_name_errors(root: Path) -> list[str]:
    listing = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             cwd=root, check=True, capture_output=True, text=True).stdout
    errors: list[str] = []
    for name in sorted(set(filter(None, listing.split("\0")))):
        if OLD_NAME.search(name):
            errors.append(f"{name}: file name")
        path = root / name
        if path.is_file() and path.suffix != ".webp":
            text = path.read_text(encoding="utf-8", errors="replace")
            errors += [f"{name}:{line}" for line in old_name_lines(text, path.suffix == ".md")]
    return errors


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("catalog", "provenance", "logos", "old-name"):
        sys.exit(__doc__)
    data = json.loads((ROOT / "channels.json").read_text(encoding="utf-8"))
    if sys.argv[1] == "catalog":
        errors = catalog_errors(data)
    elif sys.argv[1] == "provenance":
        errors = provenance_errors(data, (ROOT / "SOURCES.md").read_text(encoding="utf-8"))
    elif sys.argv[1] == "logos":
        errors = logo_errors(data, ROOT / "logos")
    else:
        errors = old_name_errors(ROOT)
    print("\n".join(errors), end="\n" if errors else "")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
