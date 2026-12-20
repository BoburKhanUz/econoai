"""Builds a small synthetic Uzbek Word document (python-docx) for the DOCX upload tests (P1-3).

Generated in the test instead of a committed binary, so the content is readable here.
"""

import io

from docx import Document


def sample_docx() -> bytes:
    d = Document()
    d.add_heading("Pul o‘tkazmalari va iste’mol", level=0)
    d.add_heading("Kirish", level=1)
    d.add_paragraph(
        "Pul o‘tkazmalari uy xo‘jaliklari iste’molini barqarorlashtiradi, ayniqsa g‘alla hududlarida."
    )
    d.add_heading("Metodologiya", level=1)
    d.add_paragraph("Qat’iy effektlar modeli va Hausman testi qo‘llanadi.")
    table = d.add_table(rows=3, cols=2)
    for r, (a, b) in enumerate(
        [("O‘zgaruvchi", "Koeffitsient"), ("Pul o‘tkazmalari", "0,25"), ("Inflyatsiya", "-0,10")]
    ):
        table.cell(r, 0).text, table.cell(r, 1).text = a, b
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
