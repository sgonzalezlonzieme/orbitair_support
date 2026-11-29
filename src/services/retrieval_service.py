"""Coordinate query embeddings, corpus retrieval and retrieval metrics."""

import logging
from collections.abc import Callable
from time import perf_counter

from clients.supabase.retrieval import find_similar_chunks, load_active_chunks
from entities.chunking import STRUCTURE
from entities.retrieval import RetrievedChunk
from services.retrieval_ranking import expand_lexical_query, fuse_rankings, rank_bm25
from utils.retrieval_metrics import record_retrieval

logger = logging.getLogger(__name__)
RETRIEVAL_MODES = ("vector", "bm25", "hybrid")


def search_chunks(
    db_url: str, query: str, vector: list[float] | None, *, mode: str, limit: int, strategy: str = STRUCTURE
) -> list[RetrievedChunk]:
    if mode == "bm25":
        return rank_bm25(query, load_active_chunks(db_url, strategy=strategy))[:limit]
    if mode not in ("vector", "hybrid") or vector is None:
        raise ValueError("Vector and hybrid search require a query embedding.")
    if mode == "vector":
        return find_similar_chunks(db_url, vector, limit=limit, strategy=strategy)

    # Fetch both rankings' source rows in one statement so they see the same corpus.
    corpus = find_similar_chunks(db_url, vector, limit=None, strategy=strategy)
    candidates = max(20, limit)
    return fuse_rankings(
        corpus[:candidates], rank_bm25(expand_lexical_query(query), corpus)[:candidates], limit=limit
    )


class RetrievalService:
    def __init__(
        self, db_url: str, embed_query: Callable[[str], list[float]], *,
        limit: int = 5, mode: str = "vector", strategy: str = STRUCTURE,
    ) -> None:
        self._db_url = db_url
        self._embed_query = embed_query
        self._limit = limit
        self._mode = mode
        self._strategy = strategy

    def retrieve(self, ticket: str) -> list[RetrievedChunk]:
        start = perf_counter()
        embedding_latency = None
        matches = []
        status = "ok"
        search_start = None
        try:
            vector = None
            if self._mode != "bm25":
                vector = self._embed_query(ticket)
                embedding_latency = perf_counter() - start
            search_start = perf_counter()
            matches = search_chunks(
                self._db_url, ticket, vector, mode=self._mode, limit=self._limit, strategy=self._strategy
            )
        except Exception as exc:
            status = "embedding_error" if search_start is None else "search_error"
            logger.warning("Corpus retrieval failed | Stage=%s | Type=%s", status, type(exc).__name__)
        finally:
            end = perf_counter()
            total_latency = end - start
            record_retrieval(
                matches,
                requested=self._limit,
                status=status,
                mode=self._mode,
                strategy=self._strategy,
                latency_s=total_latency,
                embedding_latency_s=embedding_latency,
                search_latency_s=(
                    end - search_start if search_start is not None else None
                ),
            )
        return matches
