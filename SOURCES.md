# Stream sources

Checked on 2026-12-22 with `scripts/check_streams.py`, from two places:

* **Türkiye**, one run by the maintainer: every source listed here passed, except TGRT
  Haber, where the check itself was at fault (see below).
* a data centre in the **USA**, three to four runs, and a look at a decoded frame for the
  channel's logo. The "Result" column says what happened there.

ATV, Show TV, Star TV, NOW TV, A Haber, A Spor, A2, Minika and CNBC-e were looked at again
from the USA later that day, when ATV had failed in Türkiye with read timeouts. Changes that
came out of it have **not** been run in Türkiye yet.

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
| Show TV | 1 | `ciner.daioncdn.net/showtv` | player on showtv.com.tr | verified + picture |
| | 2 | `…turknet.ercdn.net/…/showtv/showtv.m3u8` | master playlist of the address used before | verified + picture, sometimes slow to start |
| Kanal D | 1 | `demiroren.daioncdn.net/kanald` | used before | verified |
| | 2 | `kdlive.duhnet.tv/…/kanalddainp` | broadcaster group's own CDN | verified + picture |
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
| A Haber | 1 | `trkvz-live.ercdn.net/ahaberhd` | broadcaster's CDN account, up to 720p | verified + picture |
| | 2 | `…turknet.ercdn.net/…/ahaber` | used before | verified + picture, sometimes slow to start |
| TRT Spor | 1 | `tv-trtspor1.medya.trt.com.tr` | TRT | Türkiye only |
| | 2 | `trt.daioncdn.net/trtspor` | page of trtspor.com.tr | Türkiye only |
| TRT Spor Yıldız | 1 | `trt.daioncdn.net/trtspor-yildiz` | used before | Türkiye only |
| | 2 | `tv-trtspor2.medya.trt.com.tr` | page of tabii.com | Türkiye only |
| A Spor | 1 | `trkvz-live.ercdn.net/asporhd` | broadcaster's CDN account, up to 720p | verified + picture |
| | 2 | `…turknet.ercdn.net/…/aspor` | used before | verified + picture, but slow or down in several runs |

No channel has two addresses on the same host any more: they fail together.

### Why these are ahead of `turknet.ercdn.net`

| Channel | First (top quality) | `turknet` (top quality) | Time to first media, first / `turknet` |
|---|---|---|---|
| A Haber | 720p, 948 kbit/s | 1080p, 874 kbit/s | 1.1–1.3 s / 3.2–8.9 s |
| A Spor | 720p, 948 kbit/s | 1080p, 1550 kbit/s | 1.1–1.4 s / 1.5–7.4 s |
| Show TV | 1080p, 1505 kbit/s | 1080p, 1417 kbit/s | 2.0–2.7 s / 1.7–11.9 s |

Video only, measured over 90 s (Show TV 40 s). All are H.264 High with AAC-LC at 25 fps. On
A Haber and A Spor, `turknet`'s 1080p is nominal: reduced to 720p and enlarged again it stays
almost the same picture (SSIM 0.99). These are short samples; fast sport may differ.

## Still one source

ATV, Star TV, NOW TV, TV8, 360, Beyaz TV, A2, CNBC-e, TRT Türk, TRT Avaz, TRT Kurdî, NTV, CNN Türk, TRT Haber,
24 TV, TGRT Haber, Bloomberg HT, Ekotürk, KRT, Flash Haber, DMAX, TRT Belgesel, TRT 2,
TRT Müzik, Dream Türk, TRT Çocuk, Minika Çocuk, Minika Go, TRT Diyanet Çocuk. No second
address was found that is both the broadcaster's own and publicly reachable. TV8, TRT
Belgesel, KRT and DMAX passed in Türkiye only. TRT 2 and TRT Çocuk answered the USA in some
runs and refused it in others.

## Known weak spots

* **ATV and NOW TV** have only `turknet.ercdn.net`, and it stalls. The master playlist
  answers within a second, then a variant often does not answer for 12 seconds and more. Which
  one changes from request to request. ATV failed this way in Türkiye, too. The broadcasters'
  own addresses need a signature (see "Tried and not used").
* **A2, Minika Çocuk and Minika Go** share the host with ATV and have no other source. They
  worked in every run so far.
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

## Tried and not used

The player that atv.com.tr, minikacocuk.com.tr and minikago.com.tr share
(`tmdplayersetupv2.js`) names an address on `trkvz.daioncdn.net` for each channel. It can ask
`securevideotoken.tmgrup.com.tr` for a signature on every start. A fixed address cannot carry
one that expires.

| Channel | Address | Answer from the USA |
|---|---|---|
| ATV, A2, Minika Çocuk, Minika Go | `trkvz.daioncdn.net/{atv,a2tv,minikago_cocuk,minikago}/…` | HTTP 403 without a signature |
| ATV Avrupa (**other programme**) | `trkvz-live.ercdn.net/atvavrupahd` | HTTP 401 |
| ATV, A2, Minika Çocuk, Minika Go | `trkvz-live.ercdn.net/…`, names formed like `ahaberhd` | HTTP 403, but so does any made-up name: says nothing |
| ATV, A2, Minika Çocuk, Minika Go | `trkvz-live.daioncdn.net/…` | HTTP 404 |
| NOW TV | `nowtv.daioncdn.net/nowtv`, `nowtv-live-ad.ercdn.net/nowtv` | HTTP 403; nowtv.com.tr adds `st=…&e=…`, which expires |
| Show TV | `ciner-live.ercdn.net/showtv` | HTTP 403; showtv.com.tr adds `st=…&e=…`, which expires |
| CNBC-e | `{ciner,dogus}.daioncdn.net/{cnbc-e,cnbce}` (guesses) | HTTP 404. The live page of cnbce.com refuses automated visits, so its player was not read. |

A 403 can also be a country restriction. Before giving up on the first row, try those
addresses once from Türkiye.

## Checking from Türkiye

Some sources answer only there, so the daily check on GitHub's servers cannot confirm them:

```bash
python3 scripts/check_streams.py
```

Move a source up only after it passed there; delete it if it fails there on several days.
