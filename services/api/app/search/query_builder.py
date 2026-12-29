"""Search query generator (architecture §5.3).

The LLM only extracts concepts and English synonyms as JSON. Query syntax (OpenAlex/Crossref text, Scopus
TITLE-ABS-KEY string) is assembled here by deterministic code, so the model can never produce broken syntax.
The Scopus string is shown to the user as text to copy into Scopus: it is NOT a search result.
"""

import json
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from app.connectors.uzbek import to_latin
from app.datasources.auto_match import country_of

SYSTEM = (
    "Siz ilmiy qidiruv yordamchisisiz. Foydalanuvchi savolidan ilmiy bazalarda qidirish uchun asosiy "
    "tushunchalarni ajrating. Har bir tushuncha uchun o‘zbekcha nom va 1–3 ta inglizcha sinonim bering. "
    "Mamlakat yoki hudud tilga olinsa, uni ham alohida tushuncha qiling. Yil chegarasi aytilgan bo‘lsa, "
    "years_from ga yozing, aks holda null. Faqat JSON qaytaring, boshqa matn yozmang."
)
FORMAT = '{"concepts": [{"name": "...", "synonyms_en": ["..."]}], "years_from": null}'


class Concept(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    synonyms_en: list[str] = Field(default_factory=list)

    @field_validator("synonyms_en")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for s in v:
            s = clean_term(s)
            if s and s.lower() not in (o.lower() for o in out):
                out.append(s)
        return out[:3]

    @model_validator(mode="after")
    def _known(self) -> "Concept":
        """«Pul o‘tkazmalari» alone means money sent by migrants; the real model searched for «cash transfers»
        (2026-12-27). «Ijtimoiy pul o‘tkazmalari» keeps the model's terms."""
        if to_latin(self.name).lower().startswith("pul o'tkazma"):
            named = [s for s in self.synonyms_en if "remittance" in s.lower()] or ["Remittances"]
            others = [s for s in self.synonyms_en if s not in named and "cash transfer" not in s.lower()]
            self.synonyms_en = [*named, *others][:3]
        return self


class ConceptSet(BaseModel):
    concepts: list[Concept] = Field(min_length=1, max_length=8)
    years_from: int | None = None

    @field_validator("concepts", mode="before")
    @classmethod
    def _most(cls, v: Any) -> Any:
        return v[:8] if isinstance(v, list) else v

    @field_validator("years_from", mode="before")
    @classmethod
    def _year(cls, v: Any) -> int | None:
        """A wrong year must not throw the English terms away (real model, 2026-12-27: «3 yilga» → 3)."""
        year = int(v) if isinstance(v, int | str) and str(v).strip().isdigit() else 0
        return year if 1900 <= year <= 2100 else None


class BuiltQuery(BaseModel):
    concepts: list[Concept]
    years_from: int | None
    search_text: str = Field(description="plain text used for OpenAlex / Crossref / arXiv")
    scopus_query: str = Field(description="TITLE-ABS-KEY string to copy into Scopus (text, not a result)")


def clean_term(s: str) -> str:
    """Remove characters that would break boolean query syntax."""
    return re.sub(r"\s+", " ", re.sub(r"[\"()\[\]{}:*?\\]", " ", s)).strip()[:80]


def user_prompt(question: str) -> str:
    return f"Foydalanuvchi savoli: “{question}”. Faqat JSON qaytaring: {FORMAT}"


def parse_concepts(raw: str) -> ConceptSet:
    """Accept bare JSON or JSON inside ```json fences / surrounding text. Raises ValueError."""
    text = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no JSON object in model output")
        text = text[start : end + 1]
    try:
        return ConceptSet.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError) as e:
        raise ValueError(f"invalid concept JSON: {type(e).__name__}") from e


# Words about the relation, not the subject: «Correlation» in the query brought «Correlation analysis on the
# environment protection industry» above the works on the question (real model, 2026-12-27).
_RELATION = re.compile(
    r"(?:(?:social|economic|statistical|causal|empirical|mutual)\s+)?"
    r"(?:relations?|relationships?|correlations?|impacts?|effects?|influences?|associations?|links?|linkages?"
    r"|connections?|nexus|dependenc[ey]|interdependence|causality|analysis|stud(?:y|ies)|research|articles?"
    r"|papers?|scientific\s+(?:articles?|papers?))",
    re.IGNORECASE,
)
_RELATION_UZ = re.compile(r"(?:o'zaro\s+)?(?:bog'liqli\w*|aloqa\w*|ta'sir\w*|munosabat\w*)", re.IGNORECASE)


# Where to search is not what to search for: «Scopus dan elektron biznes bo‘yicha maqolalar» became
# «e-business Scopus database» and brought bibliometric studies of anything (real model, 2026-12-29).
# arXiv is not here: «arxiv» is also the Uzbek word for an archive.
_DATABASE = re.compile(
    r"\b(?:scopus|web\s+of\s+science|science\s?direct|google\s+scholar|semantic\s+scholar|openalex|crossref"
    r"|ziyo\s?net)\w*",
    re.IGNORECASE,
)
# Asked for by name, but not searched by the program.
_NOT_SEARCHED = {
    "Scopus": re.compile(r"\b(?:scopus|skopus)", re.IGNORECASE),
    "Web of Science": re.compile(r"\bweb\s+of\s+science", re.IGNORECASE),
    "ScienceDirect": re.compile(r"\bscience\s?direct", re.IGNORECASE),
    "Google Scholar": re.compile(r"\bgoogle\s+scholar", re.IGNORECASE),
}


def without_databases(text: str) -> str:
    return re.sub(r"\s+", " ", _DATABASE.sub(" ", text)).strip()


def databases_not_searched(question: str) -> list[str]:
    text = to_latin(question)
    return [name for name, pattern in _NOT_SEARCHED.items() if pattern.search(text)]


def subjects(cs: ConceptSet) -> list[Concept]:
    """The concepts without «relationship», «impact», names of databases and the like; all of them when
    nothing else is left."""
    rest = []
    for c in cs.concepts:
        name = to_latin(c.name).strip()
        terms = [t for t in c.synonyms_en if not _RELATION.fullmatch(t) and not _DATABASE.search(t)]
        if (terms or not c.synonyms_en) and not _RELATION_UZ.fullmatch(name) and not _DATABASE.match(name):
            rest.append(c.model_copy(update={"synonyms_en": terms}))
    return rest or cs.concepts


_COUNTRY = re.compile(r"^o['‘’ʻ`]?zbekiston", re.IGNORECASE)


_PLACE = re.compile(
    r"\b(?:asia|africa|europe|america|world|cis|osiyo|afrika|yevropa|evropa|amerika|jahon|dunyo|mdh)\w*"
    r"|\b(?:developing|transition|emerging|rivojlanayotgan)\s+(?:countr|econom|market|mamlakat|davlat)",
    re.IGNORECASE,
)


def is_place(names: list[str]) -> bool:
    """A country or a part of the world: it says where, not about what."""
    latin = [to_latin(n) for n in names]
    return any(_PLACE.search(n) or (n.split() and country_of(n.split()[0])) for n in latin)


def local_terms(cs: ConceptSet) -> list[str]:
    """Uzbek concept names for the local sources: there the country itself says nothing."""
    names = [clean_term(c.name) for c in subjects(cs)]
    return [n for n in names if len(n) > 2 and not _COUNTRY.match(n)]


def build_queries(cs: ConceptSet) -> BuiltQuery:
    terms: list[list[str]] = []
    for c in subjects(cs):
        group = c.synonyms_en or ([clean_term(c.name)] if clean_term(c.name) else [])
        if group:
            terms.append(group)
    search_text = " ".join(g[0] for g in terms)
    groups = [" OR ".join(f'"{t}"' for t in g) for g in terms]
    scopus = " AND ".join(f"({g})" for g in groups)
    scopus = f"TITLE-ABS-KEY({scopus})" if scopus else ""
    if cs.years_from and scopus:
        scopus += f" AND PUBYEAR > {cs.years_from - 1}"
    if scopus:
        scopus += " AND SUBJAREA(ECON)"
    return BuiltQuery(
        concepts=cs.concepts, years_from=cs.years_from, search_text=search_text, scopus_query=scopus
    )
