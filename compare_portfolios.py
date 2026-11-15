"""
Sanal portfoydeki portfoylerin GECMIS veride nasil davrandigini gosterir.

Calistir:  python compare_portfolios.py

DIKKAT: Bu tablo bir kanit degil, bir tanisma aracidir. Altin ve ABD hissesi, 2015'ten
beri TL deger kaybettigi icin TL cinsinden cok yukseldi; bu donemde onlari iceren her
portfoy parlak gorunur. Gelecekte de boyle olacagini gostermez. Asil test, sanal
portfoyun bugunden itibaren gercek zamanli sonucudur.
"""
import sys

import pandas as pd

import backtest
import cash
import config
from portfolios import PORTFOLIOS
from run_backtest import load_prices

PERIODS = {"2015-2022": ("2015-01-01", "2022-12-31"), "2023-bugun": ("2023-01-01", None)}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    pd.set_option("display.width", 200)
    open_, close = load_prices(stocks_only=False)

    computed, skipped = {}, []
    for name, (_, fn) in PORTFOLIOS.items():
        try:
            computed[name] = fn(close)
        except Exception as e:
            skipped.append(f"{name} ({e})")

    for label, (start, end) in PERIODS.items():
        window = slice(start, end)
        factors = cash.daily_factors(close.loc[window].index)
        rows = []
        for name, (weights, rebalance) in computed.items():
            result = backtest.run(open_.loc[window], close.loc[window], weights.loc[window],
                                  config.INITIAL_CASH, config.COMMISSION, cash_factors=factors,
                                  rebalance=None if rebalance is None else rebalance.loc[window])
            m = backtest.metrics(result)
            worst_year = result.equity.resample("YE").last().pct_change().min()
            rows.append({"portfoy": name, "yillik_getiri_%": m["yillik_getiri_%"],
                         "en_buyuk_dusus_%": m["en_buyuk_dusus_%"], "yillik_oynaklik_%": m["yillik_oynaklik_%"],
                         "en_kotu_yil_%": round(100 * worst_year, 1) if pd.notna(worst_year) else float("nan"),
                         "islem_sayisi": m["islem_sayisi"], "piyasada_kalma_%": m["piyasada_kalma_%"]})
        cash_only = 100 * (factors.prod() ** (365.25 / (factors.index[-1] - factors.index[0]).days) - 1)
        print(f"\n=== {label} ===   (yalnizca nakit: yillik %{cash_only:.1f})")
        print(pd.DataFrame(rows).set_index("portfoy").to_string())

    if skipped:
        print("\nHesaplanamayan portfoyler: " + "; ".join(skipped))
    print("\nGetiriler TL bazinda ve enflasyondan arindirilmamistir. Bu tablo gecmise bakar; kanit degildir.")


if __name__ == "__main__":
    main()
