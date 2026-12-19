"""Embeddings via the local Ollama server only (`/api/embed`). Never sent to a cloud API."""

import httpx


class EmbeddingError(RuntimeError):
    pass


class OllamaEmbedder:
    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        batch_size: int = 16,
        timeout: float = 300.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.batch_size = max(1, batch_size)
        self.timeout = timeout
        self._transport = transport

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        # trust_env=False: a local model server must never be reached through an outbound proxy.
        with httpx.Client(transport=self._transport, timeout=self.timeout, trust_env=False) as c:
            for i in range(0, len(texts), self.batch_size):
                batch = texts[i : i + self.batch_size]
                try:
                    r = c.post(f"{self.base_url}/api/embed", json={"model": self.model, "input": batch})
                except httpx.HTTPError as e:
                    raise EmbeddingError(f"Ollama embed: {type(e).__name__}") from e
                if r.status_code != 200:
                    raise EmbeddingError(f"Ollama embed HTTP {r.status_code}: {r.text[:200]}")
                vecs = r.json().get("embeddings") or []
                if len(vecs) != len(batch):
                    raise EmbeddingError("Ollama embed returned a different number of vectors")
                out.extend(vecs)
        return out


def to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in vec) + "]"
