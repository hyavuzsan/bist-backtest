# BIST Kural Tabanlı Strateji Backtest

Kural tabanlı al-sat stratejilerini Borsa İstanbul hisselerinin geçmiş verisinde,
komisyon dahil ve "al-tut" ile karşılaştırarak sınar. Amaç para kazandıran sihirli
kuralı bulmak değil; bir kuralın gerçekten işe yarayıp yaramadığını para riske
atmadan öğrenmek.

> Bu proje yatırım tavsiyesi değildir. Geçmiş performans geleceği garanti etmez.

## Kurulum (Windows)

```
py -V:3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Çalıştırma

```
python test_backtest.py          (motor testleri; veri gerekmez)
python fetch_data.py             (fiyat verisini indirir, kalite raporu basar)
python run_backtest.py           (tasarım dönemi sonuçları)
python run_backtest.py --test    (test dönemi; kuralları ayarlamayı bitirince)
python run_backtest.py --exclude SASA   (bazı hisseleri dışarıda bırak)
python explore_momentum.py       (momentum kuralının farklı ayarlarda sağlamlık testi)
python paper_trade.py --no-mail  (sanal portföy raporu; mail atmadan)
python alerts.py                 (yalnızca takip listesi uyarıları, eldeki veriyle)
python compare_portfolios.py     (sanal portföydeki portföylerin geçmişteki davranışı)
```

## Dosyalar (okuma sırasıyla)

| Dosya | Ne yapar |
|---|---|
| `config.py` | Hisse listesi, dönemler, sermaye, komisyon |
| `fetch_data.py` | Yahoo Finance'ten günlük veriyi indirir, DuckDB'ye yükler, kalite raporu basar |
| `strategies.py` | Stratejiler. Her biri "hangi hisseden ne kadar tutmak istiyorum" kararını üretir |
| `backtest.py` | Motor: kararları geçmiş fiyatlarla uygular, metrikleri hesaplar |
| `run_backtest.py` | Tüm stratejileri çalıştırır, al-tut ile karşılaştırır |
| `portfolios.py` | Sanal portföyde izlenen altı portföyün tanımı |
| `compare_portfolios.py` | Bu portföylerin geçmiş veride getiri, düşüş ve oynaklık karşılaştırması |
| `paper_trade.py` | Sanal portföy: günlük durum, bir sonraki açılışın emirleri, rapor ve e-posta |
| `.github/workflows/paper.yml` | GitHub Actions iş akışı: her iş günü 19:30'da (Türkiye saati) `paper_trade.py` çalıştırır |
| `cash.py` | Boştaki nakdin getirisi: para piyasası fonu verisi, yoksa tahmini oran; stopaj düşülür |
| `chart.py` | Sanal portföylerin değer grafiği |
| `mail.py` | Günlük e-postanın telefonda okunacak sade özeti (HTML ve düz metin) |
| `watchlist.py` | Takip listesi: kendi belirlediğin hisse ve fiyat koşulları |
| `alerts.py` | Takip listesindeki koşulları kontrol eder; günlük rapora eklenir |
| `explore_momentum.py` | Momentumu farklı geçmiş uzunlukları ve hisse sayılarıyla dener |
| `test_backtest.py` | Motorun ve stratejilerin doğruluk testleri |

## Stratejiler

| Ad | Kural |
|---|---|
| `al_tut` | Kıyas: her hisseyi eşit ağırlıkla al, hiç satma |
| `ortalama_kesisimi_50_200` | 50 günlük ortalama 200 günlüğün üstündeyken tut |
| `rsi2_dususte_alim` | Fiyat 200 günlük ortalamanın üstündeyken RSI(2) < 10 ise al; 5 günlük ortalamanın üstünde kapanınca sat |
| `kirilim_20_10` | Önceki 20 günün en yüksek kapanışını geçince al; önceki 10 günün en düşüğünün altına inince sat |
| `zirveden_dusus_kar_zarar` | 20 günlük zirveden %10 düşünce al; %8 kârda ya da %5 zararda sat |
| `momentum_12ay_ilk5` | Her ayın ilk işlem günü, son 12 ayda (son ay hariç) en çok yükselen 5 hisseyi seç ve tut |

Parametreler literatürdeki varsayılan değerlerdir; bu veriye göre ayarlanmamıştır.

## Motorun kuralları

- Karar gün kapanışında verilir, işlem **ertesi gün açılışında** yapılır (ileriye bakma yok).
- Her alım ve satımda komisyon ödenir (`config.COMMISSION`).
- Yalnızca karar değişince işlem yapılır.
- Per-hisse stratejilerde sermaye 30 eşit dilime bölünür; pozisyon yokken dilim nakitte bekler.
- Boştaki nakdin bir para piyasası fonunda durduğu varsayılır. Fonun (`config.CASH_FUND`) günlük fiyatı
  TEFAS'tan indirilir; TEFAS yalnızca son 5 yılı verdiği için daha eski günlerde `config.CASH_RATES`
  içindeki kaba tahmin kullanılır. Getiriden stopaj (`config.CASH_TAX`) günlük olarak düşülür.

## Sınırlar (sonuçları okurken bunları unutma)

- **Hayatta kalma yanlılığı:** Liste bugünün büyük şirketlerinden oluşuyor. Tüm sonuçlar,
  al-tut dahil, olduğundan iyi görünür.
- **Enflasyon:** Getiriler TL bazında ve nominaldir. Yüksek enflasyonda neredeyse her strateji
  kâr gösterir; anlamlı ölçü al-tut ile farktır.
- **Nakit getirisi:** Son 5 yıl gerçek fon verisi, öncesi kaba tahmin. Stopaj gerçekte satışta
  kesilir; burada günlük düşüldüğü için net getiri çok az düşük hesaplanır.
- **Veri kalitesi:** Ücretsiz kaynak; bölünme düzeltmeleri hatalı olabilir. `fetch_data.py`
  kalite raporundaki işaretli hisseleri kontrol et.
- **İşlem gerçekçiliği:** Açılış fiyatından istenen miktarda işlem yapılabildiği varsayılır;
  kayma (slippage), tavan/taban kilitleri ve lot kısıtı modellenmez.
- **Çoklu deneme:** Altı stratejiyi deneyip en iyisini seçmek de bir tür geçmişe uydurmadır.
  Test dönemi bu yüzden ayrı tutulur.

## Bulgular (15 Kasım 2026)

Yıllık getiri, yüzde; parantez içi al-tut'a göre fark (yüzde puan). 30 hisse, komisyon %0,2.
Nakit getirisi: son 5 yıl BGP para piyasası fonu (stopaj sonrası), öncesi tahmini oran.

| Strateji | Tasarım 2015-2022 | Test 2023 - Kas 2026 | Test: en büyük düşüş |
|---|---|---|---|
| Al-tut | 55,4 | 31,0 | -28,0 |
| Yalnızca nakit (para piyasası fonu) | 11,2 | 38,9 | -0,1 |
| Ortalama kesişimi 50/200 | 39,8 (-15,6) | 28,7 (-2,3) | -28,0 |
| RSI(2) düşüşte alım | 10,7 (-44,7) | 33,8 (+2,8) | -8,9 |
| Kırılım 20/10 | 29,1 (-26,3) | 27,3 (-3,7) | -13,4 |
| Zirveden düşüş, kâr/zarar | 13,5 (-41,9) | 34,6 (+3,6) | -17,7 |
| Momentum 12 ay, ilk 5 | 68,1 (+12,7) | 32,7 (+1,7) | -28,5 |

- **Test döneminde en iyi "strateji" hiçbir şey yapmamaktı:** para piyasası fonu stopaj sonrası yıllık
  %38,9 getirdi; hisse sepeti %31,0.
- **Düşüşte alım kurallarının al-tut'u geçmesi kuraldan değil, nakitten geliyor.** Bu kurallar zamanın
  %60-90'ında nakitte bekliyor. Aynı ortalama hisse oranına sahip, ayda bir dengelenen sabit bir
  hisse + nakit karışımı her iki dönemde de kuraldan daha iyi sonuç verdi ve daha az düştü
  (test dönemi: zirveden düşüş %34,6 / düşüş -%17,7; eşdeğer karışım %36,1 / -%10,4).
  Yani kuralın kendisi, zamanlama yaparak değer katmıyor, değer kaybettiriyor.
- **Momentum tasarım döneminde sağlam görünüyordu** (SASA hariç 12 ayarın 12'sinde al-tut'un
  üstünde), ama üstünlüğü test döneminde +12,7 puandan +1,7 puana indi.
- **Tasarım dönemindeki al-tut tek hisseye bağlı:** SASA 641 katına çıktı; toplam kazancın %74'ü
  üç hisseden geliyor. SASA hariç al-tut yıllık %37,5.
- Test dönemine bakıldı. Bundan sonra bu veride kural ayarlamak geçmişe uydurma olur.

## Sanal portföy

Altı portföy aynı gün (`config.PAPER_START`) 100.000 TL sanal sermayeyle başlar ve yan yana izlenir.
Üç varlık sınıfı kullanılır: 30 hisselik BIST sepeti, gram altın ve ABD hisse sepeti (S&P 500, TL
cinsinden). Bunlara ayrılmayan pay nakitte (para piyasası fonunda) bekler.

| Portföy | Tür | Kural |
|---|---|---|
| `al_tut` | Sabit | Tamamı hissede; diğerlerinin kıyaslandığı temel |
| `karma` | Sabit | 1/3 hisse, 1/3 altın, 1/3 nakit |
| `dengeli` | Sabit | 1/4 hisse, 1/4 altın, 1/4 ABD hissesi, 1/4 nakit |
| `momentum` | Kurallı | Son 12 ayın en iyi 5 hissesi, aylık yenileme |
| `trend` | Kurallı | Her varlık sınıfına 1/3; 10 aylık ortalamasının üstündeyse tut, altındaysa o pay nakde |
| `cift_momentum` | Kurallı | Son 12 ayın en iyi varlık sınıfının tamamı; o da nakdi geçemediyse nakit |

Sabit portföyler yılda bir (yılın ilk işlem günü) hedef oranlarına geri çekilir. Kurallı portföyler
kararlarını ayın ilk işlem gününün kapanışında verir.

### Bu yaklaşımlar nereden geliyor

- **Varlık dağılımı ve çeşitlendirme (`karma`, `dengeli`).** Brinson, Hood ve Beebower'ın 1986 çalışması
  ve Vanguard'ın sonraki araştırmaları, çeşitlendirilmiş bir portföyün getiri dalgalanmasının büyük
  kısmını varlık dağılımının açıkladığını; zamanlama ve hisse seçiminin etkisinin görece küçük
  kaldığını gösterir. Türkiye için yapılan çalışmalar altının ve yabancı hisselerin riski azalttığını bulur.
- **Az işlem.** Barber ve Odean (2000), 66.465 hanenin hesabını inceledi: en çok işlem yapanlar yıllık
  %11,4 kazanırken piyasa %17,9 getirdi. Bu yüzden portföylerin hiçbiri günlük al-sat yapmaz.
- **Trend takibi (`trend`).** Faber (2007): bir varlık sınıfı 10 aylık ortalamasının üstündeyken tutulur,
  altındayken nakde geçilir. 1973-2011 verisinde getiriyi çok değiştirmeden en büyük düşüşü -%46'dan
  -%10 civarına indirmiştir. Eleştirisi: 10 ay seçimi geçmişe uydurma olabilir; yatay piyasada sık sık
  yanlış sinyal verir.
- **Çift momentum (`cift_momentum`).** Antonacci (2014): göreli momentum (hangisi daha iyi) ile mutlak
  momentumu (nakitten iyi mi) birleştirir. Eleştirisi: her an tek bir varlıkta durduğu için sert
  geçişler yapar ve boğa piyasalarında geride kalabilir.

Bu kaynakların çoğu ABD verisine dayanır; Türkiye'de aynı sonucu vereceği varsayılmamalıdır.
Sanal portföyün amacı tam olarak bunu gerçek zamanlı görmektir.

Durum dosyası tutulmaz; her çalıştırmada tüm geçmiş fiyat verisinden yeniden hesaplanır.
Çıktılar `paper/` klasörüne yazılır: `report.md` (son rapor), `history.csv` (günlük değerler),
`orders.csv` (bir sonraki açılışta yapılacak işlemler).

Kurallar sonuç görülmeden sabitlenmiştir. `portfolios.py` ve `PAPER_START` sonradan değiştirilmemeli;
yeni bir fikir için mevcut portföyü değiştirmek yerine yeni portföy eklenmeli.

Altın ve ABD hisse sepeti, dolar fiyatından ve dolar kurundan hesaplanan yaklaşık TL fiyatlarıdır;
banka alış-satış makasını, fon yönetim ücretini ve S&P 500 temettülerini içermez.
Nakit getirisi para piyasası fonunun gerçek fiyatından gelir; fon verisi indirilemezse rapor bunu
belirtir ve tahmini orana düşer. İki günden fazla veri olduğunda `paper/chart.png` grafiği üretilir,
rapora ve e-postaya eklenir.

### Takip listesi ve fiyat uyarıları

`watchlist.py` içindeki koşullar her çalıştırmada gün sonu kapanışıyla kontrol edilir ve raporun
başında gösterilir. Varsayılan liste kendi kendini günceller: koşullar sabit bir fiyata değil, varlığın
kendi yakın geçmişine göre tanımlıdır ve `"varlik": "HEPSI"` ile tüm hisselere ve altına uygulanır.

| Koşul | Anlamı |
|---|---|
| `zirveden_dusus` | Son N günün zirvesinden en az %X düşmüş |
| `dipten_yukselis` | Son N günün dibinden en az %X yükselmiş |
| `gunluk_degisim` | Bir günde en az %X hareket |
| `yeni_dip` / `yeni_zirve` | Bugünkü kapanış son N günün en düşüğü / en yükseği |
| `fiyat_altinda` / `fiyat_ustunde` | Sabit seviye (elle güncellenir) |

Bir koşul son 10 işlem gününde tetiklenmediyse "YENI" sayılır ve e-posta başlığına yazılır; eşik
etrafında gidip gelen fiyat tekrar tekrar alarm üretmez. Varsayılan eşikler son bir yılın verisinde
haftada ortalama 3 yeni uyarı üretir.

Uyarılar gün sonu verisine dayanır; gün içinde bir seviyeye değip dönen fiyatı yakalamaz.
Takip listesi sanal portföyleri etkilemez ve istenildiği zaman değiştirilebilir.

### GitHub Actions ile her gün otomatik çalıştırma

1. Kod bir GitHub deposunda durur; iş akışı `.github/workflows/paper.yml` dosyasındadır.
2. Depoda Settings → Secrets and variables → Actions altında üç gizli anahtar tanımla:
   `SMTP_USER` (gönderen Gmail adresi), `SMTP_PASSWORD` (Gmail uygulama şifresi), `MAIL_TO` (raporun gideceği adres).
3. Actions sekmesinde "Sanal portfoy" iş akışını seç, "Run workflow" ile bir kez elle çalıştır.
4. Sonrasında her iş günü 19:30'da (Türkiye saati) kendiliğinden çalışır.

Gizli anahtarlar tanımlı değilse rapor yine üretilir ve depoya kaydedilir; yalnızca mail atlanır.

## Yol haritası

- [x] Veri, stratejiler, backtest motoru, testler
- [x] Sonuçların incelenmesi: hiçbir kural al-tut'a karşı kanıtlanmış üstünlük göstermedi
- [x] Sanal portföy: her gün çalışır, kararları sanal parayla uygular, günlük raporu e-postayla gönderir
- [x] Takip listesi ve fiyat uyarıları
- [x] Araştırmaya dayalı portföyler: çeşitlendirme, trend takibi, çift momentum
- [ ] Birkaç ay sonra: sanal sonuçların değerlendirilmesi
- [ ] (İsteğe bağlı) Gerçek hesap: API sunan bir aracı kurum, küçük tutar, kaldıraçsız,
      günlük zarar limiti. Stratejiler değişmez; yalnızca emirleri uygulayan parça değişir.
