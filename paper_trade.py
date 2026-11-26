"""
5. ADIM - Sanal portfoy (paper trading).

Her calistiginda:
  1) guncel fiyatlari indirir,
  2) her portfoyu PAPER_START gununden bugune kadar ayni backtest motoruyla hesaplar,
  3) bugunku durumu ve BIR SONRAKI ACILISTA yapilacak islemleri raporlar,
  4) raporu paper/ klasorune yazar ve (ayarliysa) e-postayla gonderir.

Durum dosyasi tutulmaz: her sey fiyat verisinden yeniden hesaplanir. Boylece bir gun
calismasa bile ertesi gun dogru sonucu verir.

Calistir:
  python paper_trade.py                      (veri indir + rapor + mail)
  python paper_trade.py --no-fetch --no-mail (eldeki veriyle, mail atmadan dene)

E-posta icin ortam degiskenleri: SMTP_USER, SMTP_PASSWORD, MAIL_TO
(istege bagli: SMTP_HOST, SMTP_PORT; varsayilan Gmail). Yoksa mail atlanir.
"""
import argparse
import os
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path

import numpy as np
import pandas as pd

import alerts
import backtest
import cash
import chart
import config
import fetch_data
import mail
from portfolios import PORTFOLIOS
from run_backtest import load_prices

MIN_ORDER_TL = 50      # bundan kucuk farklar icin emir uretme
MAX_LINES = 12         # raporda portfoy basina en fazla kac satir gosterilsin


def load_decisions() -> pd.DataFrame:
    """Daha once verilmis kararlar: tarih, portfoy, varlik, agirlik (NAKIT satiri dahil)."""
    if not config.DECISIONS.exists():
        return pd.DataFrame(columns=["tarih", "portfoy", "varlik", "agirlik"])
    return pd.read_csv(config.DECISIONS, parse_dates=["tarih"])


def apply_decisions(name: str, weights: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    """Kaydedilmis gunlerde, yeniden hesaplanan karar yerine o gun verilmis karari kullanir.
    Boylece sonradan degisen veri (ornegin eksik inen fon fiyati) gecmis kararlari degistiremez."""
    mine = decisions[decisions["portfoy"] == name]
    if mine.empty:
        return weights
    weights = weights.copy()
    for day, rows in mine.groupby("tarih"):
        if day not in weights.index:
            continue
        weights.loc[day] = 0.0
        for asset, weight in zip(rows["varlik"], rows["agirlik"]):
            if asset in weights.columns:
                weights.loc[day, asset] = weight
    return weights


def new_decision_rows(name: str, weights: pd.DataFrame, decisions: pd.DataFrame) -> list[dict]:
    """Henuz kaydedilmemis gunlerin kararlari (PAPER_START'tan itibaren)."""
    recorded = set(decisions.loc[decisions["portfoy"] == name, "tarih"])
    rows = []
    for day, row in weights.loc[config.PAPER_START:].iterrows():
        if day in recorded:
            continue
        held = row[row > 1e-9]
        rows += [{"tarih": day, "portfoy": name, "varlik": a, "agirlik": round(float(w), 8)} for a, w in held.items()]
        rows.append({"tarih": day, "portfoy": name, "varlik": "NAKIT", "agirlik": round(max(0.0, 1 - float(held.sum())), 8)})
    return rows


def evaluate(name: str, open_: pd.DataFrame, close: pd.DataFrame, decisions: pd.DataFrame | None = None) -> dict:
    """Bir portfoyu baslangictan bugune hesaplar; durum ve bekleyen emirleri dondurur."""
    _, fn = PORTFOLIOS[name]
    weights, rebalance = fn(close)
    if decisions is not None:
        weights = apply_decisions(name, weights, decisions)
    window = slice(config.PAPER_START, None)
    result = backtest.run(open_.loc[window], close.loc[window], weights.loc[window],
                          config.INITIAL_CASH, config.COMMISSION,
                          rebalance=None if rebalance is None else rebalance.loc[window],
                          cash_factors=cash.daily_factors(close.loc[window].index))
    last = close.loc[window].iloc[-1]
    equity = result.equity.iloc[-1]
    value = (result.shares * last).fillna(0.0)

    # Bugunun kapanisinda verilen karar ile eldeki durum arasindaki fark = yarinki emirler
    target = weights.iloc[-1]
    changed = ~np.isclose(target, result.applied)
    if rebalance is not None and rebalance.iloc[-1]:
        changed[:] = True
    gap = (target * equity - value)[changed]
    orders = [
        {"portfoy": name, "islem": "AL" if tl > 0 else "SAT", "varlik": asset,
         "tutar_TL": round(abs(tl)), "yaklasik_adet": round(abs(tl) / last[asset], 2)}
        for asset, tl in gap.items() if abs(tl) >= MIN_ORDER_TL and not np.isnan(last[asset])
    ]
    orders.sort(key=lambda o: (o["islem"] != "SAT", -o["tutar_TL"]))   # once satislar

    return {"name": name, "equity": result.equity, "value": value[value > 1].sort_values(ascending=False),
            "cash": result.cash, "orders": orders, "trades": result.trades, "weights": weights}


def table(rows: list[list], header: list[str]) -> str:
    """Duz metin tablo (e-postada ve raporda ayni gorunsun diye)."""
    widths = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    lines = ["  ".join(str(h).ljust(w) for h, w in zip(header, widths)), "  ".join("-" * w for w in widths)]
    lines += ["  ".join(str(x).ljust(w) if i == 0 else str(x).rjust(w) for i, (x, w) in enumerate(zip(r, widths))) for r in rows]
    return "\n".join(lines)


def build_report(results: list[dict], skipped: list[str], last_day: pd.Timestamp,
                 alert_results: list[dict] | None = None, cash_note: str = "") -> str:
    base = next((r for r in results if r["name"] == "al_tut"), None)
    rows = []
    for r in results:
        eq = r["equity"]
        total = 100 * (eq.iloc[-1] / config.INITIAL_CASH - 1)
        day = 100 * (eq.iloc[-1] / eq.iloc[-2] - 1) if len(eq) > 1 else 0.0
        diff = total - 100 * (base["equity"].iloc[-1] / config.INITIAL_CASH - 1) if base else float("nan")
        rows.append([r["name"], f"{eq.iloc[-1]:,.0f}", f"{day:+.2f}", f"{total:+.2f}", f"{diff:+.2f}", r["trades"]])

    out = [f"SANAL PORTFOY RAPORU - {last_day.date()} kapanisi",
           f"Baslangic: {config.PAPER_START}, {config.INITIAL_CASH:,.0f} TL sanal sermaye, {len(results[0]['equity'])} islem gunu",
           "",
           table(rows, ["portfoy", "deger_TL", "gun_%", "toplam_%", "al_tut_farki", "islem"])]
    out += alerts.format_section(alert_results or [])

    for r in results:
        out += ["", f"--- {r['name']}: {PORTFOLIOS[r['name']][0]} ---"]
        eq = r["equity"].iloc[-1]
        held = [f"{asset} %{100 * v / eq:.1f}" for asset, v in r["value"].items()]
        shown = ", ".join(held[:MAX_LINES]) + (f" ve {len(held) - MAX_LINES} varlik daha" if len(held) > MAX_LINES else "")
        out.append(f"Eldekiler: {shown or 'yok'} | nakit %{100 * r['cash'] / eq:.1f}")
        if r["orders"]:
            out.append(f"Bir sonraki acilista yapilacak islemler ({len(r['orders'])}):")
            out += [f"  {o['islem']:<3} {o['varlik']:<6} ~{o['tutar_TL']:>9,} TL  (~{o['yaklasik_adet']:,} adet)"
                    for o in r["orders"][:MAX_LINES]]
            if len(r["orders"]) > MAX_LINES:
                out.append(f"  ... ve {len(r['orders']) - MAX_LINES} islem daha (tam liste: paper/orders.csv)")
        else:
            out.append("Bir sonraki acilista islem yok.")

    if skipped:
        out += ["", "Hesaplanamayan portfoyler: " + "; ".join(skipped)]
    out += ["", *([cash_note] if cash_note else []),
            "Bu bir simulasyondur; gercek para yok. Yatirim tavsiyesi degildir.",
            "Tutarlar yaklasik: gercek acilis fiyati ve komisyon farkli olabilir."]
    return "\n".join(out)


def build_message(subject: str, text: str, html_body: str, sender: str, to: str,
                  image: Path | None = None) -> EmailMessage:
    """Duz metin + HTML e-posta. Grafik varsa ek olarak degil, metnin icine gomulur."""
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, to
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    if image is not None:
        msg.get_payload()[1].add_related(image.read_bytes(), "image", "png", cid="<grafik>")
    return msg


def send_mail(subject: str, text: str, html_body: str, image: Path | None = None) -> bool:
    """Raporu e-postayla gonderir. True: gonderildi ya da e-posta hic ayarlanmamis.
    False: ayarli ama gonderilemedi (rapor yine de kaydedilir; hata ekrana yazilir)."""
    user = (os.getenv("SMTP_USER") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "").replace(" ", "").strip()   # Google sifreyi 4'lu gruplar halinde gosterir
    to = (os.getenv("MAIL_TO") or "").strip()
    if not (user and password and to):
        print("\n(E-posta ayarli degil: SMTP_USER / SMTP_PASSWORD / MAIL_TO yok. Mail atlandi.)")
        return True
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    msg = build_message(subject, text, html_body, user, to, image)

    # Iki yol denenir: once 587 (STARTTLS), olmazsa 465 (SSL). Gmail ikisini de destekler.
    errors = []
    for label, connect in (
        ("587/STARTTLS", lambda: smtplib.SMTP(host, 587, timeout=30)),
        ("465/SSL", lambda: smtplib.SMTP_SSL(host, 465, timeout=30)),
    ):
        try:
            with connect() as smtp:
                if label.startswith("587"):
                    smtp.starttls()
                smtp.login(user, password)
                smtp.send_message(msg)
            print(f"\nE-posta gonderildi ({label}).")
            return True
        except Exception as e:
            errors.append(f"{label}: {type(e).__name__}: {str(e)[:200]}")

    # Teshis icin guvenli bilgiler (adresin ve sifrenin kendisi yazilmaz)
    print("\nE-POSTA GONDERILEMEDI. Rapor yine de kaydedildi.")
    for line in errors:
        print(f"  {line}")
    print(f"  sunucu: {host} | gonderen alan adi: {user.rsplit('@', 1)[-1] if '@' in user else '(@ yok)'} | "
          f"sifre 16 karakter mi: {'evet' if len(password) == 16 else 'hayir'} | "
          f"sifre yalnizca harf mi: {'evet' if password.isalpha() and password.isascii() else 'hayir'}")
    print("  Gmail icin: SMTP_USER tam Gmail adresi, SMTP_PASSWORD 16 harfli UYGULAMA SIFRESI olmali (normal sifre calismaz).")
    return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-fetch", action="store_true", help="veri indirme, eldeki veriyi kullan")
    parser.add_argument("--no-mail", action="store_true", help="e-posta gonderme")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.no_fetch:
        fetch_data.main()
    open_, close = load_prices(stocks_only=False)
    if close.loc[config.PAPER_START:].empty:
        raise SystemExit(f"PAPER_START ({config.PAPER_START}) tarihinden sonra veri yok.")
    last_day = close.index[-1]

    # Veri kaynagi (Yahoo) zaman zaman son gunu gecici olarak vermiyor. Indirilen veri, daha once
    # kaydedilmis rapordan ESKIYSE hicbir sey yazma ve mail atma: rapor geriye gitmesin.
    saved = config.PAPER_DIR / "history.csv"
    if saved.exists():
        saved_last = pd.to_datetime(pd.read_csv(saved, usecols=[0]).iloc[:, 0]).max()
        if pd.notna(saved_last) and last_day < saved_last:
            print(f"\nIndirilen veri {last_day.date()} tarihinde bitiyor, kayitli rapor ise {saved_last.date()} "
                  "tarihli. Veri kaynagi gecici olarak eksik; rapor ve e-posta degistirilmedi.")
            return

    decisions = load_decisions()
    results, skipped = [], []
    for name in PORTFOLIOS:
        try:
            results.append(evaluate(name, open_, close, decisions))
        except Exception as e:
            skipped.append(f"{name} ({e})")
    if not results:
        raise SystemExit("Hicbir portfoy hesaplanamadi: " + "; ".join(skipped))

    alert_results = alerts.check(close)
    report = build_report(results, skipped, last_day, alert_results, cash.describe(close.index))
    print("\n" + report)

    # Kayitlar: son rapor, tum gecmis, bekleyen emirler
    config.PAPER_DIR.mkdir(exist_ok=True)

    # Yeni gunlerin kararlarini kalici kayda ekle. Nakit getirisi gercek fon verisinden gelmiyorsa
    # kaydetme: tahmini oranla verilmis bir karar (ornegin "nakit yerine ABD") kalici olmasin.
    fund_covered, _ = cash.recent_yield(close.index)
    if fund_covered or not config.CASH_FUND:
        rows = [row for r in results for row in new_decision_rows(r["name"], r["weights"], decisions)]
        if rows:
            pd.concat([decisions, pd.DataFrame(rows)], ignore_index=True).sort_values(["tarih", "portfoy", "varlik"]) \
                .to_csv(config.DECISIONS, index=False, date_format="%Y-%m-%d")
    else:
        print("\nUYARI: fon verisi yok; bugunun kararlari kalici kayda yazilmadi (bir sonraki calismada yazilacak).")
    history = pd.DataFrame({r["name"]: r["equity"].round(2) for r in results})
    history.index.name = "tarih"
    history.to_csv(config.PAPER_DIR / "history.csv", encoding="utf-8")
    chart_path = config.PAPER_DIR / "chart.png"
    has_chart = len(history) >= 2          # tek gunle cizilecek bir sey yok
    if has_chart:
        chart.draw(history, chart_path, config.INITIAL_CASH, {k: v[0] for k, v in mail.LABELS.items()})
    picture = "![Sanal portfoy grafigi](chart.png)\n\n" if has_chart else ""
    (config.PAPER_DIR / "report.md").write_text(f"{picture}```\n{report}\n```\n", encoding="utf-8")
    pd.DataFrame([o for r in results for o in r["orders"]],
                 columns=["portfoy", "islem", "varlik", "tutar_TL", "yaklasik_adet"]
                 ).to_csv(config.PAPER_DIR / "orders.csv", index=False, encoding="utf-8")

    if not args.no_mail:
        # Ayni gunun raporu iki kez gonderilmesin: GitHub zamanlanmis calismalari bazen atlar, bu yuzden
        # is akisi gunde iki kez tetiklenir. Ikinci calisma (ve tatil gunleri) burada sessizce gecer.
        marker = config.PAPER_DIR / "last_mail.txt"
        sent_day = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
        already_sent = bool(sent_day) and pd.Timestamp(sent_day) >= last_day.normalize()
        if os.getenv("GITHUB_EVENT_NAME") == "schedule" and already_sent:
            print(f"\n{last_day.date()} raporu daha once e-postayla gonderildi; tekrar gonderilmedi.")
            return

        # E-posta: telefonda okunacak sade ozet. Ayrintili rapor depoda (paper/report.md) kalir.
        summary = mail.summarize(results, alert_results, last_day, close.index)
        repo = os.getenv("GITHUB_REPOSITORY")          # GitHub Actions'ta otomatik gelir: "kullanici/depo"
        report_url = f"https://github.com/{repo}/blob/main/paper/report.md" if repo else ""
        if not send_mail(mail.subject(summary), mail.render_text(summary),
                         mail.render_html(summary, has_chart, report_url), chart_path if has_chart else None):
            sys.exit(2)      # rapor dosyalari yazildi; mail hatasi gorunsun diye islem "basarisiz" bitirilir
        marker.write_text(str(last_day.date()), encoding="utf-8")


if __name__ == "__main__":
    main()
