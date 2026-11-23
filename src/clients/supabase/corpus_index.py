"""Persist corpus chunks in the Supabase Postgres database."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from clients.openai.embeddings import EMBEDDING_MODEL, EMBEDDING_PROVIDER

if TYPE_CHECKING:
    from psycopg import Connection

CHUNKING_STRATEGY = "markdown_structure"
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
) -> tuple[int, int]:
    document_ids = sorted({chunk.document_id for chunk in chunks})
    current_ids = {chunk.id for chunk in chunks}
    provider_model = (EMBEDDING_PROVIDER, EMBEDDING_MODEL, None)
    with conn.transaction():
        conn.execute("select pg_advisory_xact_lock(%s)", (INDEX_LOCK,))
        rows = conn.execute(
            """
            select c.id, c.text, m.id, m.document_id, m.chunk_index, m.section,
                   m.chunking_strategy, m.embedding_provider, m.embedding_model,
                   m.embedding_model_version, m.active
            from public.chunks c join public.metadata m on m.id = c.metadata
            where m.document_id = any(%s)
              and (m.active or c.id = any(%s))
            """,
            (document_ids, sorted(current_ids)),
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
            if row[0] in embeddings or (row[0] not in current_ids and row[6] == CHUNKING_STRATEGY)
        ]
        if retired_ids:
            # Keep the original logical ID available for the next valid version.
            conn.execute(
                "update public.chunks set id = id || '::retired::' || metadata::text where metadata = any(%s)",
                (retired_ids,),
            )
            conn.execute("update public.metadata set active = false where id = any(%s)", (retired_ids,))

        for chunk in chunks:
            metadata = (chunk.document_id, chunk.index, chunk.section, CHUNKING_STRATEGY, *provider_model)
            if chunk.id in embeddings:
                metadata_id = conn.execute(
                    """
                    insert into public.metadata (
                        document_id, chunk_index, section, chunking_strategy,
                        embedding_provider, embedding_model, embedding_model_version
                    ) values (%s, %s, %s, %s, %s, %s, %s) returning id
                    """,
                    metadata,
                ).fetchone()[0]
                conn.execute(
                    """
                    insert into public.chunks (id, embedding, text, metadata)
                    values (%s, %s::extensions.vector, %s, %s)
                    """,
                    (chunk.id, json.dumps(embeddings[chunk.id]), chunk.text, metadata_id),
                )
                continue
            row = existing[chunk.id]
            if row[3:10] != metadata:
                conn.execute(
                    """
                    update public.metadata
                    set (document_id, chunk_index, section, chunking_strategy,
                         embedding_provider, embedding_model, embedding_model_version)
                        = (%s, %s, %s, %s, %s, %s, %s)
                    where id = %s
                    """,
                    (*metadata, row[2]),
                )

    return len(changed), len(retired_ids)
