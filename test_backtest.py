"""
Motorun ve stratejilerin dogrulugunu sinayan testler. Internet ya da veri gerekmez.

Calistir:  python test_backtest.py
Motoru ya da bir stratejiyi degistirdikten sonra mutlaka calistir.
"""
import numpy as np
import pandas as pd

import backtest
from strategies import STRATEGIES


def frame(values: list[float]) -> pd.DataFrame:
    return pd.DataFrame({"X": values}, index=pd.bdate_range("2020-01-01", periods=len(values)))


def test_buy_next_open_with_commission():
    """Karar 0. gun kapanisinda; alim 1. gun acilisinda, komisyon dusulerek yapilir."""
    open_, close = frame([10, 10, 20, 20]), frame([10, 12, 20, 20])
    weights = frame([1, 1, 1, 1])
    r = backtest.run(open_, close, weights, cash=1000, commission=0.01)
    shares = (1000 / 1.01) / 10
    assert np.isclose(r.equity.iloc[0], 1000)             # 0. gun: henuz islem yok
    assert np.isclose(r.equity.iloc[1], shares * 12)      # 1. gun: acilistan (10) alindi, kapanis 12
    assert np.isclose(r.equity.iloc[3], shares * 20)
    assert r.trades == 1 and np.isclose(r.commission, 1000 - 1000 / 1.01)


def test_sell_next_open():
    """1. gun kapanisinda 'sat' karari; satis 2. gun acilisindan (20) yapilir."""
    open_, close = frame([10, 10, 20, 30]), frame([10, 10, 25, 30])
    weights = frame([1, 0, 0, 0])
    r = backtest.run(open_, close, weights, cash=1000, commission=0.01)
    shares = (1000 / 1.01) / 10
    assert np.isclose(r.equity.iloc[2], shares * 20 * 0.99)   # 25'ten degil 20'den satildi
    assert np.isclose(r.equity.iloc[3], shares * 20 * 0.99)   # sonra nakitte: 30'a cikis etkilemez
    assert r.trades == 2


def test_no_trade_without_change():
    """Karar degismedikce islem yapilmaz (al-tut tek alimla kalir)."""
    n = 50
    open_ = close = frame(list(np.linspace(10, 30, n)))
    r = backtest.run(open_, close, frame([1] * n), cash=1000, commission=0.002)
    assert r.trades == 1


def test_missing_data_waits():
    """Fiyati olmayan (henuz halka arz olmamis) hisse, veri gelene kadar alinmaz."""
    open_, close = frame([np.nan, np.nan, 10, 10, 20]), frame([np.nan, np.nan, 10, 10, 20])
    r = backtest.run(open_, close, frame([1, 1, 1, 1, 1]), cash=1000, commission=0)
    assert np.isclose(r.equity.iloc[1], 1000) and np.isclose(r.equity.iloc[4], 2000)


def test_cash_earns_interest():
    """Hic hisse tutulmuyorsa portfoy yalnizca nakit faizi kadar buyur."""
    days = pd.bdate_range("2021-01-01", "2021-12-31")
    prices = pd.DataFrame({"X": 10.0}, index=days)
    r = backtest.run(prices, prices, prices * 0, cash=1000, commission=0, cash_rates={2021: 0.20})
    expected = 1000 * 1.20 ** ((days[-1] - days[0]).days / 365)
    assert np.isclose(r.equity.iloc[-1], expected)
    assert np.isclose(backtest.run(prices, prices, prices * 0, 1000, 0).equity.iloc[-1], 1000)


def test_rebalance_restores_target_weights():
    """Yeniden dengeleme gunu, kaymis agirliklar hedefe geri cekilir."""
    days = pd.bdate_range("2020-01-01", periods=5)
    prices = pd.DataFrame({"A": [10, 10, 20, 20, 20], "B": [10.0] * 5}, index=days)
    weights = pd.DataFrame({"A": 0.5, "B": 0.5}, index=days)
    flag = pd.Series([False, False, True, False, False], index=days)   # 2. gun kapanisinda karar
    r = backtest.run(prices, prices, weights, cash=1000, commission=0, rebalance=flag)
    # 1. gun: 50 A + 50 B. A ikiye katlaninca 1000 A + 500 B = 1500. Dengeleme: 750 / 750.
    assert np.isclose(r.shares["A"], 37.5) and np.isclose(r.shares["B"], 75) and r.trades == 4
    no_reb = backtest.run(prices, prices, weights, cash=1000, commission=0)
    assert np.isclose(no_reb.shares["A"], 50) and no_reb.trades == 2


def test_alert_conditions():
    """Takip listesi kosullari dogru tetikleniyor ve 'yeni' ayrimi dogru yapiliyor."""
    import alerts
    days = pd.bdate_range("2024-01-01", periods=6)
    close = pd.DataFrame({"A": [100, 110, 120, 105, 104, 96.0]}, index=days)
    cases = [
        ({"varlik": "A", "kosul": "fiyat_altinda", "deger": 100}, True, True),     # bugun ilk kez 100 alti
        ({"varlik": "A", "kosul": "fiyat_altinda", "deger": 105}, True, False),    # dun de altindaydi
        ({"varlik": "A", "kosul": "fiyat_ustunde", "deger": 100}, False, False),
        ({"varlik": "A", "kosul": "zirveden_dusus", "gun": 5, "yuzde": 20}, True, True),   # 120 -> 96 = -%20
        ({"varlik": "A", "kosul": "dipten_yukselis", "gun": 5, "yuzde": 5}, False, False),
        # 104 -> 96 = -%7,7 tetikler; ama 2 gun once de (120 -> 105) tetiklenmisti: bekleme suresi icinde, YENI degil
        ({"varlik": "A", "kosul": "gunluk_degisim", "yuzde": 7}, True, False),
        ({"varlik": "A", "kosul": "yeni_dip", "gun": 6}, True, True),               # 96 = 6 gunun en dusugu
        ({"varlik": "A", "kosul": "yeni_zirve", "gun": 6}, False, False),
        ({"varlik": "YOK", "kosul": "fiyat_altinda", "deger": 1}, False, False),   # veri yok: hata, cokme yok
        ({"varlik": "A", "kosul": "sacma"}, False, False),                          # bilinmeyen kosul: hata
    ]
    original = alerts.WATCHLIST
    try:
        for rule, hit, new in cases:
            alerts.WATCHLIST = [rule]
            result = alerts.check(close)[0]
            assert (result["tetik"], result["yeni"]) == (hit, new), (rule, result)
        assert "HATA" in result["durum"]
        # Sakin bir donemden sonraki ilk sert gun YENI sayilir
        calm = pd.DataFrame({"A": [100.0] * 15 + [92.0]}, index=pd.bdate_range("2024-01-01", periods=16))
        alerts.WATCHLIST = [{"varlik": "A", "kosul": "gunluk_degisim", "yuzde": 7}]
        assert alerts.check(calm)[0]["yeni"] is True
        # "HEPSI": listedeki her varlik icin ayri sonuc uretilir
        original_tickers, alerts.config.TICKERS = alerts.config.TICKERS, ["A", "B"]
        alerts.WATCHLIST = [{"varlik": "HEPSI", "kosul": "gunluk_degisim", "yuzde": 7}]
        both = alerts.check(close.assign(B=100.0))
        alerts.config.TICKERS = original_tickers
        assert [(r["varlik"], r["tetik"]) for r in both] == [("A", True), ("B", False)]
    finally:
        alerts.WATCHLIST = original


def test_cash_factors_use_fund_then_fallback():
    """Fon fiyati olan gunlerde fon getirisi, olmayan gunlerde tahmini oran kullanilir; ikisinden de stopaj dusulur."""
    import cash
    saved = (cash.config.CASH_RATES, cash.config.CASH_TAX)
    cash.config.CASH_RATES, cash.config.CASH_TAX = {2024: 0.365}, 0.20
    try:
        days = pd.bdate_range("2024-01-01", periods=6)
        fund = pd.Series([1.0, 1.01, 1.02], index=days[2:5])          # ilk 2 gun ve son gun icin fon verisi yok
        f = cash.daily_factors(days, fund)
        assert f.iloc[0] == 1.0
        assert np.isclose(f.iloc[1], 1 + (1.365 ** (1 / 365) - 1) * 0.8)   # oran bazli, stopaj sonrasi
        assert np.isclose(f.iloc[3], 1 + 0.01 * 0.8)                       # fon: +%1 brut -> +%0,8 net
        assert np.isclose(f.iloc[5], 1 + (1.365 ** (3 / 365) - 1) * 0.8)   # fon bitti (hafta sonu dahil 3 gun): yeniden oran
        assert np.allclose(cash.daily_factors(days, pd.Series(dtype=float)).iloc[1:5], f.iloc[1])
    finally:
        cash.config.CASH_RATES, cash.config.CASH_TAX = saved


def test_strategies_do_not_look_ahead():
    """En onemli test: bir gunun karari, o gunden SONRAKI veriye bagli olmamali.
    Veriyi erken kesip hesaplanan kararlar, tam veriyle hesaplananlarla ayni olmali."""
    rng = np.random.default_rng(7)
    days = pd.bdate_range("2015-01-01", periods=900)
    close = pd.DataFrame(
        50 * np.exp(np.cumsum(rng.normal(0.0005, 0.025, (900, 8)), axis=0)),
        index=days, columns=list("ABCDEFGH"),
    )
    cut = 700
    for name, strategy in STRATEGIES.items():
        full = strategy(close).iloc[:cut]
        partial = strategy(close.iloc[:cut])
        assert np.allclose(full.to_numpy(), partial.to_numpy()), f"{name} gelecege bakiyor!"
        assert (strategy(close).sum(axis=1) <= 1 + 1e-9).all(), f"{name} sermayeden fazlasini kullaniyor"


def test_portfolios_do_not_look_ahead():
    """Sanal portfoy kurallari da gelecege bakmamali ve sermayeden fazlasini kullanmamali."""
    import config
    import portfolios
    rng = np.random.default_rng(3)
    days = pd.bdate_range("2018-01-01", periods=900)
    names = list("ABCDEF") + [config.GOLD, config.US_STOCKS]
    close = pd.DataFrame(50 * np.exp(np.cumsum(rng.normal(0.0006, 0.02, (900, len(names))), axis=0)),
                         index=days, columns=names)
    saved, config.TICKERS = config.TICKERS, list("ABCDEF")
    try:
        for name, (_, fn) in portfolios.PORTFOLIOS.items():
            full_w, full_r = fn(close)
            part_w, part_r = fn(close.iloc[:700])
            assert np.allclose(full_w.iloc[:700].to_numpy(), part_w.to_numpy()), f"{name} gelecege bakiyor!"
            assert (full_w.sum(axis=1) <= 1 + 1e-9).all() and (full_w >= 0).all().all(), f"{name}: gecersiz agirlik"
            if full_r is not None:
                assert (full_r.iloc[:700] == part_r).all(), f"{name}: dengeleme gunleri gelecege bagli"
    finally:
        config.TICKERS = saved


def test_recorded_decisions_are_not_recomputed():
    """Kaydedilmis bir gunun karari, veri degisse bile aynen kullanilir; yeni gunler kaydedilir."""
    import paper_trade
    days = pd.bdate_range("2026-11-13", periods=4)
    weights = pd.DataFrame({"ABD": [1.0, 1.0, 1.0, 1.0], "ALTIN": 0.0}, index=days)   # yeniden hesaplanan: hep ABD
    recorded = pd.DataFrame({"tarih": [days[0], days[1]], "portfoy": "p", "varlik": "NAKIT", "agirlik": 1.0})
    applied = paper_trade.apply_decisions("p", weights, recorded)
    assert (applied.iloc[:2] == 0).all().all()                    # kayitli iki gun: nakit kaldi
    assert (applied.iloc[2:]["ABD"] == 1).all()                    # kaydi olmayan gunler: yeni karar
    saved, paper_trade.config.PAPER_START = paper_trade.config.PAPER_START, str(days[0].date())
    try:
        rows = paper_trade.new_decision_rows("p", applied, recorded)
    finally:
        paper_trade.config.PAPER_START = saved
    assert {r["tarih"] for r in rows} == set(days[2:])            # yalnizca yeni gunler eklenir
    assert {(r["varlik"], r["agirlik"]) for r in rows} == {("ABD", 1.0), ("NAKIT", 0.0)}


if __name__ == "__main__":
    tests = [v for k, v in globals().items() if k.startswith("test_")]
    for test in tests:
        test()
        print(f"  OK  {test.__name__}")
    print(f"\n{len(tests)} test gecti.")
