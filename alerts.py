"""
Takip listesindeki kosullari kontrol eder.

Calistir:  python alerts.py      (eldeki veriyle, yalnizca uyari durumunu gosterir)

Her kosul icin: bugun tetikte mi ve YENI mi (son 10 islem gununde hic
tetiklenmemisse yeni sayilir). Durum dosyasi tutulmaz; her sey fiyat verisinden hesaplanir.
"""
import sys

import pandas as pd

import config
from watchlist import WATCHLIST


def extra_tickers() -> list[str]:
    """Takip listesinde olup ana hisse listesinde olmayan, indirilmesi gereken hisseler."""
    known = set(config.TICKERS) | set(config.USD_ASSETS) | {ALL}
    return sorted({str(r.get("varlik", "")).upper() for r in WATCHLIST} - known - {""})


ALL = "HEPSI"   # "varlik" alaninda: tum hisseler + altin + ABD hisse sepeti
COOLDOWN = 10   # bir kosul son 10 islem gununde tetiklendiyse yeniden "YENI" sayilmaz (esik etrafinda gidip gelmesin)
EPS = 1e-9   # tam esikteki degerler (ornegin tam -%20) kayan nokta hatasi yuzunden kacmasin


def _period(days: int) -> str:
    """Gun sayisini gunluk dile cevirir (islem gunu cinsinden)."""
    return {20: "son 1 ayın", 60: "son 3 ayın", 120: "son 6 ayın", 250: "son 1 yılın"}.get(int(days), f"son {days} günün")


def describe_rule(rule: dict, single: bool = False) -> str:
    """Kosulun sade Turkce aciklamasi. single=False: grup basligi ("... düşenler");
    single=True: tek bir varlik icin cumle sonu ("... düştü")."""
    kind = rule.get("kosul")
    forms = {
        "zirveden_dusus": lambda: (f"{_period(rule['gun'])} zirvesinden en az %{rule['yuzde']:g}", "düşenler", "düştü"),
        "dipten_yukselis": lambda: (f"{_period(rule['gun'])} dibinden en az %{rule['yuzde']:g}", "yükselenler", "yükseldi"),
        "gunluk_degisim": lambda: (f"bir günde en az %{rule['yuzde']:g}", "hareket edenler", "hareket etti"),
        "yeni_dip": lambda: (f"{_period(rule['gun'])} en düşük kapanışını", "yapanlar", "yaptı"),
        "yeni_zirve": lambda: (f"{_period(rule['gun'])} en yüksek kapanışını", "yapanlar", "yaptı"),
        "fiyat_altinda": lambda: (f"{rule['deger']:g} TL altına", "inenler", "indi"),
        "fiyat_ustunde": lambda: (f"{rule['deger']:g} TL üstüne", "çıkanlar", "çıktı"),
    }
    if kind not in forms:
        return str(kind)
    stem, plural, singular = forms[kind]()
    text = f"{stem} {singular if single else plural}"
    return text if single else text[0].upper() + text[1:]


def _evaluate(rule: dict, prices: pd.Series) -> tuple[bool, str]:
    """(tetikte_mi, durum_metni). prices: tek varligin kapanis serisi (son deger = bugun)."""
    kind, last = rule["kosul"], prices.iloc[-1]
    if kind in ("fiyat_altinda", "fiyat_ustunde"):
        level = float(rule["deger"])
        hit = last <= level + EPS if kind == "fiyat_altinda" else last >= level - EPS
        return bool(hit), f"fiyat {last:,.2f}, seviye {level:,.2f} (uzaklik %{100 * (last / level - 1):+.1f})"
    if kind in ("zirveden_dusus", "dipten_yukselis"):
        days, pct = int(rule["gun"]), float(rule["yuzde"])
        window = prices.iloc[-days:]
        if kind == "zirveden_dusus":
            ref, change = window.max(), 100 * (last / window.max() - 1)
            return bool(change <= -pct + EPS), f"fiyat {last:,.2f}, {days} gunluk zirve {ref:,.2f} (%{change:+.1f}; esik -%{pct:g})"
        ref, change = window.min(), 100 * (last / window.min() - 1)
        return bool(change >= pct - EPS), f"fiyat {last:,.2f}, {days} gunluk dip {ref:,.2f} (%{change:+.1f}; esik +%{pct:g})"
    if kind in ("yeni_dip", "yeni_zirve"):
        days = int(rule["gun"])
        window = prices.iloc[-days:]
        if len(window) < days:
            return False, f"fiyat {last:,.2f}, {days} gunluk gecmis henuz yok"
        if kind == "yeni_dip":
            return bool(last <= window.min() + EPS), f"fiyat {last:,.2f}, {days} gunluk dip {window.min():,.2f}"
        return bool(last >= window.max() - EPS), f"fiyat {last:,.2f}, {days} gunluk zirve {window.max():,.2f}"
    if kind == "gunluk_degisim":
        pct = float(rule["yuzde"])
        change = 100 * (last / prices.iloc[-2] - 1)
        return bool(abs(change) >= pct - EPS), f"fiyat {last:,.2f}, gunluk %{change:+.1f} (esik %{pct:g})"
    raise ValueError(f"bilinmeyen kosul: {kind}")


def check(close: pd.DataFrame) -> list[dict]:
    """Tum takip listesini degerlendirir. Hatali satir programi durdurmaz; raporda hata olarak gorunur."""
    results = []
    everything = [t for t in config.TICKERS + list(config.USD_ASSETS) if t in close.columns]
    # "HEPSI" satirlarini tek tek varliklara ac
    expanded = []
    for rule in WATCHLIST:
        name = str(rule.get("varlik", "")).upper()
        expanded += [(rule, a, True) for a in everything] if name == ALL else [(rule, name, False)]

    for rule, asset, grouped in expanded:
        entry = {"varlik": asset, "kosul": rule.get("kosul", "?"), "not": rule.get("not", ""),
                 "tetik": False, "yeni": False, "durum": "", "grup": grouped, "kural": rule,
                 "fiyat": None, "gunluk_%": None}
        try:
            if asset not in close.columns:
                raise ValueError("veri yok (kod yanlis olabilir ya da henuz indirilmedi: python fetch_data.py)")
            prices = close[asset].dropna()
            if len(prices) < 3:
                raise ValueError("yeterli veri yok")
            entry["fiyat"] = float(prices.iloc[-1])
            entry["gunluk_%"] = float(100 * (prices.iloc[-1] / prices.iloc[-2] - 1))
            entry["tetik"], entry["durum"] = _evaluate(rule, prices)
            if entry["tetik"]:
                # YENI = bugun tetikte ve son COOLDOWN gunde hic tetiklenmemis
                recent = [_evaluate(rule, prices.iloc[:-k])[0] for k in range(1, COOLDOWN + 1) if len(prices) - k >= 3]
                entry["yeni"] = not any(recent)
        except (KeyError, ValueError, TypeError) as e:
            entry["durum"] = f"HATA: {e}"
        results.append(entry)
    return results


def format_section(results: list[dict]) -> list[str]:
    """Rapor bolumu. Yeni tetiklenenler tek tek; gunlerdir tetikte olanlar ve
    'HEPSI' kosullarinda bekleyenler ozet halinde (rapor uzamasin diye)."""
    if not results:
        return []
    new = [r for r in results if r["yeni"]]
    ongoing = [r for r in results if r["tetik"] and not r["yeni"]]
    errors = [r for r in results if r["durum"].startswith("HATA")]
    waiting = [r for r in results if not r["tetik"] and not r["grup"] and r not in errors]

    lines = ["", f"=== TAKIP LISTESI: {len(new)} yeni uyari, {len(ongoing)} devam eden ==="]
    for r in new:
        note = f"  [{r['not']}]" if r["not"] else ""
        lines.append(f"  YENI  {r['varlik']:<6} {r['kosul']:<16} {r['durum']}{note}")
    by_kind: dict[str, list[str]] = {}
    for r in ongoing:
        by_kind.setdefault(r["kosul"], []).append(r["varlik"])
    for kind, assets in by_kind.items():
        lines.append(f"  devam {kind:<16} {', '.join(assets)}")
    for r in waiting:
        lines.append(f"  bekliyor {r['varlik']:<6} {r['kosul']:<16} {r['durum']}")
    for r in errors:
        lines.append(f"  {r['varlik']:<6} {r['kosul']:<16} {r['durum']}")
    if not new and not ongoing:
        lines.append("  Tetiklenen kosul yok.")
    return lines


if __name__ == "__main__":
    from run_backtest import load_prices
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _, close = load_prices(stocks_only=False)
    print(f"Son veri gunu: {close.index[-1].date()}")
    print("\n".join(format_section(check(close))))
