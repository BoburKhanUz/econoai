import io
from datetime import datetime

import pandas as pd
import pytest
from openpyxl import Workbook

from app.datasets.parsing import DatasetParseError, parse_table


def info(parsed, name):
    return next(c for c in parsed.columns if c.name == name)


def test_uzbek_csv_semicolon_decimal_comma_space_thousands():
    data = (
        "Hudud;Yil;YaIM, mlrd so‘m;Inflyatsiya\n"
        "Toshkent;2023;14 154,60;8,8%\n"
        "Samarqand;2023;1\u00a0020,5;9,1%\n"
        "Buxoro;2023;..;−0,5%\n"
    ).encode()
    p = parse_table(data, "hududlar.csv")
    assert list(p.frame.columns) == ["Hudud", "Yil", "YaIM, mlrd so‘m", "Inflyatsiya"]
    assert info(p, "Yil").type == "integer" and p.frame["Yil"].dtype == "int64"
    assert info(p, "YaIM, mlrd so‘m").type == "numeric"
    assert p.frame["YaIM, mlrd so‘m"].tolist()[:2] == [14154.6, 1020.5]
    assert pd.isna(p.frame["YaIM, mlrd so‘m"][2]) and info(p, "YaIM, mlrd so‘m").missing == 1
    assert p.frame["Inflyatsiya"].tolist() == [8.8, 9.1, -0.5]
    assert "foiz" in info(p, "Inflyatsiya").note
    assert info(p, "Hudud").type == "text"
    assert p.report[0] == "3 ta qator, 4 ta ustun o‘qildi."


def test_dot_decimal_with_comma_thousands():
    p = parse_table(b'a,b\n"1,234.5",1\n"2,000.25",2\n', "x.csv")
    assert p.frame["a"].tolist() == [1234.5, 2000.25]


def test_ambiguous_separator_is_reported():
    p = parse_table(b'v\n"1,234"\n"2,500"\n', "x.csv")
    assert p.frame["v"].tolist() == [1234, 2500]
    assert "noaniq" in info(p, "v").note and any("noaniq" in r for r in p.report)


def test_headers_cleaned_and_empty_columns_dropped():
    p = parse_table(b"x,,x,  a   b ,bo'sh\n1,2,3,4,\n5,6,7,8,-\n", "x.csv")
    assert list(p.frame.columns) == ["x", "ustun_2", "x_2", "a b"]
    assert any("Bo‘sh ustunlar" in r for r in p.report)
    assert any("«  a   b » → «a b»" in r for r in p.report)


def test_invalid_numbers_are_counted_not_hidden():
    rows = "\n".join(f"{i}" for i in range(1, 20))
    p = parse_table(f"n\n{rows}\nxato\n".encode(), "x.csv")
    c = info(p, "n")
    assert c.type == "numeric" or c.type == "integer"
    assert c.invalid == 1 and any("o‘qilmadi" in r for r in p.report)


def test_dates_day_first_and_iso():
    p = parse_table(b"sana,iso\n31.01.2024,2024-01-31\n29.02.2024,2024-02-29\n", "x.csv")
    assert info(p, "sana").type == "datetime" and info(p, "iso").type == "datetime"
    assert p.frame["sana"].dt.month.tolist() == [1, 2]


def test_cp1251_cyrillic_csv():
    data = "Регион;Значение\nТашкент;1,5\n".encode("cp1251")
    p = parse_table(data, "ru.csv")
    assert list(p.frame.columns) == ["Регион", "Значение"] and p.frame["Значение"][0] == 1.5
    assert any("cp1251" in r for r in p.report)


def xlsx_bytes(sheets: dict[str, list[list]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_xlsx_typed_cells_and_sheet_choice():
    data = xlsx_bytes(
        {
            "Izoh": [["faqat matn"]],
            "Ma’lumot": [
                ["yil", "qiymat", "sana"],
                [2020, 1.5, datetime(2020, 1, 1)],
                [2021, "2,5", datetime(2021, 1, 1)],
            ],
        }
    )
    p = parse_table(data, "f.xlsx", sheet="Ma’lumot")
    assert p.sheets == ["Izoh", "Ma’lumot"] and p.sheet == "Ma’lumot"
    assert p.frame["yil"].tolist() == [2020, 2021] and p.frame["qiymat"].tolist() == [1.5, 2.5]
    assert info(p, "sana").type == "datetime"
    with pytest.raises(DatasetParseError, match="Varaq topilmadi"):
        parse_table(data, "f.xlsx", sheet="Yo‘q")


@pytest.mark.parametrize(
    "data,name,msg",
    [
        (b"", "x.csv", "bo‘sh"),
        (b"\xd0\xcf\x11\xe0", "old.xls", ".xls"),
        (b"PK\x03\x04broken", "b.xlsx", "ochib bo‘lmadi"),
        (b"faqat_sarlavha\n", "x.csv", "qatorlari yo‘q"),
    ],
)
def test_parse_errors_are_uzbek(data, name, msg):
    with pytest.raises(DatasetParseError, match=msg):
        parse_table(data, name)
