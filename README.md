# etona-data

[Etona](https://github.com/order-afk/Etona) uygulamasının kanal listesi: Türkçe TV kanalları,
yayın adresleri, logolar ve yayın akışı (EPG) adresi. Bu depo video barındırmaz.

Uygulama `channels.json` dosyasını açılışta `main` dalından okur. **`main` dalına giren her
değişiklik, uygulama güncellemesi olmadan bütün cihazlara ulaşır.**

## Katalog

26 Aralık 2026 itibarıyla `channels.json`: 52 kanal, 67 yayın adresi, 5 kategori.

| Kategori | Kimlik | Kanal |
|---|---|---|
| Ulusal | `ulusal` | 19 |
| Haber | `haber` | 15 |
| Spor | `spor` | 3 |
| Belgesel & Yaşam | `belgesel` | 10 |
| Çocuk | `cocuk` | 5 |

* **Arama:** Bütün kanallarda `aliases` var: Türkçe karaktersiz yazım, kısaltma, eski ad.
* **EPG:** Kaynak, [open-epg.com](https://www.open-epg.com/files/turkey.xml.gz) XMLTV dosyası.
  50 kanal eşleşti; Power Dance ve PowerTürk Akustik bu kaynakta yok.
* **Logolar:** `logos/<id>.webp`, en fazla 160x160. Kanal 7 ve Bloomberg HT dışındakiler saydam.
* **Yedek:** 13 kanalın birden fazla kaynağı var, 39 kanalın tek kaynağı var.

## Kaynak politikası

* Yalnızca şifresiz ve herkese açık HLS yayınları eklenir; tercih yayıncının kendi adresidir.
* Korsan yayın, ücretli TV yayını, DRM'li veya süresi dolan imzalı adres eklenmez.
* Her adresin kökeni [`SOURCES.md`](SOURCES.md) içinde yazar. Denenip eklenmeyenler de oradadır.

Bu kurallardan eski, belgelenmiş istisnalar. Yenileri için örnek değildir:

| Kanal | İstisna |
|---|---|
| CNN Türk | Tek kaynağı HTTPS kullanmayan (`http://`) çıplak bir IP adresi; işleteni bilinmiyor |
| KRT | Tek kaynağı, üçüncü bir kişinin GitHub deposundaki aktarıcı; arkasındaki sunucu HTTPS kullanmıyor |
| Sözcü TV | 3. kaynağı aynı depodaki aktarıcı; arkasındaki sunucu aynı |
| Habertürk | 2. kaynağı bir haber sitesinin aktarıcısı |

26 Aralık 2026'da Türkiye'den yapılan denetimde KRT ve Sözcü TV aktarıcıları HTTP 403
verdi. Bazı eski adreslerin kime ait olduğu da doğrulanmadı; `SOURCES.md` bunları belirtir.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `channels.json` | Kategoriler, kanallar, tercih sırasıyla yayın adresleri, EPG adresi |
| `logos/` | Kanal logoları |
| `SOURCES.md` | Her adresin kökeni ve doğrulama durumu (İngilizce) |
| `scripts/qa-gate.sh` | Çevrimdışı denetimlerin tamamı |
| `scripts/check_repo.py` | Liste, köken ve logo kuralları |
| `scripts/check_streams.py`, `scripts/hls_probe.py` | Canlı yayın ve EPG denetimi |
| `scripts/sync_logos.py` | Logoyu indirir, küçültür, WebP yapar |
| `tests/` | Birim testleri |
| `.github/workflows/ci.yml` | QA gate: her pull request'te ve `main` dalında |
| `.github/workflows/check-streams.yml` | Canlı denetim: her gün; ayrıca `main` dalında liste veya betikler değişince |

## Veri biçimi

```json
{
  "id": "trt1",
  "name": "TRT 1",
  "aliases": ["TRT1", "TRT Bir"],
  "categoryId": "ulusal",
  "order": 1,
  "epgId": "TRT1.tr",
  "isDefaultFavorite": true,
  "streams": [{ "url": "https://tv-trt1.medya.trt.com.tr/master.m3u8" }],
  "logo": "https://raw.githubusercontent.com/order-afk/etona-data/main/logos/trt1.webp"
}
```

| Nesne | Zorunlu | İsteğe bağlı |
|---|---|---|
| Kök | `version`, `updatedAt`, `epgUrl`, `categories`, `channels` | – |
| Kategori | `id`, `name`, `order` | – |
| Kanal | `id`, `name`, `categoryId`, `order`, `isDefaultFavorite`, `streams`, `logo` | `epgId`, `aliases` |
| Yayın | `url` | `userAgent`, `referer` |

* `id` yalnızca `a-z` ve `0-9` içerir ve yayımlandıktan sonra değişmez.
* `streams` sırası önemlidir: uygulama ilk adresle başlar, çalışmazsa sonrakine geçer.
* Bir `aliases` değeri yalnızca bir kanala ait olabilir.
* Eski sürümler de bu dosyayı okur: zorunlu alanlar silinmez, adları değişmez. Yeni alan
  yalnızca isteğe bağlı olarak eklenir.

## Denetimler

Çevrimdışı; Python 3 ve git yeter:

```bash
./scripts/qa-gate.sh
```

Şunları reddeder:

* bir kanalda aynı sunucu adına giden iki yayın
* `scripts/check_repo.py` içindeki `HTTP_ALLOWED` dışında `http://` adresi
* bilinmeyen alan, yanlış tür, iki kez kullanılan kimlik, ad, sıra, EPG kimliği veya `aliases`
* logosu olmayan kanal, kanalı olmayan logo
* `SOURCES.md` sonundaki tabloda numarası, adresi ve kökeniyle yer almayan yayın
* deponun eski adının "Geçmiş" bölümü dışında kullanılması

Canlı yayınlar ve EPG; internet gerekir, pull request'i engellemez:

```bash
python3 scripts/check_streams.py
```

Tek kanal:

```bash
python3 scripts/check_streams.py --channel trt1
```

Türkiye'deki bir bağlantıdan:

```bash
python3 scripts/check_streams.py --in-turkiye
```

Denetim, oynatıcı gibi ilerler: ana liste, kalite listesi, canlı uca yakın bir video parçası ve
listenin ilerleyip ilerlemediği. Sonuçlar `stream_report.md` ve `stream_report.json` dosyalarına
yazılır.

* **❌ Kritik:** kanalın hiçbir kaynağı çalışmıyor veya EPG alınamıyor. Günlük denetim issue açar.
* **⚠️ Bozuk kaynak:** kanal başka bir kaynaktan çalışıyor.
* **🌍 Bölge uyarısı:** kaynak 401, 403 veya 451 verdi ya da aktarıcının arkasındaki sunucu
  yanıtsız. GitHub sunucuları Türkiye dışında olduğundan arıza sayılmaz. `--in-turkiye` ile
  bunlar da arıza sayılır. "Bu ülkede izlenemez" yayınına yönlendirme de böyledir. Aktarıcının 401, 403 veya 451 vermesi her yerde arızadır.
* **ℹ️ Güvensiz kaynak:** yayın yolunda HTTPS kullanmayan ilk sunucu. Listedeki adres `https://`
  olsa da arkasındaki sunucu olmayabilir; çevrimdışı denetim bunu göremez.

## Katkı

1. Yayının yayıncıya ait olduğunu doğrulayın: resmî canlı yayın sayfası veya kendi alan adı.
2. `channels.json` içinde kanalı ekleyin veya düzeltin. İkinci adres ancak farklı bir sunucudaysa
   ve çalışıyorsa eklenir; çalışmayan yedek izleyiciyi bekletir.
3. `epgId` değerini EPG dosyasından alın. Kanal orada yoksa alanı yazmayın.
4. Yeni logo için `logo` alanına görselin adresini yazıp `python3 scripts/sync_logos.py`
   çalıştırın (Pillow gerekir). Görseli `logos/` içine kaydeder ve alanı düzeltir.
5. Adresi ve kökenini `SOURCES.md` sonundaki tabloya ekleyin.
6. Kanalı `--channel <id>` ile canlı denetleyin, ardından `./scripts/qa-gate.sh` çalıştırın.
7. Pull request'te denetimi hangi ülkeden yaptığınızı belirtin.

## Geçmiş

Bu depo eskiden `sade-tv-data` adını taşıyordu. Eski Sade TV kurulumları listeyi GitHub'ın
yönlendirmesiyle almaya devam eder. Bu yüzden eski adla yeni bir depo açılmamalıdır.

## Lisans ve Üçüncü Parti Hakları

Betikler, testler, belgeler, veri şeması ve derlenen kanal bilgileri
[MIT Lisansı](LICENSE) ile sunulur.

MIT Lisansı şunları **kapsamaz**; hakları sahiplerine aittir:

* `logos/` altındaki yayıncı logoları, kanal adları ve markalar
* `channels.json` içinden bağlantı verilen canlı yayınlar ve içerikleri
* harici EPG kaynağının program verileri

Kanalların burada yer alması, yayıncılarla bir bağ veya onay olduğu anlamına gelmez.

Hak sahibiyseniz ve bir logonun ya da bağlantının kaldırılmasını veya düzeltilmesini
istiyorsanız [issue açın](https://github.com/order-afk/etona-data/issues). Kanalın adını, ilgili
adresi veya dosyayı ve talebinizi yazmanız yeterlidir. Issue'lar herkese açıktır; kişisel bilgi
eklemeyin.
