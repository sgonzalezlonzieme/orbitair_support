"""OpenAI embeddings shared by indexing and retrieval."""

import math
from collections.abc import Sequence

from openai import OpenAI

EMBEDDING_PROVIDER = "openai"
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
BATCH_SIZE = 32


def embed_texts(client: OpenAI, texts: Sequence[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = list(texts[start:start + BATCH_SIZE])
        response = client.embeddings.create(
            model=EMBEDDING_MODEL,
            dimensions=EMBEDDING_DIMENSIONS,
            input=batch,
        )
        items = sorted(response.data, key=lambda item: item.index)
        if [item.index for item in items] != list(range(len(batch))):
            raise ValueError("Invalid embedding response indexes.")
        for item in items:
            if len(item.embedding) != EMBEDDING_DIMENSIONS or not all(
                math.isfinite(value) for value in item.embedding
            ):
                raise ValueError("Invalid embedding vector.")
            vectors.append(item.embedding)
    return vectors
