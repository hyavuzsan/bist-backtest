"""
Sanal portfoyde yan yana izlenen portfoyler.

Her portfoy fonksiyonu tum varliklarin kapanis fiyatlarini alir ve
(agirliklar, yeniden_dengeleme_gunleri) dondurur.

Uc varlik sinifi kullanilir (hepsi TL cinsinden):
  hisse sepeti : config.TICKERS'taki 30 BIST hissesi, esit agirlik
  ALTIN        : gram altin
  ABD          : ABD hisse sepeti (S&P 500)
Portfoyde bu ucune ayrilmayan pay nakitte (para piyasasi fonunda) bekler.

Portfoyler iki gruptur:
  SABIT DAGILIM   : oranlar hic degismez; yalnizca yilda bir yeniden dengelenir.
  KURALLI DAGILIM : oranlar ayda bir, onceden belirlenmis bir kurala gore degisir.
Kurallarin parametreleri (10 ay, 12 ay) yayinlandiklari kaynaklardaki degerlerdir;
bu veriye gore ayarlanmamistir.

Sanal portfoy basladiktan sonra bu dosyadaki kurallari DEGISTIRME. Yeni bir fikir
icin mevcut portfoyu degistirmek yerine yeni bir portfoy ekle.
(Bu liste 15 Kasim 2026'da, ilk islem gununden once son halini aldi.)
"""
import numpy as np
import pandas as pd

import cash
import config
import strategies

TREND_DAYS = 210    # 10 ay (ayda ~21 islem gunu)
YEAR_DAYS = 252     # 12 ay


# ---------- yardimcilar ----------

def _stocks(close: pd.DataFrame) -> pd.DataFrame:
    """Hisse evreni: yalnizca config.TICKERS (altin, ABD ve takip listesi hisseleri haric)."""
    return close[[t for t in config.TICKERS if t in close.columns]]


def _all_assets(weights: pd.DataFrame, close: pd.DataFrame) -> pd.DataFrame:
    """Hisse agirliklarini tum varlik kolonlarina genisletir (digerleri = 0)."""
    return weights.reindex(columns=close.columns, fill_value=0.0)


def _require(close: pd.DataFrame, *assets: str) -> None:
    missing = [a for a in assets if a not in close.columns]
    if missing:
        raise ValueError(f"{', '.join(missing)} verisi yok")


def _first_days(index: pd.DatetimeIndex, freq: str) -> pd.Series:
    """Her ayin ("M") ya da yilin ("Y") ilk islem gununde True. Bir gunun 'ilk gun' oldugu
    o gun bilinebilir; 'son gun' oldugu bilinemez. Bu yuzden kararlar donem basinda verilir."""
    first = index.to_series().groupby(index.to_period(freq)).min()
    flags = pd.Series(index.isin(first), index=index)
    flags.iloc[0] = False        # verinin ilk gunu donem basi sayilmasin
    return flags


def _classes(close: pd.DataFrame) -> pd.DataFrame:
    """Uc varlik sinifinin fiyat serisi. Hisse sepeti icin esit agirlikli bir endeks hesaplanir."""
    basket = (1 + _stocks(close).pct_change(fill_method=None).mean(axis=1).fillna(0)).cumprod()
    return pd.DataFrame({"hisse": basket, config.GOLD: close[config.GOLD], config.US_STOCKS: close[config.US_STOCKS]})


def _from_class_shares(shares: pd.DataFrame, close: pd.DataFrame) -> pd.DataFrame:
    """Varlik sinifi paylarini (hisse / ALTIN / ABD) tek tek varlik agirliklarina cevirir.
    Hisse payi 30 hisseye esit bolunur."""
    stocks = _stocks(close)
    available = stocks.notna().astype(float)
    weights = _all_assets(available.div(stocks.shape[1]).mul(shares["hisse"], axis=0), close)
    weights[config.GOLD] = shares[config.GOLD]
    weights[config.US_STOCKS] = shares[config.US_STOCKS]
    return weights


def _monthly(decisions: pd.DataFrame, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Karar yalnizca ayin ilk islem gununde verilir, ay boyunca sabit kalir."""
    month_start = _first_days(index, "M")
    return decisions.where(month_start, axis=0).ffill().fillna(0.0)


# ---------- SABIT DAGILIM ----------

def al_tut(close):
    """Tamami hissede. Diger her seyin kiyaslandigi temel."""
    return _all_assets(strategies.buy_and_hold(_stocks(close)), close), None


def karma(close):
    """1/3 hisse, 1/3 altin, 1/3 nakit."""
    _require(close, config.GOLD)
    stocks = _stocks(close)
    weights = _all_assets(stocks.notna().astype(float) / stocks.shape[1] / 3, close)
    weights[config.GOLD] = close[config.GOLD].notna().astype(float) / 3
    return weights, _first_days(close.index, "Y")


def dengeli(close):
    """Dort esit parca: hisse, altin, ABD hissesi, nakit. Amac hicbir tek varliga
    ya da tek ulkeye bagli kalmamak (cesitlendirme)."""
    _require(close, config.GOLD, config.US_STOCKS)
    shares = pd.DataFrame(0.25, index=close.index, columns=["hisse", config.GOLD, config.US_STOCKS])
    return _from_class_shares(shares, close), _first_days(close.index, "Y")


# ---------- KURALLI DAGILIM ----------

def momentum(close):
    """Hisse ici momentum: son 12 ayin en iyi 5 hissesi, aylik yenileme."""
    return _all_assets(strategies.momentum(_stocks(close)), close), None


def trend(close):
    """TREND TAKIBI (Faber, 2007): uc varlik sinifinin her birine 1/3 pay ayrilir.
    Her ay basinda bakilir: sinifin fiyati kendi 10 aylik ortalamasinin ustundeyse
    payi o varlikta durur, altindaysa nakde gecer. Amac getiriyi artirmak degil,
    buyuk dususlerin bir kismindan kacinmak."""
    _require(close, config.GOLD, config.US_STOCKS)
    prices = _classes(close)
    above = (prices > prices.rolling(TREND_DAYS).mean()).astype(float)
    shares = _monthly(above / 3, close.index)
    return _from_class_shares(shares, close), _first_days(close.index, "Y")


def cift_momentum(close):
    """CIFT MOMENTUM (Antonacci, 2014): her ay basinda uc varlik sinifindan son 12 ayda
    en cok kazandirani secer (goreli momentum). O da nakitten az kazandirdiysa tamamen
    nakde gecer (mutlak momentum). Her an tek bir yerde durur: ya bir varlik sinifi ya nakit."""
    _require(close, config.GOLD, config.US_STOCKS)
    prices = _classes(close)
    past = prices / prices.shift(YEAR_DAYS) - 1
    cash_growth = np.log(cash.daily_factors(close.index)).rolling(YEAR_DAYS).sum()
    cash_return = np.exp(cash_growth) - 1
    ready = past.notna().all(axis=1)                       # uc sinifin da 12 aylik gecmisi olmali
    best = past.fillna(-np.inf).idxmax(axis=1)
    beats_cash = past.max(axis=1) > cash_return
    picks = pd.DataFrame({c: ((best == c) & beats_cash & ready).astype(float) for c in prices.columns})
    return _from_class_shares(_monthly(picks, close.index), close), None


# ad -> (aciklama, fonksiyon)
PORTFOLIOS = {
    "al_tut": ("30 hisse, esit agirlik, hic satma", al_tut),
    "karma": ("Sabit: 1/3 hisse, 1/3 altin, 1/3 nakit", karma),
    "dengeli": ("Sabit: 1/4 hisse, 1/4 altin, 1/4 ABD hissesi, 1/4 nakit", dengeli),
    "momentum": ("Kuralli: son 12 ayin en iyi 5 hissesi", momentum),
    "trend": ("Kuralli: hisse/altin/ABD, 10 aylik ortalamasinin ustundeyse tut, degilse nakit", trend),
    "cift_momentum": ("Kuralli: son 12 ayin en iyi varlik sinifi; nakdi gecemiyorsa nakit", cift_momentum),
}
