"""Server-side charts (matplotlib: SVG for the web, PNG for DOCX) drawn only from a stored AnalysisResult
(+ the dataset for scatter).

The same figure is used by the DOCX report (stage 4), so a chart in the UI and in a report is identical.
Static images: light surface, validated categorical slots 1–3, blue↔gray↔red diverging scale; identity is
never colour-only (legend + direct labels), and the result tables in the UI are the table view.
"""

import io
import math
from collections.abc import Callable
from typing import Any, Literal

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator, ScalarFormatter  # noqa: E402

from app.analysis.types import AnalysisResult, Table  # noqa: E402

TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e5e5e5"
SURFACE = "#ffffff"
SERIES = ["#257de0", "#f47230", "#00b894"]  # slots 1–3 (validated all-pairs, light)
DIVERGING = LinearSegmentedColormap.from_list("econoai_div", ["#1757ac", "#efefef", "#dc3c3d"])
MODEL_LABELS = {"pooled": "Pooled OLS", "fe": "Fixed effects", "re": "Random effects"}

matplotlib.rcParams.update(
    {
        "svg.fonttype": "none",  # keep text as text (selectable, small files)
        "svg.hashsalt": "econoai",  # deterministic element ids
        "font.family": "sans-serif",
        "font.size": 10,
        "text.color": TEXT,
        "axes.labelcolor": TEXT_2,
        "axes.edgecolor": GRID,
        "xtick.color": TEXT_2,
        "ytick.color": TEXT_2,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


ChartFormat = Literal["svg", "png"]


class NoChart(Exception):
    """This result has nothing to draw (e.g. descriptive statistics)."""


def _figure(width: float = 7.5, height: float = 4.2) -> tuple[Figure, Any]:
    fig = Figure(figsize=(width, height), facecolor=SURFACE)
    ax = fig.add_subplot()
    ax.set_facecolor(SURFACE)
    ax.grid(True, axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _readable_units(ax: Any) -> None:
    """Large values as «150» with «mlrd» in the axis label, not «1.5» with a «1e11» in the corner."""
    for axis in (ax.xaxis, ax.yaxis):
        if not isinstance(axis.get_major_formatter(), ScalarFormatter) or axis.get_scale() != "linear":
            continue
        top = max(abs(v) for v in axis.get_view_interval())
        unit = next((u for u in ((1e12, "trln"), (1e9, "mlrd"), (1e6, "mln")) if top >= u[0]), None)
        if unit is None:
            continue
        size, name = unit
        axis.set_major_formatter(FuncFormatter(lambda v, _pos, size=size: f"{v / size:g}"))
        label = axis.get_label_text()
        axis.set_label_text(f"{label}, {name}" if label else name)


def _encode(fig: Figure, fmt: ChartFormat) -> bytes:
    for ax in fig.axes:
        _readable_units(ax)
    fig.tight_layout()
    buf = io.BytesIO()
    if fmt == "png":  # raster for DOCX reports: same figure, 200 dpi
        fig.savefig(buf, format="png", dpi=200, metadata={"Software": "EconoAI"})
    else:
        fig.savefig(buf, format="svg", metadata={"Date": None, "Creator": "EconoAI"})
    return buf.getvalue()


def _table(r: AnalysisResult, name: str) -> Table | None:
    return next((t for t in r.tables if t.name == name), None)


def _num(v: Any) -> float:
    return float("nan") if v is None else float(v)


def _tick_positions(n: int, max_ticks: int = 12) -> list[int]:
    step = max(1, math.ceil(n / max_ticks))
    return list(range(0, n, step))


def forecast_chart(r: AnalysisResult) -> Figure:
    hist = next((s for s in r.series if s.name == "history"), None)
    fc = next((s for s in r.series if s.name == "forecast"), None)
    if hist is None or fc is None:
        raise NoChart
    labels = [str(x) for x in hist.x] + [str(x) for x in fc.x]
    xh = np.arange(len(hist.x))
    xf = np.arange(len(hist.x), len(labels))
    fig, ax = _figure()
    conf = r.summary.get("confidence") or 0.95
    ax.fill_between(
        xf,
        [_num(v) for v in fc.lower or []],
        [_num(v) for v in fc.upper or []],
        color=SERIES[1],
        alpha=0.18,
        linewidth=0,
        label=f"{round(conf * 100)}% ishonch oralig‘i",
    )
    ax.plot(xh, [_num(v) for v in hist.y], color=SERIES[0], linewidth=2, label="Haqiqiy qiymatlar")
    # connect the last observed point to the first forecast so the line reads as continuous
    ax.plot(
        np.concatenate([[xh[-1]], xf]),
        [_num(hist.y[-1])] + [_num(v) for v in fc.y],
        color=SERIES[1],
        linewidth=2,
        linestyle="--",
        marker="o",
        markersize=4,
        label=f"Prognoz — {r.summary.get('model', '')}",
    )
    ax.axvline(xh[-1], color=TEXT_2, linewidth=0.8, linestyle=":")
    ticks = _tick_positions(len(labels))
    ax.set_xticks(ticks, [labels[i] for i in ticks], rotation=0 if len(labels) <= 14 else 45)
    ax.legend(frameon=False, loc="best", fontsize=9)
    ax.set_title("Prognoz va ishonch oralig‘i", loc="left", fontsize=11, color=TEXT)
    return fig


def coefficient_chart(r: AnalysisResult) -> Figure:
    tables = [t for t in r.tables if t.name.startswith("coefficients")]
    if not tables:
        raise NoChart
    terms = [row[0] for row in tables[0].rows if row[0] != "const"]
    if not terms:
        raise NoChart
    fig, ax = _figure(height=max(2.6, 0.55 * len(terms) * max(1, len(tables)) + 1.2))
    ax.grid(False)
    ax.grid(True, axis="x", color=GRID, linewidth=0.8)
    offsets = np.linspace(-0.25, 0.25, len(tables)) if len(tables) > 1 else [0.0]
    for i, (t, off) in enumerate(zip(tables, offsets, strict=True)):
        rows = {row[0]: row for row in t.rows}
        kind = t.name.removeprefix("coefficients").lstrip("_") or "ols"
        ys, coefs, lows, highs = [], [], [], []
        for j, term in enumerate(terms):
            row = rows.get(term)
            if row is None:
                continue
            ys.append(j + off)
            coefs.append(_num(row[1]))
            lows.append(_num(row[5]))
            highs.append(_num(row[6]))
        color = SERIES[i % len(SERIES)]
        ax.hlines(ys, lows, highs, color=color, linewidth=2)
        ax.plot(
            coefs,
            ys,
            "o",
            color=color,
            markersize=8,
            markeredgecolor=SURFACE,
            markeredgewidth=2,
            label=MODEL_LABELS.get(kind, "OLS"),
        )
    ax.axvline(0, color=TEXT_2, linewidth=1)
    ax.set_yticks(range(len(terms)), terms)
    ax.invert_yaxis()
    ax.set_xlabel("Koeffitsient va 95% ishonch oralig‘i")
    if len(tables) > 1:
        ax.legend(frameon=False, fontsize=9, loc="best")
    ax.set_title("Regressiya koeffitsientlari", loc="left", fontsize=11, color=TEXT)
    return fig


def scatter_chart(r: AnalysisResult, params: dict[str, Any], frame: pd.DataFrame) -> Figure:
    """y vs the single regressor with the fitted line from the stored coefficients."""
    x_name, y_name = params["x"][0], params["y"]
    coefs = {
        row[0]: row[1] for row in (_table(r, "coefficients") or Table(name="", columns=[], rows=[])).rows
    }
    data = frame[[x_name, y_name]].apply(pd.to_numeric, errors="coerce").dropna()
    if data.empty or x_name not in coefs:
        raise NoChart
    y = np.log(data[y_name]) if params.get("log_y") else data[y_name]
    fig, ax = _figure()
    ax.grid(True, axis="both", color=GRID, linewidth=0.8)
    ax.scatter(data[x_name], y, s=36, color=SERIES[0], edgecolors=SURFACE, linewidths=1.5, label="Kuzatuvlar")
    xs = np.linspace(data[x_name].min(), data[x_name].max(), 50)
    ax.plot(
        xs,
        (coefs.get("const") or 0.0) + coefs[x_name] * xs,
        color=SERIES[1],
        linewidth=2,
        label="OLS chizig‘i",
    )
    ax.set_xlabel(x_name)
    ax.set_ylabel(f"log({y_name})" if params.get("log_y") else y_name)
    ax.legend(frameon=False, fontsize=9, loc="best")
    ax.set_title(f"{y_name} va {x_name}", loc="left", fontsize=11, color=TEXT)
    return fig


def correlation_chart(r: AnalysisResult) -> Figure:
    t = _table(r, "correlation")
    if t is None:
        raise NoChart
    names = [row[0] for row in t.rows]
    m = np.array([[_num(v) for v in row[1:]] for row in t.rows])
    n = len(names)
    size = min(9.0, 2.2 + 0.6 * n)
    fig, ax = _figure(width=size + 1.2, height=size)
    ax.grid(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_visible(False)
    im = ax.imshow(m, cmap=DIVERGING, vmin=-1, vmax=1)
    ax.set_xticks(range(n), names, rotation=45, ha="right")
    ax.set_yticks(range(n), names)
    if n <= 10:
        for i in range(n):
            for j in range(n):
                if not math.isnan(m[i, j]):
                    ax.text(
                        j,
                        i,
                        f"{m[i, j]:.2f}",
                        ha="center",
                        va="center",
                        fontsize=8,
                        color=SURFACE if abs(m[i, j]) > 0.6 else TEXT,
                    )
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cb.outline.set_visible(False)
    ax.set_title("Korrelyatsiya matritsasi", loc="left", fontsize=11, color=TEXT)
    return fig


IRF_MAX_PANELS = 12


def irf_chart(r: AnalysisResult, fevd: bool = False) -> Figure:
    """One small panel per impulse → response pair: response line, asymptotic band, zero line.

    FEVD (`fevd=True`) uses the same panels: the variance share of the response due to the shock (0–1, no
    band), by forecast horizon."""
    pairs = [s for s in r.series if " → " in s.name]
    if not pairs:
        raise NoChart
    shown = pairs[:IRF_MAX_PANELS]
    ncols = min(3, len(shown))
    nrows = math.ceil(len(shown) / ncols)
    fig = Figure(figsize=(7.5, 0.5 + 2.1 * nrows), facecolor=SURFACE)
    axes = fig.subplots(nrows, ncols, squeeze=False)
    conf = r.summary.get("confidence") or 0.95
    for k, ax in enumerate(axes.flat):
        if k >= len(shown):
            ax.set_visible(False)
            continue
        s = shown[k]
        x = np.asarray(s.x, dtype=float)
        ax.set_facecolor(SURFACE)
        ax.grid(True, axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        if s.lower and s.upper:
            ax.fill_between(
                x,
                [_num(v) for v in s.lower],
                [_num(v) for v in s.upper],
                color=SERIES[0],
                alpha=0.18,
                linewidth=0,
                label=f"{round(conf * 100)}% ishonch oralig‘i",
            )
        ax.plot(x, [_num(v) for v in s.y], color=SERIES[0], linewidth=2, label="Ulush" if fevd else "Javob")
        ax.axhline(0, color=TEXT_2, linewidth=0.8)
        if fevd:
            ax.set_ylim(0, 1.05)
        ax.set_title(s.name, loc="left", fontsize=9, color=TEXT)
        ax.tick_params(labelsize=8)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    if not fevd:
        axes.flat[0].legend(frameon=False, fontsize=8, loc="best")
    title = (
        "Prognoz xatosi dispersiyasi ulushlari (zarba → qator)"
        if fevd
        else "Impuls javoblari (ortogonallashtirilgan)"
    )
    if len(pairs) > len(shown):
        title += f" — dastlabki {len(shown)} juftlik"
    fig.suptitle(title, x=0.01, ha="left", fontsize=11, color=TEXT)
    fig.supxlabel("Prognoz gorizonti (davr)" if fevd else "Zarbadan keyingi davr", fontsize=9, color=TEXT_2)
    return fig


def did_chart(r: AnalysisResult) -> Figure:
    """Difference-in-differences: mean outcome of the treated and control groups by period, with a line at
    the first post-policy period (parallel trends are judged on the periods before it)."""
    groups = [s for s in r.series if s.name in ("Tajriba guruhi", "Nazorat guruhi")]
    if len(groups) != 2:
        raise NoChart
    fig, ax = _figure()
    for s, color in zip(groups, SERIES, strict=False):
        x = np.asarray(s.x, dtype=float)
        y = [_num(v) for v in s.y]
        ax.plot(x, y, color=color, linewidth=2, marker="o", markersize=3.5, label=s.name)
        last = next((i for i in range(len(y) - 1, -1, -1) if not math.isnan(y[i])), None)
        if last is not None:
            ax.annotate(
                s.name,
                (x[last], y[last]),
                xytext=(6, 0),
                textcoords="offset points",
                fontsize=8,
                color=color,
                va="center",
            )
    means = _table(r, "group_means")
    if means is not None:
        post = [row[0] for row in means.rows if row[1] == "keyin"]
        if post:
            ax.axvline(float(post[0]), color=TEXT_2, linewidth=0.9, linestyle="--")
            ax.annotate(
                "siyosat boshlanishi",
                (float(post[0]), 1),
                xycoords=("data", "axes fraction"),
                xytext=(4, -10),
                textcoords="offset points",
                fontsize=8,
                color=TEXT_2,
            )
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.legend(frameon=False, fontsize=8, loc="best")
    ax.set_title("Guruhlar o‘rtachasi davrlar bo‘yicha (farqlar farqi)", loc="left", fontsize=11, color=TEXT)
    ax.set_xlabel("Davr")
    return fig


LOSS = "#dc3c3d"  # the red pole of the diverging scale: a loss, always also signed and labelled


def _signed_bars(ax: Any, labels: list[str], values: list[float], horizontal: bool) -> None:
    colors = [LOSS if v < 0 else SERIES[0] for v in values]
    pos = np.arange(len(labels))
    bars = (ax.barh if horizontal else ax.bar)(pos, values, color=colors, edgecolor=SURFACE, linewidth=2)
    for bar, v in zip(bars, values, strict=True):
        text = f"{v:,.0f}".replace(",", " ") if abs(v) >= 100 else f"{v:.3g}"
        if horizontal:
            ax.annotate(
                text,
                (v, bar.get_y() + bar.get_height() / 2),
                xytext=(4 if v >= 0 else -4, 0),
                textcoords="offset points",
                ha="left" if v >= 0 else "right",
                va="center",
                fontsize=8,
                color=TEXT,
            )
        else:
            ax.annotate(
                text,
                (bar.get_x() + bar.get_width() / 2, v),
                xytext=(0, 3 if v >= 0 else -3),
                textcoords="offset points",
                ha="center",
                va="bottom" if v >= 0 else "top",
                fontsize=8,
                color=TEXT,
            )
    if horizontal:
        ax.set_yticks(pos, labels)
        ax.invert_yaxis()
        ax.axvline(0, color=TEXT_2, linewidth=1)
    else:
        ticks = _tick_positions(len(labels))
        ax.set_xticks([pos[i] for i in ticks], [labels[i] for i in ticks])
        ax.axhline(0, color=TEXT_2, linewidth=1)
    if any(v < 0 for v in values):
        ax.legend(
            handles=[Patch(color=SERIES[0], label="Foyda"), Patch(color=LOSS, label="Zarar")],
            frameon=False,
            fontsize=8,
            loc="best",
        )


def profitability_chart(r: AnalysisResult) -> Figure:
    """Profit (loss) by product/crop, else by period, else the cost structure (shares of total costs)."""
    by_group = _table(r, "profitability_by_group")
    by_period = _table(r, "profitability_by_period")
    for table, title, horizontal in (
        (by_group, "Foyda (zarar) mahsulotlar bo‘yicha", True),
        (by_period, "Foyda (zarar) davrlar bo‘yicha", False),
    ):
        if table is None:
            continue
        rows = [row for row in table.rows if row[3] is not None]
        if not rows:
            continue
        labels = [str(row[0]) for row in rows]
        height = max(2.6, 0.5 * len(rows) + 1.4) if horizontal else 4.2
        fig, ax = _figure(height=height)
        if horizontal:
            ax.grid(False)
            ax.grid(True, axis="x", color=GRID, linewidth=0.8)
        _signed_bars(ax, labels, [float(row[3]) for row in rows], horizontal)
        ax.set_title(title, loc="left", fontsize=11, color=TEXT)
        return fig
    structure = _table(r, "cost_structure")
    if structure is None or len(structure.rows) < 2:
        raise NoChart
    rows = [row for row in structure.rows if row[2] is not None]
    fig, ax = _figure(height=max(2.6, 0.5 * len(rows) + 1.4))
    ax.grid(False)
    ax.grid(True, axis="x", color=GRID, linewidth=0.8)
    pos = np.arange(len(rows))
    bars = ax.barh(pos, [float(row[2]) for row in rows], color=SERIES[0], edgecolor=SURFACE, linewidth=2)
    for bar, row in zip(bars, rows, strict=True):
        ax.annotate(
            f"{float(row[2]):.1f}%",
            (bar.get_width(), bar.get_y() + bar.get_height() / 2),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            fontsize=8,
            color=TEXT,
        )
    ax.set_yticks(pos, [str(row[0]) for row in rows])
    ax.invert_yaxis()
    ax.set_xlabel("Jami xarajatdagi ulush, %")
    ax.set_title("Xarajatlar tarkibi", loc="left", fontsize=11, color=TEXT)
    return fig


def dynamics_chart(r: AnalysisResult, params: dict[str, Any]) -> Figure:
    """One line per column. Columns in different units, or more of them than there are colours, get a panel
    each: never two scales on one plot."""
    if not r.series or max(len(s.x) for s in r.series) < 2:
        raise NoChart
    periods = sorted({x for s in r.series for x in s.x})
    together = 1 < len(r.series) <= len(SERIES) and bool(params.get("same_unit"))
    n = 1 if together else len(r.series)
    fig = Figure(figsize=(7.5, 4.2 if n == 1 else 2.3 * n + 0.6), facecolor=SURFACE)
    axes = np.atleast_1d(fig.subplots(n, 1, sharex=True))
    for i, s in enumerate(r.series):
        ax = axes[0] if together else axes[i]
        values = dict(zip(s.x, s.y, strict=True))
        ax.plot(
            range(len(periods)),
            [_num(values.get(x)) for x in periods],
            color=SERIES[i if together else 0],
            linewidth=2,
            marker="o",
            markersize=4,
            label=s.name,
        )
        if not together:
            ax.set_title(s.name, loc="left", fontsize=11, color=TEXT)
    for ax in axes:
        ax.set_facecolor(SURFACE)
        ax.grid(True, axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
    if together:
        axes[0].legend(frameon=False, loc="best", fontsize=9)
        axes[0].set_title("Ko‘rsatkich dinamikasi", loc="left", fontsize=11, color=TEXT)
    ticks = _tick_positions(len(periods))
    axes[-1].set_xticks(ticks, [str(periods[i]) for i in ticks], rotation=0 if len(ticks) <= 14 else 45)
    return fig


def build_figure(
    tool: str, result: dict[str, Any], params: dict[str, Any], load_frame: Callable[[], pd.DataFrame]
) -> Figure:
    r = AnalysisResult.model_validate(result)
    if tool == "dynamics":
        return dynamics_chart(r, params)
    if tool == "forecast":
        return forecast_chart(r)
    if tool == "correlation":
        return correlation_chart(r)
    if tool == "ols":
        if len(params.get("x", [])) == 1:
            return scatter_chart(r, params, load_frame())
        return coefficient_chart(r)
    if tool == "panel":
        return coefficient_chart(r)
    if tool == "irf":
        return irf_chart(r)
    if tool == "fevd":
        return irf_chart(r, fevd=True)
    if tool == "did":
        return did_chart(r)
    if tool == "profitability":
        return profitability_chart(r)
    raise NoChart


def render_chart(
    tool: str,
    result: dict[str, Any],
    params: dict[str, Any],
    load_frame: Callable[[], pd.DataFrame],
    fmt: ChartFormat = "svg",
) -> bytes:
    """SVG (web) or PNG (DOCX) bytes for a stored run; raises NoChart when the tool has no chart."""
    return _encode(build_figure(tool, result, params, load_frame), fmt)


def has_chart(tool: str) -> bool:
    return tool in {
        "dynamics",
        "forecast",
        "correlation",
        "ols",
        "panel",
        "irf",
        "fevd",
        "did",
        "profitability",
    }
