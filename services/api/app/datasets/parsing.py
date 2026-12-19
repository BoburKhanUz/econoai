"""CSV/XLSX → typed DataFrame with an explicit cleaning report. Nothing is changed silently.

Number formats seen in Uzbek statistics (Spike 04): decimal comma, space/NBSP thousands (`14 154,60`),
percent signs, unicode minus. The decimal separator is decided per column from evidence; when a column
gives no evidence (`1,234` only) the interpretation is reported as ambiguous.
"""

import csv
import io
import re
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


def _decode(data: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise DatasetParseError("Fayl kodlashini aniqlab bo‘lmadi (UTF-8 yoki Windows-1251 kutilgan).")


def _read_csv(data: bytes, report: list[str]) -> pd.DataFrame:
    textdata, enc = _decode(data)
    sample = textdata[:65536]
    try:
        delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delim = ";" if sample.count(";") > sample.count(",") else ","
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
    except (pd.errors.ParserError, ValueError) as e:
        raise DatasetParseError(f"CSV faylni o‘qib bo‘lmadi: {e}") from e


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
    filled = raw.map(lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else v)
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
    names, originals = _clean_names(list(raw.iloc[0]))
    body = raw.iloc[1:].reset_index(drop=True)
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
    report.insert(0, f"{len(frame)} ta qator, {len(frame.columns)} ta ustun o‘qildi.")
    return Parsed(frame=frame, columns=infos, report=report, sheets=sheets, sheet=sheet_name)
