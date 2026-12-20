"""The TypeScript reader used by the contract tests reports what it should (no DB needed)."""

from tests.contract.ts_types import interface, literal_union, shape_errors

SRC = """
export type Color = "red" | "green";
export type Shade = Color | "dark";
export interface Base {
  id: number;
}
export interface Item extends Base {
  /** a comment; with a semicolon */
  name: string;
  color: Color;
  note?: string | null;
  meta: {
    source: string;
    kind: "a" | "b";
  } | null;
  rows: { x: number; y?: number }[];
  data: Record<string, string | number>;
}
"""


def test_reads_fields_literals_nested_and_extends():
    f = interface(SRC, "Item")
    assert list(f) == ["id", "name", "color", "note", "meta", "rows", "data"]
    assert f["note"].optional and not f["name"].optional
    assert f["color"].literals == {"red", "green"}
    assert literal_union(SRC, "Shade") == {"red", "green", "dark"}
    assert set(f["meta"].nested) == {"source", "kind"} and not f["meta"].array
    assert f["rows"].array and f["rows"].nested["y"].optional
    assert f["data"].literals == set()


def test_shape_errors_find_missing_fields_and_bad_literals():
    f = interface(SRC, "Item")
    good = {"id": 1, "name": "n", "color": "red", "meta": None, "rows": [{"x": 1}], "data": {}}
    assert shape_errors(good, f) == []
    bad = {"id": 1, "color": "blue", "meta": {"source": "s", "kind": "c"}, "rows": [{}], "data": {}}
    assert shape_errors(bad, f) == [
        "$.name: missing",
        "$.color: 'blue' not in ['green', 'red']",
        "$.meta.kind: 'c' not in ['a', 'b']",
        "$.rows[0].x: missing",
    ]
