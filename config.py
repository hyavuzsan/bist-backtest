"""
Tum ayarlar tek yerde. Bir seyi degistirmek istersen once buraya bak.
"""
from pathlib import Path

ROOT = Path(__file__).parent
DB_PATH = ROOT / "data" / "market.duckdb"
RESULTS_DIR = ROOT / "results"

# Evren: BIST'in buyuk ve uzun gecmisi olan 30 hissesi.
# DIKKAT 1: Bu liste resmi BIST 30 endeksi degildir; istedigin gibi degistir.
# DIKKAT 2: Liste BUGUNUN buyuk sirketlerinden olusuyor. 2015'te bunlarin
#           buyuyecegini bilemezdik; bu yuzden al-tut dahil TUM sonuclar
#           oldugundan iyi gorunur ("hayatta kalma yanliligi").
TICKERS = [
    "AKBNK", "ALARK", "ARCLK", "ASELS", "BIMAS", "EKGYO", "ENKAI", "EREGL", "FROTO", "GARAN",
    "GUBRF", "HALKB", "ISCTR", "KCHOL", "KRDMD", "MGROS", "PETKM", "PGSUS", "SAHOL", "SASA",
    "SISE", "TAVHL", "TCELL", "THYAO", "TOASO", "TTKOM", "TUPRS", "ULKER", "VAKBN", "YKBNK",
]

# Hisse disi varliklar. Ikisi de dolar fiyatindan ve dolar kurundan TL'ye cevrilerek hesaplanir:
#   ALTIN : gram altin (TL)        = ons altin (USD) * USDTRY / 31,1035
#   ABD   : ABD hisse sepeti (TL)  = S&P 500 endeksi (USD) * USDTRY
# Bunlar yaklasik fiyatlardir: banka alis-satis makasini, fon yonetim ucretini ve S&P 500'un
# temettulerini icermez. Gercekte bir altin hesabi / altin fonu ve bir ABD hisse fonu ile izlenir.
GOLD = "ALTIN"
US_STOCKS = "ABD"
USD_TRY = "USDTRY=X"
USD_ASSETS = {            # ad: (Yahoo sembolu, carpan)
    GOLD: ("GC=F", 1 / 31.1035),
    US_STOCKS: ("^GSPC", 1.0),
}

# Veri 2014'ten indirilir: 200 gunluk ortalama ve 12 aylik momentum icin isinma payi.
DATA_START = "2014-01-01"

# Donemler. Kurallari TASARIM doneminde dene ve ayarla; TEST donemine yalnizca
# en sonda, kurallara dokunmadan bak. Yoksa kurali gecmise uydurmus olursun.
PERIODS = {
    "tasarim": ("2015-01-01", "2022-12-31"),
    "test": ("2023-01-01", None),          # None = verinin sonuna kadar
}

INITIAL_CASH = 100_000.0    # sanal baslangic sermayesi (TL)
COMMISSION = 0.002          # her alim ve satimda islem tutarinin %0,2'si (kurumuna gore degistir)

# ---------- NAKIT GETIRISI ----------
# Bostaki nakdin bir para piyasasi fonunda durdugu varsayilir.
# CASH_FUND: fiyati TEFAS'tan indirilen fonun kodu. BGP = Ak Portfoy Ucuncu Para Piyasasi (TL) Fonu.
#            Kendi kullandigin fonun koduyla degistirebilirsin; None yaparsan yalnizca tahmini oran kullanilir.
#            TEFAS en fazla son 5 yilin verisini verir; daha eski gunler icin CASH_RATES kullanilir.
# CASH_TAX : fon getirisinden kesilen stopaj. Hisse alim-satim kazancinda stopaj yoktur (%0).
CASH_FUND = "BGP"
CASH_TAX = 0.175

# Fon verisinin olmadigi gunler icin yillik BRUT getiri tahmini, yil bazinda.
# DIKKAT: Bunlar KABA TAHMINLERDIR, resmi veri degildir.
# Faizi tamamen kapatmak icin: CASH_FUND = None ve CASH_RATES = {}
CASH_RATES = {
    2014: 0.09, 2015: 0.09, 2016: 0.09, 2017: 0.11, 2018: 0.17, 2019: 0.18, 2020: 0.10,
    2021: 0.16, 2022: 0.15, 2023: 0.22, 2024: 0.45, 2025: 0.40, 2026: 0.36, 2027: 0.30,
}

# ---------- SANAL PORTFOY ----------
# Sanal portfoyun baslangic gunu. Bu gunun kapanisinda ilk kararlar verilir,
# ilk islemler bir sonraki islem gununun acilisinda yapilir.
# Bir kez belirle ve DEGISTIRME: degistirirsen tum sanal gecmis yeniden hesaplanir.
PAPER_START = "2026-11-13"
PAPER_DIR = ROOT / "paper"
# Depoda saklanan iki kayit (her calismada yeniden indirilen veriden bagimsiz):
FUND_CACHE = PAPER_DIR / "cash_fund.csv"     # para piyasasi fonu fiyatlari; TEFAS'a ulasilamazsa bu kullanilir
DECISIONS = PAPER_DIR / "decisions.csv"      # her gun verilmis portfoy kararlari; bir kez yazilinca degismez
