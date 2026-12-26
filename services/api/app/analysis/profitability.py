"""Profit, loss and profitability of one enterprise or farm (module B, micro analysis; ADR-025).

Plain accounting arithmetic in pandas, no model: every number a user or the LLM sees is computed here.

- total costs = the sum of the chosen cost columns (each row);
- profit = revenue − total costs (a negative profit is a loss);
- cost profitability (xarajat rentabelligi) = profit / total costs × 100;
- sales profitability (sotish rentabelligi, rentabellik normasi) = profit / revenue × 100;
- with an area column (ha): revenue, costs and profit per hectare; with an output column (t, pieces): unit
  cost (tannarx) = costs / output, average price = revenue / output, profit per unit;
- with fixed cost columns (a subset of the costs) and output: break-even output = fixed costs / (price −
  variable cost per unit) and the margin of safety = (output − break-even output) / output × 100.

Sums are taken over the rows of each level (total, product/crop, period): a ratio of sums, never a mean of
row ratios. Percentages are stored as percent (23.5 means 23.5%).
"""

from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from app.analysis.frame import numeric_frame, require_columns
from app.analysis.types import AnalysisError, AnalysisResult, Series, Table, clean_float

MAX_GROUPS = 60
MAX_PERIODS = 60
DOUBLE_COUNT_RTOL = 0.005

BASE_COLUMNS = [
    "revenue",
    "costs",
    "profit",
    "cost_profitability_pct",
    "sales_profitability_pct",
]
AREA_COLUMNS = ["area", "revenue_per_ha", "costs_per_ha", "profit_per_ha"]
OUTPUT_COLUMNS = ["output", "unit_cost", "price", "profit_per_unit"]


class ProfitabilityParams(BaseModel):
    revenue: str = Field(description="daromad (sotishdan tushum) ustuni")
    costs: list[str] = Field(
        min_length=1, max_length=20, description="xarajat ustunlari; jami xarajat — ularning yig‘indisi"
    )
    group: str | None = Field(default=None, description="mahsulot, ekin yoki bo‘lim ustuni (ixtiyoriy)")
    time: str | None = Field(default=None, description="yil yoki davr ustuni (ixtiyoriy)")
    area: str | None = Field(default=None, description="maydon ustuni, gektar (ixtiyoriy)")
    output: str | None = Field(default=None, description="ishlab chiqarish hajmi: tonna, dona (ixtiyoriy)")
    fixed_costs: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="doimiy xarajatlar (ijara, amortizatsiya…): zararsizlik nuqtasi uchun, output kerak",
    )


def param_problem(p: ProfitabilityParams) -> str | None:
    """Rules between parameters (Uzbek, also sent back to the LLM planner)."""
    if len(set(p.costs)) != len(p.costs):
        return "Xarajat ustunlari (costs) takrorlanmasin."
    if p.revenue in p.costs:
        return f"Daromad ustuni «{p.revenue}» xarajatlar (costs) ichida bo‘lmasin."
    roles = {"group": p.group, "time": p.time, "area": p.area, "output": p.output}
    for name, col in roles.items():
        if col and (col == p.revenue or col in p.costs):
            return f"«{name}» = «{col}» daromad yoki xarajat ustuni bo‘lmasin."
    picked = [c for c in roles.values() if c]
    if len(set(picked)) != len(picked):
        return "group, time, area va output turli ustunlar bo‘lishi kerak."
    extra = [c for c in p.fixed_costs if c not in p.costs]
    if extra:
        return f"Doimiy xarajatlar (fixed_costs) xarajatlar (costs) ichidan tanlanadi: {', '.join(extra)}."
    if p.fixed_costs and not p.output:
        return "Zararsizlik nuqtasi uchun ishlab chiqarish hajmi (output) ustuni kerak."
    return None


def _pct(num: float, den: float) -> float | None:
    return clean_float(num / den * 100) if den > 0 else None


def _ratio(num: float, den: float) -> float | None:
    return clean_float(num / den) if den > 0 else None


def _level(frame: pd.DataFrame, p: ProfitabilityParams) -> dict[str, float | None]:
    revenue = float(frame["_revenue"].sum())
    costs = float(frame["_costs"].sum())
    profit = revenue - costs
    out: dict[str, float | None] = {
        "revenue": clean_float(revenue),
        "costs": clean_float(costs),
        "profit": clean_float(profit),
        "cost_profitability_pct": _pct(profit, costs),
        "sales_profitability_pct": _pct(profit, revenue),
    }
    if p.area:
        area = float(frame[p.area].sum())
        out |= {
            "area": clean_float(area),
            "revenue_per_ha": _ratio(revenue, area),
            "costs_per_ha": _ratio(costs, area),
            "profit_per_ha": _ratio(profit, area),
        }
    if p.output:
        output = float(frame[p.output].sum())
        out |= {
            "output": clean_float(output),
            "unit_cost": _ratio(costs, output),
            "price": _ratio(revenue, output),
            "profit_per_unit": _ratio(profit, output),
        }
    return out


def _level_columns(p: ProfitabilityParams) -> list[str]:
    return BASE_COLUMNS + (AREA_COLUMNS if p.area else []) + (OUTPUT_COLUMNS if p.output else [])


def _break_even(frame: pd.DataFrame, p: ProfitabilityParams) -> list[Any] | None:
    output = float(frame[p.output].sum()) if p.output else 0.0
    if output <= 0:
        return None
    fixed = float(frame[p.fixed_costs].sum().sum())
    variable = float(frame["_costs"].sum()) - fixed
    price = float(frame["_revenue"].sum()) / output
    v_unit = variable / output
    margin = price - v_unit
    be = fixed / margin if margin > 0 else None
    safety = (output - be) / output * 100 if be is not None else None
    return [
        clean_float(fixed),
        clean_float(v_unit),
        clean_float(price),
        clean_float(margin),
        clean_float(be),
        clean_float(output),
        clean_float(safety),
    ]


def _first_to_last(rows: list[list[Any]], summary: dict[str, Any]) -> list[str]:
    """Revenue and cost growth from the first period to the last: answers «do costs grow faster than revenue?»
    with one computed comparison (real model, 2026-12-26 probe c, p4: the year-on-year columns alone left it
    saying the question could not be answered)."""
    first, last = rows[0], rows[-1]
    rev = _pct(last[1] - first[1], first[1]) if first[1] is not None and last[1] is not None else None
    cost = _pct(last[2] - first[2], first[2]) if first[2] is not None and last[2] is not None else None
    summary |= {k: v for k, v in (("revenue_change_pct", rev), ("costs_change_pct", cost)) if v is not None}
    if rev is None or cost is None:
        return []
    if round(cost, 2) == round(rev, 2):
        verdict = "xarajat va daromad bir xil sur’atda o‘zgargan"
    else:
        verdict = f"xarajat daromaddan {'tezroq' if cost > rev else 'sekinroq'} o‘sgan"
        if rev < 0 and cost < 0:
            verdict = f"xarajat daromaddan {'sekinroq' if cost > rev else 'tezroq'} kamaygan"
        elif rev < 0 or cost < 0:
            verdict = "daromad kamaygan, xarajat o‘sgan" if rev < 0 else "daromad o‘sgan, xarajat kamaygan"
    return [
        f"Birinchi davrdan ({first[0]}) oxirgisigacha ({last[0]}): daromad {rev:+.2f}%, "
        f"xarajat {cost:+.2f}% — {verdict}."
    ]


def _fmt(v: float | None) -> str:
    if v is None:
        return "—"
    if abs(v) >= 100 or float(v).is_integer():
        return f"{v:,.0f}".replace(",", " ")
    return f"{v:.4g}"


def _double_counted(data: pd.DataFrame, costs: list[str]) -> str | None:
    """A cost column equal (row by row) to the sum of the other cost columns: a total picked with parts."""
    if len(costs) < 3:
        return None
    for c in costs:
        others = data[[o for o in costs if o != c]].sum(axis=1)
        if data[c].abs().sum() > 0 and np.allclose(data[c], others, rtol=DOUBLE_COUNT_RTOL, atol=1e-9):
            return c
    return None


def profitability(df: pd.DataFrame, p: ProfitabilityParams) -> AnalysisResult:
    problem = param_problem(p)
    if problem:
        raise AnalysisError(problem)
    money = [p.revenue, *p.costs]
    sizes = [c for c in (p.area, p.output) if c]
    labels = [c for c in (p.group, p.time) if c]
    require_columns(df, money + sizes + labels)
    data = numeric_frame(df, money + sizes)
    for c in labels:
        data[c] = df[c]
    complete = data.dropna(subset=money + sizes + labels)
    dropped = len(data) - len(complete)
    if complete.empty:
        raise AnalysisError(
            "Bo‘sh qiymatlarsiz birorta ham qator qolmadi: daromad va xarajat ustunlarini tekshiring."
        )
    data = complete.copy()

    negative = [c for c in money + sizes if (data[c] < 0).any()]
    if negative:
        raise AnalysisError(
            f"Manfiy qiymat bor: {', '.join(negative)}. Daromad, xarajat, maydon va hajm manfiy bo‘lmaydi; "
            "qaytarilgan summa yoki tuzatish bo‘lsa, uni tegishli xarajatdan ayirib yozing."
        )
    doubled = _double_counted(data, p.costs)
    if doubled:
        raise AnalysisError(
            f"«{doubled}» ustuni boshqa xarajat ustunlari yig‘indisiga teng: u jami xarajat bo‘lsa, ikki "
            "marta hisoblanadi. Yo faqat shu ustunni, yo faqat tarkibiy xarajatlarni tanlang."
        )
    data["_revenue"] = data[p.revenue]
    data["_costs"] = data[p.costs].sum(axis=1)

    if p.group:
        data[p.group] = data[p.group].astype(str).str.strip()
    groups = list(dict.fromkeys(data[p.group])) if p.group else []
    if len(groups) > MAX_GROUPS:
        raise AnalysisError(
            f"«{p.group}» ustunida {len(groups)} ta qiymat bor (ko‘pi bilan {MAX_GROUPS}). Mahsulot yoki "
            "bo‘lim ustunini tanlang."
        )
    periods = sorted(data[p.time].unique().tolist()) if p.time else []
    if len(periods) > MAX_PERIODS:
        raise AnalysisError(f"«{p.time}» ustunida {len(periods)} ta davr bor (ko‘pi bilan {MAX_PERIODS}).")

    cols = _level_columns(p)
    total = _level(data, p)
    tables: list[Table] = []
    series: list[Series] = []
    notes: list[str] = [
        "Pul birligi — ustunlardagi birlik (so‘m, ming so‘m va h.k.): dastur uni o‘zgartirmaydi. "
        "Rentabellik foizda: xarajat rentabelligi = foyda / jami xarajat × 100, sotish rentabelligi = "
        "foyda / daromad × 100.",
        f"Jami xarajat = {' + '.join(f'«{c}»' for c in p.costs)}.",
    ]
    if dropped:
        notes.append(f"Bo‘sh qiymatli {dropped} ta qator hisobga olinmadi.")
    if not p.group and not p.time and len(data) > 1:
        notes.append(f"Mahsulot va davr ustuni tanlanmagan: {len(data)} ta qatorning yig‘indisi olindi.")

    summary: dict[str, Any] = {
        "revenue_total": total["revenue"],
        "costs_total": total["costs"],
        "profit_total": total["profit"],
        "cost_profitability_pct": total["cost_profitability_pct"],
        "sales_profitability_pct": total["sales_profitability_pct"],
        "rows": len(data),
    }
    for k in ("area", "profit_per_ha", "unit_cost", "price"):
        if k in total:
            summary[k if k != "area" else "area_total"] = total[k]

    if p.group:
        rows = []
        for g in groups:
            lv = _level(data[data[p.group] == g], p)
            rows.append([g, *(lv[c] for c in cols)])
        rows.sort(key=lambda r: -(r[3] if r[3] is not None else -np.inf))
        tables.append(Table(name="profitability_by_group", columns=["item", *cols], rows=rows))
        losses = [r for r in rows if r[3] is not None and r[3] < 0]
        summary |= {"groups": len(rows), "loss_groups": len(losses)}
        if losses:
            listed = ", ".join(f"«{r[0]}» ({_fmt(r[3])})" for r in losses)
            notes.append(f"Zarar ko‘rgan ({p.group}): {listed}.")
        else:
            notes.append(f"Barcha {len(rows)} ta «{p.group}» qiymati bo‘yicha zarar yo‘q.")
        series.append(Series(name="profit_by_group", x=[r[0] for r in rows], y=[r[3] for r in rows]))

    if p.time:
        rows = []
        prev: dict[str, float | None] | None = None
        for t in periods:
            lv = _level(data[data[p.time] == t], p)
            change = (
                clean_float(lv["profit"] - prev["profit"])
                if prev and lv["profit"] is not None and prev["profit"] is not None
                else None
            )
            rev_g = _pct(lv["revenue"] - prev["revenue"], prev["revenue"]) if prev else None
            cost_g = _pct(lv["costs"] - prev["costs"], prev["costs"]) if prev else None
            rows.append([_scalar(t), *(lv[c] for c in cols), change, rev_g, cost_g])
            prev = lv
        tables.append(
            Table(
                name="profitability_by_period",
                columns=["period", *cols, "profit_change", "revenue_growth_pct", "costs_growth_pct"],
                rows=rows,
            )
        )
        losses = [r for r in rows if r[3] is not None and r[3] < 0]
        summary |= {"periods": len(rows), "loss_periods": len(losses)}
        if losses:
            notes.append(f"Zarar bilan yakunlangan davrlar: {', '.join(str(r[0]) for r in losses)}.")
        if len(rows) >= 2:
            notes += _first_to_last(rows, summary)
        for name, idx in (("revenue", 1), ("costs", 2), ("profit", 3)):
            series.append(Series(name=f"{name}_by_period", x=[r[0] for r in rows], y=[r[idx] for r in rows]))

    if p.group and p.time:
        rows = []
        for g in groups:
            for t in periods:
                part = data[(data[p.group] == g) & (data[p.time] == t)]
                if part.empty:
                    continue
                lv = _level(part, p)
                rows.append([g, _scalar(t), *(lv[c] for c in BASE_COLUMNS)])
        tables.append(
            Table(name="profitability_by_group_period", columns=["item", "period", *BASE_COLUMNS], rows=rows)
        )
        losses = [r for r in rows if r[4] is not None and r[4] < 0]
        if losses:
            listed = ", ".join(f"«{r[0]}» {r[1]} ({_fmt(r[4])})" for r in losses)
            notes.append(f"Zarar ko‘rgan ({p.group} va davr bo‘yicha): {listed}.")

    cost_total = float(data["_costs"].sum())
    structure = sorted(
        ([c, clean_float(float(data[c].sum())), _pct(float(data[c].sum()), cost_total)] for c in p.costs),
        key=lambda r: -(r[1] or 0),
    )
    tables.append(Table(name="cost_structure", columns=["cost", "amount", "share_pct"], rows=structure))
    if len(p.costs) > 1 and structure[0][2] is not None:
        notes.append(
            f"Eng katta xarajat moddasi — «{structure[0][0]}»: jami xarajatning {_fmt(structure[0][2])}%."
        )
    if p.group and len(p.costs) > 1:
        rows = []
        for g in groups:
            part = data[data[p.group] == g]
            g_total = float(part["_costs"].sum())
            for c in p.costs:
                rows.append([g, c, clean_float(float(part[c].sum())), _pct(float(part[c].sum()), g_total)])
        tables.append(
            Table(name="cost_structure_by_group", columns=["item", "cost", "amount", "share_pct"], rows=rows)
        )

    if p.fixed_costs:
        be_cols = [
            "fixed_costs",
            "variable_cost_per_unit",
            "price",
            "contribution_margin_per_unit",
            "break_even_output",
            "actual_output",
            "safety_margin_pct",
        ]
        # the current position: with a time column, the last period only (sums over years would mix them)
        base = data[data[p.time] == periods[-1]] if p.time else data
        levels = [(g, base[base[p.group] == g]) for g in groups] if p.group else [("jami", base)]
        rows = []
        for name, part in levels:
            be = _break_even(part, p)
            if be is not None:
                rows.append([name, *be])
                if be[4] is None:
                    notes.append(
                        f"«{name}»: narx birlik o‘zgaruvchan xarajatidan yuqori emas — har bir birlik "
                        "zarar bilan sotilmoqda, zararsizlik nuqtasi yo‘q."
                    )
        tables.append(Table(name="break_even", columns=["level", *be_cols], rows=rows))
        notes.append(
            f"Doimiy xarajatlar: {', '.join(f'«{c}»' for c in p.fixed_costs)}; qolganlari o‘zgaruvchan deb "
            "olindi (hajmga mutanosib). Zararsizlik nuqtasi shu taxminga bog‘liq."
            + (
                f" Zararsizlik nuqtasi oxirgi davr ({_scalar(periods[-1])}) bo‘yicha hisoblandi."
                if p.time
                else ""
            )
        )

    if p.area and p.time and len(periods) > 1:
        notes.append(
            f"Mahsulot va jami qatorlarida maydon {len(periods)} ta davr bo‘yicha qo‘shilgan "
            "(gektar × davr): 1 gektar hisobiga ko‘rsatkichlar — bir davrga o‘rtacha."
        )
    if p.area and (total.get("area") or 0) <= 0:
        notes.append(f"«{p.area}» yig‘indisi 0: 1 gektar hisobiga ko‘rsatkichlar hisoblanmadi.")
    if p.output and (total.get("output") or 0) <= 0:
        notes.append(f"«{p.output}» yig‘indisi 0: birlik hisobiga ko‘rsatkichlar hisoblanmadi.")
    if total["costs"] == 0:
        notes.append("Jami xarajat 0: xarajat rentabelligi hisoblanmadi.")

    return AnalysisResult(
        tool="profitability",
        summary={k: v for k, v in summary.items() if v is not None},
        tables=tables,
        series=series,
        notes=notes,
        n_obs=len(data),
        dropped_rows=dropped,
    )


def _scalar(v: Any) -> Any:
    """Period labels as plain JSON values (numpy ints/floats → int/float; whole floats → int)."""
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v if isinstance(v, int | float) else str(v)
