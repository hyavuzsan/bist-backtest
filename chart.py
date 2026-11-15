"""
Sanal portfoylerin zaman icindeki degerini cizer (baslangic = 100).

Renkler dogrulanmis bir renk korlugu-guvenli paletten gelir ve portfoye baglidir:
ayni portfoy her zaman ayni renkte cizilir. Kimlik yalnizca renge birakilmaz;
lejantta her portfoyun adi ve guncel degeri yazar.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")   # ekran gerektirmeyen cizim (sunucuda da calisir)
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

SURFACE, TEXT, MUTED, GRID = "#fcfcfb", "#1a1a19", "#6b6a63", "#e6e5df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]   # sabit sira, donguye girmez


def draw(history: pd.DataFrame, path: Path, start_value: float, labels: dict | None = None) -> None:
    """history: satir = tarih, kolon = portfoy, deger = TL. En fazla 6 portfoy cizilir.
    labels: portfoy anahtari -> lejantta gorunecek ad. Boyutlar telefonda okunacak sekilde secildi."""
    index = 100 * history / start_value
    labels = labels or {}
    fig, ax = plt.subplots(figsize=(6.4, 4.8), dpi=150)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    for name, color in zip(index.columns[: len(SERIES)], SERIES):
        series = index[name]
        ax.plot(series.index, series, color=color, linewidth=2, solid_capstyle="round", solid_joinstyle="round",
                label=f"{labels.get(name, name)}   {series.iloc[-1]:.1f}".replace(".", ","))
        ax.plot(series.index[-1], series.iloc[-1], "o", color=color, markersize=7,
                markeredgecolor=SURFACE, markeredgewidth=2, zorder=3)

    ax.axhline(100, color=MUTED, linewidth=0.8)                      # baslangic seviyesi
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0, labelsize=11)
    locator = mdates.AutoDateLocator(minticks=3, maxticks=7)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    ax.margins(x=0.03)

    count = min(index.shape[1], len(SERIES))
    columns = 2 if count > 2 else count
    rows = -(-count // columns)                                       # lejant satir sayisi (yukari yuvarla)
    ax.set_title("Portföylerin değeri (başlangıç = 100)", loc="left", color=TEXT, fontsize=13, fontweight="bold",
                 pad=16 + 24 * rows)                                  # baslik lejantin ustunde kalsin
    legend = ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=columns, frameon=False,
                       fontsize=11.5, handlelength=1.4, columnspacing=1.8, borderaxespad=0.2)
    for text in legend.get_texts():
        text.set_color(TEXT)                                          # metin veri rengini giymez

    fig.tight_layout()
    fig.savefig(path, facecolor=SURFACE)
    plt.close(fig)
