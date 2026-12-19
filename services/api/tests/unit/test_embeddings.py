import json

import httpx
import pytest

from app.documents.embeddings import EmbeddingError, OllamaEmbedder, to_pgvector


def test_embeds_in_batches_against_local_endpoint():
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append((str(req.url), body["model"], len(body["input"])))
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]] * len(body["input"])})

    e = OllamaEmbedder(
        "http://ollama:11434/", "emb-model", batch_size=2, transport=httpx.MockTransport(handler)
    )
    vecs = e.embed(["a", "b", "c"])
    assert len(vecs) == 3
    assert seen == [
        ("http://ollama:11434/api/embed", "emb-model", 2),
        ("http://ollama:11434/api/embed", "emb-model", 1),
    ]


def test_embed_errors_are_explicit():
    bad = OllamaEmbedder(
        "http://x", "m", transport=httpx.MockTransport(lambda r: httpx.Response(404, text="nf"))
    )
    with pytest.raises(EmbeddingError, match="404"):
        bad.embed(["a"])
    short = OllamaEmbedder(
        "http://x", "m", transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"embeddings": []}))
    )
    with pytest.raises(EmbeddingError):
        short.embed(["a"])


def test_to_pgvector():
    assert to_pgvector([1.0, -0.5, 0.123456789]) == "[1,-0.5,0.1234568]"
