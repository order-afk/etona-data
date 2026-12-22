# Stream sources

Checked on 2026-12-22 with `scripts/check_streams.py`, from two places:

* **Türkiye**, one run by the maintainer: every source listed here passed, except TGRT
  Haber, where the check itself was at fault (see below).
* a data centre in the **USA**, three to four runs, and a look at a decoded frame for the
  channel's logo. The "Result" column says what happened there.

What the results mean:

* **verified** – playlist, variant and media segments load, the playlist advances
* **+ picture** – a decoded frame also showed the right channel
* **Türkiye only** – passed in Türkiye, refused the check from the USA (HTTP 401/403), or
  could not be reached from there

None of this is a test on a phone or a TV.

## Channels with more than one source

| Channel | # | Address | Origin | Result |
|---|---|---|---|---|
| TRT 1 | 1 | `tv-trt1.medya.trt.com.tr` | TRT | verified |
| | 2 | `trt.daioncdn.net/trt-1` | TRT's second CDN | verified + picture |
| ATV | 1 | `…turknet.ercdn.net/…/atv/atv.m3u8` | master playlist of the address used before | verified |
| | 2 | `…/atv/atv_1080p.m3u8` | used before (one fixed quality) | verified |
| Show TV | 1 | `…turknet.ercdn.net/…/showtv/showtv.m3u8` | master playlist of the address used before | verified + picture |
| | 2 | `ciner.daioncdn.net/showtv` | player on showtv.com.tr | verified + picture |
| Kanal D | 1 | `demiroren.daioncdn.net/kanald` | used before | verified |
| | 2 | `kdlive.duhnet.tv/…/kanalddainp` | broadcaster group's own CDN | verified + picture |
| Star TV | 1 | `dogus.daioncdn.net/startv/startv.m3u8` | master playlist of the address used before | verified + picture |
| | 2 | `…/startv/startv_720p.m3u8` | used before (one fixed quality) | verified |
| NOW TV | 1 | `…turknet.ercdn.net/…/nowtv/nowtv.m3u8` | master playlist of the address used before | verified + picture, timed out once |
| | 2 | `…/nowtv/nowtv_720p.m3u8` | used before (one fixed quality) | verified |
| Kanal 7 | 1 | `kanal7.daioncdn.net` | player on kanal7.com | verified + picture, refused (401) in one run |
| | 2 | `kanal7-live.daioncdn.net` | used before | Türkiye only |
| | 3 | `livetv.radyotvonline.net/…/kanal7avr` | Kanal 7 Avrupa: **the programme differs** | verified + picture |
| Diyanet TV | 1 | `eustr73.mediatriple.net` | used before | verified |
| | 2 | `b01c02nl.mediatriple.net` | another edge of the same CDN | verified + picture |
| Habertürk | 1 | `ciner.daioncdn.net/haberturktv` | broadcaster's CDN account | verified + picture |
| | 2 | `tv.ensonhaber.com` | used before; a news site's relay | verified |
| Halk TV | 1 | `halktv-live.daioncdn.net` | used before | verified |
| | 2 | `halktv.daioncdn.net` | broadcaster's CDN account | verified + picture |
| Sözcü TV | 1 | `sozcutv-live.daioncdn.net` | broadcaster's CDN account | verified + picture |
| | 2 | `sozcutv.daioncdn.net` | broadcaster's CDN account | verified + picture |
| | 3 | `raw.githubusercontent.com/…/filbox` | used before; third-party relay | Türkiye only |
| A Haber | 1 | `…turknet.ercdn.net/…/ahaber` | used before | verified |
| | 2 | `trkvz-live.ercdn.net/ahaberhd` | broadcaster's CDN account, up to 720p | verified + picture |
| TRT Spor | 1 | `tv-trtspor1.medya.trt.com.tr` | TRT | Türkiye only |
| | 2 | `trt.daioncdn.net/trtspor` | page of trtspor.com.tr | Türkiye only |
| TRT Spor Yıldız | 1 | `trt.daioncdn.net/trtspor-yildiz` | used before | Türkiye only |
| | 2 | `tv-trtspor2.medya.trt.com.tr` | page of tabii.com | Türkiye only |
| A Spor | 1 | `…turknet.ercdn.net/…/aspor` | used before | verified, but slow or down in several runs |
| | 2 | `trkvz-live.ercdn.net/asporhd` | broadcaster's CDN account, up to 720p | verified + picture |

ATV, Star TV and NOW TV have two addresses on the *same* host. The second covers a broken
master playlist, not an outage of that CDN.

## Still one source

TV8, 360, Beyaz TV, A2, CNBC-e, TRT Türk, TRT Avaz, TRT Kurdî, NTV, CNN Türk, TRT Haber,
24 TV, TGRT Haber, Bloomberg HT, Ekotürk, KRT, Flash Haber, DMAX, TRT Belgesel, TRT 2,
TRT Müzik, Dream Türk, TRT Çocuk, Minika Çocuk, Minika Go, TRT Diyanet Çocuk. No second
address was found that is both the broadcaster's own and publicly reachable. TV8, TRT
Belgesel, KRT and DMAX passed in Türkiye only. TRT 2 and TRT Çocuk answered the USA in some
runs and refused it in others.

## Known weak spots

* **KRT and DMAX** depend on a relay in someone else's GitHub repository. It leads to plain
  HTTP on an unusual port with a shared token. It can vanish at any time, and nothing better
  was found.
* **CNN Türk's** only source is a bare IP address without HTTPS.
* **TGRT Haber** has two servers behind `canli.tgrthaber.com`, each with its own segment
  numbers. A segment listed by one is a 404 on the other. The check used to open a new
  connection for every request and so mixed them up at random; it now keeps its connection,
  as players do. The address is the one on tgrthaber.com.

## Tried and removed

| Channel | Address | Why |
|---|---|---|
| CNN Türk | `live.duhnet.tv/…/cnnturknp` | HTTP 403 in Türkiye and in the USA, with any Referer and User-Agent. The player on cnnturk.com adds a signature that expires after about three hours (`st=…&e=…`), so no fixed address can work. |
| DMAX | `dogus.daioncdn.net/dmax` | HTTP 404 in Türkiye, a geoblock clip in the USA. The live page on dmax.com.tr could not be read: its certificate expired on 2026-11-14. TLC, a channel of the same group, gets a new token in its address on every page load. |

## Checking from Türkiye

Some sources answer only there, so the daily check on GitHub's servers cannot confirm them:

```bash
python3 scripts/check_streams.py
```

Move a source up only after it passed there; delete it if it fails there on several days.
