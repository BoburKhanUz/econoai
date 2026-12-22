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


def test_semicolon_wins_when_header_has_a_comma_and_values_use_decimal_commas():
    # Both "," and ";" split every line into 2 fields; csv.Sniffer used to pick "," (wrong columns).
    data = "Йил;ЯИМ, млрд сўм\n2020;580 203,2\n2021;734 587,7\n".encode()
    p = parse_table(data, "yaim.csv")
    assert list(p.frame.columns) == ["Йил", "ЯИМ, млрд сўм"]
    assert p.frame["ЯИМ, млрд сўм"].tolist() == [580203.2, 734587.7]


def test_comma_and_tab_files_still_detected():
    assert list(parse_table(b"a,b\n1.5,2\n2.5,3\n", "x.csv").frame.columns) == ["a", "b"]
    p = parse_table(b"a\tb\n1,5\t2\n2,5\t3\n", "x.tsv")
    assert p.frame["a"].tolist() == [1.5, 2.5]


def test_csv_title_above_table_and_notes_below_are_reported_not_parsed():
    data = (
        "Ялпи ички маҳсулот (жорий нархларда)\n"
        "\n"
        "Йил;ЯИМ;Аҳоли\n"
        "2020;580 203,2;34 558,9\n"
        "2021;734 587,7;35 271,3\n"
        "Izoh: 2021 yil ma’lumoti dastlabki\n"
    ).encode()
    p = parse_table(data, "siat.csv")  # rows of different length used to raise a pandas C error
    assert list(p.frame.columns) == ["Йил", "ЯИМ", "Аҳоли"]
    assert p.frame["Йил"].tolist() == [2020, 2021] and p.frame["Аҳоли"].tolist() == [34558.9, 35271.3]
    assert any("sarlavhasi" in r and "Ялпи ички маҳсулот" in r for r in p.report)
    assert any("izoh qatori" in r and "dastlabki" in r for r in p.report)


def test_single_cell_header_row_is_not_mistaken_for_a_title():
    p = parse_table(b"yil;\n2020;5\n2021;6\n", "x.csv")
    assert list(p.frame.columns) == ["yil", "ustun_2"] and p.frame["yil"].tolist() == [2020, 2021]
    assert not any("sarlavhasi" in r for r in p.report)


def test_data_row_with_only_a_name_is_kept():
    p = parse_table(b"Hudud;2020;2021\nAndijon;1,5;2,5\nNavoiy;;\n", "x.csv")
    assert p.frame["Hudud"].tolist() == ["Andijon", "Navoiy"]
    assert not any("izoh qatori" in r for r in p.report)


def test_siat_like_wide_xlsx_with_title_and_footnote():
    data = xlsx_bytes(
        {
            "Sheet": [
                ["Doimiy aholi soni (jami), ming kishi"],
                [None],
                ["Code", "Hudud", 2019, 2020, 2021],
                [1700, "O‘zbekiston Respublikasi", 33255.5, 33905.2, 34558.9],
                [1703, "Andijon viloyati", 3127.7, 3188.7, 3253.5],
                [None],
                ["Izoh: 2021 yil dastlabki ma'lumot"],
            ]
        }
    )
    p = parse_table(data, "siat.xlsx")
    assert list(p.frame.columns) == ["Code", "Hudud", "2019", "2020", "2021"]
    assert p.frame["2021"].tolist() == [34558.9, 3253.5] and info(p, "2019").type == "numeric"
    joined = "\n".join(p.report)
    assert "Doimiy aholi soni" in joined and "izoh qatori" in joined
    assert "keng formatda" in joined and "2019–2021" in joined


def test_exact_duplicate_rows_are_reported_not_removed():
    p = parse_table(b"yil;v\n2020;1,5\n2020;1,5\n2021;2,5\n", "x.csv")
    assert len(p.frame) == 3
    assert any("1 ta qator boshqa qatorning aynan takrori" in r for r in p.report)


SIAT_WIDE = [
    ["Doimiy aholi soni (jami), ming kishi"],
    ["Code", "Hudud", 2019, 2020, 2021],
    [1700, "O‘zbekiston Respublikasi", 33255.5, 33905.2, 34558.9],
    [1703, "Andijon viloyati", 3127.7, None, 3253.5],
]


def test_to_long_moves_values_without_changing_them():
    from app.datasets.parsing import to_long

    p = to_long(parse_table(xlsx_bytes({"Sheet": SIAT_WIDE}), "siat.xlsx"))
    assert list(p.frame.columns) == ["Code", "Hudud", "Yil", "Qiymat"]
    assert p.frame[["Code", "Yil"]].values.tolist() == [
        [1700, 2019],
        [1700, 2020],
        [1700, 2021],
        [1703, 2019],
        [1703, 2020],
        [1703, 2021],
    ]
    assert p.frame["Qiymat"].tolist()[:3] == [33255.5, 33905.2, 34558.9]
    assert pd.isna(p.frame["Qiymat"][4]) and info(p, "Qiymat").missing == 1  # not filled
    assert info(p, "Yil").type == "integer" and p.frame["Yil"].dtype == "int64"
    assert p.report[0] == "6 ta qator, 4 ta ustun (uzun format)."
    joined = "\n".join(p.report)
    assert "uzun formatga o‘tkazildi" in joined and "1 ta bo‘sh katak" in joined
    assert "Doimiy aholi soni" in joined and "keng formatda" not in joined


def test_to_long_refuses_tables_without_numeric_year_columns():
    from app.datasets.parsing import to_long

    with pytest.raises(DatasetParseError, match="kamida 2 ta yil"):
        to_long(parse_table(b"yil;v\n2020;1\n2021;2\n", "x.csv"))
    with pytest.raises(DatasetParseError, match="son emas"):
        to_long(parse_table(b"Hudud;2020;2021\nA;bor;yo'q\nB;bor;bor\n", "x.csv"))


def test_xlsx_numeric_columns_with_empty_cells_stay_numeric():
    # Regression: a float column with one empty Excel cell was typed "text" and stored "nan" strings.
    data = xlsx_bytes(
        {
            "S": [
                ["yil", "yaim", "aholi"],
                [2020, 1.5, 100],
                [2021, None, 101],
                [2022, 3.5, None],
                [2023, 4.5, 103],
            ]
        }
    )
    p = parse_table(data, "f.xlsx")
    assert info(p, "yaim").type == "numeric" and info(p, "yaim").missing == 1
    assert info(p, "aholi").type == "integer" and info(p, "aholi").missing == 1
    assert p.frame["yaim"].tolist()[0] == 1.5 and pd.isna(p.frame["yaim"][1])
    assert pd.isna(p.frame["aholi"][2]) and p.frame["aholi"][3] == 103


# D-04: multi-row (merged) headers. Workbooks are written here; values are made up for the tests.
def merged_xlsx(rows: list[list], merges: tuple[str, ...] = ()) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    for m in merges:
        ws.merge_cells(m)  # openpyxl keeps the top-left value only, like an exported SIAT table
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


TWO_ROW = [
    ["Hudud", "YaIM, mlrd so‘m", None, "Aholi, ming kishi", None],
    [None, 2023, 2024, 2023, 2024],
    ["Andijon viloyati", 1.5, 2.5, 3000, 3100],
    ["Buxoro viloyati", 1.25, None, 1900, 1950],
]
TWO_ROW_MERGES = ("A1:A2", "B1:C1", "D1:E1")


def test_two_row_merged_header_is_combined_with_numeric_types():
    p = parse_table(merged_xlsx(TWO_ROW, TWO_ROW_MERGES), "siat.xlsx")
    assert list(p.frame.columns) == [
        "Hudud",
        "YaIM, mlrd so‘m / 2023",
        "YaIM, mlrd so‘m / 2024",
        "Aholi, ming kishi / 2023",
        "Aholi, ming kishi / 2024",
    ]
    assert len(p.frame) == 2  # the year row is not a data row
    assert info(p, "Hudud").type == "text"
    assert info(p, "YaIM, mlrd so‘m / 2023").type == "numeric"
    assert info(p, "YaIM, mlrd so‘m / 2024").missing == 1
    assert info(p, "Aholi, ming kishi / 2024").type == "integer"
    assert p.frame["Aholi, ming kishi / 2024"].dtype == "int64"
    assert p.frame["YaIM, mlrd so‘m / 2023"].tolist() == [1.5, 1.25]
    line = next(r for r in p.report if "qatordan iborat" in r)
    assert line.startswith(
        "Sarlavha 2 qatordan iborat: ustun nomlari «yuqori / quyi» ko‘rinishida birlashtirildi"
    )
    assert "«YaIM, mlrd so‘m / 2023»" in line
    assert p.header_parts["YaIM, mlrd so‘m / 2024"] == ("YaIM, mlrd so‘m", "2024")
    assert any("keng formatda" in r and "2023–2024, 4 ta" in r for r in p.report)


def test_two_row_header_in_csv_with_blank_cells_and_units_row():
    data = (
        "Hudud;YaIM;;Aholi;\n"
        ";2023;2024;2023;2024\n"
        "Andijon;1,5;2,5;3 000;3 100\n"
        "Buxoro;1,25;2,25;1 900;1 950\n"
    )
    p = parse_table(data.encode(), "x.csv")
    assert list(p.frame.columns) == ["Hudud", "YaIM / 2023", "YaIM / 2024", "Aholi / 2023", "Aholi / 2024"]
    assert p.frame["Aholi / 2023"].tolist() == [3000, 1900]
    # A units row under a full header row (no merged cells): «Hudud» spans both rows, units label numbers.
    units = merged_xlsx(
        [["Hudud", "YaIM", "Aholi"], [None, "mlrd so‘m", "ming kishi"], ["Andijon", 1.5, 3000]]
    )
    q = parse_table(units, "u.xlsx")
    assert list(q.frame.columns) == ["Hudud", "YaIM / mlrd so‘m", "Aholi / ming kishi"]
    assert info(q, "YaIM / mlrd so‘m").type == "numeric" and len(q.frame) == 1


def test_three_row_header_and_identical_parts_not_repeated():
    rows = [
        ["Hudud", "Iqtisodiyot", None, None, None, "Izoh"],
        [None, "YaIM", None, "Aholi", None, "Izoh"],
        [None, 2023, 2024, 2023, 2024, None],
        ["Andijon", 1.5, 2.5, 3000, 3100, "dastlabki"],
        ["Buxoro", 1.25, 2.25, 1900, 1950, None],
    ]
    p = parse_table(merged_xlsx(rows, ("A1:A3", "B1:E1", "B2:C2", "D2:E2")), "x.xlsx")
    assert list(p.frame.columns) == [
        "Hudud",
        "Iqtisodiyot / YaIM / 2023",
        "Iqtisodiyot / YaIM / 2024",
        "Iqtisodiyot / Aholi / 2023",
        "Iqtisodiyot / Aholi / 2024",
        "Izoh",  # «Izoh» written in two header rows stays «Izoh», not «Izoh / Izoh»
    ]
    assert len(p.frame) == 2 and info(p, "Iqtisodiyot / Aholi / 2024").type == "integer"
    assert any(r.startswith("Sarlavha 3 qatordan iborat") for r in p.report)


def test_title_row_above_two_row_header():
    rows = [["Hududlar bo‘yicha yalpi hududiy mahsulot (test jadvali)"], [None], *TWO_ROW]
    p = parse_table(merged_xlsx(rows, ("A3:A4", "B3:C3", "D3:E3")), "siat.xlsx")
    assert list(p.frame.columns)[1] == "YaIM, mlrd so‘m / 2023" and len(p.frame) == 2
    joined = "\n".join(p.report)
    assert "Jadval sarlavhasi deb 1 ta yuqori qator" in joined and "yalpi hududiy" in joined
    assert "Sarlavha 2 qatordan iborat" in joined


@pytest.mark.parametrize(
    "rows",
    [
        # second row holds numbers: it is data (the blank header cell stays «ustun_3»)
        [["Hudud", "YaIM", None], [None, 1.5, 2.5], ["Andijon", 3.5, 4.5]],
        # field/value sheet (R-5 «Manba» layout): text rows under a full header are data
        [["Maydon", "Qiymat"], ["Manba", "SIAT"], ["Litsenziya", "CC BY 4.0"]],
        # unnamed column and a text value in the first data row
        [["Hudud", "Yil", None], ["Andijon", 2020, "yaxshi"], ["Buxoro", 2021, 5]],
        # a year above a column of years is the first data row
        [["Yil", "YaIM", None], [2020, "dastlabki", "izoh"], [2021, 2.5, None], [2022, 3.5, None]],
        # the region in the second row also appears below: data
        [["Hudud", "YaIM", None], ["Andijon", "n.a.", "izoh"], ["Andijon", 2.5, None], ["Buxoro", 3, None]],
    ],
)
def test_second_row_that_can_be_data_stays_data(rows):
    p = parse_table(merged_xlsx(rows), "x.xlsx")
    assert len(p.frame) == len(rows) - 1
    assert not any("qatordan iborat" in r for r in p.report) and p.header_parts == {}
    assert [c.name for c in p.columns][:2] == [str(v) for v in rows[0][:2]]


def test_single_row_headers_unchanged():
    p = parse_table(xlsx_bytes({"Sheet": SIAT_WIDE}), "siat.xlsx")
    assert list(p.frame.columns) == ["Code", "Hudud", "2019", "2020", "2021"] and len(p.frame) == 2
    assert p.header_parts == {} and not any("qatordan iborat" in r for r in p.report)


def test_long_format_with_two_row_header_one_value_column_per_indicator():
    from app.datasets.parsing import to_long

    p = to_long(parse_table(merged_xlsx(TWO_ROW, TWO_ROW_MERGES), "siat.xlsx"))
    assert list(p.frame.columns) == ["Hudud", "Yil", "YaIM, mlrd so‘m", "Aholi, ming kishi"]
    assert p.frame.values.tolist()[:2] == [
        ["Andijon viloyati", 2023, 1.5, 3000],
        ["Andijon viloyati", 2024, 2.5, 3100],
    ]
    assert pd.isna(p.frame["YaIM, mlrd so‘m"][3]) and info(p, "YaIM, mlrd so‘m").missing == 1  # not filled
    assert info(p, "Aholi, ming kishi").type == "integer" and p.frame["Yil"].dtype == "int64"
    assert p.report[0] == "4 ta qator, 4 ta ustun (uzun format)."
    joined = "\n".join(p.report)
    assert "Sarlavha 2 qatordan iborat" in joined and "keng formatda" not in joined
    assert "→ «Yil» va 2 ta qiymat ustuni («YaIM, mlrd so‘m», «Aholi, ming kishi»)" in joined
    assert "1 ta bo‘sh katak" in joined


def test_long_format_with_one_group_label_over_years():
    from app.datasets.parsing import to_long

    rows = [
        ["Doimiy aholi soni (test jadvali)"],
        ["Hudud", "Aholi, ming kishi", None, None],
        [None, 2019, 2020, 2021],
        ["Andijon", 3127.7, 3188.7, 3253.5],
        ["Buxoro", 1923.9, None, 1990.5],
    ]
    p = to_long(parse_table(merged_xlsx(rows, ("A2:A3", "B2:D2")), "x.xlsx"))
    assert list(p.frame.columns) == ["Hudud", "Yil", "Qiymat"]
    assert p.frame["Yil"].tolist() == [2019, 2020, 2021] * 2
    assert p.frame["Qiymat"].tolist()[:3] == [3127.7, 3188.7, 3253.5] and pd.isna(p.frame["Qiymat"][4])
    assert info(p, "Qiymat").note == "sarlavha: «Aholi, ming kishi»"
    assert any("(umumiy sarlavha «Aholi, ming kishi»)" in r for r in p.report)


def test_single_label_over_a_row_of_years_is_a_title():
    # Found by comparing the old and new parser on generated tables: a title over a header of years only.
    p = parse_table(
        merged_xlsx([["Aholi soni (test)", None], [2020, 2021], [1.5, 2.5], [3.5, 4.5]]), "x.xlsx"
    )
    assert list(p.frame.columns) == ["2020", "2021"] and len(p.frame) == 2
    assert any("Jadval sarlavhasi deb 1 ta yuqori qator" in r and "Aholi soni" in r for r in p.report)
    assert not any("qatordan iborat" in r for r in p.report)


def test_single_label_spanning_the_header_rows_is_a_column_name_not_a_title():
    rows = [["Hudud", None, None], [None, 2023, 2024], ["Andijon", 1.5, 2.5], ["Buxoro", 3.5, 4.5]]
    p = parse_table(merged_xlsx(rows, ("A1:A2",)), "x.xlsx")
    assert list(p.frame.columns) == ["Hudud", "2023", "2024"] and len(p.frame) == 2
    assert info(p, "2023").type == "numeric"
    assert not any("Jadval sarlavhasi" in r for r in p.report)
    assert any(r.startswith("Sarlavha 2 qatordan iborat") and "«Hudud»" in r for r in p.report)
