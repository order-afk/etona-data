# etona-data

The channel list that the Etona app downloads. The app reads `channels.json` from `main`
at start, so **a merge to `main` reaches every device** without an app update.

| File | Purpose |
|---|---|
| `channels.json` | Categories, channels, stream addresses in order of preference, EPG address |
| `logos/` | Channel logos (WebP, `<id>.webp`, transparent, longest side 160) |
| `SOURCES.md` | Where each address comes from and how far it was verified |
| `scripts/check_repo.py` | Offline rules for the list, `SOURCES.md` and the logos |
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

The QA gate refuses:

* two streams of one channel on the same host
* plain `http://`, except the addresses in `HTTP_ALLOWED` in `scripts/check_repo.py`
* unknown fields, wrong types, and an id, name, order or EPG id that is used twice
* a channel without its own logo, and a logo without a channel
* a stream that is not in the last table of `SOURCES.md` with its number, address and origin

Fields that apps need are never renamed, removed or added; new ones are optional. `epgId` may
be left out if the EPG feed does not have the channel. `aliases` holds other spellings to search
for (without Turkish letters, abbreviations, former names). Each belongs to one channel only.

## Reading the daily report

The check follows each stream down to its media: master playlist, variant, a segment near
the live edge, and whether the playlist moves on.

* **❌ Kritik** – no source of the channel works. An issue is opened.
* **⚠️ Bozuk kaynak** – one source is down, the channel plays from another.
* **🌍 Uyarı: bu ülkeden doğrulanamadı** – refused with 401/403, or a relay (KRT, DMAX) opens but
  the server behind it does not answer. Never counts as an outage. GitHub's servers are outside
  Türkiye, so this usually is a country restriction. Only a check from a connection in
  Türkiye tells.
