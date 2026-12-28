"""Tool registry: name -> (params model, function). Used by the API and by the LLM plan validator."""

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd
from pydantic import BaseModel

from app.analysis.descriptive import CorrelationParams, DescribeParams, correlation, describe
from app.analysis.did import DidParams, did
from app.analysis.dynamics import DynamicsParams, dynamics
from app.analysis.forecast import ForecastParams, forecast
from app.analysis.panel import PanelParams, panel
from app.analysis.profitability import ProfitabilityParams, profitability
from app.analysis.regression import OLSParams, ols
from app.analysis.timeseries import GrangerParams, UnitRootParams, granger, unit_root
from app.analysis.types import AnalysisResult
from app.analysis.vector_ar import (
    CointegrationParams,
    EngleGrangerParams,
    FevdParams,
    IrfParams,
    VarParams,
    cointegration,
    engle_granger,
    fevd,
    irf,
    var,
)


@dataclass(frozen=True)
class Tool:
    name: str
    params: type[BaseModel]
    run: Callable[[pd.DataFrame, BaseModel], AnalysisResult]
    description: str  # for the LLM planner (English or Uzbek; never shown as a result)
    planned: bool = True  # False: chosen by rule, not offered to the LLM planner


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool("describe", DescribeParams, describe, "descriptive statistics of columns"),
        Tool("dynamics", DynamicsParams, dynamics, "values of a period and change over time", planned=False),
        Tool("correlation", CorrelationParams, correlation, "pairwise correlation matrix with p-values"),
        Tool("ols", OLSParams, ols, "linear regression y ~ x (robust standard errors)"),
        Tool(
            "panel",
            PanelParams,
            panel,
            "panel regression: pooled, fixed effects, random effects, Hausman test",
        ),
        Tool(
            "forecast", ForecastParams, forecast, "time series forecast (ARIMA/ETS) with confidence interval"
        ),
        Tool(
            "unit_root",
            UnitRootParams,
            unit_root,
            "ADF unit root (stationarity) test of time series, levels and first differences",
        ),
        Tool(
            "granger",
            GrangerParams,
            granger,
            "Granger causality F test: do past values of x help predict y (both directions)",
        ),
        Tool(
            "var",
            VarParams,
            var,
            "VAR model of 2-6 series jointly: lag order by AIC/BIC, coefficients, stability (roots)",
        ),
        Tool(
            "irf",
            IrfParams,
            irf,
            "impulse responses from a VAR: how a shock to one series moves the others over time (with bands)",
        ),
        Tool(
            "cointegration",
            CointegrationParams,
            cointegration,
            "Johansen cointegration test (trace, max-eigenvalue): long-run relation of non-stationary series",
        ),
        Tool(
            "fevd",
            FevdParams,
            fevd,
            "VAR prognoz xatosi dispersiyasining dekompozitsiyasi (FEVD): har bir qator o‘zgarishining "
            "necha foizi qaysi qator zarbasi bilan tushuntiriladi, davrlar bo‘yicha",
        ),
        Tool(
            "engle_granger",
            EngleGrangerParams,
            engle_granger,
            "Engle–Granger ikki bosqichli kointegratsiya testi: aynan 2 ta nostatsionar qator orasida uzoq "
            "muddatli munosabat bormi (y = a + b·x qoldiqlariga ADF)",
        ),
        Tool(
            "did",
            DidParams,
            did,
            "farqlar farqi (difference-in-differences): siyosat yoki islohot ta’sirini baholash — tajriba va "
            "nazorat guruhini siyosatdan oldin va keyin solishtirish (treated = guruh belgisi 0/1, post = "
            "keyingi davr belgisi 0/1 yoki treatment_start = boshlanish yili)",
        ),
        Tool(
            "profitability",
            ProfitabilityParams,
            profitability,
            "korxona yoki xo‘jalik foydasi, zarari va rentabelligi (%), mahsulot/ekin (group) va yil "
            "(time) kesimida, xarajatlar tarkibi, zararsizlik nuqtasi. revenue — pul ko‘rinishidagi "
            "daromad (tushum, sotuv) ustuni, hosil yoki hajm EMAS; costs — BARCHA pul xarajati ustunlari "
            "ro‘yxati; area — maydon (ga); output — hosil yoki hajm (t, dona); fixed_costs — costs "
            "ichidagi doimiy xarajatlar ro‘yxati (ijara, amortizatsiya), output bilan. Savolda foyda, "
            "zarar, rentabellik, tannarx yoki xarajat tarkibi so‘ralsa — shu vosita",
        ),
    ]
}


def run_tool(name: str, df: pd.DataFrame, params: dict) -> AnalysisResult:
    tool = TOOLS[name]
    return tool.run(df, tool.params.model_validate(params))
