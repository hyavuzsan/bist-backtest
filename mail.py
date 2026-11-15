"""
Gunluk e-postanin icerigi: telefonda okunacak sekilde sade bir ozet.

Ayrintili teknik rapor (tum emirler, tum satirlar) depoda paper/report.md
dosyasinda durur; e-posta yalnizca "bugun ne oldu, yarin ne degisecek" sorusunu yanitlar.
"""
import html

import alerts
import cash
import config

# Portfoylerin e-postadaki adi ve tek cumlelik aciklamasi
LABELS = {
    "al_tut": ("Hepsi hisse", "Paranın tamamı 30 BIST hissesinde; kıyas noktası"),
    "karma": ("Karma", "1/3 hisse, 1/3 altın, 1/3 nakit"),
    "dengeli": ("Dengeli", "1/4 hisse, 1/4 altın, 1/4 ABD hissesi, 1/4 nakit"),
    "momentum": ("Momentum", "Son 12 ayın en iyi 5 hissesi"),
    "trend": ("Trend", "Hisse, altın, ABD: yükseliş trendinde olan tutulur, olmayan nakde geçer"),
    "cift_momentum": ("Çift momentum", "Son 12 ayın en iyi varlığı; nakdi geçemiyorsa nakit"),
}
ASSET_NAMES = {"hisse": "BIST hisseleri", config.GOLD: "altın", config.US_STOCKS: "ABD hisseleri", "nakit": "nakit"}
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
GREEN, RED, MUTED = "#1a7f37", "#cf222e", "#6b6a63"


# ---------- bicimlendirme ----------

def tl(value: float) -> str:
    """100000 -> '100.000'"""
    return f"{value:,.0f}".replace(",", ".")


def pct(value: float, digits: int = 1) -> str:
    """1.234 -> '+%1,2'"""
    return f"{'+' if value >= 0 else '−'}%{abs(value):.{digits}f}".replace(".", ",")


def num(value: float) -> str:
    """6282.59 -> '6.282,59'"""
    return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def cap(text: str) -> str:
    """Yalnizca ilk harfi buyut ('ABD hisseleri' bozulmasin)."""
    return text[0].upper() + text[1:]


def date_tr(day) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def asset_class(asset: str) -> str:
    return asset if asset in (config.GOLD, config.US_STOCKS) else "hisse"


# ---------- icerik (hem duz metin hem HTML bunu kullanir) ----------

def summarize(results: list[dict], alert_results: list[dict], last_day, dates) -> dict:
    """Rapor verisinden e-postada gosterilecek sade ozeti cikarir."""
    rows = []
    for r in results:
        eq = r["equity"]
        label, about = LABELS.get(r["name"], (r["name"], ""))
        total = 100 * (eq.iloc[-1] / config.INITIAL_CASH - 1)
        day = 100 * (eq.iloc[-1] / eq.iloc[-2] - 1) if len(eq) > 1 else 0.0

        # Su an nelerden olusuyor (varlik sinifi bazinda)
        mix = {}
        for asset, value in r["value"].items():
            mix[asset_class(asset)] = mix.get(asset_class(asset), 0.0) + value
        mix["nakit"] = r["cash"]
        stocks = [a for a in r["value"].index if asset_class(a) == "hisse"]
        few = f" ({', '.join(stocks)})" if 0 < len(stocks) <= 6 else ""      # az sayida hisse varsa adlarini yaz
        holdings = [f"%{100 * v / eq.iloc[-1]:.0f} {ASSET_NAMES[k]}{few if k == 'hisse' else ''}"
                    for k, v in sorted(mix.items(), key=lambda kv: -kv[1]) if v / eq.iloc[-1] >= 0.005]

        # Bir sonraki acilista ne degisecek (uzun listeler ozetlenir)
        changes = []
        for verb, side in (("satılacak", "SAT"), ("alınacak", "AL")):
            for cls in ("hisse", config.GOLD, config.US_STOCKS):
                orders = [o for o in r["orders"] if o["islem"] == side and asset_class(o["varlik"]) == cls]
                if not orders:
                    continue
                amount = round(sum(o["tutar_TL"] for o in orders), -2)     # yuzluge yuvarla
                if cls == "hisse":
                    names = ", ".join(o["varlik"] for o in orders) if len(orders) <= 6 else f"{len(orders)} hisse"
                    changes.append(f"{names} {verb} (toplam ~{tl(amount)} TL)")
                else:
                    changes.append(f"{cap(ASSET_NAMES[cls])} {verb} (~{tl(amount)} TL)")
        rows.append({"name": r["name"], "label": label, "about": about, "value": eq.iloc[-1], "day": day,
                     "total": total, "holdings": ", ".join(holdings), "changes": changes})

    days = len(results[0]["equity"])
    if days <= 1:
        headline = "Portföyler bugün kuruldu. İlk alımlar bir sonraki açılışta yapılacak; sonuçlar yarından itibaren görünür."
    else:
        best, worst = max(rows, key=lambda x: x["day"]), min(rows, key=lambda x: x["day"])
        leader = max(rows, key=lambda x: x["total"])
        headline = (f"Bugün en iyi {best['label']} ({pct(best['day'])}), en zayıf {worst['label']} ({pct(worst['day'])}). "
                    f"Başlangıçtan beri önde olan: {leader['label']} ({pct(leader['total'])}).")

    new = [a for a in alert_results if a["yeni"]]
    ongoing: dict[str, list[str]] = {}
    for a in alert_results:
        if a["tetik"] and not a["yeni"]:
            ongoing.setdefault(alerts.describe_rule(a["kural"]), []).append(a["varlik"])
    new_lines = [f"{a['varlik']} {alerts.describe_rule(a['kural'], single=True)} "
                 f"(fiyat {num(a['fiyat'])} TL, bugün {pct(a['gunluk_%'])})" for a in new]

    covered, yearly = cash.recent_yield(dates)
    source = f"{config.CASH_FUND} para piyasası fonunun gerçek getirisiyle" if covered else "tahmini bir faiz oranıyla"
    cash_note = (f"Nakit, {source} değerleniyor: son bir ayda yıllık net yaklaşık %{yearly:.0f} "
                 f"(%{100 * config.CASH_TAX:g} stopaj düşülmüş)".replace(".", ","))

    return {"date": date_tr(last_day), "days": days, "headline": headline, "rows": rows,
            "new_alerts": new_lines, "ongoing": ongoing, "cash_note": cash_note}


def subject(summary: dict) -> str:
    extra = f" · {len(summary['new_alerts'])} yeni uyarı" if summary["new_alerts"] else ""
    return f"Sanal portföy · {summary['date']}{extra}"


# ---------- duz metin ----------

def render_text(s: dict) -> str:
    out = [f"SANAL PORTFÖY · {s['date']}", "", s["headline"], ""]
    for r in s["rows"]:
        change = f"  (bugün {pct(r['day'])}, toplam {pct(r['total'])})" if s["days"] > 1 else ""
        out.append(f"{r['label']}: {tl(r['value'])} TL{change}")
    if s["new_alerts"] or s["ongoing"]:
        out += ["", "UYARILAR"]
        out += [f"  YENİ - {line}" for line in s["new_alerts"]]
        out += [f"  {title} (devam ediyor): {', '.join(assets)}" for title, assets in s["ongoing"].items()]
    out += ["", "PORTFÖYLER"]
    for r in s["rows"]:
        out += [f"{r['label']} - {r['about']}", f"  Şu an: {r['holdings'] or 'yalnızca nakit'}",
                f"  Yarın: {'; '.join(r['changes']) if r['changes'] else 'değişiklik yok'}", ""]
    out += [s["cash_note"] + ".", "Bu bir simülasyondur; gerçek para yok. Yatırım tavsiyesi değildir."]
    return "\n".join(out)


# ---------- HTML ----------

def _colored(value: float) -> str:
    color = GREEN if value > 0.005 else RED if value < -0.005 else MUTED
    return f'<span style="color:{color};white-space:nowrap">{pct(value)}</span>'


def render_html(s: dict, with_image: bool, report_url: str = "") -> str:
    e = html.escape
    cell = "padding:9px 6px;border-bottom:1px solid #e6e5df;font-size:15px"
    head = f"padding:6px;text-align:right;font-size:12px;color:{MUTED};font-weight:normal;border-bottom:1px solid #e6e5df"
    parts = [
        '<div style="max-width:600px;margin:0 auto;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;'
        'font-size:15px;line-height:1.45">',
        f'<p style="margin:0;font-size:13px;color:{MUTED}">Sanal portföy · {e(s["date"])} · {s["days"]}. gün</p>',
        f'<p style="margin:8px 0 18px;font-size:17px;line-height:1.4"><b>{e(s["headline"])}</b></p>',
    ]
    if with_image:
        parts.append('<img src="cid:grafik" alt="Portföylerin zaman içindeki değeri" style="width:100%;max-width:600px;height:auto;margin-bottom:14px">')

    parts.append('<table role="presentation" cellspacing="0" cellpadding="0" style="width:100%;border-collapse:collapse">'
                 f'<tr><th style="{head};text-align:left">Portföy</th><th style="{head}">Değer (TL)</th>'
                 f'<th style="{head}">Bugün</th><th style="{head}">Toplam</th></tr>')
    for r in s["rows"]:
        parts.append(f'<tr><td style="{cell}"><b>{e(r["label"])}</b></td>'
                     f'<td style="{cell};text-align:right;white-space:nowrap">{tl(r["value"])}</td>'
                     f'<td style="{cell};text-align:right">{_colored(r["day"]) if s["days"] > 1 else "–"}</td>'
                     f'<td style="{cell};text-align:right">{_colored(r["total"]) if s["days"] > 1 else "–"}</td></tr>')
    parts.append("</table>")

    if s["new_alerts"] or s["ongoing"]:
        parts.append('<h3 style="margin:24px 0 6px;font-size:16px">Uyarılar</h3>')
        for line in s["new_alerts"]:
            parts.append(f'<p style="margin:6px 0"><b>Yeni:</b> {e(line)}</p>')
        for title, assets in s["ongoing"].items():
            parts.append(f'<p style="margin:6px 0;color:{MUTED}">{e(title)} (devam ediyor): {e(", ".join(assets))}</p>')

    parts.append('<h3 style="margin:24px 0 6px;font-size:16px">Portföylerde ne var, yarın ne değişecek</h3>')
    for r in s["rows"]:
        change = "; ".join(r["changes"]) if r["changes"] else "değişiklik yok"
        parts.append(f'<p style="margin:12px 0"><b>{e(r["label"])}</b> '
                     f'<span style="color:{MUTED}">· {e(r["about"])}</span><br>'
                     f'Şu an: {e(r["holdings"] or "yalnızca nakit")}<br>Yarın: {e(change)}</p>')

    link = f' Ayrıntılı rapor ve tüm işlem listesi: <a href="{e(report_url)}">depodaki rapor</a>.' if report_url else ""
    parts.append(f'<p style="margin:24px 0 0;font-size:12px;color:{MUTED}">{e(s["cash_note"])}.<br>'
                 f'Bu bir simülasyondur; gerçek para yok. Yatırım tavsiyesi değildir.{link}</p></div>')
    return "".join(parts)
