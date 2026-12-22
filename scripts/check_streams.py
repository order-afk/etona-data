#!/usr/bin/env python3
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

DATA_FILE = Path("channels.json")
REPORT_FILE = Path("stream_report.md")


def fetch(url: str, user_agent: str | None = None, referer: str | None = None, timeout: int = 12):
    headers = {"User-Agent": user_agent or "Mozilla/5.0"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read(512)


def main() -> int:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    broken: list[str] = []
    geo_warnings: list[str] = []
    ok_count = 0

    cat_ids = {c["id"] for c in data.get("categories", [])}
    seen_ids: set[str] = set()

    # 1. Check EPG URL if configured
    epg_url = (data.get("epgUrl") or "").strip()
    if epg_url:
        try:
            status, chunk = fetch(epg_url, timeout=20)
            is_gz = chunk[:2] == b"\x1f\x8b"
            is_xml = b"<tv" in chunk or b"<?xml" in chunk
            if not (is_gz or is_xml):
                broken.append(f"- **EPG:** `{epg_url}` geçerli XML/GZ değil (HTTP {status})")
        except Exception as exc:
            broken.append(f"- **EPG:** `{epg_url}` erişilemedi ({exc})")

    # 2. Check every channel & stream
    for ch in data.get("channels", []):
        cid = ch.get("id", "")
        name = ch.get("name", cid or "?")
        if not cid or cid in seen_ids:
            broken.append(f"- **Şema ({name}):** Geçersiz veya tekrar eden kanal ID (`{cid}`)")
        seen_ids.add(cid)

        if ch.get("categoryId") not in cat_ids:
            broken.append(f"- **Şema ({name}):** Tanımsız kategori (`{ch.get('categoryId')}`)")

        streams = ch.get("streams", [])
        if not streams:
            broken.append(f"- **{name}:** Akış listesi boş")
            continue

        for idx, s in enumerate(streams, start=1):
            url = (s.get("url") or "").strip()
            if not url:
                broken.append(f"- **{name} (akış #{idx}):** Boş URL")
                continue
            try:
                status, chunk = fetch(url, s.get("userAgent"), s.get("referer"), timeout=12)
                text = chunk.decode("utf-8", errors="ignore")
                if "#EXTM3U" in text:
                    ok_count += 1
                else:
                    broken.append(f"- **{name} (akış #{idx}):** HTTP {status} ama `#EXTM3U` yok (`{url}`)")
            except urllib.error.HTTPError as exc:
                if exc.code == 403:
                    geo_warnings.append(
                        f"- **{name} (akış #{idx}):** HTTP 403 — ABD runner bölge kilidi veya referer olabilir (`{url}`)"
                    )
                else:
                    broken.append(f"- **{name} (akış #{idx}):** HTTP {exc.code} (`{url}`)")
            except Exception as exc:
                broken.append(f"- **{name} (akış #{idx}):** {exc} (`{url}`)")

    lines = [
        "## Sade TV Günlük Yayın & EPG Kontrolü",
        f"- **Çalışan akış:** {ok_count}",
        f"- **Kritik bozuk akış/EPG:** {len(broken)}",
        f"- **403 (Geo-block/Referer uyarısı):** {len(geo_warnings)}",
        "",
    ]
    if broken:
        lines.append("### ❌ Kritik Hatalar (404 / Timeout / Geçersiz M3U)")
        lines.extend(broken)
        lines.append("")
    if geo_warnings:
        lines.append("### ⚠️ HTTP 403 Uyarıları (GitHub ABD IP'si kaynaklı olabilir)")
        lines.extend(geo_warnings)
        lines.append("")

    report = "\n".join(lines)
    REPORT_FILE.write_text(report, encoding="utf-8")
    print(report)
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
