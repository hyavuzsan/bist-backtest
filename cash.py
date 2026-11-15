"""
Bostaki nakdin getirisi.

Oncelik sirasi:
  1) Gercek para piyasasi fonu (config.CASH_FUND) fiyat verisi varsa o kullanilir.
  2) Fon verisinin olmadigi gunlerde config.CASH_RATES'teki yillik tahmini oran kullanilir.
Her iki durumda da getiriden stopaj (config.CASH_TAX) dusulur.
"""
import duckdb
import pandas as pd

import config


def fund_prices() -> pd.Series:
    """Veritabanindaki para piyasasi fonu fiyatlari (yoksa bos seri)."""
    if not config.DB_PATH.exists():
        return pd.Series(dtype=float)
    con = duckdb.connect(str(config.DB_PATH), read_only=True)
    try:
        exists = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'cash_fund'").fetchone()[0]
        if not exists:
            return pd.Series(dtype=float)
        df = con.execute("SELECT date, price FROM cash_fund ORDER BY date").df()
    finally:
        con.close()
    return pd.Series(df["price"].to_numpy(), index=pd.to_datetime(df["date"]))


def daily_factors(dates: pd.DatetimeIndex, prices: pd.Series | None = None) -> pd.Series:
    """Her islem gunu icin nakdin (stopaj sonrasi) buyume carpani: bir onceki islem gununden bugune."""
    prices = fund_prices() if prices is None else prices
    gap_days = pd.Series(dates, index=dates).diff().dt.days.fillna(0)
    rates = pd.Series([config.CASH_RATES.get(d.year, 0.0) for d in dates], index=dates)
    gross = (1 + rates) ** (gap_days / 365)                     # yedek: yillik tahmini oran

    if not prices.empty:
        # Fon fiyatini islem takvimine oturt; ilk fiyattan onceki ve son fiyattan sonraki gunler bos kalir
        union = prices.index.union(dates)
        aligned = prices.reindex(union).ffill().reindex(dates)
        aligned[dates > prices.index[-1]] = float("nan")        # bayat fiyati ileri tasima
        fund = aligned / aligned.shift(1)
        gross = fund.where(fund.notna(), gross)

    net = 1 + (gross - 1) * (1 - config.CASH_TAX)
    net.iloc[0] = 1.0
    return net


def recent_yield(dates: pd.DatetimeIndex) -> tuple[bool, float]:
    """(fon verisi guncel mi, son bir ayin yilliklandirilmis net getirisi %)."""
    prices = fund_prices()
    factors = daily_factors(dates, prices)
    covered = not prices.empty and prices.index[-1] >= dates[-1] - pd.Timedelta(days=7)
    recent = factors.iloc[-21:]
    span = max((recent.index[-1] - recent.index[0]).days, 1)
    yearly = 100 * (recent.iloc[1:].prod() ** (365 / span) - 1) if len(recent) > 1 else float("nan")
    return covered, yearly


def describe(dates: pd.DatetimeIndex) -> str:
    """Raporda gosterilecek tek satirlik aciklama."""
    covered, yearly = recent_yield(dates)
    source = f"{config.CASH_FUND} fonu (TEFAS)" if covered else "tahmini oran (config.CASH_RATES)"
    return f"Nakit getirisi: {source}; son bir ayda yillik net yaklasik %{yearly:.1f} (stopaj %{100 * config.CASH_TAX:g} dusulmus)"
