# Stream sources

Checked on 2026-12-22 from a data centre in the **USA**, with `scripts/check_streams.py`
(three to four runs) and by looking at a decoded frame for the channel's logo.

* **verified** – playlist, variant and media segments load, the playlist advances
* **+ picture** – a decoded frame also showed the right channel
* **refused here** – HTTP 401/403 or a "not available in your country" loop. The address
  exists, but nobody has confirmed that it plays. **Needs a check in Türkiye.**
* **unreachable here** – connection refused from the checking machine, which may be that
  machine's own restriction. **Needs a check in Türkiye.**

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
| | 2 | `kanal7-live.daioncdn.net` | used before | refused here |
| | 3 | `livetv.radyotvonline.net/…/kanal7avr` | Kanal 7 Avrupa: **the programme differs** | verified + picture |
| Diyanet TV | 1 | `eustr73.mediatriple.net` | used before | verified |
| | 2 | `b01c02nl.mediatriple.net` | another edge of the same CDN | verified + picture |
| CNN Türk | 1 | `http://85.117.61.84` | used before; bare IP, no HTTPS | verified + picture |
| | 2 | `live.duhnet.tv/…/cnnturknp` | page of cnnturk.com | **refused here** |
| Habertürk | 1 | `ciner.daioncdn.net/haberturktv` | broadcaster's CDN account | verified + picture |
| | 2 | `tv.ensonhaber.com` | used before; a news site's relay | verified |
| Halk TV | 1 | `halktv-live.daioncdn.net` | used before | verified |
| | 2 | `halktv.daioncdn.net` | broadcaster's CDN account | verified + picture |
| Sözcü TV | 1 | `sozcutv-live.daioncdn.net` | broadcaster's CDN account | verified + picture |
| | 2 | `sozcutv.daioncdn.net` | broadcaster's CDN account | verified + picture |
| | 3 | `raw.githubusercontent.com/…/filbox` | used before; third-party relay | unreachable here |
| A Haber | 1 | `…turknet.ercdn.net/…/ahaber` | used before | verified |
| | 2 | `trkvz-live.ercdn.net/ahaberhd` | broadcaster's CDN account, up to 720p | verified + picture |
| TRT Spor | 1 | `tv-trtspor1.medya.trt.com.tr` | TRT | **refused here** |
| | 2 | `trt.daioncdn.net/trtspor` | page of trtspor.com.tr | **refused here** |
| TRT Spor Yıldız | 1 | `trt.daioncdn.net/trtspor-yildiz` | used before | **refused here** |
| | 2 | `tv-trtspor2.medya.trt.com.tr` | page of tabii.com | **refused here** |
| A Spor | 1 | `…turknet.ercdn.net/…/aspor` | used before | verified, but slow or down in several runs |
| | 2 | `trkvz-live.ercdn.net/asporhd` | broadcaster's CDN account, up to 720p | verified + picture |
| DMAX | 1 | `raw.githubusercontent.com/…/filbox` | used before; third-party relay | unreachable here |
| | 2 | `dogus.daioncdn.net/dmax` | broadcaster group's CDN account | **refused here** |

ATV, Star TV and NOW TV have two addresses on the *same* host. The second covers a broken
master playlist, not an outage of that CDN.

## Still one source

TV8, 360, Beyaz TV, A2, CNBC-e, TRT Türk, TRT Avaz, TRT Kurdî, NTV, TRT Haber, 24 TV,
TGRT Haber, Bloomberg HT, Ekotürk, KRT, Flash Haber, TRT Belgesel, TRT 2, TRT Müzik,
Dream Türk, TRT Çocuk, Minika Çocuk, Minika Go, TRT Diyanet Çocuk. No second address was
found that is both the broadcaster's own and publicly reachable. TV8, TRT Belgesel and TRT 2
refused the check from the USA.

## Known weak spots

* **KRT and DMAX** depend on a relay in someone else's GitHub repository. It leads to plain
  HTTP on an unusual port with a shared token. It can vanish at any time. For KRT nothing
  better was found.
* **CNN Türk's** main source is a bare IP address without HTTPS.

## Confirming from Türkiye

```bash
python3 scripts/check_streams.py --channel cnnturk --channel dmax --channel krt --channel trtspor --channel trtsporyildiz --channel tv8 --channel trt2 --channel trtbelgesel --channel kanal7
```

Move a source up only after it passed there; delete it if it fails there on several days.
