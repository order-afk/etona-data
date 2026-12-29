import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_streams  # noqa: E402
from check_repo import (HTTP_ALLOWED, PROVENANCE_HEADING, RAW_BASE, catalog_errors, logo_errors,  # noqa: E402
                        old_name_lines, provenance_errors, webp_size)
from hls_probe import BROKEN, GEO, OK, Result  # noqa: E402

OLD = "sade" + "-tv-data"  # In two parts, or the check would find this file.
RELAY = "https://raw.githubusercontent.com/a/b/krt.m3u8"


def webp(*chunks):
    body = b"WEBP" + b"".join(k + len(b).to_bytes(4, "little") + b + b"\0" * (len(b) % 2) for k, b in chunks)
    return b"RIFF" + len(body).to_bytes(4, "little") + body


def lossless(width, height):
    return b"VP8L", b"\x2f" + (width - 1 | height - 1 << 14).to_bytes(4, "little")


def lossy(width, height):
    return b"VP8 ", b"\0\0\0\x9d\x01\x2a" + width.to_bytes(2, "little") + height.to_bytes(2, "little")


def canvas(width, height):
    return b"VP8X", bytes(4) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")


class LogoTest(unittest.TestCase):
    def test_size_of_every_kind_of_webp(self):
        self.assertEqual((160, 17), webp_size(webp(lossy(160, 17))))
        self.assertEqual((160, 17), webp_size(webp(lossless(160, 17))))
        self.assertEqual((160, 17), webp_size(webp(canvas(160, 17), (b"ALPH", b"x"), lossy(160, 17))))

    def test_damaged_files_are_refused(self):
        good = webp(lossy(160, 17))
        for raw in (b"", b"\x89PNG\r\n\x1a\n" + bytes(20), good[:-1], good + b"x", webp(), webp(canvas(9, 9)),
                    webp(lossy(0, 17))):
            with self.assertRaises(ValueError, msg=raw):
                webp_size(raw)

    def test_every_channel_has_its_file_and_every_file_its_channel(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)

            def errors(identifier="a", url=RAW_BASE + "a.webp"):
                return logo_errors({"channels": [{"id": identifier, "logo": url}]}, folder)

            self.assertEqual(1, len(errors()))  # No such file.
            for raw, count in ((webp(lossy(160, 160)), 0), (webp(lossy(161, 10)), 1), (b"", 1)):
                (folder / "a.webp").write_bytes(raw)
                self.assertEqual(count, len(errors()), raw)
            (folder / "a.webp").write_bytes(webp(lossy(160, 160)))
            for url in ("", None, "https://example.com/a.png", RAW_BASE + "A.webp", RAW_BASE + "b.webp",
                        RAW_BASE + "a.png", RAW_BASE.replace("/main/", "/other/") + "a.webp",
                        RAW_BASE.replace("etona-data", OLD) + "a.webp"):
                self.assertEqual(1, len(errors(url=url)), url)
            (folder / "orphan.webp").write_bytes(webp(lossy(160, 160)))
            self.assertEqual(["logos/orphan.webp: no channel uses it"], errors())


class CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "channels.json").read_text(encoding="utf-8"))
        cls.sources = (ROOT / "SOURCES.md").read_text(encoding="utf-8")

    def errors(self, change):
        """What is found after [change] was made to the channel at the top of the list."""
        data = copy.deepcopy(self.data)
        change(data["channels"][0])
        return catalog_errors(data)

    def test_published_files_are_valid(self):
        self.assertEqual([], catalog_errors(self.data))
        self.assertEqual([], provenance_errors(self.data, self.sources))
        self.assertEqual([], logo_errors(self.data, ROOT / "logos"))

    def test_required_fields_and_types(self):
        for field in ("id", "name", "categoryId", "order", "isDefaultFavorite", "streams", "logo"):
            self.assertTrue(self.errors(lambda c: c.pop(field)), field)
        for change in ({"order": "1"}, {"order": True}, {"isDefaultFavorite": 1}, {"streams": {}}, {"streams": []},
                       {"streams": ["https://x/a"]}, {"streams": [{"url": "https://x/a", "refrer": "typo"}]},
                       {"name": " A"}, {"id": "A b"}, {"categoryId": "none"}, {"epgId": ""}, {"epgId": None},
                       {"alias": ["typo"]}):
            self.assertTrue(self.errors(lambda c: c.update(change)), change)

    def test_optional_fields_may_be_left_out(self):
        self.assertEqual([], self.errors(lambda c: (c.pop("epgId", None), c.pop("aliases", None))))

    def test_nothing_is_used_twice(self):
        other = self.data["channels"][1]
        for field in ("id", "name", "order", "epgId"):
            self.assertTrue(self.errors(lambda c: c.update({field: other[field]})), field)

    def test_aliases(self):
        name, other = self.data["channels"][0]["name"], self.data["channels"][1]["name"]
        self.assertEqual([], self.errors(lambda c: c.update(aliases=["Bir Kanal", "birkanal"])))
        for aliases in ("text", [], [""], [1], [" a"], ["a  b"], ["Işık", "ışık"], ["İz", "iz"], [name.lower()], [other]):
            self.assertTrue(self.errors(lambda c: c.update(aliases=aliases)), aliases)

    def test_one_stream_per_host(self):
        def streams(*urls):
            return self.errors(lambda c: c.update(streams=[{"url": url} for url in urls]))

        self.assertEqual([], streams("https://a.example/1.m3u8", "https://b.example/1.m3u8"))
        for second in ("https://a.example/2.m3u8", "https://A.EXAMPLE/2.m3u8", "https://a.example:443/2.m3u8",
                       "https://a.example./2.m3u8"):
            self.assertTrue(streams("https://a.example/1.m3u8", second), second)

    def test_plain_http_only_where_allowed(self):
        (channel, address), = HTTP_ALLOWED
        for url in ("http://a.example/1.m3u8", address, "ftp://a.example/1", "https:///1", "https://a.example:x/1"):
            self.assertTrue(self.errors(lambda c: c.update(streams=[{"url": url}])), url)
        data = copy.deepcopy(self.data)
        next(c for c in data["channels"] if c["id"] == channel)["streams"] = [{"url": "https://a.example/1.m3u8"}]
        self.assertEqual(1, len(catalog_errors(data)))  # The exception is no longer in use.

    def test_provenance(self):
        data = {"channels": [{"id": "a", "streams": [{"url": "https://x/1"}, {"url": "https://y/2"}]}]}
        rows = ["| `a` | 1 | `https://x/1` | broadcaster |", "| `a` | 2 | `https://y/2` | broadcaster |"]

        def errors(*lines, heading=PROVENANCE_HEADING):
            return provenance_errors(data, "\n".join(["# Title", heading, *lines, "## Next", "| `z` | text |"]))

        self.assertEqual([], errors(*rows))
        self.assertTrue(errors(*rows, heading="## Other"))
        for wrong in ([rows[0]], [*rows, rows[1]], [*rows, "| `b` | 1 | `https://z/1` | gone |"],
                      [rows[0], "| `a` | 2 | `https://y/2` |  |"], [rows[0], "| `a` | 2 | `https://y/other` | old |"]):
            self.assertTrue(errors(*wrong), wrong)


class VerdictTest(unittest.TestCase):
    def run_check(self, results, *flags):
        """Exit code, verdict and number of tries for KRT, if its only source gives these results in turn."""
        with (tempfile.TemporaryDirectory() as folder,
              mock.patch.object(check_streams, "probe", side_effect=results) as probe,
              mock.patch.object(check_streams, "RETRY_DELAY_SECONDS", 0),
              mock.patch.object(sys, "argv", ["check_streams.py", "--channel", "krt", "--output", folder, *flags]),
              contextlib.redirect_stdout(io.StringIO())):
            code = check_streams.main()
            report = json.loads((Path(folder) / "stream_report.json").read_text(encoding="utf-8"))
        return code, report["channels"]["krt"]["verdict"], probe.call_count

    def test_a_refused_relay_is_an_outage_everywhere(self):
        # In December 2026 the relays answered 403 in Türkiye and abroad alike.
        refused = Result(url=RELAY, status=GEO, reason="variant: HTTP 403")
        for flags in ((), ("--in-turkiye",)):
            self.assertEqual((1, BROKEN, 2), self.run_check([copy.copy(refused), copy.copy(refused)], *flags), flags)
            # One bad moment is not an outage.
            self.assertEqual((0, OK, 2), self.run_check([copy.copy(refused), Result(url=RELAY, status=OK)], *flags), flags)

    def test_a_silent_relay_is_an_outage_only_in_turkiye(self):
        silent = Result(url=RELAY, status=BROKEN, reason="variant: timed out", unreachable_part="variant")
        self.assertEqual((0, GEO, 2), self.run_check([copy.copy(silent), copy.copy(silent)]))
        self.assertEqual((1, BROKEN, 2), self.run_check([copy.copy(silent), copy.copy(silent)], "--in-turkiye"))

    def test_a_refusing_broadcaster_is_an_outage_only_in_turkiye(self):
        refused = Result(url="https://tv.example/a.m3u8", status=GEO, reason="playlist: HTTP 403")
        self.assertEqual((0, GEO, 1), self.run_check([copy.copy(refused)]))
        self.assertEqual((1, BROKEN, 2), self.run_check([copy.copy(refused), copy.copy(refused)], "--in-turkiye"))


class ReportTest(unittest.TestCase):
    def test_names_the_server_without_https_behind_a_source(self):
        channels = [{"id": i, "name": i.upper(), "streams": [{}]} for i in ("direct", "relay", "safe")]
        results = {("direct", 0): Result(url="http://192.0.2.1/x.m3u8", status=OK, plain_http="192.0.2.1"),
                   ("relay", 0): Result(url=RELAY, status=BROKEN, plain_http="cdn.example:9090"),
                   ("safe", 0): Result(url="https://tv.example/x.m3u8", status=OK)}
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            check_streams.write_report(channels, results, None, [], Path(folder))
            report = (Path(folder) / "stream_report.md").read_text(encoding="utf-8")
        section = report.split("(http) kaynak\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual(["- **DIRECT** (akış #1): `192.0.2.1`", "- **RELAY** (akış #1): `cdn.example:9090`"],
                         section.strip().splitlines())


class OldNameTest(unittest.TestCase):
    def test_only_a_historical_section_may_keep_it(self):
        text = f"# Title\n{OLD}\n## History\n{OLD}\n### Detail\n{OLD}\n## Next\nSade" + "TV\n"
        self.assertEqual([2, 8], old_name_lines(text, markdown=True))
        self.assertEqual([2, 4, 6, 8], old_name_lines(text, markdown=False))


if __name__ == "__main__":
    unittest.main()
