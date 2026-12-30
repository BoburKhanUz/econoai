"""Report specification (request body) and the resolved data the DOCX builder renders."""

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.analysis.types import AnalysisResult
from app.references.styles import Formatted, Style

MAX_SECTIONS = 40
MAX_RUN_SECTIONS = 20


class TextSection(BaseModel):
    kind: Literal["text"] = "text"
    heading: str = Field(default="", max_length=300)
    body: str = Field(default="", max_length=20_000)


class RunSection(BaseModel):
    kind: Literal["run"] = "run"
    run_id: int
    heading: str = Field(default="", max_length=300, description="empty = tool name and dataset title")
    include_interpretation: bool = True


class ReviewSection(BaseModel):
    """An AI literature review (from POST /api/library/review). Its check is recomputed at build time."""

    kind: Literal["review"] = "review"
    heading: str = Field(default="Adabiyotlar sharhi", max_length=300)
    text: str = Field(min_length=1, max_length=30_000)
    topic: str = Field(default="", max_length=500, description="the topic the review was asked for")
    work_ids: list[uuid.UUID] = Field(min_length=1, max_length=20, description="sources [1]..[n] in order")


class ResearchSection(BaseModel):
    """A finished deep research run (S5-4). Its text and sources come from the stored run; the check is
    recomputed at build time."""

    kind: Literal["research"] = "research"
    run_id: uuid.UUID
    heading: str = Field(default="", max_length=300, description="empty = the research question")


Section = Annotated[TextSection | RunSection | ReviewSection | ResearchSection, Field(discriminator="kind")]


class ReportSpec(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    author: str = Field(default="", max_length=300)
    style: Style = "apa"
    sections: list[Section] = Field(min_length=1, max_length=MAX_SECTIONS)
    references: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    include_software: bool = Field(default=True, description="cite statsmodels/linearmodels when used")


class AnswerSection(BaseModel):
    """A stored chat answer. Not part of `ReportSpec`: a client cannot send one, so a report never shows
    client text as a checked AI answer."""

    kind: Literal["answer"] = "answer"
    heading: str
    text: str
    label: str
    check: dict[str, Any] | None = None  # stored by the server with the answer
    works: list[dict[str, Any]] = Field(default_factory=list)  # {"n", "work"} of a scientific search
    excerpts: list[str] = Field(default_factory=list)  # lines naming the document parts [n]
    model: dict[str, Any] | None = None


class ConversationReport(ReportSpec):
    sections: list[Annotated[RunSection | AnswerSection, Field(discriminator="kind")]] = Field(min_length=1)


@dataclass
class TextBlock:
    heading: str
    body: str


@dataclass
class RunBlock:
    heading: str
    tool: str
    params: dict[str, Any]
    result: AnalysisResult
    dataset_title: str
    dataset_source: str
    dataset_rows: int
    dataset_filename: str | None = None
    provenance: dict[str, Any] | None = None
    chart_png: bytes | None = None
    chart_name: str | None = None
    interpretation: str | None = None
    interpretation_meta: dict[str, Any] | None = None
    citation: str | None = None  # in-text citation of the data source, e.g. "(World Bank, 2026)" or "[3]"


@dataclass
class ReviewBlock:
    heading: str
    text: str  # markers already converted to the report's citation style
    check: dict[str, Any]
    highlight: list[str] = field(default_factory=list)  # unverified numbers and invalid markers


@dataclass
class ResearchPart:
    heading: str
    text: str  # markers already converted to the report's citation style
    check: dict[str, Any]
    highlight: list[str] = field(default_factory=list)


@dataclass
class ResearchBlock:
    heading: str
    parts: list[ResearchPart]
    ok: bool  # every part passed the check
    warnings: list[str] = field(default_factory=list)  # e.g. sub-questions without sources
    llm: list[dict[str, Any]] = field(default_factory=list)  # models that wrote it: provider, model, locality
    statistics: dict[str, Any] | None = None  # official figures of the region (ADR-040)


@dataclass
class AnswerBlock:
    heading: str
    text: str  # markers of found works already converted to the report's citation style
    label: str
    check: dict[str, Any] | None = None
    excerpts: list[str] = field(default_factory=list)
    model: dict[str, Any] | None = None


@dataclass
class ReportData:
    title: str
    author: str
    style: Style
    created: date
    blocks: list[TextBlock | RunBlock | ReviewBlock | ResearchBlock | AnswerBlock] = field(
        default_factory=list
    )
    references: list[Formatted] = field(default_factory=list)
