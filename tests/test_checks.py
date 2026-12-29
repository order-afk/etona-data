"""python3 -m unittest discover tests  (no internet needed: a local server plays every kind of source)"""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from check_streams import channel_verdict, region_blocked_relays, schema_errors  # noqa: E402
from hls_probe import BROKEN, GEO, OK, Result, _Client, probe  # noqa: E402

TS = (b"\x47" + b"\x00" * 187) * 4


class Server(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # Keeps connections open, as real servers do.
    hits: dict = {}
    connections = 0

    def setup(self):
        super().setup()
        Server.connections += 1
        self.twin = Server.connections % 2

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/twins/"):
            return self.answer_as_twin(path)
        Server.hits[path] = count = Server.hits.get(path, 0) + 1
        name = path.strip("/").split("/")[0]
        if name == "forbidden" or (name == "locked" and path.endswith(".ts")):
            return self.answer(401 if name == "locked" else 403)
        if name == "relay":  # Loads, but leads to a server that does not answer.
            return self.answer(200, b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nhttp://127.0.0.1:1/x.m3u8\n")
        if name == "abroad":  # As DMAX does: a clip that says "not in your country", and that plays.
            return self.answer(302, location="/tv_geoblock.smil/master.m3u8")
        if name in ("moved", "loop"):
            return self.answer(302, location="/good3/master.m3u8" if name == "moved" else self.path)
        if name == "hangup":
            self.close_connection = True  # Without announcing it, like a server that ran into its idle limit.
        if name == "referer" and self.headers.get("Referer") != "https://tv.example/":
            return self.answer(403)
        if path.endswith("master.m3u8"):
            return self.answer(200, b"#EXTM3U\n"
                               b'#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=854x480,CODECS="avc1,mp4a"\nlow.m3u8\n'
                               b'#EXT-X-STREAM-INF:BANDWIDTH=2200000,RESOLUTION=1920x1080,CODECS="avc1,mp4a"\nmain.m3u8\n'
                               b'#EXT-X-STREAM-INF:BANDWIDTH=9000000,RESOLUTION=3840x2160\nuhd.m3u8\n')
        if path.endswith("main.m3u8") and name != "novariant":
            sequence = 5 if name == "frozen" else 5 + count
            key = b'#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x"\n' if name == "drm" else b""
            end = b"#EXT-X-ENDLIST\n" if name == "vod" else b""
            return self.answer(200, b"#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:%d\n" % sequence + key +
                               b"".join(b"#EXTINF:2.0,\n%d.ts\n" % (sequence + i) for i in range(4)) + end)
        if path.endswith(".ts"):
            newest = 5 + Server.hits.get(f"/{name}/main.m3u8", 0) + 3
            if name == "early" and path.endswith(f"/{newest}.ts"):
                return self.answer(404)
            return self.answer(200, b"<html>error</html>" if name == "html" else TS)
        self.answer(404)

    def answer_as_twin(self, path):
        """Two servers behind one name, each with its own segment numbers, as TGRT Haber has."""
        base = 5000 if self.twin else 600000
        if path.endswith(".m3u8"):
            Server.hits[path] = count = Server.hits.get(path, 0) + 1
            return self.answer(200, b"#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXT-X-MEDIA-SEQUENCE:%d\n" % (base + count) +
                               b"".join(b"#EXTINF:2.0,\n%d.ts\n" % (base + count + i) for i in range(4)))
        number = int(path.split("/")[-1].split(".")[0])
        self.answer(200, TS) if number // 1000 == base // 1000 else self.answer(404)

    def answer(self, code, body=b"", location=None):
        self.send_response(code)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class ProbeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def check(self, name, file="master.m3u8", **options):
        return probe(f"http://127.0.0.1:{self.server.server_port}/{name}/{file}", timeout=3, **options)

    def test_live_stream_with_and_without_master(self):
        result = self.check("good")
        self.assertEqual((OK, [480, 1080, 2160], "ts", True),
                         (result.status, result.heights, result.container, result.advancing), result.reason)
        self.assertEqual(OK, self.check("good2", "main.m3u8").status)

    def test_playlist_alone_is_not_enough(self):
        # All of these answer "200 #EXTM3U" first, which is all that the old check looked at.
        for name, expected in {"locked": (GEO, "401"), "novariant": (BROKEN, "404"), "html": (BROKEN, "video"),
                               "frozen": (BROKEN, "ilerlemiyor"), "drm": (BROKEN, "DRM"), "vod": (BROKEN, "ENDLIST")}.items():
            result = self.check(name)
            self.assertEqual(expected[0], result.status, name)
            self.assertIn(expected[1], result.reason, name)

    def test_starts_behind_the_live_edge_like_a_player(self):
        # Some CDNs list the newest segment a moment before they serve it.
        self.assertEqual(OK, self.check("early").status)

    def test_stays_with_one_server_like_a_player(self):
        for _ in range(4):
            result = self.check("twins", "live.m3u8")
            self.assertEqual(OK, result.status, result.reason)

    def test_a_connection_closed_by_the_server_is_replaced(self):
        self.assertEqual(OK, self.check("hangup").status)

    def test_redirects_are_followed(self):
        result = self.check("moved")
        self.assertEqual(OK, result.status, result.reason)
        self.assertTrue(result.redirected_to.endswith("/good3/master.m3u8"), result.redirected_to)
        self.assertEqual(BROKEN, self.check("loop").status)

    def test_a_geoblock_clip_is_not_the_channel(self):
        result = self.check("abroad")
        self.assertEqual(GEO, result.status, result.reason)
        self.assertIn("bölge", result.reason)

    def test_refused_is_not_broken(self):
        self.assertEqual(GEO, self.check("forbidden").status)
        self.assertEqual(BROKEN, self.check("missing", "x.m3u8").status)
        self.assertEqual(BROKEN, probe("http://127.0.0.1:1/x.m3u8", timeout=2).status)

    def test_referer_is_sent_with_every_request(self):
        self.assertEqual(GEO, self.check("referer").status)
        self.assertEqual(OK, self.check("referer", referer="https://tv.example/").status)

    def test_silence_behind_a_relay_is_a_region_warning_but_a_lost_relay_is_not(self):
        silent, gone = self.check("relay"), self.check("missing", "x.m3u8")
        self.assertEqual((BROKEN, "variant"), (silent.status, silent.unreachable_part))
        self.assertEqual((BROKEN, None), (gone.status, gone.unreachable_part))
        relay = "https://raw.githubusercontent.com/a/b/x.m3u8"
        for url, part, expected in ((relay, "variant", GEO), (relay, "segment", GEO), (relay, "playlist", BROKEN),
                                    (relay, None, BROKEN), ("https://tv.example/x.m3u8", "variant", BROKEN)):
            result = Result(url=url, unreachable_part=part)
            region_blocked_relays({("a", 0): result})
            self.assertEqual(expected, result.status, (url, part))

    def test_plain_http_is_noticed_wherever_it_starts(self):
        # An https address can lead to a server without it, as the relays of KRT and DMAX do.
        host = f"127.0.0.1:{self.server.server_port}"
        self.assertEqual(host, self.check("good4").plain_http)
        self.assertEqual("127.0.0.1:1", probe("http://127.0.0.1:1/x.m3u8", timeout=2).plain_http)
        client = _Client({}, timeout=3)
        with client, mock.patch.object(client, "_request", side_effect=[
                (200, None, b"playlist"), (302, "http://cdn.example:9090/b.ts", b""), (200, None, b"media")]):
            client.get("https://tv.example/a.m3u8", "playlist")
            self.assertIsNone(client.plain_http)
            client.get("https://tv.example/a.ts", "segment")
            self.assertEqual("cdn.example:9090", client.plain_http)

    def test_channel_lives_as_long_as_one_source_does(self):
        self.assertEqual(OK, channel_verdict([BROKEN, GEO, OK]))
        self.assertEqual(GEO, channel_verdict([BROKEN, GEO]))
        self.assertEqual(BROKEN, channel_verdict([BROKEN, BROKEN]))


class SchemaTest(unittest.TestCase):
    def test_published_list_is_valid(self):
        self.assertEqual([], schema_errors(json.loads((ROOT / "channels.json").read_text(encoding="utf-8"))))

    def test_mistakes_are_found(self):
        def errors(**change):
            channel = {"id": "a", "name": "A", "categoryId": "c", "order": 1, "streams": [{"url": "https://x/a"}]}
            return schema_errors({"categories": [{"id": "c", "name": "C"}], "channels": [{**channel, **change}]})

        self.assertEqual([], errors())
        for change in ({"id": ""}, {"name": ""}, {"categoryId": "x"}, {"order": None}, {"streams": []},
                       {"streams": [{"url": ""}]}, {"streams": [{"url": "https://x/a b"}]},
                       {"streams": [{"url": "https://x/a"}, {"url": "https://x/a"}]},
                       {"streams": [{"url": "https://x/a", "refrer": "typo"}]}):
            self.assertTrue(errors(**change), change)


if __name__ == "__main__":
    unittest.main()
