"""Resolve a ReportSpec against the user's stored runs, datasets and saved works, then build the DOCX."""

import importlib.metadata
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.analysis.charts import NoChart, has_chart, render_chart
from app.analysis.runs import RunError, get_owned_run
from app.analysis.types import AnalysisResult
from app.datasets.declared_source import SIAT_PUBLISHER, SIAT_TITLE, SIAT_URL
from app.datasets.service import load_frame
from app.datasources.imf import DATASET_URL as IMF_DATASET_URL
from app.datasources.imf import PUBLISHER as IMF_PUBLISHER
from app.datasources.imf import TITLE as IMF_TITLE
from app.db.models import AnalysisRun, Dataset
from app.references import review as review_mod
from app.references import service as library
from app.references.model import Name, Reference
from app.references.styles import Formatted, Style, apa_in_text, format_reference, sort_key
from app.reports import labels as L
from app.reports.docx_builder import build_docx
from app.reports.spec import (
    MAX_RUN_SECTIONS,
    AnswerBlock,
    AnswerSection,
    ReportData,
    ReportSpec,
    ResearchBlock,
    ResearchPart,
    ResearchSection,
    ReviewBlock,
    ReviewSection,
    RunBlock,
    RunSection,
    TextBlock,
    TextSection,
)
from app.research.deep import checks as deep_checks
from app.research.deep import runs as deep_runs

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


# Analysis tools computed with statsmodels (regression, ARIMA/ETS, ADF, Granger, VAR/IRF, Johansen) and with
# linearmodels.
STATSMODELS_TOOLS = frozenset({"ols", "forecast", "unit_root", "granger", "var", "irf", "cointegration"})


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


def worldbank_provenance(ds: Dataset) -> dict | None:
    """Provenance of the World Bank data in a dataset: all of it, or one part of a table that the chat joined
    from World Bank and SIAT (ADR-029; stored as SIAT with both originals under `sources`)."""
    prov = ds.provenance or {}
    if ds.source == "worldbank":
        return prov
    return (prov.get("sources") or {}).get("worldbank")


def is_siat(ds: Dataset) -> bool:
    """A dataset whose file declared SIAT (CC BY 4.0) as its source (app/datasets/declared_source.py)."""
    return (ds.provenance or {}).get("source") == "siat"


def siat_reference(retrieved: list[str]) -> Reference:
    """SIAT portal as a data set. Year/accessed come from the file's retrieval date; without one: n.d."""
    latest = max(retrieved) if retrieved else None
    return Reference(
        type="dataset",
        title=SIAT_TITLE,
        organization=SIAT_PUBLISHER,
        year=int(latest[:4]) if latest else None,
        publisher=SIAT_PUBLISHER,
        place="Toshkent",
        medium="Data set",
        url=SIAT_URL,
        accessed=latest[:10] if latest else None,
    )


def is_imf(ds: Dataset) -> bool:
    """A dataset imported through the IMF WEO connector (ADR-021)."""
    return (ds.provenance or {}).get("source") == "imf"


def imf_reference(retrieved: list[str]) -> Reference:
    """IMF WEO as a data set, as the IMF suggests citing it (database, link, access date)."""
    latest = max(retrieved) if retrieved else datetime.now(UTC).date().isoformat()
    return Reference(
        type="dataset",
        title=IMF_TITLE,
        organization=IMF_PUBLISHER,
        year=int(latest[:4]),
        publisher=IMF_PUBLISHER,
        place="Washington, DC",
        medium="Data set",
        url=IMF_DATASET_URL,
        accessed=latest[:10],
    )


def _chart_name(tool: str, params: dict[str, Any]) -> str:
    if tool == "ols":
        return L.CHART_NAMES["ols_scatter" if len(params.get("x", [])) == 1 else "coefficients"]
    if tool == "panel":
        return L.CHART_NAMES["coefficients"]
    if tool == "profitability":
        key = "group" if params.get("group") else "period" if params.get("time") else "costs"
        return L.CHART_NAMES[f"profitability_{key}"]
    return L.CHART_NAMES.get(tool, L.TOOLS.get(tool, tool))


def _in_text(ref: Reference, number: int, style: Style) -> str:
    return f"[{number}]" if style == "gost" else f"({apa_in_text(ref)})"


def _ref_key(r: Reference) -> str:
    return f"doi:{r.doi}" if r.doi else f"t:{r.title.casefold()}|{r.year}"


def convert_markers(text: str, local: dict[int, Reference], number_of: dict[str, int], style: Style) -> str:
    """Review markers [n] (local numbering) -> '[global n]' (GOST) or '(Author, year)' (APA).

    Markers pointing outside the review's sources are left untouched (and flagged by the check)."""

    def sub(m) -> str:
        nums = list(dict.fromkeys(review_mod.expand_marker(m.group(1))))
        if not nums or any(n not in local for n in nums):
            return m.group(0)
        if style == "gost":
            return (
                "[" + ", ".join(str(g) for g in sorted({number_of[_ref_key(local[n])] for n in nums})) + "]"
            )
        return "(" + "; ".join(dict.fromkeys(apa_in_text(local[n]) for n in nums)) + ")"

    return review_mod.MARKER.sub(sub, text)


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

    reviews: dict[int, list[review_mod.Source]] = {}
    for i, s in enumerate(spec.sections):
        if isinstance(s, ReviewSection):
            try:
                reviews[i] = review_mod.load_sources(db, user_id, s.work_ids)
            except review_mod.ReviewError as e:
                raise ReportError(e.status, e.detail) from e

    research: dict[int, tuple[dict[str, Any], list[review_mod.Source]]] = {}
    for i, s in enumerate(spec.sections):
        if isinstance(s, ResearchSection):
            research[i] = _load_research(db, user_id, s)

    # Works found in a chat search: the cited ones, or all when the answer cites none.
    found: dict[int, dict[int, Reference]] = {}
    for i, s in enumerate(spec.sections):
        if isinstance(s, AnswerSection):
            cited = set((s.check or {}).get("cited") or [])
            items = [w for w in s.works if not cited or w["n"] in cited]
            found[i] = {src.n: src.reference for src in deep_checks.to_sources(items)}

    # Reference list: chosen works + reviewed / researched works + data sources (World Bank, SIAT, IMF)
    # + software.
    refs: list[Reference] = [library.reference_of(r) for r in saved]
    refs += [src.reference for sources in reviews.values() for src in sources]
    refs += [ref for result, sources in research.values() for ref in _cited(result, sources)]
    refs += [ref for works in found.values() for ref in works.values()]
    wb_dates = [
        str(wb.get("retrieved_at", ""))[:10]
        for d in datasets.values()
        if (wb := worldbank_provenance(d)) is not None
    ]
    wb_ref = worldbank_reference([x for x in wb_dates if x]) if wb_dates else None
    if wb_ref:
        refs.append(wb_ref)
    siat_dates = [
        str((d.provenance or {}).get("retrieved_at", ""))[:10] for d in datasets.values() if is_siat(d)
    ]
    siat_ref = siat_reference([x for x in siat_dates if x]) if siat_dates else None
    if siat_ref:
        refs.append(siat_ref)
    imf_dates = [
        str((d.provenance or {}).get("retrieved_at", ""))[:10] for d in datasets.values() if is_imf(d)
    ]
    imf_ref = imf_reference([x for x in imf_dates if x]) if imf_dates else None
    if imf_ref:
        refs.append(imf_ref)
    tools = {r.tool for r in runs.values()}
    if spec.include_software and tools & STATSMODELS_TOOLS:
        refs.append(STATSMODELS)
    if spec.include_software and "panel" in tools:
        refs.append(linearmodels_reference())
    refs = _dedupe(refs)
    refs.sort(key=sort_key)
    formatted: list[Formatted] = [format_reference(r, spec.style) for r in refs]
    number_of = {_ref_key(r): i for i, r in enumerate(refs, start=1)}
    wb_cite = _in_text(wb_ref, number_of[_ref_key(wb_ref)], spec.style) if wb_ref else None
    siat_cite = _in_text(siat_ref, number_of[_ref_key(siat_ref)], spec.style) if siat_ref else None
    imf_cite = _in_text(imf_ref, number_of[_ref_key(imf_ref)], spec.style) if imf_ref else None

    blocks: list[TextBlock | RunBlock | ReviewBlock | ResearchBlock | AnswerBlock] = []
    for i, s in enumerate(spec.sections):
        if isinstance(s, TextSection):
            blocks.append(TextBlock(heading=s.heading.strip(), body=s.body))
            continue
        if isinstance(s, ReviewSection):
            sources = reviews[i]
            prepared = review_mod.PreparedReview(topic=s.topic, sources=sources, sensitive=False)
            check = review_mod.check_review(s.text, len(sources), review_mod.context_texts(prepared), sources)
            local = {src.n: src.reference for src in sources}
            blocks.append(
                ReviewBlock(
                    heading=s.heading.strip() or "Adabiyotlar sharhi",
                    text=convert_markers(s.text, local, number_of, spec.style),
                    check=check,
                    highlight=[*check["invalid_markers"], *check["numbers"]["unverified"]],
                )
            )
            continue
        if isinstance(s, AnswerSection):
            blocks.append(
                AnswerBlock(
                    heading=s.heading,
                    text=convert_markers(s.text, found[i], number_of, spec.style) if s.works else s.text,
                    label=s.label,
                    check=s.check,
                    excerpts=s.excerpts,
                    model=s.model,
                )
            )
            continue
        if isinstance(s, ResearchSection):
            result, sources = research[i]
            blocks.append(_research_block(s, result, sources, number_of, spec.style))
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
                citation=(
                    wb_cite
                    if ds.source == "worldbank"
                    else " ".join(c for c in (worldbank_provenance(ds) and wb_cite, siat_cite) if c)
                    if is_siat(ds)
                    else imf_cite
                    if is_imf(ds)
                    else None
                ),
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


def _load_research(
    db: Session, user_id: int, s: ResearchSection
) -> tuple[dict[str, Any], list[review_mod.Source]]:
    try:
        run = deep_runs.get_owned(db, user_id, s.run_id)
    except deep_runs.RunError as e:
        raise ReportError(404, f"Chuqur tadqiqot topilmadi: {s.run_id}.") from e
    if run.status != "done" or not run.result:
        raise ReportError(422, "Chuqur tadqiqot hali tugamagan yoki xato bilan tugagan.")
    return run.result, deep_checks.to_sources(run.result.get("sources") or [])


def _cited(result: dict[str, Any], sources: list[review_mod.Source]) -> list[Reference]:
    """Sources the deep research text really cites: a found but uncited work is not «foydalanilgan»."""
    cited: set[int] = set()
    for p in result.get("parts") or []:
        given = set(p.get("sources") or [])
        for m in review_mod.MARKER.finditer(p["text"]):
            cited |= given & set(review_mod.expand_marker(m.group(1)))
    return [src.reference for src in sources if src.n in cited]


def _research_block(
    s: ResearchSection,
    result: dict[str, Any],
    sources: list[review_mod.Source],
    number_of: dict[str, int],
    style: Style,
) -> ResearchBlock:
    """Parts of a deep research run, re-checked from the stored text (a stored "ok" is never trusted).

    Markers are converted only for the sources that part was given; any other marker stays as written and is
    highlighted as invalid."""
    contexts = deep_checks.context_texts(result["question"], result.get("sub_questions") or [], sources)
    refs = {src.n: src.reference for src in sources}
    parts = []
    for p in result.get("parts") or []:
        allowed = [n for n in p.get("sources") or [] if n in refs]
        check = deep_checks.check_part(p["text"], allowed, len(sources), contexts, sources)
        local = {n: refs[n] for n in allowed}
        parts.append(
            ResearchPart(
                heading=p["heading"],
                text=convert_markers(p["text"], local, number_of, style),
                check=check,
                highlight=[*check["invalid_markers"], *check["numbers"]["unverified"]],
            )
        )
    return ResearchBlock(
        heading=s.heading.strip() or result["question"],
        parts=parts,
        ok=all(p.check["ok"] for p in parts),
        warnings=list(result.get("warnings") or []),
        llm=[x for x in result.get("llm") or [] if isinstance(x, dict)],
        statistics=result.get("statistics"),
    )


def _dedupe(refs: list[Reference]) -> list[Reference]:
    seen: set[str] = set()
    out = []
    for r in refs:
        key = _ref_key(r)
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out
