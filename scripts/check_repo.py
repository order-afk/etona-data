#!/usr/bin/env python3
"""Checks the logos and looks for the repository's old name. No network, no Pillow.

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

ROOT = Path(__file__).resolve().parent.parent
# Both as in sync_logos.py, which cannot be imported without Pillow.
RAW_BASE = "https://raw.githubusercontent.com/order-afk/etona-data/main/logos/"
MAX_SIDE = 160
OWN_REPOSITORY = re.compile(r"order-afk/etona-data(?![\w.-])", re.IGNORECASE)
OLD_NAME = re.compile(r"sade[-_ ]?tv", re.IGNORECASE)
HEADING = re.compile(r"(#{1,6})\s+(.*)")
HISTORICAL = re.compile(r"\b(history|historical|geçmiş|tarihçe)\b", re.IGNORECASE)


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
    """An empty logo is fine (the app shows a monogram), and so is one on another host."""
    errors: list[str] = []
    files = {path.name for path in folder.iterdir()}  # Exact case, also on a Mac.
    for channel in data.get("channels", []):
        name, url = channel.get("id"), channel.get("logo") or ""
        if OLD_NAME.search(url):
            errors.append(f"{name}: logo uses the repository's old name: {url}")
        if not OWN_REPOSITORY.search(url):
            continue
        file = url.removeprefix(RAW_BASE)
        if file == url or not re.fullmatch(r"[\w-]+\.webp", file):
            errors.append(f"{name}: logo address is not {RAW_BASE}<name>.webp: {url}")
        elif file not in files:
            errors.append(f"{name}: logos/{file} does not exist")
        else:
            try:
                width, height = webp_size((folder / file).read_bytes())
            except ValueError as error:
                errors.append(f"{name}: logos/{file}: {error}")
            else:
                if max(width, height) > MAX_SIDE:
                    errors.append(f"{name}: logos/{file} is {width}x{height}, more than {MAX_SIDE}x{MAX_SIDE}")
    return errors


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
    if sys.argv[1:] == ["logos"]:
        data = json.loads((ROOT / "channels.json").read_text(encoding="utf-8"))
        errors = logo_errors(data, ROOT / "logos")
    elif sys.argv[1:] == ["old-name"]:
        errors = old_name_errors(ROOT)
    else:
        sys.exit(__doc__)
    print("\n".join(errors), end="\n" if errors else "")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
