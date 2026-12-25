#!/usr/bin/env python3
"""Document retrieval evaluation: full-text only vs vector only vs hybrid (RRF), with a real embedding model.

Corpus (real text in this repository, no invented facts):
    demo/docs/src/pul_massasi_inflyatsiya.html, demo/docs/src/panel_regressiya.html  (demo teaching texts)
    docs/user-guide/{var-irf-kointegratsiya,ocr,backup,imf}.md                         (user guide)
The texts are cut into blocks (headings / paragraphs / tables) and fed through the production chunker and
`service.process_document` (Docling is not used), then searched with the production `service.retrieve`.

Questions: scripts/eval_rag_questions.json. Each question names its document and one or more evidence
strings; the gold chunks are the chunks of that document whose text contains an evidence string (so a
question is answerable from the text by construction; the script refuses a question whose evidence is
not found in any chunk).

Run from services/api against a PostgreSQL + pgvector database (it is migrated to head; a temporary
user and its documents are deleted at the end) and a local Ollama with the embedding model:
    TEST_DATABASE_URL=postgresql+psycopg://... EMBEDDING_MODEL=bge-m3 \
        uv run python ../../scripts/eval_rag.py [--ollama http://localhost:11434] [--out results.json]
"""

import argparse
import hashlib
import html
import json
import os
import pathlib
import re
import statistics
import sys
import time
import uuid
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parents[1]
API = ROOT / "services" / "api"
QUESTIONS = ROOT / "scripts" / "eval_rag_questions.json"
CORPUS = {
    "pul": ROOT / "demo/docs/src/pul_massasi_inflyatsiya.html",
    "panel": ROOT / "demo/docs/src/panel_regressiya.html",
    "var": ROOT / "docs/user-guide/var-irf-kointegratsiya.md",
    "ocr": ROOT / "docs/user-guide/ocr.md",
    "backup": ROOT / "docs/user-guide/backup.md",
    "imf": ROOT / "docs/user-guide/imf.md",
}
KS = (1, 3, 6)
MRR_K = 10


class _HtmlBlocks(HTMLParser):
    """h1–h3 → heading, p/li → text; <style> and <title> are skipped."""

    def __init__(self):
        super().__init__()
        self.blocks: list[tuple[str, str]] = []
        self._buf: list[str] = []
        self._kind: str | None = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "title", "head"):
            self._skip += 1
        elif tag in ("h1", "h2", "h3"):
            self._flush()
            self._kind = "heading"
        elif tag in ("p", "li"):
            self._flush()
            self._kind = "text"

    def handle_endtag(self, tag):
        if tag in ("style", "title", "head"):
            self._skip -= 1
        elif tag in ("h1", "h2", "h3", "p", "li"):
            self._flush()

    def handle_data(self, data):
        if not self._skip and self._kind:
            self._buf.append(data)

    def _flush(self):
        t = re.sub(r"\s+", " ", html.unescape("".join(self._buf))).strip()
        if t and self._kind:
            self.blocks.append((self._kind, t))
        self._buf, self._kind = [], None


def html_blocks(path: pathlib.Path) -> list[tuple[str, str]]:
    p = _HtmlBlocks()
    p.feed(path.read_text(encoding="utf-8"))
    p.close()
    return p.blocks


def md_blocks(path: pathlib.Path) -> list[tuple[str, str]]:
    """`#` lines → heading; a run of `|` lines → table; other runs of lines → text (lists split per item)."""
    out: list[tuple[str, str]] = []
    buf: list[str] = []
    kind = "text"

    def flush():
        nonlocal buf
        t = "\n".join(buf).strip()
        if t:
            out.append((kind, t))
        buf = []

    in_code = False
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if not in_code and s.startswith("#"):
            flush()
            out.append(("heading", s.lstrip("#").strip()))
            continue
        if not s:
            flush()
            kind = "text"
            continue
        is_table = s.startswith("|")
        new_item = not in_code and re.match(r"^(\d+\.|-|\*)\s", s) and not line.startswith("  ")
        if (is_table and kind != "table") or (not is_table and kind == "table") or new_item:
            flush()
            kind = "table" if is_table else "text"
        if is_table and re.fullmatch(r"\|[\s|:-]+\|", s):
            continue  # markdown table separator row
        buf.append(s)
    flush()
    return out


def load_corpus():
    from app.documents.chunker import Block

    docs = {}
    for key, path in CORPUS.items():
        raw = html_blocks(path) if path.suffix == ".html" else md_blocks(path)
        docs[key] = [Block(k, t, 1) for k, t in raw]
    return docs


class CachedEmbedder:
    """Wraps the real OllamaEmbedder; vectors already computed for the same model and text are reused."""

    def __init__(self, inner, path: pathlib.Path | None):
        self.inner, self.model, self.path = inner, inner.model, path
        self.cache: dict[str, list[float]] = {}
        if path and path.exists():
            self.cache = json.loads(path.read_text(encoding="utf-8"))
        self.computed = 0

    def _key(self, t: str) -> str:
        return hashlib.sha256(f"{self.model}\0{t}".encode()).hexdigest()

    def embed(self, texts, *, timeout=None):
        todo = [t for t in dict.fromkeys(texts) if self._key(t) not in self.cache]
        for i in range(0, len(todo), self.inner.batch_size):
            batch = todo[i : i + self.inner.batch_size]
            t0 = time.monotonic()
            for t, v in zip(batch, self.inner.embed(batch, timeout=timeout), strict=True):
                self.cache[self._key(t)] = v
            self.computed += len(batch)
            print(
                f"  embedded {len(batch)} text(s) in {time.monotonic() - t0:.1f} s",
                file=sys.stderr,
                flush=True,
            )
            if self.path:
                self.path.write_text(json.dumps(self.cache), encoding="utf-8")
        return [self.cache[self._key(t)] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self.embed([text])[0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ollama", default=os.environ.get("EMBEDDING_BASE_URL") or "http://localhost:11434")
    ap.add_argument("--model", default=os.environ.get("EMBEDDING_MODEL", ""))
    ap.add_argument("--out", type=pathlib.Path, help="raw results (JSON)")
    ap.add_argument(
        "--cache",
        type=pathlib.Path,
        help="JSON file that keeps computed vectors (key: model + text) so a rerun does not embed again",
    )
    ap.add_argument("--timeout", type=float, default=1800.0, help="seconds per Ollama request (CPU is slow)")
    ap.add_argument("--batch", type=int, default=4, help="chunks per Ollama request")
    ap.add_argument("--show-chunks", action="store_true", help="print the chunks and exit (no database)")
    args = ap.parse_args()

    sys.path.insert(0, str(API))
    os.environ.setdefault("APP_ENV", "test")
    if "TEST_DATABASE_URL" in os.environ:
        os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

    from app.core.config import get_settings
    from app.documents.chunker import chunk_blocks, normalize_for_search

    settings = get_settings()
    corpus = load_corpus()
    if args.show_chunks:
        for key, blocks in corpus.items():
            for i, c in enumerate(
                chunk_blocks(blocks, settings.docs_chunk_chars, settings.docs_chunk_overlap_chars)
            ):
                print(f"--- {key} #{i} [{c.kind}] {c.heading!r} ({len(c.content)} chars)\n{c.content[:300]}")
        return 0
    if not args.model:
        print("EMBEDDING_MODEL (or --model) is required.", file=sys.stderr)
        return 2

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import select, text

    from app.auth.service import create_user
    from app.db.models import Document, DocumentChunk, User
    from app.db.session import get_sessionmaker
    from app.documents import service
    from app.documents.embeddings import OllamaEmbedder, to_pgvector
    from app.documents.parser import ParsedDocument

    command.upgrade(Config(str(API / "alembic.ini")), "head")
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    embedder = CachedEmbedder(
        OllamaEmbedder(
            args.ollama, args.model, batch_size=args.batch, timeout=args.timeout, query_timeout=args.timeout
        ),
        args.cache,
    )

    db = get_sessionmaker()()
    user = create_user(db, f"rag-eval-{uuid.uuid4().hex[:8]}@example.invalid", uuid.uuid4().hex + "Aa1!")
    try:
        docs: dict[str, Document] = {}
        timings: dict[str, float] = {}
        for key, blocks in corpus.items():
            d = Document(
                id=uuid.uuid4(),
                user_id=user.id,
                title=key,
                filename=CORPUS[key].name,
                mime="text/plain",
                size_bytes=0,
                sha256="0" * 64,
                storage_path=str(CORPUS[key]),
            )
            db.add(d)
            db.commit()
            t0 = time.monotonic()
            res = service.process_document(
                db,
                d.id,
                parse=lambda p, ocr=False, b=blocks: ParsedDocument(pages=1, blocks=b),
                embedder=embedder,
            )
            timings[key] = round(time.monotonic() - t0, 2)
            if not res.get("embedded"):
                print(f"{key}: not embedded: {res}", file=sys.stderr)
                return 1
            db.refresh(d)
            docs[key] = d
        doc_list = list(docs.values())
        chunks = list(
            db.scalars(select(DocumentChunk).where(DocumentChunk.document_id.in_([d.id for d in doc_list])))
        )
        dims = (
            db.execute(
                text(
                    "SELECT DISTINCT vector_dims(embedding) FROM document_chunks "
                    "WHERE document_id = ANY(:ids)"
                ),
                {"ids": [d.id for d in doc_list]},
            )
            .scalars()
            .all()
        )
        by_doc = {d.id: k for k, d in docs.items()}

        def norm(s: str) -> str:
            return re.sub(r"\s+", " ", normalize_for_search(s))

        chunk_text = {c.id: norm(f"{c.heading} {c.content}") for c in chunks}

        def gold_ids(q) -> set[int]:
            ev = [norm(e) for e in q["evidence"]]
            return {
                c.id
                for c in chunks
                if by_doc[c.document_id] == q["doc"] and any(e in chunk_text[c.id] for e in ev)
            }

        def vector_only(question: str) -> list[int]:
            vec = to_pgvector(embedder.embed_query(question))
            return list(
                db.execute(
                    text(
                        "SELECT id FROM document_chunks WHERE document_id = ANY(:ids) "
                        "AND embedding IS NOT NULL ORDER BY embedding <=> CAST(:v AS vector) LIMIT :k"
                    ),
                    {"v": vec, "ids": [d.id for d in doc_list], "k": MRR_K},
                ).scalars()
            )

        def words(s: str) -> set[str]:
            return {w for w in re.findall(r"\w{3,}", normalize_for_search(s))}

        rows = []
        for q in questions:
            gold = gold_ids(q)
            if not gold:
                print(
                    f"{q['id']}: evidence not found in document {q['doc']!r} — fix the question",
                    file=sys.stderr,
                )
                return 1
            t0 = time.monotonic()
            fts = [h.chunk_id for h in service.retrieve(db, doc_list, q["q"], MRR_K, None)]
            t_fts = time.monotonic() - t0
            t0 = time.monotonic()
            hyb = [h.chunk_id for h in service.retrieve(db, doc_list, q["q"], MRR_K, embedder)]
            t_hyb = time.monotonic() - t0
            vec = vector_only(q["q"])
            gold_words = set().union(*(words(chunk_text[g]) for g in gold))
            qw = words(q["q"])
            rows.append(
                {
                    "id": q["id"],
                    "type": q["type"],
                    "q": q["q"],
                    "doc": q["doc"],
                    "gold": sorted(gold),
                    # share of the question's words (≥3 letters, exact) that occur in a gold chunk
                    "overlap": round(len(qw & gold_words) / len(qw), 2) if qw else 0.0,
                    "fulltext": fts,
                    "vector": vec,
                    "hybrid": hyb,
                    "ms_fulltext": round(t_fts * 1000),
                    "ms_hybrid": round(t_hyb * 1000),
                }
            )

        def rank(ids, gold):
            for i, cid in enumerate(ids, 1):
                if cid in gold:
                    return i
            return None

        def summary(subset, mode):
            ranks = [rank(r[mode], set(r["gold"])) for r in subset]
            out = {f"recall@{k}": round(sum(1 for x in ranks if x and x <= k) / len(ranks), 3) for k in KS}
            out[f"mrr@{MRR_K}"] = round(sum(1 / x for x in ranks if x) / len(ranks), 3)
            out["empty"] = sum(1 for r in subset if not r[mode])
            return out

        groups = {"all": rows}
        for t in sorted({r["type"] for r in rows}):
            groups[t] = [r for r in rows if r["type"] == t]
        table = {
            g: {"n": len(rs), **{m: summary(rs, m) for m in ("fulltext", "vector", "hybrid")}}
            for g, rs in groups.items()
        }

        result = {
            "model": args.model,
            "vectors_computed_this_run": embedder.computed,
            "vectors_from_cache": bool(args.cache),
            "chunk_chars": settings.docs_chunk_chars,
            "chunk_overlap_chars": settings.docs_chunk_overlap_chars,
            "documents": {k: {"chunks": d.chunks, "embed_seconds": timings[k]} for k, d in docs.items()},
            "total_chunks": len(chunks),
            "vector_dims": dims,
            "questions": len(rows),
            "summary": table,
            "latency_ms_median": {
                "fulltext": statistics.median(r["ms_fulltext"] for r in rows),
                "hybrid": statistics.median(r["ms_hybrid"] for r in rows),
            },
            "rows": rows,
        }
        print(
            f"model={args.model} dims={dims} documents={len(docs)} chunks={len(chunks)} questions={len(rows)}"
        )
        print(f"embedding time per document (s): {timings}")
        modes = ("fulltext", "vector", "hybrid")
        print("| group | n | mode | recall@1 | recall@3 | recall@6 | MRR@10 | no result |")
        print("|---|---|---|---|---|---|---|---|")
        for g, sm in table.items():
            for m in modes:
                v = sm[m]
                print(
                    f"| {g} | {sm['n']} | {m} | {v['recall@1']:.3f} | {v['recall@3']:.3f} | "
                    f"{v['recall@6']:.3f} | {v[f'mrr@{MRR_K}']:.3f} | {v['empty']} |"
                )
        print(f"median latency ms: {result['latency_ms_median']}")
        for r in rows:
            f, v, h = (rank(r[m], set(r["gold"])) for m in ("fulltext", "vector", "hybrid"))
            print(
                f"{r['id']} {r['type']:<11} overlap={r['overlap']:.2f} rank fts={f} vec={v} hyb={h}  {r['q']}"
            )
        if args.out:
            args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"raw results: {args.out}")
        return 0
    finally:
        db.rollback()
        db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})  # cascades to documents/chunks
        db.commit()
        db.close()
        _ = User


if __name__ == "__main__":
    raise SystemExit(main())
