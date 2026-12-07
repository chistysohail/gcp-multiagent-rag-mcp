"""Embedding client supporting Vertex AI text-embedding-004 and deterministic offline mode."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from collections import Counter

import numpy as np

from rag_api.config import Settings

logger = logging.getLogger("scada.rag_api.embeddings")

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _offline_hash_embedding(text: str, dim: int = 768) -> list[float]:
    """Deterministic sublinear-TF bag-of-unigrams+bigrams feature hashing.

    Provides reliable semantic/lexical overlap scoring for offline unit tests and CI
    without requiring live Vertex AI credentials.
    """
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return vec.tolist()

    unigram_counts = Counter(tokens)
    bigram_counts = Counter(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))

    features: list[tuple[str, float]] = [
        (tok, 1.0 + math.log(cnt)) for tok, cnt in unigram_counts.items()
    ]
    features.extend((bg, 1.5 * (1.0 + math.log(cnt))) for bg, cnt in bigram_counts.items())

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little")
        idx = h % dim
        sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec /= norm
    return vec.tolist()


class EmbeddingClient:
    """Generates dense vector embeddings via Vertex AI or deterministic offline fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.dim = settings.embedding_dim
        self._genai_client = None

        if settings.llm_backend.lower() == "vertex":
            try:
                from google import genai

                self._genai_client = genai.Client(
                    vertexai=True,
                    project=settings.gcp_project_id,
                    location=settings.gcp_region,
                )
            except Exception as exc:  # pragma: no cover - defensive fallback
                logger.warning("Vertex AI embedding client init failed, using offline: %s", exc)
                self._genai_client = None

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        if self._genai_client is not None:
            try:
                response = self._genai_client.models.embed_content(
                    model=self.settings.vertex_embedding_model,
                    contents=texts,
                )
                return [list(emb.values) for emb in response.embeddings]
            except Exception as exc:  # pragma: no cover - graceful degradation
                logger.warning(
                    "Vertex AI embed_content failed (%s); falling back to offline hash embeddings.",
                    exc,
                )

        return [_offline_hash_embedding(t, dim=self.dim) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]
