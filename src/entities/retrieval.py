"""Data returned by a corpus similarity search."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievedChunk:
    id: str
    text: str
    document_id: str
    section: str | None
    chunk_index: int
    cosine_distance: float | None = None
    bm25_score: float | None = None
    rrf_score: float | None = None

    @property
    def cosine_similarity(self) -> float | None:
        return 1.0 - self.cosine_distance if self.cosine_distance is not None else None
