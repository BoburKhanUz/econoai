"""Minimal reader for the TypeScript types the web client declares (apps/web/src/lib/*.ts).

Contract tests compare real API responses with these declarations, so a field renamed on one side and not
the other fails in CI instead of in the browser. It understands only what those files use:
`export interface X [extends Y] { key[?]: type; ... }` with inline object types, and
`export type X = "a" | "b";` literal unions.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

WEB_LIB = Path(__file__).resolve().parents[4] / "apps" / "web" / "src" / "lib"


@dataclass
class TsField:
    optional: bool
    type_text: str
    nested: dict[str, "TsField"] | None = None
    array: bool = False
    literals: set[str] = field(default_factory=set)


def read_lib(name: str) -> str:
    return (WEB_LIB / name).read_text(encoding="utf-8")


def _strip_comments(s: str) -> str:
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    return re.sub(r"(?m)^\s*//[^\n]*$", "", s)


def _matching(s: str, start: int) -> int:
    """Index of the bracket closing the one at `start`."""
    pairs = {"{": "}", "[": "]", "(": ")", "<": ">"}
    depth, open_ch = 0, s[start]
    for i in range(start, len(s)):
        if s[i] == open_ch:
            depth += 1
        elif s[i] == pairs[open_ch]:
            depth -= 1
            if depth == 0:
                return i
    raise ValueError(f"unbalanced {open_ch!r}")


def _split_top(s: str, sep: str) -> list[str]:
    out, cur, depth, quote = [], [], 0, None
    for ch in s:
        if quote:
            quote = None if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch in "{[(<":
            depth += 1
        elif ch in "}])>":
            depth -= 1
        if ch == sep and depth == 0 and not quote:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur))
    return out


def literal_union(src: str, name: str) -> set[str]:
    """Values of `export type Name = "a" | "b";` (empty set when it is not a pure literal union)."""
    m = re.search(rf"export type {name}\s*=([^;]+);", src)
    if not m:
        raise KeyError(name)
    return _literals(m.group(1), src)


def _literals(type_text: str, src: str) -> set[str]:
    parts = [p.strip() for p in _split_top(type_text.strip().lstrip("|"), "|")]
    values: set[str] = set()
    for p in parts:
        if p in ("null", "undefined"):
            continue
        if re.fullmatch(r'"[^"]*"', p):
            values.add(p[1:-1])
        elif re.fullmatch(r"\w+", p) and re.search(rf"export type {p}\s*=", src):
            sub = literal_union(src, p)
            if not sub:
                return set()
            values |= sub
        else:
            return set()  # not a pure literal union: no value check
    return values


def _members(body: str, src: str) -> dict[str, TsField]:
    fields: dict[str, TsField] = {}
    for member in _split_top(_strip_comments(body), ";"):
        member = member.strip()
        if not member:
            continue
        m = re.match(r"(\w+)(\?)?\s*:\s*(.*)$", member, re.S)
        if not m:
            raise ValueError(f"cannot parse member {member!r}")
        key, opt, typ = m.group(1), bool(m.group(2)), m.group(3).strip()
        f = TsField(optional=opt, type_text=typ)
        if typ.startswith("{"):
            end = _matching(typ, 0)
            f.nested = _members(typ[1:end], src)
            f.array = typ[end + 1 :].lstrip().startswith("[]")
        else:
            f.literals = _literals(typ, src)
        fields[key] = f
    return fields


def interface(src: str, name: str) -> dict[str, TsField]:
    """Fields of `export interface Name`, including those of the interface it extends."""
    m = re.search(rf"export interface {name}(?:\s+extends\s+(\w+))?\s*\{{", src)
    if not m:
        raise KeyError(name)
    start = m.end() - 1
    fields = _members(src[start + 1 : _matching(src, start)], src)
    if m.group(1):
        fields = {**interface(src, m.group(1)), **fields}
    return fields


def shape_errors(obj, fields: dict[str, TsField], where: str = "$") -> list[str]:
    """Required TS fields missing from a JSON object, or values outside a declared literal union."""
    if not isinstance(obj, dict):
        return [f"{where}: expected an object, got {type(obj).__name__}"]
    errors = [f"{where}.{k}: missing" for k, f in fields.items() if not f.optional and k not in obj]
    for k, f in fields.items():
        v = obj.get(k)
        if v is None:
            continue
        if f.nested is not None:
            items = v if f.array else [v]
            if f.array and not isinstance(v, list):
                errors.append(f"{where}.{k}: expected an array")
                continue
            for i, item in enumerate(items):
                errors += shape_errors(item, f.nested, f"{where}.{k}" + (f"[{i}]" if f.array else ""))
        elif f.literals and isinstance(v, str) and v not in f.literals:
            errors.append(f"{where}.{k}: {v!r} not in {sorted(f.literals)}")
    return errors


def client_paths() -> set[str]:
    """Every backend path the web client calls, as OpenAPI templates (`/api/x/{}`), from src/lib/*.ts."""
    paths: set[str] = set()
    for f in sorted(WEB_LIB.glob("*.ts")):
        src = _strip_comments(f.read_text(encoding="utf-8"))
        base = re.search(r'const BASE = "(/api/[^"]*)"', src)
        if base:
            src = src.replace("${BASE}", base.group(1))
            paths.add(base.group(1))
        # A literal passed to startsWith(...) is a prefix check (e.g. "/api/auth/"), not a request path.
        for prefix_check, lit in re.findall(r'(startsWith\(\s*)?["`](/api/[^"`]*)["`]', src):
            if prefix_check:
                continue
            p = lit.split("?", 1)[0]
            p = re.sub(r"\$\{[^}]*\}", "{}", p)
            paths.add(p.rstrip("/") if p != "/api/" else p)
    return paths
