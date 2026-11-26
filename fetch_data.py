"""
1. ADIM - Fiyat verisini indir ve DuckDB'ye yukle.

Kaynak: Yahoo Finance (yfinance). Fiyatlar bolunme ve temettuye gore
duzeltilmistir (auto_adjust). Ucretsiz bir kaynak oldugu icin hatasiz
degildir; asagidaki kalite raporuna mutlaka bak.

Calistir:  python fetch_data.py
Sonuc:     data/market.duckdb  (tablo: prices)
"""
import time

import duckdb
import pandas as pd
import yfinance as yf

import config
from alerts import extra_tickers


def history(symbol: str, tries: int = 3) -> pd.DataFrame:
    """Yahoo'dan bir sembolun gecmisini indirir; gecici hatalarda birkac kez dener."""
    for attempt in range(tries):
        try:
            raw = yf.Ticker(symbol).history(start=config.DATA_START, auto_adjust=True)
            if not raw.empty:
                return raw
        except Exception:
            pass
        time.sleep(3 * (attempt + 1))
    return pd.DataFrame()


def download(ticker: str) -> pd.DataFrame:
    """Tek hissenin gunluk verisini indirir. BIST hisseleri Yahoo'da '.IS' ile biter."""
    raw = history(f"{ticker}.IS")
    if raw.empty:
        return raw
    df = raw.reset_index()[["Date", "Open", "High", "Low", "Close", "Volume"]]
    df.columns = ["date", "open", "high", "low", "close", "volume"]
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    df.insert(0, "ticker", ticker)
    return df.dropna(subset=["open", "close"])


def closes(symbol: str) -> pd.Series:
    """Bir Yahoo sembolunun gunluk kapanis serisi (bos donebilir)."""
    raw = history(symbol)
    if raw.empty:
        return pd.Series(dtype=float)
    s = raw["Close"].copy()
    s.index = pd.to_datetime(s.index).tz_localize(None).normalize()
    return s[~s.index.duplicated(keep="last")]


def usd_asset_in_try(name: str, usd_price: pd.Series, usdtry: pd.Series, factor: float) -> pd.DataFrame:
    """Dolar fiyatli bir varligi TL'ye cevirir: fiyat_USD * USDTRY * carpan.
    Acilis fiyati olarak bir onceki gunun kapanisi kullanilir (yaklasik)."""
    if usd_price.empty or usdtry.empty:
        return pd.DataFrame()
    both = pd.concat({"usd": usd_price, "usdtry": usdtry}, axis=1).sort_index().ffill().dropna()
    price = both["usd"] * both["usdtry"] * factor
    df = pd.DataFrame({"ticker": name, "date": price.index, "open": price.shift(1).to_numpy(),
                       "high": price.to_numpy(), "low": price.to_numpy(), "close": price.to_numpy(), "volume": 0.0})
    return df.dropna(subset=["open", "close"])


def download_cash_fund() -> pd.DataFrame:
    """Para piyasasi fonunun gunluk fiyatlarini TEFAS'tan indirir (en fazla son 5 yil).
    Basarisiz olursa bos doner; o durumda nakit getirisi icin tahmini oran kullanilir."""
    if not config.CASH_FUND:
        return pd.DataFrame()
    from tefas import Crawler
    start = (pd.Timestamp.today() - pd.DateOffset(years=5) + pd.Timedelta(days=5)).strftime("%Y-%m-%d")
    end = pd.Timestamp.today().strftime("%Y-%m-%d")
    raw = None
    for attempt in range(3):                       # TEFAS baglantiyi zaman zaman kesiyor: birkac kez dene
        try:
            raw = Crawler().fetch(start=start, end=end, name=config.CASH_FUND, columns=["date", "price"])
            if raw is not None and not raw.empty:
                break
        except Exception as e:
            print(f"  [deneme {attempt + 1}: {type(e).__name__}]", end="", flush=True)
        time.sleep(5 * (attempt + 1))
    if raw is None or raw.empty:
        return pd.DataFrame()
    df = raw.dropna(subset=["date", "price"]).copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df[df["price"] > 0].drop_duplicates("date").sort_values("date")
    return df[["date", "price"]].reset_index(drop=True)


def merge_with_cache(fund: pd.DataFrame) -> pd.DataFrame:
    """Fon fiyatlarini depodaki onbellekle (paper/cash_fund.csv) birlestirir.
    Indirme basariliysa onbellek guncellenir; basarisizsa onbellekteki fiyatlar kullanilir."""
    cache = pd.DataFrame(columns=["date", "price"])
    if config.FUND_CACHE.exists():
        cache = pd.read_csv(config.FUND_CACHE, parse_dates=["date"])
    if fund.empty:
        return cache
    merged = (pd.concat([cache, fund], ignore_index=True)
              .drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True))
    config.FUND_CACHE.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(config.FUND_CACHE, index=False, date_format="%Y-%m-%d")
    return merged


def save_cash_fund(con: duckdb.DuckDBPyConnection, fund: pd.DataFrame) -> None:
    """Fon fiyatlarini cash_fund tablosuna yazar. Indirme basarisizsa eski tabloya dokunmaz."""
    if fund.empty:
        return
    con.register("downloaded_fund", fund)
    con.execute("CREATE OR REPLACE TABLE cash_fund AS SELECT * FROM downloaded_fund ORDER BY date")
    con.unregister("downloaded_fund")


def quality_report(con: duckdb.DuckDBPyConnection) -> None:
    """Basit veri kalite kontrolleri. BIST'te gunluk fiyat limiti genelde %10'dur;
    %20'yi asan gunluk degisim cogu zaman duzeltilmemis bir bolunmeye isaret eder."""
    rows = con.execute("""
        WITH r AS (
            SELECT ticker, date, close / LAG(close) OVER (PARTITION BY ticker ORDER BY date) - 1 AS ret
            FROM prices
        )
        SELECT p.ticker, MIN(p.date)::DATE, MAX(p.date)::DATE, COUNT(*),
               (SELECT COUNT(*) FROM r WHERE r.ticker = p.ticker AND ABS(r.ret) > 0.20)
        FROM prices p GROUP BY p.ticker ORDER BY p.ticker
    """).fetchall()
    print(f"\n  {'hisse':<7} {'ilk gun':<11} {'son gun':<11} {'gun':>5}  {'>%20 hareket':>12}")
    for ticker, first, last, n, jumps in rows:
        flag = "  <-- kontrol et" if jumps > 3 else ""
        print(f"  {ticker:<7} {first!s:<11} {last!s:<11} {n:>5}  {jumps:>12}{flag}")


def save(con: duckdb.DuckDBPyConnection, downloaded: pd.DataFrame) -> None:
    """Indirilen veriyi prices tablosuna yazar (tabloyu bastan olusturur).
    DataFrame acikca 'downloaded' adiyla kaydedilir: adi 'prices' olsaydi DuckDB
    onu degil veritabanindaki ESKI prices tablosunu okur, yeni veri hic yazilmazdi."""
    con.register("downloaded", downloaded)
    con.execute("CREATE OR REPLACE TABLE prices AS SELECT * FROM downloaded ORDER BY ticker, date")
    con.unregister("downloaded")


def main() -> None:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    frames, failed = [], []
    tickers = config.TICKERS + extra_tickers()     # ana liste + takip listesindeki ek hisseler
    for i, ticker in enumerate(tickers, 1):
        print(f"  {i:>2}/{len(tickers)} {ticker}", end="", flush=True)
        try:
            df = download(ticker)
        except Exception as e:
            df = pd.DataFrame()
            print(f"  HATA: {str(e)[:80]}", end="")
        if df.empty:
            failed.append(ticker)
            print("  veri yok")
        else:
            frames.append(df)
            print(f"  {len(df)} gun")

    usdtry = closes(config.USD_TRY)                 # dolar kuru bir kez indirilir
    for name, (symbol, factor) in config.USD_ASSETS.items():
        print(f"  {name} ({symbol})", end="", flush=True)
        asset = usd_asset_in_try(name, closes(symbol), usdtry, factor)
        if asset.empty:
            failed.append(name)
            print("  veri yok")
        else:
            frames.append(asset)
            print(f"  {len(asset)} gun")

    if not frames:
        raise SystemExit("\nHic veri indirilemedi. Internet baglantisi ya da sirket agi Yahoo'yu engelliyor olabilir.")

    fund = pd.DataFrame()
    if config.CASH_FUND:
        print(f"  para piyasasi fonu ({config.CASH_FUND})", end="", flush=True)
        downloaded = download_cash_fund()
        fund = merge_with_cache(downloaded)
        if not downloaded.empty:
            print(f"  {len(downloaded)} gun")
        elif not fund.empty:
            print(f"  indirilemedi; depodaki kayit kullanildi ({len(fund)} gun, son: {fund['date'].max().date()})")
        else:
            print("  veri yok (tahmini oran kullanilacak)")

    con = duckdb.connect(str(config.DB_PATH))
    save(con, pd.concat(frames, ignore_index=True))
    save_cash_fund(con, fund)
    quality_report(con)
    con.close()

    if failed:
        print(f"\nIndirilemeyen hisseler: {', '.join(failed)} (config.py'daki listeden cikarabilirsin)")
    print(f"\nTamam -> {config.DB_PATH}")


if __name__ == "__main__":
    main()
