"""Data source declared inside an uploaded workbook (R-5: SIAT attribution, CC BY 4.0).

An uploaded file carries no provenance of its own, and guessing the source from column names could put a
wrong source (and licence) on a user's own table. The only signal used here is an explicit declaration in
the file: a sheet named «Manba» with field/value rows, as written by `scripts/make_demo_data.py` for the
SIAT demo files (`demo/data/*.xlsx`):

    Maydon       | Qiymat
    Manba        | O‘zbekiston Respublikasi Statistika agentligi, SIAT portali (https://siat.stat.uz)
    Litsenziya   | CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) — ...
    Yuklab olingan sana | 2026-12-19
    <column>: kodi / nomi / sahifa | ...

The dataset is recorded as SIAT data only when the «Manba» row names siat.stat.uz AND the «Litsenziya» row
names CC BY 4.0 (not BY-NC/BY-SA/BY-ND). Publisher, portal URL and licence URL in the provenance are fixed
constants, not copied from the file; only the retrieval date, indicator codes/names, SIAT indicator pages and
the preparer's note are taken from it. The report says that the source is the one declared in the file.
"""

import io
import re
from datetime import date
from typing import Any

SIAT_PUBLISHER = "O‘zbekiston Respublikasi Statistika agentligi"
SIAT_TITLE = "SIAT portali"
SIAT_URL = "https://siat.stat.uz"
CC_BY_4 = "CC BY 4.0"
CC_BY_4_URL = "https://creativecommons.org/licenses/by/4.0/"

SOURCE_SHEET = "manba"
MAX_ROWS = 500
MAX_ITEMS = 50
MAX_TEXT = 300
_CC_BY_4 = re.compile(r"\bCC[\s-]?BY[\s-]?4\.0\b", re.IGNORECASE)
_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_SPACES = re.compile(r"\s+")


def _text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, date):  # a date cell (datetime is a subclass of date)
        return v.isoformat()[:10]
    return _SPACES.sub(" ", str(v)).strip()


def _fields(data: bytes) -> tuple[str, dict[str, str]] | None:
    """(sheet name, {field: value}) of the workbook's «Manba» sheet; first occurrence of a field wins."""
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 - not a readable workbook: parse_table reports the error itself
        return None
    try:
        name = next((s for s in book.sheetnames if s.strip().casefold() == SOURCE_SHEET), None)
        if name is None:
            return None
        fields: dict[str, str] = {}
        for i, row in enumerate(book[name].iter_rows(max_col=2, values_only=True)):
            if i >= MAX_ROWS:
                break
            if len(row) < 2:
                continue
            key, value = _text(row[0]), _text(row[1])
            if key and value and key not in fields:
                fields[key] = value
        return name, fields
    finally:
        book.close()


def read_declared_source(data: bytes) -> dict[str, Any] | None:
    """Provenance of a workbook that declares SIAT (CC BY 4.0) as its source in a «Manba» sheet, else None."""
    if data[:4] != b"PK\x03\x04":
        return None
    found = _fields(data)
    if found is None:
        return None
    sheet, fields = found
    source = fields.get("Manba", "")
    licence = fields.get("Litsenziya", "")
    if "siat.stat.uz" not in source.casefold() or not _CC_BY_4.search(licence):
        return None
    prov: dict[str, Any] = {
        "source": "siat",
        "declared_in": sheet,
        "publisher": SIAT_PUBLISHER,
        "title": SIAT_TITLE,
        "url": SIAT_URL,
        "license": CC_BY_4,
        "license_url": CC_BY_4_URL,
        "is_sample": False,
    }
    m = _ISO_DATE.match(fields.get("Yuklab olingan sana", ""))
    if m:
        prov["retrieved_at"] = m.group(0)
    indicators: dict[str, str] = {}
    pages: list[str] = []
    for key, value in fields.items():
        column, _, part = key.rpartition(":")
        part = part.strip()
        if part == "kodi" and len(indicators) < MAX_ITEMS:
            indicators[value[:MAX_TEXT]] = fields.get(f"{column}: nomi", "")[:MAX_TEXT]
        elif part == "sahifa" and value.startswith(SIAT_URL + "/") and len(pages) < MAX_ITEMS:
            pages.append(value[:MAX_TEXT])
    if indicators:
        prov["indicators"] = indicators
    if pages:
        prov["pages"] = list(dict.fromkeys(pages))
    if fields.get("Tayyorlagan"):
        prov["prepared_note"] = fields["Tayyorlagan"][:MAX_TEXT]
    return prov


def report_line(prov: dict[str, Any]) -> str:
    """The dataset cleaning-report line shown in the UI after upload."""
    return (
        f"Manba: {prov['publisher']}, {prov['title']} ({prov['url']}), litsenziya {prov['license']} — "
        f"fayldagi «{prov['declared_in']}» varag‘iga ko‘ra. Hisobotda manba sifatida ko‘rsatiladi."
    )
