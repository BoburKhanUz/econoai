"""CSV/XLSX → typed DataFrame with an explicit cleaning report. Nothing is changed silently.

Number formats seen in Uzbek statistics (Spike 04): decimal comma, space/NBSP thousands (`14 154,60`),
percent signs, unicode minus. The decimal separator is decided per column from evidence; when a column
gives no evidence (`1,234` only) the interpretation is reported as ambiguous.
"""

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

ColumnType = Literal["integer", "numeric", "datetime", "text"]
MAX_ROWS = 200_000
MAX_COLS = 200
NUMERIC_SHARE = 0.9  # a column is numeric when >= 90% of its non-empty cells parse as numbers
NA_TOKENS = {"", "-", "–", "—", "..", "...", "n/a", "na", "nan", "null", "none", "x", "#n/a", "#value!"}
_SPACES = re.compile(r"[\s\u00a0\u202f\u2009]+")
_NUMBER_CHARS = re.compile(r"^[+-]?[\d.,]+$")
_COMMA_DEC = re.compile(r"^[+-]?(\d+,\d{1,2}|\d+,\d{4,}|0,\d+)$")
_DOT_DEC = re.compile(r"^[+-]?(\d+\.\d{1,2}|\d+\.\d{4,}|0\.\d+)$")
# Tie-break order: ";" first, because files that use ";" do so precisely because "," is the decimal
# separator (and units in headers such as "YaIM, mlrd so‘m" add one comma per line too).
DELIMITERS = (";", "\t", ",", "|")
SNIFF_CHARS = 65536
_YEAR_HEADER = re.compile(r"^(1[89]|20)\d{2}$")
MAX_HEADER_ROWS = 3
HEADER_SEP = " / "
_HEADER_BODY_SAMPLE = 1000  # body rows used to judge whether a column holds numbers
# Trailing footnotes in statistical tables (SIAT, stat.uz, ministries): "Izoh: ...", "Manba: ...", "*) ..."
_NOTE_PREFIX = re.compile(
    r"^\s*(izoh|manba|eslatma|изоҳ|манба|эслатма|примечани|источник|note|source|[*¹²³]|\d\))",
    re.IGNORECASE,
)


class DatasetParseError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


@dataclass
class ColumnInfo:
    name: str
    original: str
    type: ColumnType
    missing: int
    invalid: int = 0  # non-empty cells that did not parse for the chosen type (set to empty)
    note: str | None = None


@dataclass
class Parsed:
    frame: pd.DataFrame
    columns: list[ColumnInfo]
    report: list[str] = field(default_factory=list)
    sheets: list[str] = field(default_factory=list)
    sheet: str | None = None
    # Multi-row headers (D-04): column name -> header parts top to bottom, e.g. ("YaIM, mlrd so‘m", "2023").
    # Only for columns whose name is exactly the joined parts; empty for single-row headers.
    header_parts: dict[str, tuple[str, ...]] = field(default_factory=dict)


def _decode(data: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise DatasetParseError("Fayl kodlashini aniqlab bo‘lmadi (UTF-8 yoki Windows-1251 kutilgan).")


def _sniff_delimiter(sample: str, truncated: bool) -> str:
    """The delimiter that splits the most lines into the same number (>= 2) of fields.

    csv.Sniffer preferred "," whenever both "," and ";" were consistent, so a semicolon file with
    decimal commas and a comma in a header ("Yil;YaIM, mlrd so‘m") was split on commas.
    """
    best, best_score = ",", 0.0
    for d in DELIMITERS:
        try:
            rows = [r for r in csv.reader(io.StringIO(sample), delimiter=d) if any(c.strip() for c in r)]
        except csv.Error:
            continue
        if truncated and len(rows) > 1:
            rows = rows[:-1]  # the last line of a truncated sample may be cut in half
        rows = rows[:200]
        if not rows:
            continue
        counts = Counter(len(r) for r in rows)
        width = max(counts, key=lambda w: (counts[w], w))
        if width < 2:
            continue
        score = counts[width] / len(rows)
        if score > best_score:
            best, best_score = d, score
    return best


def _read_csv(data: bytes, report: list[str]) -> pd.DataFrame:
    textdata, enc = _decode(data)
    delim = _sniff_delimiter(textdata[:SNIFF_CHARS], truncated=len(textdata) > SNIFF_CHARS)
    if enc != "utf-8-sig":
        report.append(f"Fayl kodlashi: {enc}.")
    try:
        return pd.read_csv(
            io.StringIO(textdata),
            sep=delim,
            dtype=str,
            keep_default_na=False,
            header=None,
            skip_blank_lines=True,
        )
    except pd.errors.ParserError:
        pass  # rows of different length (title line above the table, notes below): read them as they are
    except ValueError as e:
        raise DatasetParseError(f"CSV faylni o‘qib bo‘lmadi: {e}") from e
    try:
        rows = [r for r in csv.reader(io.StringIO(textdata), delimiter=delim) if any(c.strip() for c in r)]
    except csv.Error as e:
        raise DatasetParseError(f"CSV faylni o‘qib bo‘lmadi: {e}") from e
    width = max((len(r) for r in rows), default=0)
    return pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=str)


def _read_xlsx(data: bytes, sheet: str | None) -> tuple[pd.DataFrame, list[str], str]:
    try:
        book = pd.ExcelFile(io.BytesIO(data), engine="openpyxl")
    except Exception as e:  # noqa: BLE001 - openpyxl raises many types for broken files
        raise DatasetParseError("XLSX faylni ochib bo‘lmadi (buzilgan yoki parol bilan himoyalangan).") from e
    sheets = [str(s) for s in book.sheet_names]
    name = sheet or sheets[0]
    if name not in sheets:
        raise DatasetParseError(f"Varaq topilmadi: {name}. Mavjud varaqlar: {', '.join(sheets)}")
    df = pd.read_excel(book, sheet_name=name, header=None, dtype=object)
    return df, sheets, name


def _clean_names(raw: list) -> tuple[list[str], list[str]]:
    names, seen = [], {}
    originals = []
    for i, v in enumerate(raw):
        orig = "" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)
        n = _SPACES.sub(" ", orig).strip() or f"ustun_{i + 1}"
        base, k = n, 2
        while n in seen:
            n = f"{base}_{k}"
            k += 1
        seen[n] = True
        names.append(n)
        originals.append(orig)
    return names, originals


def _is_na(v: str) -> bool:
    return v.strip().lower() in NA_TOKENS


def _decimal_rule(values: list[str]) -> tuple[str, bool]:
    """Return (decimal separator, ambiguous) for a column of compact numeric strings."""
    comma = any(_COMMA_DEC.match(v) for v in values)
    dot = any(_DOT_DEC.match(v) for v in values)
    both = any("," in v and "." in v for v in values)
    if both:
        last = [v for v in values if "," in v and "." in v][0]
        return ("," if last.rfind(",") > last.rfind(".") else "."), False
    if comma and not dot:
        return ",", False
    if dot and not comma:
        return ".", False
    used_comma = any("," in v for v in values)
    used_dot = any("." in v for v in values)
    if used_comma and used_dot:  # e.g. "1,234" and "1.234" in one column: thousands both ways
        return ".", True
    return ".", used_comma or used_dot


def _to_number(v: str, dec: str) -> float | None:
    s = v.replace("\u2212", "-")
    if s.endswith("%"):
        s = s[:-1]
    s = _SPACES.sub("", s)
    if not _NUMBER_CHARS.match(s):
        return None
    thou = "," if dec == "." else "."
    s = s.replace(thou, "").replace(dec, ".")
    if s.count(".") > 1:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _infer(name: str, original: str, raw: pd.Series) -> tuple[pd.Series, ColumnInfo]:
    """raw: object series (strings, numbers, datetimes from Excel, or None)."""
    # Built as an object Series on purpose: Series.map() re-infers the dtype, so an Excel column of floats
    # with one empty cell came back as float64 with NaN (not None); NaN then counted as a filled cell and
    # the whole column was typed "text" with "nan" strings.
    filled = pd.Series(
        [None if v is None or (isinstance(v, float) and np.isnan(v)) else v for v in raw], dtype=object
    )
    strs = filled.map(lambda v: None if v is None else (v if isinstance(v, str) else None))
    nonempty_mask = filled.map(lambda v: v is not None and not (isinstance(v, str) and _is_na(v)))
    n_nonempty = int(nonempty_mask.sum())
    missing = len(raw) - n_nonempty
    if n_nonempty == 0:
        return pd.Series([None] * len(raw), dtype=object), ColumnInfo(name, original, "text", missing)

    # Excel already gives numbers / datetimes for typed cells
    native_num = filled.map(
        lambda v: isinstance(v, int | float | np.integer | np.floating) and not isinstance(v, bool)
    )

    compact = [_SPACES.sub("", s.replace("\u2212", "-")).rstrip("%") for s in strs.dropna() if not _is_na(s)]
    dec, ambiguous = _decimal_rule([c for c in compact if _NUMBER_CHARS.match(c)])
    nums = pd.Series(
        [
            float(v)
            if native_num[i]
            else (None if not nonempty_mask[i] or not isinstance(v, str) else _to_number(v, dec))
            for i, v in enumerate(filled)
        ],
        dtype="float64",
    )
    parsed_num = int(nums.notna().sum())
    if parsed_num >= NUMERIC_SHARE * n_nonempty:
        invalid = n_nonempty - parsed_num
        is_int = bool(nums.dropna().map(float.is_integer).all())
        note = None
        if any(isinstance(s, str) and s.strip().endswith("%") for s in strs.dropna()):
            note = "foiz belgisi olib tashlandi (qiymat o‘zgartirilmadi, 100 ga bo‘linmadi)"
        if ambiguous:
            amb = f"ajratgich noaniq: «.» o‘nlik, «,» minglik deb talqin qilindi (masalan «{compact[0]}»)"
            note = f"{note}; {amb}" if note else amb
        typ: ColumnType = "integer" if is_int else "numeric"
        return nums, ColumnInfo(name, original, typ, missing + invalid, invalid, note)

    if int(native_num.sum()) == 0:
        cleaned = filled.map(lambda v: (None if _is_na(v) else v.strip()) if isinstance(v, str) else v)
        texts = [v for v in cleaned.dropna() if isinstance(v, str)]
        iso = all(re.match(r"^\d{4}-\d{2}-\d{2}", t) for t in texts)
        dt = pd.to_datetime(cleaned, errors="coerce", dayfirst=not iso, format="mixed")
        parsed_dt = int(dt.notna().sum())
        if parsed_dt >= NUMERIC_SHARE * n_nonempty:
            invalid = n_nonempty - parsed_dt
            return dt, ColumnInfo(name, original, "datetime", missing + invalid, invalid)

    text = filled.map(lambda v: None if v is None or (isinstance(v, str) and _is_na(v)) else str(v).strip())
    return text.astype(object), ColumnInfo(name, original, "text", missing)


def _empty(v: object) -> bool:
    return v is None or (isinstance(v, float) and np.isnan(v)) or (isinstance(v, str) and _is_na(v))


def _numberlike(v: object) -> bool:
    if isinstance(v, int | float | np.integer | np.floating) and not isinstance(v, bool):
        return True
    s = _SPACES.sub("", str(v)).replace("\u2212", "-").rstrip("%")
    return bool(_NUMBER_CHARS.match(s))


def _strip_titles_and_notes(raw: pd.DataFrame, report: list[str]) -> pd.DataFrame:
    """Drop a table title above the header and footnotes below the data, and say so.

    Title: leading rows with a single filled cell, when the row after them looks like a header (its
    filled cells are text or year numbers, not data values). Notes: trailing single-cell rows that start
    like a footnote ("Izoh:", "Manba:", "*", "1)"). A data row such as "Navoiy viloyati;;;" is kept.
    """
    edge = 50  # titles and notes live at the edges; do not scan a 200 000-row body row by row
    idx = sorted(set(range(min(edge, len(raw)))) | set(range(max(0, len(raw) - edge), len(raw))))
    cells = {i: [v for v in raw.iloc[i] if not _empty(v)] for i in idx}
    if raw.shape[1] < 2 or max(len(c) for c in cells.values()) < 2:
        return raw
    lead = 0
    while lead < min(edge, len(raw)) - 1 and len(cells[lead]) <= 1:
        lead += 1
    if 0 < lead < len(raw):
        header = cells[lead]
        values = [v for v in header if _numberlike(v) and not _YEAR_HEADER.match(str(v).split(".")[0])]
        has_text = any(not _numberlike(v) for v in header)
        if len(header) < 2 or not has_text or len(values) * 2 > len(header):
            lead = 0  # the next row is data, so the single-cell row is the (partly empty) header itself
    tail = len(raw)
    while tail > max(lead + 1, len(raw) - edge):
        last = cells[tail - 1]
        if len(last) == 1 and isinstance(last[0], str) and _NOTE_PREFIX.match(last[0]):
            tail -= 1
        else:
            break
    if lead:
        titles = [str(cells[i][0]) for i in range(lead) if cells[i]]
        report.append(
            f"Jadval sarlavhasi deb {lead} ta yuqori qator o‘tkazib yuborildi"
            + (f": «{' / '.join(titles)[:200]}»" if titles else "")
            + "."
        )
    if tail < len(raw):
        notes = [str(cells[i][0]) for i in range(tail, len(raw))]
        text = " / ".join(notes)[:300]
        report.append(f"Jadval ostidagi {len(notes)} ta izoh qatori ma’lumotga qo‘shilmadi: «{text}».")
    return raw.iloc[lead:tail]


def _yearlike(v: object) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, int | np.integer):
        return bool(_YEAR_HEADER.match(str(int(v))))
    if isinstance(v, float | np.floating):
        return float(v).is_integer() and bool(_YEAR_HEADER.match(str(int(v))))
    return isinstance(v, str) and bool(_YEAR_HEADER.match(v.strip()))


def _header_label(v: object) -> str:
    if isinstance(v, float | np.floating) and float(v).is_integer():
        return str(int(v))  # 2023.0 from an Excel cell is the year 2023
    return _SPACES.sub(" ", str(v)).strip()


def _fill_header(rows: list[list]) -> tuple[list[list[str | None]], bool]:
    """Labels per header level with merged cells filled to the right; and whether any cell was filled.

    A merged cell is read as its top-left value with blanks to its right. A blank cell at level L takes the
    label of its left neighbour when both columns have a label below level L (so the label is a group over
    sub-columns, not a column such as «Hudud» spanning the header vertically) and, below the top level,
    when both sit under the same group of level L-1.
    """
    height, width = len(rows), len(rows[0])
    filled = [[not _empty(v) for v in r] for r in rows]
    labels = [
        [_header_label(v) if f else None for v, f in zip(r, fr, strict=True)]
        for r, fr in zip(rows, filled, strict=True)
    ]
    origin = [[j if filled[lv][j] else None for j in range(width)] for lv in range(height)]
    inherited = False
    for lv in range(height - 1):
        for j in range(1, width):
            if filled[lv][j] or origin[lv][j - 1] is None:
                continue
            below = [any(filled[k][c] for k in range(lv + 1, height)) for c in (j - 1, j)]
            if not all(below) or (lv and origin[lv - 1][j] != origin[lv - 1][j - 1]):
                continue
            labels[lv][j], origin[lv][j] = labels[lv][j - 1], origin[lv][j - 1]
            inherited = True
    return labels, inherited


def _body_kind(values: pd.Series) -> str:
    """'empty', 'year', 'numeric' or 'text' for a sample of a column's body cells."""
    cells = [v for v in values if not _empty(v)]
    if not cells:
        return "empty"
    nums = [v for v in cells if _numberlike(v)]
    if len(nums) < NUMERIC_SHARE * len(cells):
        return "text"
    return "year" if all(_yearlike(v) for v in nums) else "numeric"


def _norm(v: object) -> str:
    return _header_label(v).casefold()


def _multirow_header(raw: pd.DataFrame, height: int) -> list[tuple[str, ...]] | None:
    """Header parts per column when the first `height` rows form one header, else None.

    Conservative: a row is taken as a header row only when it cannot be a data row. Every filled cell of the
    lower header rows is text or a year; none is a value seen in the body of its column; at least one sits
    above a column of numbers; and the layout has the shape of merged header cells (a group label spanning
    sub-columns, or a column label spanning the rows vertically while all lower cells label number columns).
    """
    rows = [list(raw.iloc[i]) for i in range(height)]
    sample = raw.iloc[height : height + _HEADER_BODY_SAMPLE]
    width = len(rows[0])
    filled = [[not _empty(v) for v in r] for r in rows]
    leaf = height - 1
    if sum(filled[leaf]) < 2:
        return None
    for lv in range(1, height):
        cells = [v for v, f in zip(rows[lv], filled[lv], strict=True) if f]
        if not cells or any(_numberlike(v) and not _yearlike(v) for v in cells):
            return None
    kinds = [_body_kind(sample.iloc[:, j]) for j in range(width)]
    body_text: dict[int, set[str]] = {}
    for lv in range(1, height):
        for j, v in enumerate(rows[lv]):
            if not filled[lv][j]:
                continue
            if kinds[j] == "year" and _numberlike(v):
                return None  # «2020» above a column of years is the first data row
            if kinds[j] == "text":
                if j not in body_text:
                    body_text[j] = {_norm(b) for b in raw.iloc[height:, j] if not _empty(b)}
                if _norm(v) in body_text[j]:
                    return None  # the cell repeats a body value: it is data
    labels, horizontal = _fill_header(rows)

    def labels_number_column(j: int) -> bool:
        v = rows[leaf][j]
        return kinds[j] in ("numeric", "year") and (not _numberlike(v) or kinds[j] == "numeric")

    leaf_cols = [j for j in range(width) if filled[leaf][j]]
    if not any(labels_number_column(j) for j in leaf_cols):
        return None
    strong = all(labels_number_column(j) for j in leaf_cols)
    vertical = any(any(filled[lv][j] for lv in range(leaf)) and not filled[leaf][j] for j in range(width))
    standalone = any(
        filled[leaf][j] and all(labels[lv][j] is None for lv in range(leaf)) for j in range(width)
    )
    if not ((horizontal and (vertical or standalone or strong)) or (vertical and strong)):
        return None
    parts: list[tuple[str, ...]] = []
    for j in range(width):
        seen: list[str] = []
        for lv in range(height):
            lab = labels[lv][j]
            if lab and lab.casefold() not in (s.casefold() for s in seen):
                seen.append(lab)
        parts.append(tuple(seen))
    return parts


def _header_rows(raw: pd.DataFrame) -> tuple[int, list[tuple[str, ...]] | None]:
    """(number of header rows, header parts per column or None for a single-row header)."""
    if raw.shape[1] < 2:
        return 1, None
    for height in range(MAX_HEADER_ROWS, 1, -1):
        if len(raw) > height:
            parts = _multirow_header(raw, height)
            if parts is not None:
                return height, parts
    return 1, None


def _column_year(name: str, header_parts: dict[str, tuple[str, ...]]) -> tuple[str | None, int] | None:
    """(group label or None, year) for a year column: «2023», or «YaIM / 2023» from a multi-row header."""
    if _YEAR_HEADER.match(name):
        return None, int(name)
    parts = header_parts.get(name)
    if parts and len(parts) > 1 and _YEAR_HEADER.match(parts[-1]):
        return HEADER_SEP.join(parts[:-1]), int(parts[-1])
    return None


def parse_table(data: bytes, filename: str, sheet: str | None = None) -> Parsed:
    if not data:
        raise DatasetParseError("Fayl bo‘sh.")
    report: list[str] = []
    lower = filename.lower()
    sheets: list[str] = []
    sheet_name = None
    if data[:4] == b"PK\x03\x04" or lower.endswith((".xlsx", ".xlsm")):
        raw, sheets, sheet_name = _read_xlsx(data, sheet)
        if len(sheets) > 1:
            report.append(f"Varaq: «{sheet_name}» ({len(sheets)} ta varaqdan).")
    elif lower.endswith(".xls"):
        raise DatasetParseError(
            "Eski .xls format qo‘llab-quvvatlanmaydi. Faylni .xlsx yoki .csv sifatida saqlang."
        )
    else:
        raw = _read_csv(data, report)

    raw = raw.dropna(how="all")
    raw = raw.loc[~raw.apply(lambda r: all(isinstance(v, str) and _is_na(v) or v is None for v in r), axis=1)]
    if raw.empty:
        raise DatasetParseError("Faylda ma’lumot topilmadi.")
    raw = _strip_titles_and_notes(raw, report)
    height, parts = _header_rows(raw)
    top = [j for j, v in enumerate(raw.iloc[0]) if not _empty(v)]
    if parts is not None and len(top) == 1 and not _empty(raw.iloc[height - 1, top[0]]):
        # One label over the whole table above a row of years (the title trimmer keeps it, because a row
        # of years can be data): it is the table title, not a group of columns. A single label with nothing
        # below it («Hudud» spanning the header rows) is a column name and stays.
        title = str(raw.iloc[0, top[0]])[:200]
        report.append(f"Jadval sarlavhasi deb 1 ta yuqori qator o‘tkazib yuborildi: «{title}».")
        raw = raw.iloc[1:]
        height, parts = _header_rows(raw)
    header_parts: dict[str, tuple[str, ...]] = {}
    if parts is None:
        names, originals = _clean_names(list(raw.iloc[0]))
    else:
        names, originals = _clean_names([HEADER_SEP.join(p) or None for p in parts])
        header_parts = {n: p for n, p in zip(names, parts, strict=True) if p and n == HEADER_SEP.join(p)}
        combined = [n for n, p in zip(names, parts, strict=True) if len(p) > 1] or names
        report.append(
            f"Sarlavha {height} qatordan iborat: ustun nomlari «yuqori{HEADER_SEP}quyi» ko‘rinishida "
            "birlashtirildi (birlashtirilgan katakning nomi ostidagi barcha ustunlarga berildi): "
            + ", ".join(f"«{n}»" for n in combined[:6])
            + (f" va yana {len(combined) - 6} ta" if len(combined) > 6 else "")
            + "."
        )
    body = raw.iloc[height:].reset_index(drop=True)
    body.columns = names
    empty_cols = [
        c
        for c in names
        if body[c]
        .map(
            lambda v: (
                v is None or (isinstance(v, float) and np.isnan(v)) or (isinstance(v, str) and _is_na(v))
            )
        )
        .all()
    ]
    if empty_cols:
        body = body.drop(columns=empty_cols)
        report.append(f"Bo‘sh ustunlar olib tashlandi: {len(empty_cols)} ta.")
    if body.empty or not len(body.columns):
        raise DatasetParseError("Sarlavhadan keyin ma’lumot qatorlari yo‘q.")
    if len(body) > MAX_ROWS:
        raise DatasetParseError(f"Qatorlar juda ko‘p ({len(body)}). Ko‘pi bilan {MAX_ROWS} ta.")
    if len(body.columns) > MAX_COLS:
        raise DatasetParseError(f"Ustunlar juda ko‘p ({len(body.columns)}). Ko‘pi bilan {MAX_COLS} ta.")
    renamed = [
        f"«{o}» → «{n}»"
        for n, o in zip(names, originals, strict=True)
        if n not in empty_cols and o.strip() != n
    ]
    if renamed:
        report.append(
            "Ustun nomlari tozalandi: " + ", ".join(renamed[:10]) + (" …" if len(renamed) > 10 else "") + "."
        )

    out, infos = {}, []
    orig_by_name = dict(zip(names, originals, strict=True))
    for c in body.columns:
        series, info = _infer(c, orig_by_name[c], body[c].reset_index(drop=True))
        out[c] = series
        infos.append(info)
        if info.invalid:
            report.append(
                f"«{c}»: {info.invalid} ta qiymat {info.type} sifatida o‘qilmadi va bo‘sh deb olindi."
            )
        if info.note:
            report.append(f"«{c}»: {info.note}.")
    frame = pd.DataFrame(out)
    for info in infos:
        if info.type == "integer" and frame[info.name].notna().all():
            frame[info.name] = frame[info.name].astype("int64")
    dups = int(frame.duplicated().sum())
    if dups:
        report.append(
            f"{dups} ta qator boshqa qatorning aynan takrori (olib tashlanmadi — manba faylni tekshiring)."
        )
    years = [y for c in frame.columns if (y := _column_year(str(c), header_parts))]
    if len(years) >= 3:
        span = f"{years[0][1]}–{years[-1][1]}"
        report.append(
            f"Jadval keng formatda: yillar ustunlarda ({span}, {len(years)} ta). Vaqt qatori "
            "va panel tahlili uchun uzun format kerak (har qatorda: obyekt, yil, qiymat)."
        )
    report.insert(0, f"{len(frame)} ta qator, {len(frame.columns)} ta ustun o‘qildi.")
    header_parts = {n: p for n, p in header_parts.items() if n in frame.columns}
    return Parsed(
        frame=frame, columns=infos, report=report, sheets=sheets, sheet=sheet_name, header_parts=header_parts
    )


def year_columns(parsed: Parsed) -> list[str]:
    return [c.name for c in parsed.columns if _column_year(c.name, parsed.header_parts)]


def to_long(parsed: Parsed) -> Parsed:
    """Wide table with years as columns (SIAT/stat.uz exports) -> one row per (object, year).

    Opt-in only (the user asks for it at upload). Values are moved, never changed: missing cells stay
    missing and are counted. Non-year columns (code, region name, unit, ...) are repeated on every row.
    Year columns from a multi-row header («YaIM / 2023», «YaIM / 2024») count as years; with one group
    label the values go to «Qiymat» (the label is kept as its note), with several labels («YaIM / 2023»,
    «Aholi / 2023») each label becomes its own value column.
    """
    years = year_columns(parsed)
    if len(years) < 2:
        raise DatasetParseError(
            "Uzun formatga o‘tkazish uchun kamida 2 ta yil ustuni kerak (masalan «2020», «2021»)."
        )
    info = {c.name: c for c in parsed.columns}
    not_numeric = [y for y in years if info[y].type not in ("integer", "numeric")]
    if not_numeric:
        raise DatasetParseError(
            "Yil ustunlaridagi qiymatlar son emas, uzun formatga o‘tkazilmadi: " + ", ".join(not_numeric[:10])
        )
    ids = [c.name for c in parsed.columns if c.name not in years]
    year_col = "Yil" if "Yil" not in ids else "Yil_2"
    of: dict[str, tuple[str | None, int]] = {}
    groups: dict[str | None, list[str]] = {}
    for n in years:
        year = _column_year(n, parsed.header_parts)
        assert year is not None  # year_columns() kept only these
        of[n] = year
        groups.setdefault(of[n][0], []).append(n)
    if len(groups) > 1:
        return _to_long_groups(parsed, ids, year_col, groups, of)
    (label,) = groups
    value_col = "Qiymat" if "Qiymat" not in ids else "Qiymat_2"
    if len(parsed.frame) * len(years) > MAX_ROWS:
        raise DatasetParseError(
            f"Uzun formatda qatorlar juda ko‘p ({len(parsed.frame) * len(years)}). Ko‘pi bilan {MAX_ROWS} ta."
        )
    wide = parsed.frame.reset_index(drop=True).assign(_row=lambda f: range(len(f)))
    long = wide.melt(id_vars=[*ids, "_row"], value_vars=years, var_name=year_col, value_name=value_col)
    long[year_col] = long[year_col].map(lambda n: of[n][1]).astype("int64")
    long[value_col] = long[value_col].astype("float64")
    long = long.sort_values(["_row", year_col], kind="stable").drop(columns="_row").reset_index(drop=True)
    missing = int(long[value_col].isna().sum())
    is_int = bool(long[value_col].dropna().map(float.is_integer).all())
    cols = [info[n] for n in ids] + [
        ColumnInfo(
            year_col,
            year_col,
            "integer",
            0,
            note=f"asl yil ustunlari: «{years[0]}»–«{years[-1]}»"
            if label
            else f"asl yil ustunlari: {years[0]}–{years[-1]}",
        ),
        ColumnInfo(
            value_col,
            label or value_col,
            "integer" if is_int else "numeric",
            missing,
            note=f"sarlavha: «{label}»" if label else None,
        ),
    ]
    if is_int and not missing:
        long[value_col] = long[value_col].astype("int64")
    report = [f"{len(long)} ta qator, {len(long.columns)} ta ustun (uzun format)."]
    report += [r for r in parsed.report[1:] if "keng formatda" not in r]
    report.append(
        f"Keng jadval uzun formatga o‘tkazildi: {len(years)} ta yil ustuni "
        f"({of[years[0]][1]}–{of[years[-1]][1]}) → «{year_col}» va «{value_col}»"
        + (f" (umumiy sarlavha «{label}»)" if label else "")
        + "; qiymatlar o‘zgartirilmadi"
        + (f", {missing} ta bo‘sh katak bo‘sh qoldi" if missing else "")
        + "."
    )
    return Parsed(frame=long, columns=cols, report=report, sheets=parsed.sheets, sheet=parsed.sheet)


def _to_long_groups(
    parsed: Parsed,
    ids: list[str],
    year_col: str,
    groups: dict[str | None, list[str]],
    of: dict[str, tuple[str | None, int]],
) -> Parsed:
    """Several indicators over the same years («YaIM / 2023», «Aholi / 2023») -> one value column each."""
    all_years = sorted({y for _, y in of.values()})
    n_long = len(parsed.frame) * len(all_years)
    if n_long > MAX_ROWS:
        raise DatasetParseError(f"Uzun formatda qatorlar juda ko‘p ({n_long}). Ko‘pi bilan {MAX_ROWS} ta.")
    used = {*ids, year_col}
    value_cols: dict[str | None, str] = {}
    for label in groups:
        base = label or "Qiymat"
        name, k = base, 2
        while name in used:
            name = f"{base}_{k}"
            k += 1
        used.add(name)
        value_cols[label] = name
    wide = parsed.frame.reset_index(drop=True).assign(_row=lambda f: range(len(f)))
    long: pd.DataFrame | None = None
    for label, names in groups.items():
        part = (
            wide[["_row", *names]]
            .rename(columns={n: of[n][1] for n in names})
            .melt(id_vars="_row", var_name=year_col, value_name=value_cols[label])
        )
        long = part if long is None else long.merge(part, on=["_row", year_col], how="outer")
    assert long is not None  # groups is never empty
    long = wide[[*ids, "_row"]].merge(long, on="_row", how="inner")
    long[year_col] = long[year_col].astype("int64")
    long = long.sort_values(["_row", year_col], kind="stable").drop(columns="_row").reset_index(drop=True)
    info = {c.name: c for c in parsed.columns}
    years = [n for names in groups.values() for n in names]
    cols = [info[n] for n in ids] + [
        ColumnInfo(
            year_col,
            year_col,
            "integer",
            0,
            note=f"asl yil ustunlari: {len(years)} ta ({all_years[0]}–{all_years[-1]})",
        ),
    ]
    missing_total = 0
    for label, names in groups.items():
        vc = value_cols[label]
        long[vc] = long[vc].astype("float64")
        missing = int(long[vc].isna().sum())
        missing_total += missing
        is_int = bool(long[vc].dropna().map(float.is_integer).all())
        if is_int and not missing:
            long[vc] = long[vc].astype("int64")
        note = f"asl ustunlar: «{names[0]}»" + (f"–«{names[-1]}»" if len(names) > 1 else "")
        cols.append(ColumnInfo(vc, label or vc, "integer" if is_int else "numeric", missing, note=note))
    report = [f"{len(long)} ta qator, {len(long.columns)} ta ustun (uzun format)."]
    report += [r for r in parsed.report[1:] if "keng formatda" not in r]
    report.append(
        f"Keng jadval uzun formatga o‘tkazildi: {len(years)} ta yil ustuni "
        f"({all_years[0]}–{all_years[-1]}) → «{year_col}» va {len(groups)} ta qiymat ustuni ("
        + ", ".join(f"«{v}»" for v in value_cols.values())
        + "); qiymatlar o‘zgartirilmadi"
        + (f", {missing_total} ta bo‘sh katak bo‘sh qoldi" if missing_total else "")
        + "."
    )
    return Parsed(frame=long, columns=cols, report=report, sheets=parsed.sheets, sheet=parsed.sheet)
