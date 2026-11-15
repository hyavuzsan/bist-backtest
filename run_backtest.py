"""
4. ADIM - Tum stratejileri calistir ve al-tut ile karsilastir.

Calistir:
  python run_backtest.py                 (yalnizca TASARIM donemi)
  python run_backtest.py --test          (TEST donemini de goster; kurallari
                                          ayarlamayi bitirdikten SONRA bak)
  python run_backtest.py --exclude SASA  (bazi hisseleri disarida birak)
Sonuc: ekranda tablo + results/ klasorunde CSV
"""
import argparse
import sys

import duckdb
import pandas as pd

import backtest
import cash
import config
from strategies import STRATEGIES


def load_prices(exclude: list[str] | None = None, stocks_only: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """stocks_only=True: yalnizca config.TICKERS'taki hisseler. Hisse stratejileri bunu kullanir.
    stocks_only=False: altin ve takip listesindeki ek hisseler dahil tum varliklar."""
    if not config.DB_PATH.exists():
        raise SystemExit("Veri bulunamadi. Once 'python fetch_data.py' calistir.")
    con = duckdb.connect(str(config.DB_PATH), read_only=True)
    df = con.execute("SELECT ticker, date, open, close FROM prices ORDER BY date").df()
    con.close()
    open_ = df.pivot(index="date", columns="ticker", values="open")
    close = df.pivot(index="date", columns="ticker", values="close")
    # Bir hissenin tek tuk eksik gunlerinde son bilinen kapanis kullanilir; yoksa stratejiler
    # o gunu "veri yok" sanip pozisyonu kapatir. Acilis bos kalir: o gun o hissede islem yapilmaz.
    # Takvim hisselere gore belirlenir: altinin islem gordugu ama borsanin kapali oldugu gunler atilir.
    universe = [t for t in config.TICKERS if t in close.columns and t not in (exclude or [])]
    stock_days = close[universe].dropna(how="all").index
    open_, close = open_.loc[stock_days], close.ffill().loc[stock_days]
    keep = universe if stocks_only else [t for t in close.columns if t not in (exclude or [])]
    return open_[keep], close[keep]


def run_period(name: str, open_: pd.DataFrame, close: pd.DataFrame, all_weights: dict) -> pd.DataFrame:
    start, end = config.PERIODS[name]
    window = slice(start, end)
    rows = []
    for strategy, weights in all_weights.items():
        result = backtest.run(open_.loc[window], close.loc[window], weights.loc[window],
                              config.INITIAL_CASH, config.COMMISSION,
                              cash_factors=cash.daily_factors(close.loc[window].index))
        rows.append({"strateji": strategy, **backtest.metrics(result)})
    table = pd.DataFrame(rows).set_index("strateji")
    # Asil soru: al-tut'tan iyi mi?
    table.insert(2, "al_tut_farki_%", (table["yillik_getiri_%"] - table.loc["al_tut", "yillik_getiri_%"]).round(1))
    first, last = close.loc[window].index[[0, -1]]
    print(f"\n=== {name.upper()} donemi: {first.date()} - {last.date()} ===")
    print(table.to_string())
    return table


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="test donemini de goster")
    parser.add_argument("--exclude", nargs="*", default=[], metavar="HISSE", help="disarida birakilacak hisseler")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pd.set_option("display.width", 200)

    open_, close = load_prices(args.exclude)
    # Gostergeler TUM gecmis uzerinde hesaplanir (isinma payi icin), sonra donem kesilir.
    all_weights = {name: fn(close) for name, fn in STRATEGIES.items()}

    config.RESULTS_DIR.mkdir(exist_ok=True)
    for period in ["tasarim"] + (["test"] if args.test else []):
        run_period(period, open_, close, all_weights).to_csv(config.RESULTS_DIR / f"{period}.csv", encoding="utf-8")

    print(f"\nSermaye {config.INITIAL_CASH:,.0f} TL, komisyon %{100 * config.COMMISSION:.2f}, {close.shape[1]} hisse.")
    print(cash.describe(close.index))
    print("Getiriler TL bazinda ve enflasyondan arindirilmamistir; stratejileri al-tut satiriyla karsilastir.")
    if not args.test:
        print("Test donemi gizli. Kurallari ayarlamayi bitirince: python run_backtest.py --test")


if __name__ == "__main__":
    main()
