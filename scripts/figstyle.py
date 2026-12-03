"""Shared look for the presentation figures: colors, fonts, and an overlay plot.

Colors come from a colorblind-checked categorical palette. Each entity keeps
one color across all slides: Theia3D blue, OpenCap orange, no-exo gray,
exo violet.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np

THEIA = "#257de0"
OPENCAP = "#f47230"
NO_EXO = "#5c5c5c"
EXO = "#6a4ce2"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e5e5e5"

TITLE_PT, SUBTITLE_PT, LABEL_PT, TICK_PT, NOTE_PT = 21, 16, 17, 15, 14
LINE_W = 2.6


def style_axes(ax, xlabel, ylabel, xstep=None, ystep=None):
    ax.set_xlabel(xlabel, fontsize=LABEL_PT, color=TEXT, labelpad=8)
    ax.set_ylabel(ylabel, fontsize=LABEL_PT, color=TEXT, labelpad=8)
    if xstep:
        ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(xstep))
    if ystep:
        ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(ystep))
    ax.tick_params(labelsize=TICK_PT, colors=TEXT, length=5)
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(TEXT_2)


def header(ax, title, subtitle, legend=True, base=1.012, row=0.085, ncol=4):
    """Three rows above the plot, each with the full width so nothing collides:
    bold title, grey subtitle, then the legend (its bottom at `base`, in axes
    units). `row` is one row's height in axes units: smaller for taller axes.
    Keep the legend to one row (`ncol` >= number of entries)."""
    if not legend:
        base -= row
    ax.text(0, base + 2.2 * row, title, transform=ax.transAxes, fontsize=TITLE_PT,
            fontweight="bold", color=TEXT)
    ax.text(0, base + 1.2 * row, subtitle, transform=ax.transAxes, fontsize=SUBTITLE_PT,
            color=TEXT_2)
    if legend:
        ax.legend(loc="lower left", bbox_to_anchor=(0, base), ncol=ncol,
                  frameon=False, fontsize=15, handlelength=2.2, columnspacing=2.0,
                  borderaxespad=0, handletextpad=0.6)


def signed(x, fmt=".1f"):
    """Number with a typographic minus sign, for titles."""
    return format(x, "+" + fmt).replace("-", "−")


def direction_labels(ax, up, down):
    """Which way is which, at the top and bottom of the y-axis, with room made for them."""
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo - 0.06 * (hi - lo), hi + 0.06 * (hi - lo))
    ax.text(0.008, 0.985, f"▲ {up}", transform=ax.transAxes, va="top",
            fontsize=NOTE_PT, color=TEXT_2)
    ax.text(0.008, 0.015, f"▼ {down}", transform=ax.transAxes, va="bottom",
            fontsize=NOTE_PT, color=TEXT_2)


def end_labels(ax, x, ys, names, frac=0.08):
    """Name each line at its right end, nudging two labels apart if they overlap."""
    ys = list(ys)
    lo, hi = ax.get_ylim()
    gap = frac * (hi - lo)
    if len(ys) == 2 and abs(ys[0] - ys[1]) < gap:
        mid, up = np.mean(ys), (1 if ys[0] >= ys[1] else -1)
        ys = [mid + up * gap / 2, mid - up * gap / 2]
    for y, name in zip(ys, names):
        ax.annotate(name, (x, y), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=15, color=TEXT, annotation_clip=False)


def overlay(t, a, b, names, colors, title, subtitle, xlabel, ylabel, path,
            up=None, down=None, xstep=1, ystep=10):
    """Two time series on one axis (e.g. Theia3D vs OpenCap), slide-sized."""
    fig, ax = plt.subplots(figsize=(13, 6.5), dpi=200)
    ax.plot(t, a, color=colors[0], lw=LINE_W, zorder=3, label=names[0])
    ax.plot(t, b, color=colors[1], lw=LINE_W, zorder=4, label=names[1])
    ax.axhline(0, color=TEXT_2, lw=1.0, zorder=2)
    style_axes(ax, xlabel, ylabel, xstep, ystep)
    ax.set_xlim(t[0], t[-1])
    if up:
        direction_labels(ax, up, down)
    end_labels(ax, t[-1], [a[-1], b[-1]], [n.split(" (")[0] for n in names])
    header(ax, title, subtitle)
    save(fig, path)


def save(fig, path):
    fig.savefig(path, bbox_inches="tight", pad_inches=0.25, facecolor="white")
    plt.close(fig)
