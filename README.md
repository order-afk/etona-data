# etona-data

The channel list that the Etona app downloads. The app reads `channels.json` from `main`
at start, so **a merge to `main` reaches every device** without an app update.

| File | Purpose |
|---|---|
| `channels.json` | Categories, channels, stream addresses in order of preference, EPG address |
| `logos/` | Channel logos (WebP) |
| `SOURCES.md` | Where each backup address comes from and how far it was verified |
| `scripts/check_streams.py` | Checks the file, every stream and the EPG |
| `scripts/qa-gate.sh` | Offline checks: unit tests, `channels.json`, logos, leftovers |
| `.github/workflows/ci.yml` | Runs the QA gate on every pull request and on `main` |
| `.github/workflows/check-streams.yml` | Checks streams and EPG daily and after a change on `main` |

## Changing a stream

```bash
python3 scripts/check_streams.py --channel trt1
./scripts/qa-gate.sh
```

Order matters: the app starts with the first stream and moves down when one fails. It tries
a stream that has just failed last for a few minutes, then returns to the preferred order.
A stream may carry `userAgent` and `referer`. Give every channel two *independent*
addresses if there are two. Two addresses on the same host fail together, and an address
that does not work makes the viewer wait, so do not add one just to have a second.

## Reading the daily report

The check follows each stream down to its media: master playlist, variant, a segment near
the live edge, and whether the playlist moves on.

* **❌ Kritik** – no source of the channel works. An issue is opened.
* **⚠️ Bozuk kaynak** – one source is down, the channel plays from another.
* **🌍 Bu ülkeden doğrulanamadı** – refused with 401/403. GitHub's servers are outside
  Türkiye, so this usually is a country restriction. Only a check from a connection in
  Türkiye tells.
