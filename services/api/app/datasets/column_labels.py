"""What a dataset column means, for the LLM prompts that only see column names.

A SIAT import names its value columns `siat_<indicator id>` (ADR-019): stable and unique, but meaningless to a
reader. Seen on the real model: asked «how do fixed-capital investments affect GRP?» for a dataset with
`siat_1299` (GRP) and `siat_1326` (investments), the planner swapped y and x — it could not know which column
was which. The indicator name and unit are already stored in the dataset's provenance (`indicator_meta`, the
agency's own metadata), so they are handed to the planner, the interpreter, methodology and recommendations
next to the column name. Nothing is guessed: a column without stored metadata gets no label.
"""

from typing import Any

MAX_LABEL_CHARS = 200


def column_labels(ds: Any) -> dict[str, str]:
    """{column name: "indicator name, unit"} for the dataset's columns that carry source metadata."""
    prov = getattr(ds, "provenance", None) or {}
    meta = prov.get("indicator_meta") if isinstance(prov, dict) else None
    if not isinstance(meta, dict):
        return {}
    names = {c["name"] for c in getattr(ds, "columns", None) or []}
    out: dict[str, str] = {}
    for m in meta.values():
        if not isinstance(m, dict):
            continue
        # An indicator the program chose also has an Uzbek name (World Bank names are English only).
        col, name = m.get("column"), m.get("label_uz") or m.get("name")
        unit = m.get("unit_uz") or m.get("unit")
        if isinstance(m.get("columns"), dict):  # one indicator of several countries, a column for each
            for c, text in m["columns"].items():
                if c in names and isinstance(text, str):
                    out[c] = f"{text}{f', {unit}' if unit else ''}"[:MAX_LABEL_CHARS]
            continue
        if not (isinstance(col, str) and col in names and isinstance(name, str) and name.strip()):
            continue
        label = " ".join(name.split())
        if isinstance(unit, str) and unit.strip():
            label += f", {' '.join(unit.split())}"
        out[col] = label[:MAX_LABEL_CHARS]
    return out


def chosen_labels(ds: Any) -> dict[str, tuple[str, str]]:
    """{column: (Uzbek name, unit)} of the columns the program itself loaded for a question (ADR-029).
    A table the user uploaded or imported gives nothing."""
    prov = getattr(ds, "provenance", None) or {}
    meta = prov.get("indicator_meta") if isinstance(prov, dict) else None
    names = {c["name"] for c in getattr(ds, "columns", None) or []}
    out: dict[str, tuple[str, str]] = {}
    for code, m in meta.items() if isinstance(meta, dict) else ():
        if not isinstance(m, dict):
            continue
        name = m.get("label_uz")
        # A SIAT indicator has the agency's Uzbek name; imported by hand, its column is `siat_<id>`.
        if not name and str(code).isdigit() and m.get("column") != f"siat_{code}":
            name = m.get("name")
        if not name:
            continue
        unit = str(m.get("unit_uz") or m.get("unit") or "")
        each = m["columns"] if isinstance(m.get("columns"), dict) else {m.get("column"): name}
        out |= {c: (str(text), unit) for c, text in each.items() if c in names}
    return out


def columns_for_prompt(ds: Any, *, missing: bool) -> str:
    """One line per column: `- name: type[, missing][ — label]`."""
    labels = column_labels(ds)
    lines = []
    for c in ds.columns:
        line = f"- {c['name']}: {c['type']}"
        if missing:
            line += f", {c.get('missing', 0)}"
        if c["name"] in labels:
            line += f" — {labels[c['name']]}"
        lines.append(line)
    return "\n".join(lines)


def labels_for_prompt(labels: dict[str, str], used: list[str] | None = None) -> str:
    """A short block for prompts that show computed results: which indicator each used column is."""
    keys = [k for k in (used if used is not None else list(labels)) if k in labels]
    if not keys:
        return ""
    lines = "\n".join(f"- {k} — {labels[k]}" for k in dict.fromkeys(keys))
    example = f"«{labels[keys[0]].split(',')[0]} ({keys[0]})»"  # built from this dataset, never a fixed id
    return (
        "Ustunlar ma’nosi (manba metama’lumotidan):\n"
        f"{lines}\n"
        "Matnda ko‘rsatkich nomini yozing, birinchi eslaganda qavs ichida ustun nomi bilan, masalan "
        f"{example}."
    )


def used_columns(params: dict[str, Any]) -> list[str]:
    """Column names a tool call refers to (y, x, columns, entity, time, value, profitability roles)."""
    out: list[str] = []
    for key in (
        "y",
        "x",
        "columns",
        "value",
        "entity",
        "time",
        "revenue",
        "costs",
        "group",
        "area",
        "output",
    ):
        v = params.get(key)
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list):
            out += [x for x in v if isinstance(x, str)]
    return out


def regression_roles(params: dict[str, Any], labels: dict[str, str]) -> str:
    """For ols/panel: which column was computed as y and which as x, so the text keeps the computed direction.

    Seen on the real model: the planner made GRP y for «how does GRP affect investments?», and the
    interpretation then wrote the question's direction («GRP raises investments») over the opposite
    regression.
    """
    y, xs = params.get("y"), params.get("x")
    if not isinstance(y, str) or not isinstance(xs, list) or not xs:
        return ""

    def name(c: str) -> str:
        return f"{labels[c].split(',')[0]} ({c})" if c in labels else c

    factors = ", ".join(name(x) for x in xs if isinstance(x, str))
    return (
        "Hisoblangan regressiya yo‘nalishi: "
        f"bog‘liq o‘zgaruvchi (y) — {name(y)}; omil(lar) (x) — {factors}.\n"
        "Koeffitsiyent x ning y ga bog‘liqligini bildiradi: xulosani aynan shu yo‘nalishda yozing. Savolda "
        "teskari yo‘nalish so‘ralgan bo‘lsa, buni ochiq ayting: bu hisob o‘sha yo‘nalishni baholamagan."
    )
