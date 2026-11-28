"""Content-free telemetry for corpus searches."""

from collections.abc import Sequence
from datetime import datetime, timezone

from clients.embeddings import EMBEDDING_MODEL, EMBEDDING_PROVIDER, EMBEDDING_REVISION
from entities.chunking import STRUCTURE
from entities.retrieval import RetrievedChunk
from utils import metrics


def record_retrieval(
    matches: Sequence[RetrievedChunk],
    *,
    requested: int,
    status: str,
    mode: str = "vector",
    strategy: str = STRUCTURE,
    latency_s: float,
    embedding_latency_s: float | None,
    search_latency_s: float | None,
) -> None:
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "search_mode": mode,
        "chunking_strategy": strategy,
        "embedding_provider": EMBEDDING_PROVIDER if mode != "bm25" else None,
        "embedding_model": EMBEDDING_MODEL if mode != "bm25" else None,
        "embedding_model_revision": EMBEDDING_REVISION if mode != "bm25" else None,
        "requested_count": requested,
        "retrieved_count": len(matches),
        "latency_s": round(latency_s, 3),
        "embedding_latency_s": round(embedding_latency_s, 3) if embedding_latency_s is not None else None,
        "search_latency_s": round(search_latency_s, 3) if search_latency_s is not None else None,
        "latency_ms": round(latency_s * 1000),
        "embedding_latency_ms": round(embedding_latency_s * 1000) if embedding_latency_s is not None else None,
        "search_latency_ms": round(search_latency_s * 1000) if search_latency_s is not None else None,
        "matches": [
            {
                "rank": rank,
                "chunk_id": match.id,
                "document_id": match.document_id,
                "section": match.section,
                "chunk_index": match.chunk_index,
                "cosine_distance": round(match.cosine_distance, 6) if match.cosine_distance is not None else None,
                "cosine_similarity": round(match.cosine_similarity, 6) if match.cosine_similarity is not None else None,
                "bm25_score": round(match.bm25_score, 6) if match.bm25_score is not None else None,
                "rrf_score": round(match.rrf_score, 6) if match.rrf_score is not None else None,
            }
            for rank, match in enumerate(matches, 1)
        ],
    }
    metrics.append_metric("retrieval.jsonl", record)
