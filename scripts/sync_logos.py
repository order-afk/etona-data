#!/usr/bin/env python3
"""Download channel logos referenced in channels.json, optimize to 160x160 WebP,
and rewrite channels.json to use the schema field `logo` pointing to this repo.
"""
import io
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, features

DATA_FILE = Path("channels.json")
LOGOS_DIR = Path("logos")
RAW_BASE = "https://raw.githubusercontent.com/order-afk/sade-tv-data/main/logos"
MAX_SIZE = (160, 160)
USER_AGENT = "SadeTVLogoSync/1.0 (+https://github.com/order-afk/sade-tv-data)"


def download(url: str) -> bytes:
    if "wikimedia.org" in url:
        time.sleep(0.35)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def optimize_logo(raw: bytes, out_path: Path, use_webp: bool) -> int:
    with Image.open(io.BytesIO(raw)) as img:
        img = img.convert("RGBA")
        bbox = img.getbbox()
        if bbox:
            img = img.crop(bbox)
        resample = getattr(Image, "Resampling", Image).LANCZOS
        img.thumbnail(MAX_SIZE, resample)
        if use_webp:
            img.save(out_path, format="WEBP", quality=85, method=6)
        else:
            img.save(out_path, format="PNG", optimize=True)
    return out_path.stat().st_size


def main() -> int:
    if not DATA_FILE.exists():
        print("Hata: channels.json bulunamadi. ~/sade-tv-data icinde calistirin.")
        return 1

    use_webp = bool(features.check("webp"))
    ext = "webp" if use_webp else "png"
    LOGOS_DIR.mkdir(exist_ok=True)

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    ok_count = 0
    missing: list[str] = []
    failed: list[str] = []
    total_bytes = 0

    for ch in data.get("channels", []):
        cid = ch["id"]
        name = ch.get("name", cid)
        src_url = (ch.pop("logoUrl", None) or ch.get("logo") or "").strip()
        out_file = LOGOS_DIR / f"{cid}.{ext}"
        target_url = f"{RAW_BASE}/{cid}.{ext}"

        if src_url == target_url and out_file.exists():
            ch["logo"] = target_url
            ok_count += 1
            total_bytes += out_file.stat().st_size
            print(f"CACHED  {name:18} -> {out_file}")
            continue

        if not src_url:
            if out_file.exists():
                ch["logo"] = target_url
                ok_count += 1
                total_bytes += out_file.stat().st_size
                print(f"LOCAL   {name:18} -> {out_file}")
            else:
                ch["logo"] = ""
                missing.append(f"{name} ({cid})")
                print(f"NO_URL  {name:18} (monogram fallback)")
            continue

        try:
            raw = download(src_url)
            size = optimize_logo(raw, out_file, use_webp)
            ch["logo"] = target_url
            ok_count += 1
            total_bytes += size
            print(f"OK      {name:18} -> {out_file} ({size / 1024:.1f} KB)")
        except Exception as exc:
            ch["logo"] = src_url
            failed.append(f"{name} ({cid}): {exc}")
            print(f"ERR     {name:18} -> {exc}")

    data["updatedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    DATA_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("\n--- OZET ---")
    print(f"Format       : {ext.upper()}")
    print(f"Yerellestiren: {ok_count}/{len(data.get('channels', []))}")
    print(f"Toplam boyut : {total_bytes / 1024:.1f} KB")
    if missing:
        print("URL yok      :", ", ".join(missing))
    if failed:
        print("Indirilemedi :")
        for item in failed:
            print("  -", item)
    return 0


if __name__ == "__main__":
    sys.exit(main())
