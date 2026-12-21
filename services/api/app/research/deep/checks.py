"""Pure helpers shared by the graph and the DOCX report (no LangGraph import, so reports stay light).

The check is recomputed from the stored text whenever a run is shown in a report (rule 10/11)."""

from typing import Any

from app.connectors.types import Work
from app.references.model import reference_from_work
from app.references.review import MARKER, Source, check_review, expand_marker


def to_sources(items: list[dict[str, Any]]) -> list[Source]:
    out = []
    for it in items:
        w = Work.model_validate(it["work"])
        out.append(Source(n=it["n"], id=w.source_id, reference=reference_from_work(w), abstract=w.abstract))
    return out


def context_texts(question: str, sub_questions: list[dict[str, str]], sources: list[Source]) -> list[str]:
    """Texts whose numbers may appear in the report (rule 10): the question and the sources' metadata."""
    out = [question]
    for sq in sub_questions:
        out += [sq["question"], sq["search_text"]]
    for s in sources:
        r = s.reference
        out += [
            r.full_title(),
            s.abstract or "",
            str(r.year or ""),
            r.volume or "",
            r.issue or "",
            r.pages or "",
        ]
    return out


def check_part(
    text: str,
    allowed: list[int],
    n_sources: int,
    contexts: list[str],
    sources: list[Source] | None = None,
) -> dict[str, Any]:
    """`check_review` plus: a marker to a source this part was not given is invalid too, and (with `sources`)
    so is an author-year citation of a work that is not among the sources this part was given."""
    allowed_set = set(allowed)
    given = None if sources is None else [s for s in sources if s.n in allowed_set]
    check = check_review(text, n_sources, contexts, given)
    foreign = [
        m.group(0)
        for m in MARKER.finditer(text)
        if any(1 <= n <= n_sources and n not in allowed_set for n in expand_marker(m.group(1)))
    ]
    check["invalid_markers"] = list(dict.fromkeys([*check["invalid_markers"], *foreign]))
    check["cited"] = [n for n in check["cited"] if n in allowed_set]
    check["uncited_sources"] = [n for n in allowed if n not in check["cited"]]
    check["no_citations"] = not check["cited"]
    check["ok"] = check["ok"] and not check["invalid_markers"] and not check["no_citations"]
    return check
