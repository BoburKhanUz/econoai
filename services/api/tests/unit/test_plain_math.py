"""app/reports/plain_math.py: the same cases as apps/web/test/plainMath.test.ts, and the Word report."""

import io
from datetime import date

import pytest
from docx import Document

from app.reports.docx_builder import build_docx
from app.reports.plain_math import plain_math, uzbek_letters
from app.reports.spec import AnswerBlock, ReportData, TextBlock


@pytest.mark.parametrize(
    ("text", "plain"),
    [
        (r"$\text{ln\_Investitsiya}$ koeffitsiyenti $0.8564$ ni", "ln_Investitsiya koeffitsiyenti 0.8564 ni"),
        (r"ko‘rsatilgan $r\_squared$ qiymati 0.915456", "ko‘rsatilgan r_squared qiymati 0.915456"),
        (r"bu $\mathrm{R}^2$ qiymati 0.9916", "bu R² qiymati 0.9916"),
        (r"$p$-qiymati $1.18\text{e-}16$ bo'lib", "p-qiymati 1.18e-16 bo'lib"),
        (r"Multikollinearlik (VIF $\approx 11.9$)", "Multikollinearlik (VIF ≈ 11.9)"),
        (r"$p = 3.50124\mathrm{e}-24 < 0.05$", "p = 3.50124e-24 < 0.05"),
        (r"$3.5 \times 10^{-24}$", "3.5 × 10⁻²⁴"),
        (r"$x^{ab}$", "x^(ab)"),
        (r"$\alpha = 0.05$, $\beta_1 \geq 0$", "α = 0.05, β_1 ≥ 0"),
        (r"H0: $\beta_{\text{investitsiya}} = 0$", "H0: β_investitsiya = 0"),
        (r"$3{,}5$ va $12\,345$", "3,5 va 12 345"),
        (r"$\frac{a}{b}$, $\ln Y$, 5\% ga", "(a)/(b), ln Y, 5% ga"),
    ],
)
def test_latex_becomes_plain_text(text, plain):
    assert plain_math(text) == plain


@pytest.mark.parametrize(
    "text",
    [
        "Oddiy matn [1] va p = 0.05.",
        "Narx 100$ dan 200$ gacha oshdi.",
        "Eksport $100 mln va $200 mln bo‘ldi.",
        "NE.GDI.FTOT.CD (current US$); NY.GDP.MKTP.CD (current US$)",
        "**Qalin** va *kursiv* matn",
        "",
    ],
)
def test_other_text_and_dollar_amounts_are_unchanged(text):
    assert plain_math(text) == text


def test_report_cleans_the_answer_of_the_model_but_not_the_text_of_the_user():
    text = r"$r\_squared$ qiymati 0.915, p = $1.18\text{e-}16$."
    check = {"numbers": {"unverified": ["1.18e-16"]}}
    blocks = [
        TextBlock(heading="Izoh", body=text),
        AnswerBlock(heading="Savol", text=text, label="AI", check=check),
    ]
    doc = Document(
        io.BytesIO(
            build_docx(
                ReportData(title="T", author="", style="apa", created=date(2026, 12, 27), blocks=blocks)
            )
        )
    )
    found = [p for p in doc.paragraphs if "qiymati 0.915" in p.text]
    assert [p.text for p in found] == [text, "r_squared qiymati 0.915, p = 1.18e-16."]
    assert [r.text for r in found[1].runs if r.font.highlight_color] == ["1.18e-16"]


def test_uzbek_letters_as_the_orthography_writes_them():
    assert (
        uzbek_letters("Qishloq xo'jaligiga ta'sir qiladi, to`g`ri")
        == "Qishloq xo‘jaligiga ta’sir qiladi, to‘g‘ri"
    )
    assert uzbek_letters("O'zbekiston, O’zbekiston, Oʻzbekiston") == "O‘zbekiston, O‘zbekiston, O‘zbekiston"
    assert uzbek_letters("bo‘lsa, ma’lumot") == "bo‘lsa, ma’lumot"
    assert uzbek_letters("'narx' ustuni, 5' va x' = 2") == "'narx' ustuni, 5' va x' = 2"
