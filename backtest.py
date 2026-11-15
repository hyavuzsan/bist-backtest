"""
3. ADIM - Backtest motoru.

Stratejinin gunluk kararlarini gecmis fiyatlarla, gercekci kurallarla uygular:

  * Karar t gununun KAPANISINDA verilir, islem t+1 gununun ACILISINDA yapilir.
    (Kapanis fiyatini gorup ayni fiyattan almak mumkun degildir; boyle yapan
    backtestler oldugundan iyi sonuc verir.)
  * Her alim ve satimda komisyon odenir.
  * Yalnizca karar degistiginde islem yapilir. Istenirse belirli gunlerde tum
    portfoy hedef agirliklara geri cekilir (rebalance).
  * Bostaki nakit, verilen yillik orana gore gunluk faiz kazanir (cash_rates).
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Result:
    equity: pd.Series      # gun sonu toplam portfoy degeri
    trades: int            # toplam islem (alim + satim) sayisi
    commission: float      # odenen toplam komisyon
    invested: pd.Series    # gun sonu: sermayenin hissede duran orani
    shares: pd.Series      # son gun: eldeki adetler
    cash: float            # son gun: nakit
    applied: pd.Series     # son gun: uygulanmis hedef agirliklar


def run(open_: pd.DataFrame, close: pd.DataFrame, weights: pd.DataFrame,
        cash: float, commission: float, cash_rates: dict | None = None,
        rebalance: pd.Series | None = None, cash_factors: pd.Series | None = None) -> Result:
    """cash_factors: her gun icin nakdin buyume carpani (bkz. cash.py). Verilirse bu kullanilir.
    cash_rates: {yil: yillik oran}; cash_factors yoksa kullanilan basit yontem. Ikisi de yoksa nakit faiz kazanmaz.
    rebalance: True olan gunlerin kapanisinda 'tum portfoyu hedefe geri cek' karari verilir."""
    tickers = list(close.columns)
    dates, cash_rates = close.index, cash_rates or {}
    reb = np.zeros(len(close), dtype=bool) if rebalance is None else rebalance.to_numpy(dtype=bool)
    factors = None if cash_factors is None else cash_factors.reindex(dates).to_numpy()
    o, c, w = open_.to_numpy(), close.to_numpy(), weights.to_numpy()
    shares = np.zeros(len(tickers))
    last_price = np.full(len(tickers), np.nan)   # degerleme icin bilinen son fiyat
    current = np.zeros(len(tickers))             # su an uygulanmis hedef agirliklar
    equity, invested = [], []
    trades, paid = 0, 0.0

    for t in range(len(close)):
        # --- acilis: dunku kapanista verilen karari uygula ---
        if t > 0:
            # onceki gunden bugune gecen takvim gunu kadar nakde faiz islet
            if factors is not None:
                cash *= factors[t]
            else:
                rate = cash_rates.get(dates[t].year, 0.0)
                cash *= (1 + rate) ** ((dates[t] - dates[t - 1]).days / 365)
            target = w[t - 1]
            tradable = ~np.isnan(o[t])
            last_price = np.where(tradable, o[t], last_price)
            total = cash + np.nansum(shares * last_price)
            changed = tradable & (~np.isclose(target, current) | reb[t - 1])
            # her varlik icin: olmasi gereken tutar - su anki tutar
            gap = np.where(changed, target * total - shares * np.nan_to_num(o[t]), 0.0)

            # once satislar (nakit acilsin), sonra alimlar
            for i in np.where(changed & (gap < 0))[0]:
                sell = shares[i] if target[i] == 0 else -gap[i] / o[t, i]
                value = sell * o[t, i]
                cash += value * (1 - commission)
                paid += value * commission
                shares[i] -= sell
                current[i] = target[i]
                trades += 1
            for i in np.where(changed & (gap > 0))[0]:
                budget = min(gap[i], cash)                 # eldeki nakitten fazlasi alinamaz
                if budget <= 1e-9:
                    continue
                value = budget / (1 + commission)          # komisyon butceden duser
                shares[i] += value / o[t, i]
                cash -= budget
                paid += budget - value
                current[i] = target[i]
                trades += 1

        # --- kapanis: portfoyu degerle ---
        last_price = np.where(np.isnan(c[t]), last_price, c[t])
        stock_value = np.nansum(shares * last_price)
        equity.append(cash + stock_value)
        invested.append(stock_value / (cash + stock_value))

    return Result(pd.Series(equity, index=close.index), trades, paid, pd.Series(invested, index=close.index),
                  pd.Series(shares, index=tickers), cash, pd.Series(current, index=tickers))


def metrics(result: Result) -> dict:
    eq = result.equity
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    total = eq.iloc[-1] / eq.iloc[0] - 1
    drawdown = eq / eq.cummax() - 1          # zirveden dusus
    daily = eq.pct_change().dropna()
    return {
        "toplam_getiri_%": round(100 * total, 1),
        "yillik_getiri_%": round(100 * ((1 + total) ** (1 / years) - 1), 1) if years > 0 else np.nan,
        "en_buyuk_dusus_%": round(100 * drawdown.min(), 1),
        "yillik_oynaklik_%": round(100 * daily.std() * np.sqrt(252), 1),
        "islem_sayisi": result.trades,
        "komisyon_TL": round(result.commission),
        "piyasada_kalma_%": round(100 * result.invested.mean(), 1),
    }
