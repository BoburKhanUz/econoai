"""Dataset upload API on real PostgreSQL (synthetic test tables only, rule 6)."""

import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.auth.service import create_user
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "ds-test-parol-1"
CSV = (
    b"Hudud;Yil;YaIM;Inflyatsiya\n"
    b"Toshkent;2022;100,5;9,8\n"
    b"Toshkent;2023;110,2;8,8\n"
    b"Samarqand;2022;40,1;10,1\n"
    b"Samarqand;2023;43,0;9,0\n"
)


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("UPLOAD_MAX_MB", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()
    create_user(session, "u1@uni.uz", PW)
    create_user(session, "u2@uni.uz", PW)
    return tmp_path


def login(email):
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def upload(c, data=CSV, **params):
    params.setdefault("filename", "hududlar.csv")
    return c.post(
        "/api/datasets", params=params, content=data, headers={"content-type": "application/octet-stream"}
    )


def test_upload_requires_login(env):
    assert upload(TestClient(create_app())).status_code == 401


def test_csv_upload_types_report_and_preview(env):
    c = login("u1@uni.uz")
    r = upload(c)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["title"] == "hududlar" and d["source"] == "upload" and d["rows"] == 4
    types = {col["name"]: col["type"] for col in d["columns"]}
    assert types == {"Hudud": "text", "Yil": "integer", "YaIM": "numeric", "Inflyatsiya": "numeric"}
    assert d["preview"][0] == ["Toshkent", 2022, 100.5, 9.8]
    assert d["report"][0].startswith("4 ta qator") and d["provenance"] is None
    files = sorted(f.name.split(".", 1)[1] for f in (env / "datasets").iterdir())
    assert files == ["csv", "orig.csv"]
    got = c.get(f"/api/datasets/{d['id']}").json()
    assert got["preview"] == d["preview"]
    assert [x["id"] for x in c.get("/api/datasets").json()] == [d["id"]]


def test_xlsx_upload_with_sheet(env):
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["yil", "qiymat"])
    for y in range(2015, 2025):
        ws.append([y, y * 1.5])
    buf = io.BytesIO()
    wb.save(buf)
    r = upload(login("u1@uni.uz"), data=buf.getvalue(), filename="f.xlsx", sheet="Data")
    assert r.status_code == 201, r.text
    assert r.json()["sheet"] == "Data" and r.json()["rows"] == 10
    assert r.json()["provenance"] is None  # no «Manba» declaration: an ordinary user upload


@pytest.mark.parametrize(
    "data,filename,status",
    [
        (b"%PDF-1.7 ...", "x.pdf", 415),
        (b"", "x.csv", 422),
        (b"a\n" + b"1\n" * 600_000, "big.csv", 413),
        (b"PK\x03\x04broken", "b.xlsx", 422),
    ],
)
def test_upload_rejections(env, data, filename, status):
    r = upload(login("u1@uni.uz"), data=data, filename=filename)
    assert r.status_code == status, r.text
    assert isinstance(r.json()["detail"], str)


def test_sensitive_data_makes_dataset_confidential_and_sticky(env):
    c = login("u1@uni.uz")
    data = b"F.I.Sh.;JSHSHIR;Maosh\nAli Valiyev;31234567890123;5000\nVali Aliyev;41234567890123;6000\n"
    d = upload(c, data=data).json()
    assert d["confidential"] is True and d["confidential_reason"] == "sensitive_data"
    assert c.patch(f"/api/datasets/{d['id']}", json={"confidential": False}).status_code == 409


def test_ordinary_year_series_is_not_flagged_sensitive(env):
    # Regression: space-joined cells ("2001 2002 2003 2004 ...") used to match the card-number pattern.
    rows = "\n".join(f"{y};{y - 1990}{y % 7}" for y in range(2001, 2021))
    d = upload(login("u1@uni.uz"), data=f"yil;qiymat\n{rows}\n".encode()).json()
    assert d["confidential"] is False and d["confidential_reason"] is None


def test_full_precision_decimals_are_not_flagged_sensitive(env):
    # Regression: str(17.5241796514054) has a 13-digit fractional tail matching the JSHSHIR pattern, so
    # every full-precision World Bank import (and Excel export) became confidential and local-only.
    rows = "\n".join(f"{y};{17.5241796514054 + y / 7}" for y in range(2001, 2021))
    d = upload(login("u1@uni.uz"), data=f"yil;qiymat\n{rows}\n".encode()).json()
    assert d["confidential"] is False and d["confidential_reason"] is None


def test_whole_number_identifier_is_still_flagged(env):
    d = upload(login("u1@uni.uz"), data=b"id;qiymat\n31234567890123;1,5\n41234567890124;2,5\n").json()
    assert d["confidential"] is True and d["confidential_reason"] == "sensitive_data"


def test_long_format_upload_of_a_wide_year_table(env):
    wide = b"Hudud;2020;2021;2022\nAndijon;1,5;2,5;3,5\nBuxoro;4,5;;6,5\n"
    c = login("u1@uni.uz")
    plain = upload(c, data=wide).json()
    assert plain["rows"] == 2 and any("keng formatda" in r for r in plain["report"])
    r = upload(c, data=wide, long_format="true")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["rows"] == 6 and [col["name"] for col in d["columns"]] == ["Hudud", "Yil", "Qiymat"]
    assert d["preview"][:3] == [["Andijon", 2020, 1.5], ["Andijon", 2021, 2.5], ["Andijon", 2022, 3.5]]
    assert d["preview"][4] == ["Buxoro", 2021, None]
    bad = upload(c, data=b"yil;v\n2020;1\n2021;2\n", long_format="true")
    assert bad.status_code == 422 and "yil ustuni" in bad.json()["detail"]


def test_stored_paths_equal_the_pre_storage_layout(env, session):
    """ADR-024: the Storage seam keeps STORAGE_DIR/datasets/<uuid>.csv and <uuid>.orig<ext>."""
    import uuid
    from pathlib import Path

    from app.db.models import Dataset

    d = upload(login("u1@uni.uz"), filename="Hududlar.CSV").json()
    ds = session.get(Dataset, uuid.UUID(d["id"]))
    assert ds.data_path == str(Path(str(env)) / "datasets" / f"{ds.id}.csv")
    assert ds.original_path == str(Path(str(env)) / "datasets" / f"{ds.id}.orig.csv")
    assert Path(ds.original_path).read_bytes() == CSV
    assert Path(ds.data_path).read_text(encoding="utf-8").splitlines()[0] == "Hudud,Yil,YaIM,Inflyatsiya"


def test_owner_only_patch_and_delete(env):
    a, b = login("u1@uni.uz"), login("u2@uni.uz")
    d = upload(a).json()
    assert b.get(f"/api/datasets/{d['id']}").status_code == 404
    assert b.delete(f"/api/datasets/{d['id']}").status_code == 404
    r = a.patch(f"/api/datasets/{d['id']}", json={"title": "Hududlar 2022–2023", "confidential": True})
    assert r.json()["title"] == "Hududlar 2022–2023" and r.json()["confidential_reason"] == "user"
    assert a.delete(f"/api/datasets/{d['id']}").status_code == 204
    assert list((env / "datasets").glob("*")) == []


def test_siat_declared_wide_workbook_keeps_provenance_in_long_format(env):
    """R-5: «Manba» sheet declares SIAT / CC BY 4.0; the long-format conversion is recorded as a change."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Jadval"
    ws.append(["Hudud", 2020, 2021, 2022])
    ws.append(["Andijon", 1.5, 2.5, 3.5])
    ws.append(["Buxoro", 4.5, 5.5, 6.5])
    ms = wb.create_sheet("Manba")
    ms.append(["Manba", "O‘zbekiston Respublikasi Statistika agentligi, SIAT portali (https://siat.stat.uz)"])
    ms.append(["Litsenziya", "CC BY 4.0"])
    buf = io.BytesIO()
    wb.save(buf)
    r = upload(login("u1@uni.uz"), data=buf.getvalue(), filename="siat.xlsx", long_format="true")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["rows"] == 6 and d["sheet"] == "Jadval"
    prov = d["provenance"]
    assert prov["source"] == "siat" and prov["long_format"] is True and "retrieved_at" not in prov
    assert prov["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
    assert d["report"][0].startswith("Manba:") and "CC BY 4.0" in d["report"][0]


def test_two_row_header_workbook_upload_plain_and_long_format(env):
    """D-04: merged group cells over years; «Manba» sheet (R-5) handling is unchanged."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Jadval"
    ws.append(["Hududlar bo‘yicha ko‘rsatkichlar (test jadvali)"])
    ws.append(["Hudud", "YaIM, mlrd so‘m", None, "Aholi, ming kishi", None])
    ws.append([None, 2022, 2023, 2022, 2023])
    ws.append(["Andijon", 1.5, 2.5, 3000, 3100])
    ws.append(["Buxoro", 4.5, None, 1900, 1950])
    for rng in ("A2:A3", "B2:C2", "D2:E2"):
        ws.merge_cells(rng)
    ms = wb.create_sheet("Manba")
    ms.append(["Manba", "O‘zbekiston Respublikasi Statistika agentligi, SIAT portali (https://siat.stat.uz)"])
    ms.append(["Litsenziya", "CC BY 4.0"])
    buf = io.BytesIO()
    wb.save(buf)
    c = login("u1@uni.uz")
    plain = upload(c, data=buf.getvalue(), filename="siat2.xlsx")
    assert plain.status_code == 201, plain.text
    d = plain.json()
    types = {col["name"]: col["type"] for col in d["columns"]}
    assert types == {
        "Hudud": "text",
        "YaIM, mlrd so‘m / 2022": "numeric",
        "YaIM, mlrd so‘m / 2023": "numeric",
        "Aholi, ming kishi / 2022": "integer",
        "Aholi, ming kishi / 2023": "integer",
    }
    assert d["rows"] == 2 and d["preview"][1] == ["Buxoro", 4.5, None, 1900, 1950]
    assert d["report"][0].startswith("Manba:") and d["provenance"]["source"] == "siat"
    assert any(r.startswith("Sarlavha 2 qatordan iborat") for r in d["report"])
    r = upload(c, data=buf.getvalue(), filename="siat2.xlsx", long_format="true")
    assert r.status_code == 201, r.text
    d = r.json()
    assert [col["name"] for col in d["columns"]] == ["Hudud", "Yil", "YaIM, mlrd so‘m", "Aholi, ming kishi"]
    assert d["rows"] == 4 and d["preview"][:2] == [["Andijon", 2022, 1.5, 3000], ["Andijon", 2023, 2.5, 3100]]
    assert d["preview"][3] == ["Buxoro", 2023, None, 1950]
    assert d["provenance"]["long_format"] is True
    assert any("2 ta qiymat ustuni" in line for line in d["report"])


def test_cli_delete_user_removes_dataset_files(env, session):
    """delete-user: the dataset CSV and the original upload are removed with the user."""
    import uuid
    from pathlib import Path

    from app.cli import main as cli_main
    from app.db.models import Dataset

    d = upload(login("u1@uni.uz"), filename="Hududlar.CSV").json()
    ds = session.get(Dataset, uuid.UUID(d["id"]))
    paths = [Path(ds.data_path), Path(ds.original_path)]
    assert all(p.exists() for p in paths)
    session.expire_all()
    assert cli_main(["delete-user", "--email", "u1@uni.uz"]) == 0
    assert not any(p.exists() for p in paths)
