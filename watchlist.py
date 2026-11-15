"""
TAKIP LISTESI - fiyat uyarilari.

Bot her calistiginda asagidaki kosullari gun sonu kapanis fiyatiyla kontrol eder
ve raporda gosterir. Varsayilan liste KENDI KENDINI GUNCELLER: kosullar sabit bir
fiyata degil, hissenin kendi yakin gecmisine gore tanimlidir (zirve, dip, gunluk
hareket). Bir kez ayarlarsin, sonra dokunman gerekmez.

"varlik":
  "HEPSI"  -> config.py'daki tum hisseler + ALTIN + ABD icin ayni kosul uygulanir
  "THYAO"  -> tek bir hisse (ana listede olmayan bir BIST kodu da yazilabilir; otomatik indirilir)
  "ALTIN"  -> gram altin (TL)
  "ABD"    -> ABD hisse sepeti (S&P 500, TL)

Kendi kendini guncelleyen kosullar (bakim gerektirmez):
  zirveden_dusus  : son "gun" gunun zirvesinden en az %"yuzde" dusmus
  dipten_yukselis : son "gun" gunun dibinden en az %"yuzde" yukselmis
  gunluk_degisim  : bir gunde en az %"yuzde" hareket (yukari ya da asagi)
  yeni_dip        : bugunku kapanis son "gun" gunun en dusugu
  yeni_zirve      : bugunku kapanis son "gun" gunun en yuksegi

Sabit seviyeli kosullar (seviyeyi sen guncellersin; yalnizca gercekten gerekirse kullan):
  fiyat_altinda   : kapanis <= "deger"
  fiyat_ustunde   : kapanis >= "deger"

Uyarilar GUN SONU verisine dayanir; gun icinde bir seviyeye degip donen fiyati yakalamaz.
Bu dosyayi istedigin zaman degistirebilirsin (sanal portfoyleri etkilemez).
"""

# Varsayilan esikler son bir yilin verisiyle ayarlandi: 31 varlikta haftada ortalama
# 3 yeni uyari, gunlerin ucte ikisi sessiz. Daha az uyari icin yuzdeleri buyut
# (ornegin 25 ve 9), daha fazlasi icin kucult.
WATCHLIST = [
    # Sert dusus: herhangi bir varlik 3 aylik zirvesinden %20 asagida
    {"varlik": "HEPSI", "kosul": "zirveden_dusus", "gun": 60, "yuzde": 20},
    # Olagan disi gun: herhangi bir varlik bir gunde %8 ya da daha fazla oynadi
    {"varlik": "HEPSI", "kosul": "gunluk_degisim", "yuzde": 8},
    # Bir yilin en dusuk kapanisi
    {"varlik": "HEPSI", "kosul": "yeni_dip", "gun": 250},

    # Sabit seviye ornegi (kullanmak istersen bastaki # isaretini kaldir):
    # {"varlik": "THYAO", "kosul": "fiyat_altinda", "deger": 300, "not": "almayi dusun"},
]
