import json

import httpx
import pytest

from app.documents.embeddings import EmbeddingError, OllamaEmbedder, chunk_embedding_text, to_pgvector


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


def test_num_gpu_option_is_sent_only_when_configured():
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json={"embeddings": [[0.1]]})

    OllamaEmbedder("http://x", "m", transport=httpx.MockTransport(handler)).embed(["a"])
    OllamaEmbedder("http://x", "m", num_gpu=0, transport=httpx.MockTransport(handler)).embed(["a"])
    assert "options" not in bodies[0] and bodies[1]["options"] == {"num_gpu": 0}


def test_embedder_from_settings(monkeypatch):
    from app.core.config import Settings
    from app.documents.service import embedder_from_settings

    assert embedder_from_settings(Settings(_env_file=None, embedding_model="")) is None
    e = embedder_from_settings(
        Settings(
            _env_file=None,
            embedding_model="emb",
            llm_ollama_base_url="http://ollama:11434",
            embedding_timeout_seconds=900,
            embedding_query_timeout_seconds=20,
            embedding_num_gpu="0",
        )
    )
    assert (e.model, e.base_url, e.timeout, e.query_timeout, e.num_gpu) == (
        "emb",
        "http://ollama:11434",
        900,
        20,
        0,
    )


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


def test_query_embedding_uses_the_short_timeout_and_vectors_are_checked():
    seen = []

    def handler(req):
        seen.append(req.extensions["timeout"]["read"])
        return httpx.Response(200, json={"embeddings": [[0.5, 0.25, 1.0]]})

    e = OllamaEmbedder("http://x", "m", timeout=300, query_timeout=7, transport=httpx.MockTransport(handler))
    assert e.embed_query("savol") == [0.5, 0.25, 1.0]
    e.embed(["a"])
    assert seen == [7, 300]
    ragged = OllamaEmbedder(
        "http://x",
        "m",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"embeddings": [[1.0], [1.0, 2.0]]})
        ),
    )
    with pytest.raises(EmbeddingError, match="sizes"):
        ragged.embed(["a", "b"])
    not_json = OllamaEmbedder(
        "http://x", "m", transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<"))
    )
    with pytest.raises(EmbeddingError, match="non-JSON"):
        not_json.embed(["a"])


def test_timeout_and_unreachable_server_raise_embedding_error():
    def slow(req):
        raise httpx.ReadTimeout("timed out", request=req)

    with pytest.raises(EmbeddingError, match="ReadTimeout"):
        OllamaEmbedder("http://x", "m", transport=httpx.MockTransport(slow)).embed_query("savol")
    # nothing listens on this port: a real connection error, not a mock
    with pytest.raises(EmbeddingError, match="ConnectError"):
        OllamaEmbedder("http://127.0.0.1:9", "m", query_timeout=2).embed_query("savol")


def test_chunk_embedding_text():
    assert chunk_embedding_text("Kirish", "Matn") == "Kirish\nMatn"
    assert chunk_embedding_text("", "Matn") == "Matn"


def test_to_pgvector():
    assert to_pgvector([1.0, -0.5, 0.123456789]) == "[1,-0.5,0.1234568]"
