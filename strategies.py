"""
2. ADIM - Stratejiler.

Her strateji ayni sozlesmeye uyar:
    girdi : close  -> gunluk kapanis fiyatlari (satir: tarih, kolon: hisse)
    cikti : weights -> her gunun KAPANISINDA verilen karar: o hisseye toplam
            sermayenin ne kadari ayrilsin (0 = tutma)

Strateji yalnizca "ne tutmak istiyorum" der. Alim-satimi backtest.py yapar
(ileride ayni kararlar sanal portfoye ya da gercek hesaba gidebilir).

Kural: t gununun karari yalnizca t gunune kadar olan veriyi kullanabilir.
"""
import numpy as np
import pandas as pd


# ---------- yardimcilar ----------

def sma(close: pd.DataFrame, n: int) -> pd.DataFrame:
    """n gunluk basit hareketli ortalama."""
    return close.rolling(n).mean()


def rsi(close: pd.DataFrame, n: int) -> pd.DataFrame:
    """RSI (Wilder yumusatmasi). 0-100 arasi; dusuk deger = sert dusus."""
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + gain / loss)


def _stateful(close: pd.DataFrame, enter: pd.DataFrame, exit_: pd.DataFrame) -> pd.DataFrame:
    """Giris ve cikis sinyallerinden 'pozisyonda miyim' (0/1) serisi uretir:
    giris sinyaliyle pozisyona girer, cikis sinyaline kadar pozisyonda kalir."""
    position = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    for col in close.columns:
        e, x = enter[col].to_numpy(), exit_[col].to_numpy()
        held, out = False, np.zeros(len(close))
        for i in range(len(close)):
            if held and x[i]:
                held = False
            elif not held and e[i]:
                held = True
            out[i] = held
        position[col] = out
    return position


def _equal_slots(position: pd.DataFrame) -> pd.DataFrame:
    """Her hisseye sermayenin 1/N'lik bir 'dilimi' ayrilir; pozisyon yoksa dilim nakitte bekler."""
    return position / position.shape[1]


# ---------- stratejiler ----------

def buy_and_hold(close: pd.DataFrame) -> pd.DataFrame:
    """KIYAS: verisi olan her hisseyi esit agirlikla al ve hic satma."""
    return _equal_slots(close.notna().astype(float))


def sma_cross(close: pd.DataFrame, fast: int = 50, slow: int = 200) -> pd.DataFrame:
    """TREND TAKIBI: hizli ortalama yavas ortalamanin ustundeyken tut."""
    return _equal_slots((sma(close, fast) > sma(close, slow)).astype(float))


def rsi2_dip(close: pd.DataFrame, level: float = 10, trend: int = 200, exit_ma: int = 5) -> pd.DataFrame:
    """DUSUSTE ALIM (Connors RSI-2): yukselis trendindeki sert dususu al,
    fiyat kisa ortalamanin ustune donunce sat."""
    enter = (close > sma(close, trend)) & (rsi(close, 2) < level)
    exit_ = close > sma(close, exit_ma)
    return _equal_slots(_stateful(close, enter, exit_))


def breakout(close: pd.DataFrame, entry: int = 20, exit_: int = 10) -> pd.DataFrame:
    """KIRILIM (Donchian): onceki 20 gunun en yuksek kapanisini gecince al,
    onceki 10 gunun en dusuk kapanisinin altina inince sat."""
    enter = close > close.shift(1).rolling(entry).max()
    leave = close < close.shift(1).rolling(exit_).min()
    return _equal_slots(_stateful(close, enter, leave))


def dip_target_stop(close: pd.DataFrame, lookback: int = 20, dip: float = 0.10,
                    take_profit: float = 0.08, stop_loss: float = 0.05) -> pd.DataFrame:
    """SENIN ORNEGIN: son 20 gunun zirvesinden %10 dusunce al;
    alis fiyatina gore %8 karda ya da %5 zararda sat."""
    peak = close.rolling(lookback).max()
    position = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    for col in close.columns:
        c, p = close[col].to_numpy(), peak[col].to_numpy()
        held, entry_price, out = False, 0.0, np.zeros(len(close))
        for i in range(len(close)):
            if np.isnan(c[i]) or np.isnan(p[i]):
                held = False
            elif held:
                change = c[i] / entry_price - 1
                if change >= take_profit or change <= -stop_loss:
                    held = False
            elif c[i] <= p[i] * (1 - dip):
                held, entry_price = True, c[i]   # alis fiyati yaklasik olarak sinyal gununun kapanisi
            out[i] = held
        position[col] = out
    return _equal_slots(position)


def momentum(close: pd.DataFrame, lookback: int = 252, skip: int = 21, top: int = 5) -> pd.DataFrame:
    """MOMENTUM: her ayin ILK islem gununun kapanisinda, son 12 ayda (en son ay haric)
    en cok yukselen 5 hisseyi sec ve esit agirlikla tut; bir sonraki aya kadar degistirme.

    Neden ay sonu degil de ayin ilk gunu: "bugun ayin son islem gunu mu" sorusu
    o gun bilinemez (ertesi gun tatil olabilir); "bugun ayin ilk islem gunu mu"
    sorusu ise her zaman bilinir. Canli calisan bir kural yalnizca bilinebilen seye dayanmali."""
    past_return = close.shift(skip) / close.shift(lookback) - 1
    month_start = close.index.to_series().groupby(close.index.to_period("M")).min()
    weights = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for day in month_start:
        ranked = past_return.loc[day].dropna().nlargest(top)
        weights.loc[day] = 0.0
        if len(ranked) == top:
            weights.loc[day, ranked.index] = 1 / top
    return weights.ffill().fillna(0.0)


# Calistirilacak stratejiler: ad -> fonksiyon. Yeni strateji yazinca buraya ekle.
STRATEGIES = {
    "al_tut": buy_and_hold,
    "ortalama_kesisimi_50_200": sma_cross,
    "rsi2_dususte_alim": rsi2_dip,
    "kirilim_20_10": breakout,
    "zirveden_dusus_kar_zarar": dip_target_stop,
    "momentum_12ay_ilk5": momentum,
}
