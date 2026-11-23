"""Exact cosine search over the indexed corpus."""

import json
import math
from collections.abc import Sequence

import psycopg

from clients.openai.embeddings import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EMBEDDING_PROVIDER,
)
from entities.retrieval import RetrievedChunk

SEARCH_SQL = """
select c.id, c.text, m.document_id, m.section, m.chunk_index,
       c.embedding OPERATOR(extensions.<=>) %(vector)s::extensions.vector as cosine_distance
from public.chunks c
join public.metadata m on m.id = c.metadata
where m.embedding_provider = %(provider)s
  and m.embedding_model = %(model)s
  and m.embedding_model_version is null
  and m.active
order by cosine_distance, c.id
limit %(limit)s
"""


def find_similar_chunks(
    db_url: str, vector: Sequence[float], *, limit: int = 5
) -> list[RetrievedChunk]:
    if type(limit) is not int or limit < 1:
        raise ValueError("Retrieval limit must be a positive integer.")
    if (
        len(vector) != EMBEDDING_DIMENSIONS
        or not all(math.isfinite(value) for value in vector)
        or not any(vector)
    ):
        raise ValueError("Invalid query embedding for cosine search.")

    with psycopg.connect(db_url, connect_timeout=10) as conn:
        with conn.transaction():
            conn.execute("set transaction read only")
            conn.execute("set local statement_timeout = '10s'")
            rows = conn.execute(
                SEARCH_SQL,
                {
                    "vector": json.dumps(list(vector), allow_nan=False),
                    "provider": EMBEDDING_PROVIDER,
                    "model": EMBEDDING_MODEL,
                    "limit": limit,
                },
            ).fetchall()
    return [RetrievedChunk(*row) for row in rows]
