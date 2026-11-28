"""Exact cosine search over the indexed corpus."""

import json
import math
from collections.abc import Sequence

import psycopg

from clients.embeddings import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EMBEDDING_PROVIDER,
    EMBEDDING_REVISION,
)
from entities.chunking import STRUCTURE
from entities.retrieval import RetrievedChunk

CORPUS_SQL = """
from public.chunks_e5 c
join public.metadata_e5 m on m.id = c.metadata
where m.embedding_provider = %(provider)s
  and m.embedding_model = %(model)s
  and m.embedding_model_version = %(revision)s
  and m.chunking_strategy = %(strategy)s
  and m.active
"""

SEARCH_SQL = """
select c.id, c.text, m.document_id, m.section, m.chunk_index,
       c.embedding OPERATOR(extensions.<=>) %(vector)s::extensions.vector(384) as cosine_distance
""" + CORPUS_SQL + """
order by cosine_distance, c.id
limit %(limit)s
"""


LEXICAL_SQL = """
select c.id, c.text, m.document_id, m.section, m.chunk_index
""" + CORPUS_SQL + """
order by c.id
"""


def find_similar_chunks(
    db_url: str, vector: Sequence[float], *, limit: int | None = 5, strategy: str = STRUCTURE
) -> list[RetrievedChunk]:
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("Retrieval limit must be a positive integer.")
    if (
        len(vector) != EMBEDDING_DIMENSIONS
        or not all(math.isfinite(value) for value in vector)
        or not any(vector)
    ):
        raise ValueError("Invalid query embedding for cosine search.")

    return _read_chunks(
        db_url, SEARCH_SQL, vector=json.dumps(list(vector), allow_nan=False),
        limit=limit, strategy=strategy,
    )


def load_active_chunks(db_url: str, *, strategy: str = STRUCTURE) -> list[RetrievedChunk]:
    return _read_chunks(db_url, LEXICAL_SQL, strategy=strategy)


def _read_chunks(db_url: str, sql: str, **parameters) -> list[RetrievedChunk]:
    with psycopg.connect(db_url, connect_timeout=10) as conn:
        with conn.transaction():
            conn.execute("set transaction read only")
            conn.execute("set local statement_timeout = '10s'")
            rows = conn.execute(
                sql,
                {
                    **parameters,
                    "provider": EMBEDDING_PROVIDER,
                    "model": EMBEDDING_MODEL,
                    "revision": EMBEDDING_REVISION,
                },
            ).fetchall()
    return [RetrievedChunk(*row) for row in rows]
