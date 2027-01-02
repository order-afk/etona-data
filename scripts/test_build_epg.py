"""Unit tests for scripts/build_epg.py and epg-sources.json (stdlib only)."""
from __future__ import annotations

import gzip
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import build_epg  # noqa: E402


def _ts(dt: datetime) -> str:
    return dt.strftime("%Y%m%d%H%M%S +0000")


def _ts_offset(dt_utc: datetime, hours: int) -> str:
    local = dt_utc + timedelta(hours=hours)
    sign = "+" if hours >= 0 else "-"
    return f"{local.strftime('%Y%m%d%H%M%S')} {sign}{abs(hours):02d}00"


def _make_xml(channels: list[tuple[str, str]], programmes: list[tuple[str, str, str, str]]) -> bytes:
    parts = ['<?xml version="1.0" encoding="UTF-8"?>', "<tv>"]
    for cid, name in channels:
        parts.append(f'  <channel id="{cid}"><display-name>{name}</display-name></channel>')
    for cid, start, stop, title in programmes:
        parts.append(
            f'  <programme start="{start}" stop="{stop}" channel="{cid}">'
            f"<title>{title}</title></programme>"
        )
    parts.append("</tv>")
    return "\n".join(parts).encode("utf-8")


def _gz(data: bytes) -> bytes:
    return gzip.compress(data, mtime=0)


class TestBuildEpg(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2027, 1, 2, 12, 0, 0, tzinfo=timezone.utc)

    def _base_sources(self, urls: dict[str, str]) -> list[dict]:
        return [
            {"id": sid, "url": url, "timeoutSec": 10, "licenseNote": "test"}
            for sid, url in urls.items()
        ]

    def test_stale_primary_falls_back_and_prefers_two_plus_upcoming(self) -> None:
        # Source 1: ch1 stale (0 future), ch2 has only 1 future programme
        s1_xml = _make_xml(
            [("S1_CH1", "Ch 1"), ("S1_CH2", "Ch 2")],
            [
                ("S1_CH1", _ts(self.now - timedelta(hours=5)), _ts(self.now - timedelta(hours=4)), "Old"),
                ("S1_CH2", _ts(self.now - timedelta(minutes=10)), _ts(self.now + timedelta(minutes=20)), "Single"),
            ],
        )
        # Source 2: ch1 has 2 future programmes, ch2 has 2 future programmes
        s2_xml = _make_xml(
            [("S2_CH1", "Ch 1"), ("S2_CH2", "Ch 2")],
            [
                ("S2_CH1", _ts(self.now), _ts(self.now + timedelta(hours=1)), "P1"),
                ("S2_CH1", _ts(self.now + timedelta(hours=1)), _ts(self.now + timedelta(hours=2)), "P2"),
                ("S2_CH2", _ts(self.now), _ts(self.now + timedelta(hours=1)), "Q1"),
                ("S2_CH2", _ts(self.now + timedelta(hours=1)), _ts(self.now + timedelta(hours=2)), "Q2"),
            ],
        )
        feeds = {
            "https://example.test/s1.xml.gz": _gz(s1_xml),
            "https://example.test/s2.xml.gz": _gz(s2_xml),
        }
        channels_data = {
            "channels": [
                {"id": "ch1", "name": "Ch 1", "epgId": "CH1.tr"},
                {"id": "ch2", "name": "Ch 2", "epgId": "CH2.tr"},
            ]
        }
        sources_data = {
            "version": 1,
            "sources": self._base_sources({"s1": "https://example.test/s1.xml.gz", "s2": "https://example.test/s2.xml.gz"}),
            "channels": {
                "ch1": {"policy": "required", "sources": {"s1": "S1_CH1", "s2": "S2_CH1"}},
                "ch2": {"policy": "required", "sources": {"s1": "S1_CH2", "s2": "S2_CH2"}},
            },
        }
        gz_bytes, report, anti_wipe = build_epg.build_epg(
            channels_data,
            sources_data,
            now_utc=self.now,
            min_active_channels=2,
            fetcher=lambda url, _t: (gzip.decompress(feeds[url]), len(feeds[url])),
        )
        self.assertFalse(anti_wipe)
        self.assertEqual(report["channels"]["ch1"]["chosenSource"], "s2")
        self.assertEqual(report["channels"]["ch1"]["futureCount"], 2)
        self.assertEqual(report["channels"]["ch2"]["chosenSource"], "s2")
        self.assertEqual(report["channels"]["ch2"]["futureCount"], 2)
        self.assertEqual(report["missingRequired"], [])
        self.assertTrue(gz_bytes.startswith(b"\x1f\x8b"))

    def test_multi_id_candidate_list_per_source(self) -> None:
        s1_xml = _make_xml(
            [("SZC.tr", "SZC")],
            [
                ("SZC.tr", _ts(self.now), _ts(self.now + timedelta(hours=1)), "News 1"),
                ("SZC.tr", _ts(self.now + timedelta(hours=1)), _ts(self.now + timedelta(hours=2)), "News 2"),
            ],
        )
        channels_data = {"channels": [{"id": "sozcutv", "name": "Sözcü TV", "epgId": "SOZCUTV.tr"}]}
        sources_data = {
            "version": 1,
            "sources": self._base_sources({"open_epg_tr": "https://example.test/open.xml"}),
            "channels": {
                "sozcutv": {"policy": "required", "sources": {"open_epg_tr": ["SOZCUTV.tr", "SZC.tr"]}},
            },
        }
        gz_bytes, report, _ = build_epg.build_epg(
            channels_data,
            sources_data,
            now_utc=self.now,
            min_active_channels=1,
            fetcher=lambda _u, _t: (s1_xml, len(s1_xml)),
        )
        self.assertEqual(report["channels"]["sozcutv"]["sourceChannelId"], "SZC.tr")
        self.assertEqual(report["channels"]["sozcutv"]["futureCount"], 2)
        root = ET.fromstring(gzip.decompress(gz_bytes))
        self.assertEqual([c.attrib["id"] for c in root.findall("channel")], ["SOZCUTV.tr"])
        self.assertEqual({p.attrib["channel"] for p in root.findall("programme")}, {"SOZCUTV.tr"})

    def test_canonical_rewrite_filter_utc_normalize_and_prune(self) -> None:
        # Use +0300 offset to verify UTC normalization
        s1_xml = _make_xml(
            [("RAW_ID", "Raw Ch"), ("OTHER", "Other Ch")],
            [
                ("RAW_ID", _ts_offset(self.now - timedelta(hours=5), 3), _ts_offset(self.now - timedelta(hours=4), 3), "TooOld"),
                ("RAW_ID", _ts_offset(self.now - timedelta(hours=2), 3), _ts_offset(self.now - timedelta(hours=1), 3), "RecentPast"),
                ("RAW_ID", _ts_offset(self.now, 3), _ts_offset(self.now + timedelta(hours=1), 3), "Upcoming"),
                ("OTHER", _ts_offset(self.now, 3), _ts_offset(self.now + timedelta(hours=1), 3), "FilteredOut"),
            ],
        )
        channels_data = {"channels": [{"id": "c1", "name": "C1", "epgId": "CANON.tr"}]}
        sources_data = {
            "version": 1,
            "sources": self._base_sources({"s1": "https://example.test/s1.xml"}),
            "channels": {"c1": {"policy": "required", "sources": {"s1": "RAW_ID"}}},
        }
        gz_bytes, _, _ = build_epg.build_epg(
            channels_data,
            sources_data,
            now_utc=self.now,
            min_active_channels=1,
            fetcher=lambda _u, _t: (s1_xml, len(s1_xml)),
        )
        root = ET.fromstring(gzip.decompress(gz_bytes))
        self.assertEqual([c.attrib["id"] for c in root.findall("channel")], ["CANON.tr"])
        progs = root.findall("programme")
        self.assertEqual([p.findtext("title") for p in progs], ["RecentPast", "Upcoming"])
        for p in progs:
            self.assertEqual(p.attrib["channel"], "CANON.tr")
            self.assertTrue(p.attrib["start"].endswith("+0000"))
            self.assertTrue(p.attrib["stop"].endswith("+0000"))
        self.assertEqual(progs[1].attrib["start"], _ts(self.now))

    def test_carry_forward_from_previous(self) -> None:
        prev_xml = _make_xml(
            [("C1.tr", "C1")],
            [
                ("C1.tr", _ts(self.now - timedelta(hours=2)), _ts(self.now - timedelta(hours=1)), "Expired"),
                ("C1.tr", _ts(self.now), _ts(self.now + timedelta(hours=2)), "StillFuture"),
            ],
        )
        with tempfile.TemporaryDirectory() as tmp:
            prev_path = Path(tmp) / "prev.xml.gz"
            prev_path.write_bytes(_gz(prev_xml))

            def failing_fetcher(_u: str, _t: int):
                raise RuntimeError("network down")

            channels_data = {"channels": [{"id": "c1", "name": "C1", "epgId": "C1.tr"}]}
            sources_data = {
                "version": 1,
                "sources": self._base_sources({"s1": "https://example.test/s1.xml"}),
                "channels": {"c1": {"policy": "required", "sources": {"s1": "RAW"}}},
            }
            gz_bytes, report, anti_wipe = build_epg.build_epg(
                channels_data,
                sources_data,
                now_utc=self.now,
                previous_path=prev_path,
                min_active_channels=1,
                fetcher=failing_fetcher,
            )
            self.assertFalse(anti_wipe)
            self.assertTrue(report["channels"]["c1"]["carryForward"])
            self.assertEqual(report["channels"]["c1"]["chosenSource"], "previous")
            self.assertEqual(report["channels"]["c1"]["futureCount"], 1)
            self.assertEqual(report["missingRequired"], [])
            root = ET.fromstring(gzip.decompress(gz_bytes))
            self.assertEqual([p.findtext("title") for p in root.findall("programme")], ["StillFuture"])

    def test_anti_wipe_guard_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ch_file = tmp_path / "channels.json"
            src_file = tmp_path / "epg-sources.json"
            out_file = tmp_path / "epg.xml.gz"
            rep_file = tmp_path / "epg-report.json"

            out_file.write_bytes(b"KEEP_EXISTING")
            ch_file.write_text(json.dumps({"channels": [{"id": "c1", "name": "C1", "epgId": "C1.tr"}]}), encoding="utf-8")
            src_file.write_text(
                json.dumps({
                    "version": 1,
                    "sources": self._base_sources({"s1": "https://example.test/s1.xml"}),
                    "channels": {"c1": {"policy": "required", "sources": {"s1": "RAW"}}},
                }),
                encoding="utf-8",
            )
            with mock.patch.object(build_epg, "fetch_feed", side_effect=RuntimeError("boom")):
                with mock.patch.object(
                    sys,
                    "argv",
                    [
                        "build_epg.py",
                        "--channels", str(ch_file),
                        "--sources", str(src_file),
                        "--output", str(out_file),
                        "--report", str(rep_file),
                        "--min-active-channels", "1",
                    ],
                ):
                    code = build_epg.main()
            self.assertNotEqual(code, 0)
            self.assertEqual(out_file.read_bytes(), b"KEEP_EXISTING")
            rep = json.loads(rep_file.read_text(encoding="utf-8"))
            self.assertTrue(rep["antiWipeTriggered"])

    def test_policies_none_optional_required(self) -> None:
        empty_xml = _make_xml([], [])
        channels_data = {
            "channels": [
                {"id": "req", "name": "Req", "epgId": "REQ.tr"},
                {"id": "opt", "name": "Opt", "epgId": "OPT.tr"},
                {"id": "non", "name": "None"},
            ]
        }
        sources_data = {
            "version": 1,
            "sources": self._base_sources({"s1": "https://example.test/s1.xml"}),
            "channels": {
                "req": {"policy": "required", "sources": {"s1": "REQ.tr"}},
                "opt": {"policy": "optional", "sources": {"s1": "OPT.tr"}},
                "non": {"policy": "none", "sources": {}},
            },
        }
        gz_bytes, report, _ = build_epg.build_epg(
            channels_data,
            sources_data,
            now_utc=self.now,
            min_active_channels=0,
            fetcher=lambda _u, _t: (empty_xml, len(empty_xml)),
        )
        self.assertEqual(report["missingRequired"], ["req"])
        self.assertEqual(report["channels"]["non"]["policy"], "none")
        self.assertIsNone(report["channels"]["non"]["epgId"])
        root = ET.fromstring(gzip.decompress(gz_bytes))
        self.assertEqual([c.attrib["id"] for c in root.findall("channel")], ["REQ.tr", "OPT.tr"])

    def test_repo_epg_sources_json_is_valid(self) -> None:
        channels_data = json.loads((REPO_ROOT / "channels.json").read_text(encoding="utf-8"))
        sources_data = json.loads((REPO_ROOT / "epg-sources.json").read_text(encoding="utf-8"))
        sources_md = (REPO_ROOT / "SOURCES.md").read_text(encoding="utf-8")
        errors = build_epg.validate_epg_sources(channels_data, sources_data, sources_md)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
