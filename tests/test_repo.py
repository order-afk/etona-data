import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from check_repo import RAW_BASE, logo_errors, old_name_lines, webp_size  # noqa: E402

OLD = "sade" + "-tv-data"  # In two parts, or the check would find this file.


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

    def test_references(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "a.webp").write_bytes(webp(lossy(160, 160)))
            (folder / "big.webp").write_bytes(webp(lossy(161, 10)))
            (folder / "empty.webp").write_bytes(b"")

            def errors(url):
                return logo_errors({"channels": [{"id": "a", "logo": url}]}, folder)

            for url in (RAW_BASE + "a.webp", "", None, "https://example.com/a.png"):
                self.assertEqual([], errors(url), url)
            for url in (RAW_BASE + "missing.webp", RAW_BASE + "A.webp", RAW_BASE + "big.webp",
                        RAW_BASE + "empty.webp", RAW_BASE + "a.png", RAW_BASE + "../a.webp",
                        RAW_BASE.replace("/main/", "/other/") + "a.webp",
                        RAW_BASE.replace("etona-data", OLD) + "a.webp"):
                self.assertEqual(1, len(errors(url)), url)


class OldNameTest(unittest.TestCase):
    def test_only_a_historical_section_may_keep_it(self):
        text = f"# Title\n{OLD}\n## History\n{OLD}\n### Detail\n{OLD}\n## Next\nSade" + "TV\n"
        self.assertEqual([2, 8], old_name_lines(text, markdown=True))
        self.assertEqual([2, 4, 6, 8], old_name_lines(text, markdown=False))


if __name__ == "__main__":
    unittest.main()
