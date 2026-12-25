"""Embeddings via the local Ollama server only (`/api/embed`). Never sent to a cloud API."""

import httpx


class EmbeddingError(RuntimeError):
    pass


class OllamaEmbedder:
    """`timeout` covers document batches in the worker (a cold model load on CPU took ~25 s for bge-m3);
    `query_timeout` covers the single question embedding during an answer: when it runs out, the answer
    falls back to full-text search instead of waiting (qa.prepare_ask)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        batch_size: int = 16,
        timeout: float = 300.0,
        query_timeout: float = 60.0,
        num_gpu: int | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.batch_size = max(1, batch_size)
        self.timeout = timeout
        self.query_timeout = query_timeout
        # Ollama option `num_gpu` (layers on the GPU): 0 keeps the embedding model in system RAM so that it
        # does not compete with the chat model for a small GPU (ADR-022). None = Ollama decides.
        self.num_gpu = num_gpu
        self._transport = transport

    def embed(self, texts: list[str], *, timeout: float | None = None) -> list[list[float]]:
        out: list[list[float]] = []
        # trust_env=False: a local model server must never be reached through an outbound proxy.
        with httpx.Client(transport=self._transport, timeout=timeout or self.timeout, trust_env=False) as c:
            for i in range(0, len(texts), self.batch_size):
                batch = texts[i : i + self.batch_size]
                body: dict = {"model": self.model, "input": batch}
                if self.num_gpu is not None:
                    body["options"] = {"num_gpu": self.num_gpu}
                try:
                    r = c.post(f"{self.base_url}/api/embed", json=body)
                except httpx.HTTPError as e:
                    raise EmbeddingError(f"Ollama embed: {type(e).__name__}") from e
                if r.status_code != 200:
                    raise EmbeddingError(f"Ollama embed HTTP {r.status_code}: {r.text[:200]}")
                try:
                    vecs = r.json().get("embeddings") or []
                except ValueError as e:
                    raise EmbeddingError("Ollama embed returned a non-JSON response") from e
                if len(vecs) != len(batch):
                    raise EmbeddingError("Ollama embed returned a different number of vectors")
                out.extend(vecs)
        dims = {len(v) for v in out}
        if 0 in dims or len(dims) > 1:
            raise EmbeddingError(f"Ollama embed returned vectors of unexpected sizes: {sorted(dims)}")
        return out

    def embed_query(self, text: str) -> list[float]:
        return self.embed([text], timeout=self.query_timeout)[0]


def chunk_embedding_text(heading: str, content: str) -> str:
    """The text embedded for a chunk: the same at upload (worker) and at re-embedding (CLI)."""
    return f"{heading}\n{content}".strip()


def to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in vec) + "]"
