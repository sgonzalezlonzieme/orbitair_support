"""Data returned by a corpus similarity search."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievedChunk:
    id: str
    text: str
    document_id: str
    section: str | None
    chunk_index: int
    cosine_distance: float

    @property
    def cosine_similarity(self) -> float:
        return 1.0 - self.cosine_distance
