"""Framework error replies are in Uzbek (app/core/errors.py)."""

from fastapi import APIRouter, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.main import create_app


class Body(BaseModel):
    title: str = Field(min_length=3, max_length=10)
    count: int


def client():
    app = create_app()
    router = APIRouter()

    @router.post("/api/_v")
    def v(body: Body):
        return {"ok": True}

    @router.get("/api/_own")
    def own():
        raise HTTPException(status_code=404, detail="Hujjat topilmadi.")

    app.include_router(router)
    return TestClient(app)


def test_validation_errors_keep_their_structure_with_uzbek_messages():
    r = client().post("/api/_v", json={"title": "ab"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    by_field = {tuple(d["loc"]): d for d in detail}
    assert by_field[("body", "title")]["msg"] == "«title»: juda qisqa (kamida 3 belgi)"
    assert by_field[("body", "count")]["msg"] == "«count»: majburiy, lekin kiritilmagan"
    assert by_field[("body", "count")]["type"] == "missing"
    assert "Field required" not in r.text and "String should" not in r.text


def test_wrong_types_and_bad_json_are_explained_in_uzbek():
    c = client()
    r = c.post("/api/_v", json={"title": "abcd", "count": "ko‘p"})
    assert r.json()["detail"][0]["msg"] == "«count»: qiymat turi noto‘g‘ri"
    r = c.post("/api/_v", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422 and "JSON noto‘g‘ri" in r.json()["detail"][0]["msg"]


def test_unknown_path_and_wrong_method_are_uzbek():
    c = client()
    r = c.get("/api/yoq-bunday-manzil")
    assert r.status_code == 404 and r.json() == {"detail": "Topilmadi."}
    r = c.delete("/api/health")
    assert r.status_code == 405 and r.json() == {"detail": "Bu so‘rov usuli qo‘llab-quvvatlanmaydi."}
    assert "allow" in {k.lower() for k in r.headers}  # the Allow header is kept


def test_our_own_uzbek_details_are_not_replaced():
    r = client().get("/api/_own")
    assert r.status_code == 404 and r.json() == {"detail": "Hujjat topilmadi."}
