"""Render ReportData to a .docx (python-docx, ADR-014). Pure: no database, no network."""

import io
import math
import re
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from app.analysis.types import Table
from app.reports import labels as L
from app.reports.plain_math import plain_math, uzbek_letters
from app.reports.spec import AnswerBlock, ReportData, ResearchBlock, ReviewBlock, RunBlock, TextBlock

WARN = RGBColor(0xB0, 0x2A, 0x2A)
MUTED = RGBColor(0x59, 0x59, 0x59)
BLACK = RGBColor(0, 0, 0)
FONT = "Times New Roman"
MAX_TABLE_ROWS = 60


def _group(v: int) -> str:
    return f"{v:,}".replace(",", "\u00a0")


def _group_digits(text: str) -> str:
    """Long whole numbers in AI text; the same rule as groupDigits in apps/web."""
    return re.sub(r"(?<![\w.,/])\d{7,15}(?![\w/]|[.,]\d)", lambda m: _group(int(m.group())), text)


def format_value(v: Any) -> str:
    """Same rules as formatNumber in apps/web (lib/formatNumber.ts): report and UI show the same numbers."""
    if v is None:
        return "—"
    if isinstance(v, bool):
        return L.YES if v else L.NO
    if isinstance(v, int):
        return _group(v) if abs(v) >= 1e6 else str(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            return "—"
        a = abs(v)
        if 1e6 <= a < 1e15:
            return _group(math.floor(a + 0.5) * (1 if v > 0 else -1))
        if v.is_integer() and a < 1e15:
            return str(int(v))
        if a != 0 and (a >= 1e15 or a < 1e-4):
            mantissa, exp = f"{v:.3e}".split("e")
            return f"{mantissa}e{int(exp):+d}"
        return repr(round(v, 4))
    return str(v)


def uz_date(d) -> str:
    return f"{d.year}-yil {d.day}-{L.MONTHS[d.month - 1]}"


class _Builder:
    def __init__(self, data: ReportData):
        self.data = data
        self.doc = Document()
        self.tables = 0
        self.figures = 0
        self._setup()

    # ------------------------------------------------------------ setup
    def _setup(self) -> None:
        styles = self.doc.styles
        normal = styles["Normal"]
        normal.font.name = FONT
        normal.font.size = Pt(12)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        normal.paragraph_format.space_after = Pt(6)
        normal.paragraph_format.line_spacing = 1.15
        for name, size in (("Title", 20), ("Heading 1", 15), ("Heading 2", 13), ("Caption", 10)):
            st = styles[name]
            st.font.name = FONT
            st.font.size = Pt(size)
            st.font.color.rgb = MUTED if name == "Caption" else BLACK
            rpr = st.element.get_or_add_rPr()
            fonts = rpr.find(qn("w:rFonts"))
            if fonts is None:
                fonts = OxmlElement("w:rFonts")
                rpr.append(fonts)
            for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                fonts.set(qn(attr), FONT)
            for theme in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                fonts.attrib.pop(qn(theme), None)
        section = self.doc.sections[0]
        section.page_height, section.page_width = Cm(29.7), Cm(21.0)  # A4
        section.left_margin, section.right_margin = Cm(3.0), Cm(1.5)
        section.top_margin, section.bottom_margin = Cm(2.0), Cm(2.0)
        self._page_numbers(section)
        props = self.doc.core_properties
        props.title = self.data.title
        props.author = self.data.author or "EconoAI"
        props.comments = L.GENERATED_BY

    def _page_numbers(self, section) -> None:
        p = section.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run()
        for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
            if tag:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), tag)
            else:
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = text
            run._r.append(el)

    # ------------------------------------------------------------ pieces
    def para(self, text: str = "", *, bold=False, italic=False, color=None, size=None, style=None):
        p = self.doc.add_paragraph(style=style)
        if text:
            r = p.add_run(text)
            r.bold, r.italic = bold, italic
            if color is not None:
                r.font.color.rgb = color
            if size is not None:
                r.font.size = Pt(size)
        return p

    def caption(self, text: str, keep_with_next: bool = False):
        p = self.doc.add_paragraph(text, style="Caption")
        p.paragraph_format.keep_with_next = keep_with_next
        return p

    def table(
        self,
        header: list[str],
        rows: list[list[str]],
        caption: str | None = None,
        right: list[bool] | None = None,  # columns of numbers; by default all but the first
    ) -> None:
        if caption:
            self.tables += 1
            self.caption(L.TABLE_CAPTION.format(n=self.tables, name=caption), keep_with_next=True)
        t = self.doc.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        size = Pt(10 if len(header) <= 7 else 8)
        for cell, text in zip(t.rows[0].cells, header, strict=True):
            cell.text = ""
            run = cell.paragraphs[0].add_run(text)
            run.bold = True
            run.font.size = size
            cell.paragraphs[0].paragraph_format.keep_with_next = True
        for row in rows:
            cells = t.add_row().cells
            for i, text in enumerate(row):
                cells[i].text = ""
                run = cells[i].paragraphs[0].add_run(text)
                run.font.size = size
                if right[i] if right else i > 0:
                    cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        self.doc.add_paragraph()

    def result_table(self, tab: Table) -> None:
        matrix = tab.name in ("correlation", "p_values")
        header = [c if (matrix and i > 0) else L.COLUMNS.get(c, c) for i, c in enumerate(tab.columns)]
        rows = [[format_value(v) for v in r] for r in tab.rows[:MAX_TABLE_ROWS]]
        self.table(header, rows, L.TABLES.get(tab.name, tab.name))
        if len(tab.rows) > MAX_TABLE_ROWS:
            note = f"… jami {len(tab.rows)} qator, dastlabki {MAX_TABLE_ROWS} tasi ko‘rsatildi."
            self.para(note, color=MUTED)

    def picture(self, png: bytes, name: str) -> None:
        self.doc.add_picture(io.BytesIO(png), width=Cm(16))
        self.doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.doc.paragraphs[-1].paragraph_format.keep_with_next = True
        self.figures += 1
        self.caption(L.FIGURE_CAPTION.format(n=self.figures, name=name)).alignment = WD_ALIGN_PARAGRAPH.CENTER

    def ai_text(self, text: str, highlight: list[str] | None = None) -> None:
        """Text written by the model: LaTeX markup becomes plain text, as on the screen."""
        self.body_text(uzbek_letters(plain_math(text)), highlight=[plain_math(t) for t in highlight or []])

    def body_text(self, text: str, highlight: list[str] | None = None) -> None:
        """Plain text with light Markdown (paragraphs, '-'/'*' bullets, numbered lines, '#' headings,
        **bold**, | tables |, [text](url))."""
        pattern = _highlight_pattern(highlight or [])
        text = _LINK.sub(r"\1 (\2)", text)
        for block in re.split(r"\n\s*\n", text.strip()):
            if found := _table_rows(block):
                rows, right = found
                self.table(rows[0], rows[1:], right=right)
                continue
            for line in block.split("\n"):
                line = line.rstrip()
                if not line.strip():
                    continue
                m = re.match(r"^\s*[-*•]\s+(.*)$", line)
                numbered = re.match(r"^\s*\d+[.)]\s+\S", line)
                h = re.match(r"^\s*#{1,6}\s+(.*)$", line)
                if m:
                    p = self.doc.add_paragraph(style="List Bullet")
                    content = m.group(1)
                elif h:
                    p = self.doc.add_paragraph()
                    p.paragraph_format.keep_with_next = True
                    content = f"**{h.group(1)}**"
                elif numbered:
                    p = self.doc.add_paragraph()
                    p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(0.9), Cm(-0.6)
                    content = line.strip()
                else:
                    p = self.doc.add_paragraph()
                    content = line.strip()
                _inline(p, content, pattern)

    # ------------------------------------------------------------ sections
    def title_page(self) -> None:
        d = self.data
        self.doc.add_paragraph(d.title, style="Title")
        if d.author:
            self.para(d.author, size=13)
        self.para(uz_date(d.created), color=MUTED)
        self.para(L.GENERATED_BY, italic=True, color=MUTED)
        if any(isinstance(b, RunBlock) for b in d.blocks):
            self.para(L.METHOD_NOTE, color=MUTED, size=10)
        if any(isinstance(b, ReviewBlock | ResearchBlock | AnswerBlock) for b in d.blocks):
            self.para(L.SOURCES_NOTE, color=MUTED, size=10)

    def text_block(self, n: int, b: TextBlock) -> None:
        if b.heading:
            self.doc.add_heading(f"{n}. {b.heading}", level=1)
        if b.body.strip():
            self.body_text(b.body)

    def run_block(self, n: int, b: RunBlock) -> None:
        self.doc.add_heading(f"{n}. {b.heading}", level=1)
        self.source(b)
        params = "; ".join(
            f"{L.PARAMS.get(k, k)}: {_param(v)}"
            for k, v in b.params.items()
            if k != "same_unit" and v is not None and v != [] and v != ""
        )
        p = self.para()
        p.add_run(f"{L.PARAMETERS}: ").bold = True
        p.add_run(f"{L.TOOLS.get(b.tool, b.tool)}" + (f"; {params}." if params else "."))
        r = b.result
        obs = []
        if r.n_obs is not None:
            obs.append(f"{L.OBS}: {r.n_obs}")
        if r.dropped_rows:
            obs.append(f"{L.DROPPED}: {r.dropped_rows}")
        if obs:
            self.para("; ".join(obs) + ".")
        if r.summary:
            rows = [[L.SUMMARY.get(k, k), format_value(v)] for k, v in r.summary.items()]
            self.table([L.INDICATOR, L.VALUE], rows, L.SUMMARY_TITLE)
        for tab in r.tables:
            self.result_table(tab)
        if b.chart_png:
            self.picture(b.chart_png, b.chart_name or L.TOOLS.get(b.tool, b.tool))
        if r.notes:
            self.doc.add_heading(L.NOTES, level=2)
            for note in r.notes:
                self.doc.add_paragraph(note, style="List Bullet")
        if b.interpretation:
            self.interpretation(b)

    def source(self, b: RunBlock) -> None:
        prov = b.provenance or {}
        p = self.para()
        p.add_run(f"{L.SOURCE}: ").bold = True
        p.add_run(f"«{b.dataset_title}», {L.ROWS.format(rows=b.dataset_rows)}. ")
        if b.dataset_source == "worldbank":
            p.add_run(L.WORLDBANK.format(license=prov.get("license", "CC BY 4.0")))
            if b.citation:
                p.add_run(f" {b.citation}")
            p.add_run(".")
            details = []
            indicators = prov.get("indicators") or {}
            if indicators:
                details.append(f"{L.INDICATORS}: " + "; ".join(f"{k} — {v}" for k, v in indicators.items()))
            if prov.get("countries"):
                details.append(f"{L.COUNTRIES}: " + ", ".join(prov["countries"]))
            if prov.get("years"):
                details.append(f"{L.YEARS}: {prov['years'][0]}–{prov['years'][1]}")
            if prov.get("retrieved_at"):
                details.append(f"{L.RETRIEVED}: {str(prov['retrieved_at'])[:10]}")
            for line in details:
                self.para(line, color=MUTED, size=10)
        elif prov.get("source") == "siat":
            self.siat_source(p, b, prov)
        elif prov.get("source") == "imf":
            self.imf_source(p, b, prov)
        elif b.dataset_filename:
            p.add_run(L.UPLOAD.format(filename=b.dataset_filename) + ".")
        if prov.get("is_sample"):
            self.para(L.SAMPLE, bold=True, color=WARN)

    def siat_source(self, p, b: RunBlock, prov: dict[str, Any]) -> None:
        """CC BY 4.0 attribution: creator, title, URL, licence + link, retrieval date and changes made."""
        p.add_run(
            L.SIAT.format(
                publisher=prov.get("publisher", ""),
                title=prov.get("title", ""),
                url=prov.get("url", ""),
                license=prov.get("license", ""),
                license_url=prov.get("license_url", ""),
            )
        )
        if b.citation:
            p.add_run(f" {b.citation}")
        p.add_run(".")
        # Imported by the SIAT connector (ADR-019), not declared in an uploaded file's «Manba» sheet.
        api = prov.get("via") == "siat_api"
        if api:
            details = [L.SIAT_API]
        else:
            details = [
                L.SIAT_DECLARED.format(
                    sheet=prov.get("declared_in", "Manba"), filename=b.dataset_filename or "—"
                )
            ]
        indicators = prov.get("indicators") or {}
        if indicators:
            details.append(
                f"{L.INDICATORS}: " + "; ".join(f"{k} — {v}" if v else k for k, v in indicators.items())
            )
        if prov.get("pages"):
            details.append(f"{L.SIAT_PAGES}: " + ", ".join(prov["pages"]))
        if prov.get("retrieved_at"):
            details.append(f"{L.RETRIEVED}: {str(prov['retrieved_at'])[:10]}")
        if api:
            changes = L.CHANGES_API + "."
        else:
            changes = L.CHANGES + (L.CHANGES_LONG if prov.get("long_format") else "") + "."
        if prov.get("prepared_note"):
            changes += " " + L.PREPARED_NOTE.format(note=prov["prepared_note"]) + "."
        details.append(changes)
        for line in details:
            self.para(line, color=MUTED, size=10)

    def imf_source(self, p, b: RunBlock, prov: dict[str, Any]) -> None:
        """IMF attribution (ADR-021): source, database, link, terms, retrieval date, what was changed."""
        p.add_run(
            L.IMF.format(
                publisher=prov.get("publisher", ""),
                title=prov.get("title", ""),
                url=prov.get("url", ""),
                license_url=prov.get("license_url", ""),
            )
        )
        if b.citation:
            p.add_run(f" {b.citation}")
        p.add_run(".")
        details = [L.IMF_API]
        indicators = prov.get("indicators") or {}
        # JSONB reorders keys: the import order is kept in `indicator_codes`.
        order = [c for c in prov.get("indicator_codes") or [] if c in indicators] or list(indicators)
        if indicators:
            details.append(f"{L.INDICATORS}: " + "; ".join(f"{k} — {indicators[k]}" for k in order))
        if prov.get("countries"):
            details.append(f"{L.COUNTRIES}: " + ", ".join(prov["countries"]))
        if prov.get("years"):
            details.append(f"{L.YEARS}: {prov['years'][0]}–{prov['years'][1]}")
        if prov.get("retrieved_at"):
            details.append(f"{L.RETRIEVED}: {str(prov['retrieved_at'])[:10]}")
        meta = prov.get("indicator_meta") or {}
        projected = [
            f"{code} — " + ", ".join(f"{c}: {y}" for c, y in sorted(m["projection_years_included"].items()))
            for code in order
            if isinstance(m := meta.get(code), dict) and m.get("projection_years_included")
        ]
        details.append(f"{L.IMF_PROJECTIONS}: " + "; ".join(projected) if projected else L.IMF_NO_PROJECTIONS)
        details.append(L.IMF_CHANGES + ".")
        for line in details:
            self.para(line, color=MUTED, size=10)

    def model_line(self, metas: list[dict[str, Any]]) -> None:
        """'Model: ollama / qwen (lokal)': which model wrote an AI text (transparency of the report)."""
        items = []
        for meta in metas:
            model = " / ".join(str(x) for x in (meta.get("provider"), meta.get("model")) if x)
            if model:
                where = {"local": "lokal", "cloud": "bulut"}.get(meta.get("locality") or "", "")
                items.append(model + (f" ({where})" if where else ""))
        if items:
            self.para("Model: " + "; ".join(dict.fromkeys(items)), color=MUTED, size=10)

    def interpretation(self, b: RunBlock) -> None:
        meta = b.interpretation_meta or {}
        check = meta.get("check")
        by_program = b.tool == "dynamics"  # sentences built from the computed values, no language model
        self.doc.add_heading(L.PROGRAM_TITLE if by_program else L.AI_TITLE, level=2)
        self.model_line([meta])
        unverified = list((check or {}).get("unverified") or [])
        self.ai_text(_group_digits(b.interpretation or ""), highlight=[_group_digits(u) for u in unverified])
        if check is None:
            self.para(L.AI_UNCHECKED, bold=True, color=WARN)
        elif unverified:
            self.para(L.AI_UNVERIFIED.format(nums=", ".join(unverified)), bold=True, color=WARN)
        elif check.get("checked"):
            self.para(L.AI_VERIFIED.format(n=len(check.get("verified") or [])), color=MUTED, size=10)
        else:
            self.para(L.AI_NO_NUMBERS, color=MUTED, size=10)
        self.para(L.PROGRAM_NOTE if by_program else L.AI_DISCLAIMER, italic=True, color=MUTED, size=10)

    def review_block(self, n: int, b: ReviewBlock) -> None:
        self.doc.add_heading(f"{n}. {b.heading}", level=1)
        self.para(L.REVIEW_LABEL, italic=True, color=MUTED, size=10)
        self.ai_text(b.text, highlight=b.highlight)
        c = b.check
        warnings = self.check_warnings(c)
        for w in warnings:
            self.para(w, bold=True, color=WARN)
        if not warnings:
            self.para(L.REVIEW_OK, color=MUTED, size=10)
        if c.get("uncited_sources"):
            self.para(L.REVIEW_UNUSED.format(n=len(c["uncited_sources"])), color=MUTED, size=10)
        self.para(L.REVIEW_DISCLAIMER, italic=True, color=MUTED, size=10)

    @staticmethod
    def check_warnings(c: dict[str, Any], invalid: str = L.REVIEW_INVALID) -> list[str]:
        """Warnings of a citation/number check (literature review and deep research parts)."""
        warnings = []
        if c.get("no_citations"):
            warnings.append(L.REVIEW_NO_CITATIONS)
        if c.get("invalid_markers"):
            warnings.append(invalid.format(items=", ".join(c["invalid_markers"])))
        if c.get("paragraphs_without_citation"):
            warnings.append(L.REVIEW_UNCITED.format(n=len(c["paragraphs_without_citation"])))
        unverified = (c.get("numbers") or {}).get("unverified") or []
        if unverified:
            warnings.append(L.REVIEW_NUMBERS.format(nums=", ".join(unverified)))
        return warnings

    def research_block(self, n: int, b: ResearchBlock) -> None:
        self.doc.add_heading(f"{n}. {b.heading}", level=1)
        self.para(L.RESEARCH_LABEL, italic=True, color=MUTED, size=10)
        self.model_line(b.llm)
        if b.ok:
            self.para(L.RESEARCH_OK, color=MUTED, size=10)
        else:
            self.para(L.RESEARCH_NOT_OK, bold=True, color=WARN)
        for note in b.warnings:
            self.para(note, color=MUTED, size=10)
        if b.statistics:
            self.region_figures(b.statistics)
        for part in b.parts:
            self.doc.add_heading(part.heading, level=2)
            self.ai_text(part.text, highlight=part.highlight)
            for w in self.check_warnings(part.check, L.RESEARCH_INVALID):
                self.para(w, bold=True, color=WARN)
        self.para(L.RESEARCH_DISCLAIMER, italic=True, color=MUTED, size=10)

    def region_figures(self, s: dict[str, Any]) -> None:
        """Official figures of the region, read by the program (ADR-040), with the CC BY 4.0 attribution."""
        self.doc.add_heading(L.FIGURES_HEADING, level=2)
        table = s["table"]
        self.table(table["header"], [r["cells"] for r in table["rows"]], ", ".join(s["regions"]))
        for note in s.get("notes") or []:
            self.para(note, color=MUTED, size=10)
        urls = ", ".join(r["url"] for r in table["rows"])
        self.para(
            L.FIGURES_SOURCE.format(
                publisher=s["publisher"],
                license=s["license"],
                license_url=s["license_url"],
                date=str(s["retrieved_at"])[:10],
                urls=urls,
            ),
            color=MUTED,
            size=10,
        )

    def answer_block(self, n: int, b: AnswerBlock) -> None:
        self.doc.add_heading(f"{n}. {b.heading}", level=1)
        self.para(b.label, italic=True, color=MUTED, size=10)
        if b.model:
            self.model_line([b.model])
        check = b.check or {}
        numbers = (check.get("numbers") or {}).get("unverified") or []
        self.ai_text(b.text, highlight=[*(check.get("invalid_markers") or []), *numbers])
        if b.excerpts:
            self.para(L.ANSWER_EXCERPTS, bold=True, size=10)
            for line in b.excerpts:
                self.para(line, size=10)
        if b.check is not None:
            warnings = self.check_warnings({**check, "no_citations": check.get("uncited")})
            for w in warnings:
                self.para(w, bold=True, color=WARN)
            if not warnings and not check.get("not_found"):
                self.para(L.ANSWER_OK, color=MUTED, size=10)
        self.para(L.AI_DISCLAIMER, italic=True, color=MUTED, size=10)

    def references(self) -> None:
        if not self.data.references:
            return
        self.doc.add_heading(L.REFERENCES, level=1)
        for i, ref in enumerate(self.data.references, start=1):
            p = self.doc.add_paragraph()
            fmt = p.paragraph_format
            if self.data.style == "apa":  # hanging indent, alphabetical, unnumbered
                fmt.left_indent, fmt.first_line_indent = Cm(1.27), Cm(-1.27)
            else:
                p.add_run(f"{i}. ")
            for text, italic in ref.segments:
                p.add_run(text).italic = italic

    def build(self) -> bytes:
        self.title_page()
        for n, block in enumerate(self.data.blocks, start=1):
            if isinstance(block, RunBlock):
                self.run_block(n, block)
            elif isinstance(block, ReviewBlock):
                self.review_block(n, block)
            elif isinstance(block, ResearchBlock):
                self.research_block(n, block)
            elif isinstance(block, AnswerBlock):
                self.answer_block(n, block)
            else:
                self.text_block(n, block)
        self.references()
        buf = io.BytesIO()
        self.doc.save(buf)
        return buf.getvalue()


def _param(v: Any) -> str:
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    if isinstance(v, bool):
        return L.YES if v else L.NO
    return str(v)


def _highlight_pattern(tokens: list[str]) -> re.Pattern | None:
    tokens = sorted({t for t in tokens if t}, key=len, reverse=True)
    if not tokens:
        return None
    alt = "|".join(re.escape(t) for t in tokens)
    return re.compile(rf"(?<![\d.,])(?:{alt})(?![\d])")


_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")
_RULE = re.compile(r"\|?(?:\s*:?-{3,}:?\s*\|)+(?:\s*:?-{3,}:?\s*)?")


def _table_rows(block: str) -> tuple[list[list[str]], list[bool]] | None:
    """Header and rows of a Markdown table with its right-aligned columns; None when the block is not one."""
    lines = [x.strip() for x in block.split("\n")]
    if len(lines) < 3 or not all(x.startswith("|") for x in lines) or not _RULE.fullmatch(lines[1]):
        return None
    rows = [[c.strip().replace("**", "") for c in x.strip("|").split("|")] for x in (lines[0], *lines[2:])]
    n = len(rows[0])
    rule = [c.strip() for c in lines[1].strip("|").split("|")]
    right = [c.endswith(":") and not c.startswith(":") for c in (rule + [""] * n)[:n]]
    return [(r + [""] * n)[:n] for r in rows], right


_ITALIC = re.compile(r"(?<![*\w])\*(?![\s*])([^*\n]+?)(?<![\s*])\*(?![*\w])")


def _inline(p, text: str, highlight: re.Pattern | None) -> None:
    """Runs for `**bold**`, `*italic*` and highlighted (unverified) numbers."""
    for i, chunk in enumerate(re.split(r"\*\*", text)):
        bold = i % 2 == 1
        for j, piece in enumerate(_ITALIC.split(chunk)):  # odd indexes are the italic contents
            italic = j % 2 == 1
            pos = 0
            for m in highlight.finditer(piece) if highlight else ():
                if m.start() > pos:
                    _run(p, piece[pos : m.start()], bold, italic)
                _run(p, m.group(0), bold, italic).font.highlight_color = WD_COLOR_INDEX.YELLOW
                pos = m.end()
            if pos < len(piece):
                _run(p, piece[pos:], bold, italic)


def _run(p, text: str, bold: bool, italic: bool):
    r = p.add_run(text)
    r.bold = bold
    if italic:
        r.italic = True
    return r


def build_docx(data: ReportData) -> bytes:
    return _Builder(data).build()
