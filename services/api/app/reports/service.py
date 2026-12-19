"""Resolve a ReportSpec against the user's stored runs, datasets and saved works, then build the DOCX."""

import importlib.metadata
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.analysis.charts import NoChart, has_chart, render_chart
from app.analysis.runs import RunError, get_owned_run
from app.analysis.types import AnalysisResult
from app.datasets.service import load_frame
from app.db.models import AnalysisRun, Dataset
from app.references import service as library
from app.references.model import Name, Reference
from app.references.styles import Formatted, Style, format_reference, sort_key
from app.reports import labels as L
from app.reports.docx_builder import build_docx
from app.reports.spec import MAX_RUN_SECTIONS, ReportData, ReportSpec, RunBlock, RunSection, TextBlock

WDI_URL = "https://databank.worldbank.org/source/world-development-indicators"

STATSMODELS = Reference(
    type="chapter",
    title="Statsmodels: Econometric and Statistical Modeling with Python",
    authors=[Name(family="Seabold", given="Skipper"), Name(family="Perktold", given="Josef")],
    year=2010,
    container="Proceedings of the 9th Python in Science Conference",
    pages="92-96",
    publisher="SciPy",
    doi="10.25080/majora-92bf1922-011",
)


class ReportError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _version(pkg: str) -> str | None:
    try:
        return importlib.metadata.version(pkg)
    except importlib.metadata.PackageNotFoundError:
        return None


def linearmodels_reference() -> Reference:
    version = _version("linearmodels")
    return Reference(
        type="other",
        title="linearmodels" + (f" (Version {version})" if version else ""),
        authors=[Name(family="Sheppard", given="Kevin")],
        medium="Computer software",
        url="https://github.com/bashtage/linearmodels",
    )


def worldbank_reference(retrieved: list[str]) -> Reference:
    latest = max(retrieved) if retrieved else datetime.now(UTC).date().isoformat()
    return Reference(
        type="dataset",
        title="World Development Indicators",
        organization="World Bank",
        year=int(latest[:4]),
        publisher="World Bank",
        place="Washington, DC",
        medium="Data set",
        url=WDI_URL,
        accessed=latest[:10],
    )


def _chart_name(tool: str, params: dict[str, Any]) -> str:
    if tool == "ols":
        return L.CHART_NAMES["ols_scatter" if len(params.get("x", [])) == 1 else "coefficients"]
    if tool == "panel":
        return L.CHART_NAMES["coefficients"]
    return L.CHART_NAMES.get(tool, L.TOOLS.get(tool, tool))


def _in_text(ref: Reference, number: int, style: Style) -> str:
    if style == "gost":
        return f"[{number}]"
    lead = ref.authors[0].family if ref.authors else (ref.organization or ref.title)
    return f"({lead}, {ref.year or 'n.d.'})"


def build_report(db: Session, user_id: int, spec: ReportSpec, today: date | None = None) -> bytes:
    run_sections = [s for s in spec.sections if isinstance(s, RunSection)]
    if len(run_sections) > MAX_RUN_SECTIONS:
        limit = f"Bitta hisobotda eng ko‘pi {MAX_RUN_SECTIONS} ta tahlil natijasi bo‘lishi mumkin."
        raise ReportError(422, limit)
    runs: dict[int, AnalysisRun] = {}
    datasets: dict[Any, Dataset] = {}
    for s in run_sections:
        try:
            run = get_owned_run(db, user_id, s.run_id)
        except RunError as e:
            raise ReportError(404, f"Tahlil natijasi topilmadi: #{s.run_id}.") from e
        if run.result is None:
            raise ReportError(422, f"Tahlil natijasi #{s.run_id} hisoblanmagan.")
        runs[run.id] = run
        ds = db.get(Dataset, run.dataset_id)
        if ds is None or ds.user_id != user_id:
            raise ReportError(404, f"Tahlil #{s.run_id} uchun ma’lumotlar to‘plami topilmadi.")
        datasets[ds.id] = ds
    try:
        saved = library.get_many(db, user_id, list(dict.fromkeys(spec.references)))
    except library.LibraryError as e:
        raise ReportError(e.status, e.detail) from e

    # Reference list: chosen works + data source + software actually used.
    refs: list[Reference] = [library.reference_of(r) for r in saved]
    wb_dates = [
        str((d.provenance or {}).get("retrieved_at", ""))[:10]
        for d in datasets.values()
        if d.source == "worldbank"
    ]
    wb_ref = worldbank_reference([x for x in wb_dates if x]) if wb_dates else None
    if wb_ref:
        refs.append(wb_ref)
    tools = {r.tool for r in runs.values()}
    if spec.include_software and tools & {"ols", "forecast"}:
        refs.append(STATSMODELS)
    if spec.include_software and "panel" in tools:
        refs.append(linearmodels_reference())
    refs = _dedupe(refs)
    refs.sort(key=sort_key)
    formatted: list[Formatted] = [format_reference(r, spec.style) for r in refs]
    wb_cite = _in_text(wb_ref, refs.index(wb_ref) + 1, spec.style) if wb_ref else None

    blocks: list[TextBlock | RunBlock] = []
    for s in spec.sections:
        if not isinstance(s, RunSection):
            blocks.append(TextBlock(heading=s.heading.strip(), body=s.body))
            continue
        run = runs[s.run_id]
        ds = datasets[run.dataset_id]
        chart = None
        if has_chart(run.tool):
            try:
                chart = render_chart(run.tool, run.result, run.params, lambda ds=ds: load_frame(ds), "png")
            except NoChart:
                chart = None
        blocks.append(
            RunBlock(
                heading=s.heading.strip() or f"{L.TOOLS.get(run.tool, run.tool)}: {ds.title}",
                tool=run.tool,
                params=run.params,
                result=AnalysisResult.model_validate(run.result),
                dataset_title=ds.title,
                dataset_source=ds.source,
                dataset_rows=ds.rows,
                dataset_filename=ds.filename,
                provenance=ds.provenance,
                chart_png=chart,
                chart_name=_chart_name(run.tool, run.params) if chart else None,
                interpretation=run.interpretation if s.include_interpretation else None,
                interpretation_meta=run.interpretation_meta,
                citation=wb_cite if ds.source == "worldbank" else None,
            )
        )
    data = ReportData(
        title=spec.title.strip(),
        author=spec.author.strip(),
        style=spec.style,
        created=today or datetime.now(UTC).date(),
        blocks=blocks,
        references=formatted,
    )
    return build_docx(data)


def _dedupe(refs: list[Reference]) -> list[Reference]:
    seen: set[str] = set()
    out = []
    for r in refs:
        key = f"doi:{r.doi}" if r.doi else f"t:{r.title.casefold()}|{r.year}"
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out
