"""Persist corpus chunks in the Supabase Postgres database."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from clients.embeddings import EMBEDDING_MODEL, EMBEDDING_PROVIDER, EMBEDDING_REVISION

from entities.chunking import CHUNKING_STRATEGIES, STRUCTURE

if TYPE_CHECKING:
    from psycopg import Connection

INDEX_LOCK = 510024195


@dataclass(frozen=True)
class Chunk:
    id: str
    document_id: str
    index: int
    section: str | None
    text: str


def sync_chunks(
    conn: Connection,
    chunks: Sequence[Chunk],
    embed: Callable[[Sequence[str]], list[list[float]]],
    *,
    strategy: str = STRUCTURE,
) -> tuple[int, int]:
    if strategy not in CHUNKING_STRATEGIES:
        raise ValueError("Invalid chunking strategy.")
    document_ids = sorted({chunk.document_id for chunk in chunks})
    current_ids = {chunk.id for chunk in chunks}
    provider_model = (EMBEDDING_PROVIDER, EMBEDDING_MODEL, EMBEDDING_REVISION)
    with conn.transaction():
        conn.execute("select pg_advisory_xact_lock(%s)", (INDEX_LOCK,))
        rows = conn.execute(
            """
            select c.id, c.text, m.id, m.document_id, m.chunk_index, m.section,
                   m.chunking_strategy, m.embedding_provider, m.embedding_model,
                   m.embedding_model_version, m.active
            from public.chunks_e5 c join public.metadata_e5 m on m.id = c.metadata
            where m.chunking_strategy = %s and m.document_id = any(%s)
              and (m.active or c.id = any(%s))
            """,
            (strategy, document_ids, sorted(current_ids)),
        ).fetchall()
        existing = {row[0]: row for row in rows}
        changed = [
            chunk for chunk in chunks
            if chunk.id not in existing
            or existing[chunk.id][1] != chunk.text
            or existing[chunk.id][7:10] != provider_model
            or not existing[chunk.id][10]
        ]
        vectors = embed([chunk.text for chunk in changed]) if changed else []
        embeddings = dict(zip((chunk.id for chunk in changed), vectors, strict=True))

        retired_ids = [
            row[2] for row in rows
            if row[0] in embeddings or row[0] not in current_ids
        ]
        if retired_ids:
            # Keep the original logical ID available for the next valid version.
            conn.execute(
                "update public.chunks_e5 set id = id || '::retired::' || metadata::text where metadata = any(%s)",
                (retired_ids,),
            )
            conn.execute("update public.metadata_e5 set active = false where id = any(%s)", (retired_ids,))

        for chunk in chunks:
            metadata = (chunk.document_id, chunk.index, chunk.section, strategy, *provider_model)
            if chunk.id in embeddings:
                metadata_id = conn.execute(
                    """
                    insert into public.metadata_e5 (
                        document_id, chunk_index, section, chunking_strategy,
                        embedding_provider, embedding_model, embedding_model_version
                    ) values (%s, %s, %s, %s, %s, %s, %s) returning id
                    """,
                    metadata,
                ).fetchone()[0]
                conn.execute(
                    """
                    insert into public.chunks_e5 (id, embedding, text, metadata)
                    values (%s, %s::extensions.vector(384), %s, %s)
                    """,
                    (chunk.id, json.dumps(embeddings[chunk.id]), chunk.text, metadata_id),
                )
                continue
            row = existing[chunk.id]
            if row[3:10] != metadata:
                conn.execute(
                    """
                    update public.metadata_e5
                    set (document_id, chunk_index, section, chunking_strategy,
                         embedding_provider, embedding_model, embedding_model_version)
                        = (%s, %s, %s, %s, %s, %s, %s)
                    where id = %s
                    """,
                    (*metadata, row[2]),
                )

    return len(changed), len(retired_ids)
