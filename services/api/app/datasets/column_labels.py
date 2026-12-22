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
        col, name, unit = m.get("column"), m.get("name"), m.get("unit")
        if not (isinstance(col, str) and col in names and isinstance(name, str) and name.strip()):
            continue
        label = " ".join(name.split())
        if isinstance(unit, str) and unit.strip():
            label += f", {' '.join(unit.split())}"
        out[col] = label[:MAX_LABEL_CHARS]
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
    """Column names a tool call refers to (y, x, columns, entity, time, value), in order."""
    out: list[str] = []
    for key in ("y", "x", "columns", "value", "entity", "time"):
        v = params.get(key)
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list):
            out += [x for x in v if isinstance(x, str)]
    return out
