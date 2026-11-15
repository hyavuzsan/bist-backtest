"""
Momentum kurali saglam mi, yoksa tek bir ayarda mi calisiyor?

Farkli gecmis uzunluklari ve hisse sayilariyla TASARIM doneminde dener.
Kural gercekten bir sey yakaliyorsa, komsu ayarlarda da benzer sonuc vermelidir.
Yalnizca tek bir hucrede iyi gorunuyorsa buyuk olasilikla tesaduftur.

Calistir:  python explore_momentum.py
           python explore_momentum.py --exclude SASA
"""
import argparse

import pandas as pd

import backtest
import cash
import config
from run_backtest import load_prices
from strategies import buy_and_hold, momentum

LOOKBACKS = {"3 ay": 63, "6 ay": 126, "9 ay": 189, "12 ay": 252}
TOPS = [3, 5, 10]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exclude", nargs="*", default=[], metavar="HISSE")
    args = parser.parse_args()
    open_, close = load_prices(args.exclude)
    window = slice(*config.PERIODS["tasarim"])

    def evaluate(weights: pd.DataFrame) -> dict:
        result = backtest.run(open_.loc[window], close.loc[window], weights.loc[window],
                              config.INITIAL_CASH, config.COMMISSION,
                              cash_factors=cash.daily_factors(close.loc[window].index))
        return backtest.metrics(result)

    base = evaluate(buy_and_hold(close))
    print(f"TASARIM donemi, {close.shape[1]} hisse. Al-tut: yillik %{base['yillik_getiri_%']}, "
          f"en buyuk dusus %{base['en_buyuk_dusus_%']}\n")

    diff = pd.DataFrame(index=LOOKBACKS, columns=[f"ilk {n}" for n in TOPS], dtype=float)
    drawdown = diff.copy()
    for label, days in LOOKBACKS.items():
        for n in TOPS:
            m = evaluate(momentum(close, lookback=days, top=n))
            diff.loc[label, f"ilk {n}"] = round(m["yillik_getiri_%"] - base["yillik_getiri_%"], 1)
            drawdown.loc[label, f"ilk {n}"] = m["en_buyuk_dusus_%"]

    print("Al-tut'a gore yillik getiri farki (yuzde puan):")
    print(diff.to_string())
    print("\nEn buyuk dusus (%):")
    print(drawdown.to_string())


if __name__ == "__main__":
    main()
