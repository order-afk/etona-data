# Stream sources

Checked on 2026-12-22 with `scripts/check_streams.py`, from two places:

* **Türkiye**, one run by the maintainer: every source listed here passed, except TGRT
  Haber, where the check itself was at fault (see below).
* a data centre in the **USA**, three to four runs, and a look at a decoded frame for the
  channel's logo. The "Result" column says what happened there.

ATV, Show TV, Star TV, NOW, A Haber, A Spor, A2, Minika and CNBC-e were looked at again
from the USA later that day, when ATV had failed in Türkiye with read timeouts. Changes that
came out of it have **not** been run in Türkiye yet.

On 2026-12-26, eleven channels were added (see "Added on 2026-12-26"). They passed in the USA and
in Türkiye. In the same run in Türkiye, the relays of KRT, DMAX and Sözcü TV (#3) were refused:
`variant: HTTP 403`.

On 2026-12-29 the maintainer measured the default favourites and eleven new addresses in Türkiye, see
"Measured in Türkiye on 2026-12-29".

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
| TRT World | 1 | `tv-trtworld.medya.trt.com.tr` | TRT | verified + picture |
| | 2 | `trt.daioncdn.net/trtworld` | TRT's second CDN | verified + picture |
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

## Added on 2026-12-26

Every one of them passed `scripts/check_streams.py`, and a decoded frame showed its logo.

| Channel | Why this address counts as the broadcaster's |
|---|---|
| TV2 (formerly teve2) | the player on tv2.com.tr names it |
| Show Türk, TVNET, TRT World | the live page of the channel names it |
| TRT Genç, TRT EBA | TRT's domain; tabii.com lists both without DRM and not as "Premium" |
| Çiftçi TV | ciftcitv.com embeds the player that names it |
| PowerTürk TV, Power TV, Power Dance, PowerTürk Akustik | on the broadcaster's own domain, powerapp.com.tr |

Logos come from the broadcasters' sites (TRT's from tabii.com). Three were adapted: Power TV is
the PowerTürk logo without "TÜRK", as on air; TRT EBA is the lettering without its dark
background; the corners of TVNET's blue tile were rounded.

## Still one source

ATV, Star TV, NOW, TV8, 360 TV, Beyaz TV, A2 TV, CNBC-e, TRT Türk, TRT Avaz, TRT Kurdî, NTV, CNN Türk, TRT Haber,
24 TV, TGRT Haber, Bloomberg HT, Ekotürk, KRT, Flash Haber, DMAX, TRT Belgesel, TRT 2,
TRT Müzik, Dream Türk, TRT Çocuk, Minika Çocuk, MinikaGO, TRT Diyanet Çocuk, and all channels
added on 2026-12-26 but TRT World. No second
address was found that is both the broadcaster's own and publicly reachable. TV8, TRT
Belgesel and DMAX passed in Türkiye only. KRT did, too, but no longer does. TRT 2 and TRT Çocuk answered the USA in some
runs and refused it in others.

## Known weak spots

* **ATV and NOW** have only `turknet.ercdn.net`. There, requests for the best quality hang, on
  both of its servers (see "Measured in Türkiye on 2026-12-29"). The list therefore names one lower
  quality directly instead of the master playlist: ATV 720p, NOW 480p. Players cannot go lower on a
  slow line then. To be measured again in the evening, when more people watch. The broadcasters'
  own addresses need a signature (see "Tried and not used").
* **A2, Minika Çocuk and MinikaGO** share the host with ATV and have no other source. They
  worked in every run so far.
* **KRT** had no working source in Türkiye on 2026-12-26, and the daily check in the USA
  got the same HTTP 403 on 2026-12-29. It depends on a relay in someone else's GitHub repository. It leads to plain
  HTTP on an unusual port with a shared token. It can vanish at any time, and nothing better
  was found. The daily check therefore counts a relay's refusal as an outage, not as a region
  block.
* **DMAX** plays without the token that dmax.com.tr adds to its address. That may change. Other
  countries are sent to a clip that says so (`…tlctv_geoblock.smil`), which the check reports as a
  region block. It is no default favourite until it has worked for some time.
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
| ATV, A2, Minika Çocuk, MinikaGO | `trkvz.daioncdn.net/{atv,a2tv,minikago_cocuk,minikago}/…` | HTTP 403 without a signature |
| ATV Avrupa (**other programme**) | `trkvz-live.ercdn.net/atvavrupahd` | HTTP 401 |
| ATV, A2, Minika Çocuk, MinikaGO | `trkvz-live.ercdn.net/…`, names formed like `ahaberhd` | HTTP 403, but so does any made-up name: says nothing |
| ATV, A2, Minika Çocuk, MinikaGO | `trkvz-live.daioncdn.net/…` | HTTP 404 |
| NOW | `nowtv.daioncdn.net/nowtv`, `nowtv-live-ad.ercdn.net/nowtv` | HTTP 403; nowtv.com.tr adds `st=…&e=…`, which expires |
| Show TV | `ciner-live.ercdn.net/showtv` | HTTP 403; showtv.com.tr adds `st=…&e=…`, which expires |
| CNBC-e | `{ciner,dogus}.daioncdn.net/{cnbc-e,cnbce}` (guesses) | HTTP 404. The live page of cnbce.com refuses automated visits, so its player was not read. |

A 403 can also be a country restriction. Before giving up on the first row, try those
addresses once from Türkiye.

Looked at on 2026-12-26:

| Channel | Address | Why not |
|---|---|---|
| NOW | `nowtv.daioncdn.net`, `nowtv-live-ad.ercdn.net` | the page still adds `st=…&e=…`, valid for four hours. No fixed second address exists. |
| Beyaz TV, second source | `beyaztv.daioncdn.net/beyaztv/beyaztv.m3u8?app=fcd5c66b-da9d-44ba-a410-4f34805c397d&ce=3` | on beyaztv.com.tr, but HTTP 401 in the USA and in Türkiye |
| TV2, second source | `tv2.duhnet.tv/S2/HLS_LIVE/tv2np/playlist.m3u8` | on tv2.com.tr, but the host name does not exist, neither in the USA nor in Türkiye |
| Ülke TV | `livetv.radyotvonline.net/kanal7live/ulketv` | plays and shows the right picture, but ulketv.com only offers YouTube: not confirmed as the broadcaster's |
| DMAX | `raw.githubusercontent.com/…/filbox/dmaxhd.m3u8` | third-party relay, HTTP 403 since 2026-12-26. Replaced on 2026-12-29 by the address on dmax.com.tr/canli-izle, without its token. |
| KRT | – | krttv.com.tr refuses automated visits, so its player was not read |
| Meltem TV | `vhxyrsly.rocketcdn.com/meltemtv` | on meltemtv.com.tr, but the variant is not a playlist |
| Semerkand TV | bare IP addresses | on semerkandtv.com.tr, but plain HTTP only |
| TELE1 | `tele1-live.ercdn.net/tele1` | frozen playlist; tele1.com.tr uses YouTube |
| tv100 | `tv100-live.daioncdn.net/tv100` | no connection; tv100.com refuses automated visits |
| A Para, A News | `trkvz-live.ercdn.net/{aparahd,anewshd}` (guesses) | HTTP 403 |
| tabii Spor 1–6 | `….medya.trt.com.tr` | "Premium" on tabii.com, with DRM beside it: not free to air |
| Haber Global, Number1 TV, Number1 Türk, Kanal B, Akit TV, TV5, Bengü Türk | – | no HLS address could be read from the official page |

### Measured in Türkiye on 2026-12-29

Five runs of every source of the default favourites, one after the other. Time to the first media:

| Channel | Runs passed | Median | Longest |
|---|---|---|---|
| ATV | **1 of 5** | 10.5 s | 10.5 s |
| NOW | **3 of 5** | 4.0 s | 11.6 s |
| TRT 1 (#1 / #2) | all | 1.9 / 0.7 s | 2.7 / 0.8 s |
| TRT Belgesel | all | 1.7 s | 3.0 s |
| Show TV, Kanal D, Star TV, TV8, Kanal 7, 360 TV, NTV, TRT Haber: every source | all | 0.2–0.7 s | 1.6 s |

Show TV #2 is on `turknet.ercdn.net`, too, and had no trouble.

Then every quality of the three was requested six times, three times from each of the two servers.
Seconds until the playlist answered, "–" for none within 20 s:

| | Best quality | Next | Lower |
|---|---|---|---|
| ATV | 1080p: 0.8, 0.8, 6.8, 11.3, –, – | 720p: 0.7, 0.7, 0.8, 1.8, 2.3, 2.3 | 480p up to 4.8, 360p up to 3.7 |
| NOW | 720p: 1.2, 1.3, 2.7, 5.2, 16.8, 17.8 | 480p: 0.2, 0.2, 0.3, 0.3, 1.3, 1.7 | 360p up to 3.8 |
| Show TV #2 | 1080p: up to 2.9 | 720p: up to 1.3 | 480p up to 0.3, 360p up to 1.3 |

The server and the version of HTTP made no clear difference.

New addresses, two runs each. Only DMAX passed (0.7 s, up to 720p):

| Channel | Address | Answer in Türkiye |
|---|---|---|
| TRT Belgesel | `tv-trtbelgesel-dai.medya.trt.com.tr` | frozen playlist |
| TRT Belgesel, TRT Haber | `trt.daioncdn.net/{trtbelgesel,trthaber}` (guesses) | HTTP 404 |
| TRT Haber | `tv-trthaber-dai.medya.trt.com.tr` (guess) | no such host |
| 360 TV | `turkmedya-live.ercdn.net/tv360` | HTTP 404 |
| TV8, Star TV, NTV | `tv8-live.daioncdn.net/tv8`, `dogus-live.daioncdn.net/{startv,ntv}` | HTTP 403 |

## Checking from Türkiye

Some sources answer only there, so the daily check on GitHub's servers cannot confirm them:

```bash
python3 scripts/check_streams.py --in-turkiye
```

Move a source up only after it passed there; delete it if it fails there on several days.

## Provenance of every stream

`scripts/check_repo.py provenance` compares this table with `channels.json`: every stream must
be here, with its number, its exact address and its origin. "Used before" means that the
address was in the list before origins were written down, and that nobody has confirmed it since.

| Channel id | # | Address | Origin |
|---|---|---|---|
| `trt1` | 1 | `https://tv-trt1.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `trt1` | 2 | `https://trt.daioncdn.net/trt-1/master.m3u8?app=web` | TRT's second CDN, named by TRT's own platform (live pages of tabii.com) |
| `atv` | 1 | `https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/atv/atv_720p.m3u8` | 720p of the address used before; whose account this is was never documented |
| `showtv` | 1 | `https://ciner.daioncdn.net/showtv/showtv.m3u8?ce=3&app=4bc856ef-4c68-4a94-bc87-37dfaaa66558` | player on showtv.com.tr |
| `showtv` | 2 | `https://rmtftbjlne.turknet.ercdn.net/bpeytmnqyp/showtv/showtv.m3u8` | address used before; whose account this is was never documented |
| `kanald` | 1 | `https://demiroren.daioncdn.net/kanald/kanald.m3u8?app=kanald_web&ce=3` | Demirören's CDN account, used before |
| `kanald` | 2 | `https://kdlive.duhnet.tv/S2/HLS_LIVE/kanalddainp/playlist.m3u8` | CDN of the broadcaster's group |
| `startv` | 1 | `https://dogus.daioncdn.net/startv/startv.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9&ce=3` | Doğuş group's CDN account, used before |
| `nowtv` | 1 | `https://uycyyuuzyh.turknet.ercdn.net/nphindgytw/nowtv/nowtv_480p.m3u8` | 480p of the address used before; whose account this is was never documented |
| `tv8` | 1 | `https://tv8.daioncdn.net/tv8/tv8.m3u8?app=7ddc255a-ef47-4e81-ab14-c0e5f2949788&ce=3` | CDN account in the channel's name, used before |
| `kanal7` | 1 | `https://kanal7.daioncdn.net/kanal7/kanal7.m3u8?app=f99587ad-1637-494d-8255-da35b09d17a1&ce=3` | player on kanal7.com |
| `kanal7` | 2 | `https://kanal7-live.daioncdn.net/kanal7/kanal7.m3u8` | CDN account in the channel's name, used before |
| `kanal7` | 3 | `https://livetv.radyotvonline.net/kanal7live/kanal7avr/playlist.m3u8` | Kanal 7 Avrupa, used as a fallback: the programme differs |
| `tv360` | 1 | `https://360tv-live.lg.mncdn.com/tv360_turkmedya/live.m3u8` | live page of tv360.com.tr |
| `beyaztv` | 1 | `https://beyaztv-live.daioncdn.net/beyaztv/beyaztv.m3u8` | CDN account in the channel's name, used before |
| `a2tv` | 1 | `https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/a2tv/a2tv.m3u8` | address used before; whose account this is was never documented |
| `cnbce` | 1 | `https://hnpsechtsc.turknet.ercdn.net/xpnvudnlsv/cnbc-e/cnbc-e.m3u8` | address used before; whose account this is was never documented |
| `trtturk` | 1 | `https://tv-trtturk.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `trtavaz` | 1 | `https://tv-trtavaz.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `trtkurdi` | 1 | `https://tv-trtkurdi.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `diyanettv` | 1 | `https://eustr73.mediatriple.net/videoonlylive/mtikoimxnztxlive/broadcast_5e3bf95a47e07.smil/playlist.m3u8` | mediatriple CDN, used before |
| `diyanettv` | 2 | `https://b01c02nl.mediatriple.net/videoonlylive/mtikoimxnztxlive/broadcast_5e3bf95a47e07.smil/playlist.m3u8` | another edge of the same CDN |
| `ntv` | 1 | `https://dogus.daioncdn.net/ntv/ntv.m3u8?app=ntv_web` | Doğuş group's CDN account, used before |
| `trthaber` | 1 | `https://tv-trthaber.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `cnnturk` | 1 | `http://85.117.61.84/cnnturk/index.m3u8` | bare IP address, used before, operator unknown; the one plain HTTP exception |
| `haberturk` | 1 | `https://ciner.daioncdn.net/haberturktv/haberturktv.m3u8?app=c98ab0b0-50cc-495b-bb37-778e91f5ff5b&ce=3` | Ciner group's CDN account |
| `haberturk` | 2 | `https://tv.ensonhaber.com/haberturk/haberturk.m3u8` | relay of the news site ensonhaber.com, **not the broadcaster's** |
| `halktv` | 1 | `https://halktv-live.daioncdn.net/halktv/halktv.m3u8` | CDN account in the channel's name, used before |
| `halktv` | 2 | `https://halktv.daioncdn.net/halktv/halktv.m3u8?app=web` | CDN account in the channel's name |
| `sozcutv` | 1 | `https://sozcutv-live.daioncdn.net/sozcutv/sozcutv.m3u8` | CDN account in the channel's name |
| `sozcutv` | 2 | `https://sozcutv.daioncdn.net/sozcutv/sozcutv.m3u8?app=web` | CDN account in the channel's name |
| `sozcutv` | 3 | `https://raw.githubusercontent.com/yaskar661-lgtm/stream/refs/heads/main/filbox/szchd.m3u8` | relay in a third party's GitHub repository, **not the broadcaster's** |
| `ahaber` | 1 | `https://trkvz-live.ercdn.net/ahaberhd/ahaberhd.m3u8` | Turkuvaz group's CDN account |
| `ahaber` | 2 | `https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/ahaber/ahaber.m3u8` | address used before; whose account this is was never documented |
| `tv24` | 1 | `https://kanal24-live.lg.mncdn.com/kanal24_turkmedya/live.m3u8` | live page of yirmidort.tv |
| `tgrthaber` | 1 | `https://canli.tgrthaber.com/tgrt.m3u8` | the broadcaster's own domain, player on tgrthaber.com |
| `bloomberght` | 1 | `https://ciner.daioncdn.net/bloomberght/bloomberght.m3u8?app=web` | Ciner group's CDN account, used before |
| `ekoturk` | 1 | `https://cdn.ekoturk.net/hls/master.m3u8` | the broadcaster's own domain |
| `krt` | 1 | `https://raw.githubusercontent.com/yaskar661-lgtm/stream/refs/heads/main/filbox/krthd.m3u8` | relay in a third party's GitHub repository, **not the broadcaster's**; documented exception |
| `flashhaber` | 1 | `https://b01c02nl.mediatriple.net/videoonlylive/mtyycglqauzjhlive/broadcast_67c053c48829f.smil/playlist.m3u8` | mediatriple CDN, used before |
| `trtspor` | 1 | `https://tv-trtspor1.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `trtspor` | 2 | `https://trt.daioncdn.net/trtspor/master.m3u8?app=web&platform=trtspor` | TRT's second CDN, named by TRT's own platform (live pages of tabii.com) |
| `trtsporyildiz` | 1 | `https://trt.daioncdn.net/trtspor-yildiz/master.m3u8?app=web&platform=trtspor` | TRT's second CDN, named by TRT's own platform (live pages of tabii.com) |
| `trtsporyildiz` | 2 | `https://tv-trtspor2.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `aspor` | 1 | `https://trkvz-live.ercdn.net/asporhd/asporhd.m3u8` | Turkuvaz group's CDN account |
| `aspor` | 2 | `https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/aspor/aspor.m3u8` | address used before; whose account this is was never documented |
| `dmax` | 1 | `https://dogus.daioncdn.net/dmax/dmax.m3u8?ce=3&app=5a02c599-d17e-4982-9b04-090934d51af7` | Doğuş group's CDN account, player on dmax.com.tr |
| `trtbelgesel` | 1 | `https://tv-trtbelgesel.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `trt2` | 1 | `https://tv-trt2.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `trtmuzik` | 1 | `https://tv-trtmuzik.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `dreamturk` | 1 | `https://live.duhnet.tv/S2/HLS_LIVE/dreamturknp/playlist.m3u8` | CDN of the broadcaster's group, used before |
| `trtcocuk` | 1 | `https://tv-trtcocuk.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `minikacocuk` | 1 | `https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/minikago_cocuk/minikago_cocuk.m3u8` | address used before; whose account this is was never documented |
| `minikago` | 1 | `https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/minikago/minikago.m3u8` | address used before; whose account this is was never documented |
| `trtdiyanetcocuk` | 1 | `https://tv-trtdiyanetcocuk.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `tv2` | 1 | `https://demiroren.daioncdn.net/teve2/teve2.m3u8?ce=3&app=6aab838a-437e-4a1b-bbd0-e30f79cdbbbd` | live page of tv2.com.tr |
| `showturk` | 1 | `https://ciner.daioncdn.net/showturk/showturk.m3u8?app=web` | live page of showturk.com.tr |
| `trtgenc` | 1 | `https://tv-trtgenc.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |
| `tvnet` | 1 | `https://tvnet-live.lg.mncdn.com/tvnet-live/tvnet/playlist.m3u8` | live page of tvnet.com.tr |
| `trtworld` | 1 | `https://tv-trtworld.medya.trt.com.tr/master.m3u8` | TRT's own domain, live page of trtworld.com |
| `trtworld` | 2 | `https://trt.daioncdn.net/trtworld/master.m3u8?app=web` | TRT's second CDN |
| `ciftcitv` | 1 | `https://live.artidijitalmedya.com/artidijital_ciftcitv/ciftcitv/playlist.m3u8` | player that ciftcitv.com embeds |
| `powerturk` | 1 | `https://livetv.powerapp.com.tr/powerturkTV/powerturkhd.smil/playlist.m3u8` | the broadcaster's own domain |
| `powertv` | 1 | `https://livetv.powerapp.com.tr/powerTV/powerhd.smil/playlist.m3u8` | the broadcaster's own domain |
| `powerdance` | 1 | `https://livetv.powerapp.com.tr/dance/dance.smil/playlist.m3u8` | the broadcaster's own domain |
| `powerturkakustik` | 1 | `https://livetv.powerapp.com.tr/pturkakustik/akustik.smil/playlist.m3u8` | the broadcaster's own domain |
| `trteba` | 1 | `https://tv-e-okul01.medya.trt.com.tr/master.m3u8` | TRT's own domain, named by TRT's own platform (live pages of tabii.com) |

## EPG sources

`channels.json` consumes the compiled rolling `epg-latest` release (`https://github.com/order-afk/etona-data/releases/download/epg-latest/epg.xml.gz`). `epg-sources.json` defines the ordered open Turkish XMLTV feeds aggregated by `scripts/build_epg.py` into that release asset.

| Source id | URL | Role |
|---|---|---|
| `iptv_epg_tr` | `https://iptv-epg.org/files/epg-tr.xml.gz` | Primary (7-day horizon; covers major national channels including TRT 1, ATV, Kanal D, 24 TV, TRT Spor, TRT Spor Yıldız, TRT Çocuk) |
| `open_epg_tr` | `https://www.open-epg.com/files/turkey.xml.gz` | Secondary (covers channels missing from `iptv_epg_tr`, e.g. CNBC-e, Sözcü TV, Flash Haber, Dream Türk, TRT Diyanet Çocuk, Çiftçi TV, PowerTürk, Power TV, TRT EBA; also tracks optional `showturk`/`trtgenc`) |
| `epgshare01_tr1` | `https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz` | Tertiary backup |

> **License note:** The MIT License in `LICENSE` does **not** cover third-party EPG programme data from any of the feeds above. All rights in the programme listings remain with their respective owners.

