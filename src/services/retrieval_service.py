"""Coordinate query embeddings, corpus retrieval and retrieval metrics."""

import logging
from collections.abc import Callable
from time import perf_counter

from clients.supabase.retrieval import find_similar_chunks
from entities.retrieval import RetrievedChunk
from utils.retrieval_metrics import record_retrieval

logger = logging.getLogger(__name__)


class RetrievalService:
    def __init__(
        self, db_url: str, embed_query: Callable[[str], list[float]], *, limit: int = 5
    ) -> None:
        self._db_url = db_url
        self._embed_query = embed_query
        self._limit = limit

    def retrieve(self, ticket: str) -> list[RetrievedChunk]:
        start = perf_counter()
        embedding_latency = None
        matches = []
        status = "ok"
        try:
            vector = self._embed_query(ticket)
            embedding_latency = perf_counter() - start
            matches = find_similar_chunks(self._db_url, vector, limit=self._limit)
        except Exception as exc:
            status = "embedding_error" if embedding_latency is None else "search_error"
            logger.warning("Corpus retrieval failed | Stage=%s | Type=%s", status, type(exc).__name__)
        finally:
            total_latency = perf_counter() - start
            record_retrieval(
                matches,
                requested=self._limit,
                status=status,
                latency_s=total_latency,
                embedding_latency_s=embedding_latency,
                search_latency_s=(
                    total_latency - embedding_latency if embedding_latency is not None else None
                ),
            )
        return matches
