"""Lexical scoring and rank fusion for the active corpus."""

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from entities.retrieval import RetrievedChunk

TOKEN = re.compile(r"[^\W_]+")
BM25_K1 = 1.2
BM25_B = 0.75
RRF_K = 60
BAGGAGE_TERMS = {"equipaje", "valija", "maleta"}
BAGGAGE_LOSS = re.compile(r"\b(?:perdid[oa]s?|no (?:va[n]? a|podran?) (?:encontrar|localizar))\b")
SCHEDULE_CHANGE_TERMS = {"cambio", "cambiaron", "movio", "reprogramo", "adelanto", "atraso"}
LEXICAL_ALIASES = (
    (("cargador portatil", "bateria externa", "power bank"), "power banks"),
    (("valija", "maleta"), "equipaje"),
    (("reintegro", "devolucion", "devolver"), "reembolso"),
)


def _terms(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFD", text.casefold())
    return TOKEN.findall("".join(char for char in normalized if not unicodedata.combining(char)))


def expand_lexical_query(query: str) -> str:
    terms = _terms(query)
    words = set(terms)
    normalized = " " + " ".join(terms) + " "
    aliases = [
        canonical for variants, canonical in LEXICAL_ALIASES
        if any(f" {variant} " in normalized for variant in variants)
    ]
    if words & BAGGAGE_TERMS and BAGGAGE_LOSS.search(normalized):
        aliases.append("equipaje perdido")

    airport_change = "aeropuerto" in words or {"aep", "eze"} <= words
    if airport_change and words & SCHEDULE_CHANGE_TERMS:
        aliases.append("cambio de horario involuntario")

    return " ".join([query, *aliases])


def rank_bm25(query: str, chunks: Sequence[RetrievedChunk]) -> list[RetrievedChunk]:
    terms = sorted(set(_terms(query)))
    if not terms or not chunks:
        return []

    documents = [Counter(_terms(chunk.text)) for chunk in chunks]
    lengths = [sum(document.values()) for document in documents]
    average_length = sum(lengths) / len(documents)
    if not average_length:
        return []

    idf = {}
    for term in terms:
        frequency = sum(term in document for document in documents)
        idf[term] = math.log1p((len(documents) - frequency + 0.5) / (frequency + 0.5))

    ranked = []
    for chunk, document, length in zip(chunks, documents, lengths, strict=True):
        normalization = BM25_K1 * (1 - BM25_B + BM25_B * length / average_length)
        score = sum(
            idf[term] * document[term] * (BM25_K1 + 1) / (document[term] + normalization)
            for term in terms
            if term in document
        )
        if score > 0:
            ranked.append(replace(chunk, bm25_score=score))
    return sorted(ranked, key=lambda chunk: (-chunk.bm25_score, chunk.id))


def fuse_rankings(
    vector: Sequence[RetrievedChunk], lexical: Sequence[RetrievedChunk], *, limit: int
) -> list[RetrievedChunk]:
    scores: Counter[str] = Counter()
    chunks = {}
    for ranking in (vector, lexical):
        for rank, chunk in enumerate(ranking, 1):
            scores[chunk.id] += 1 / (RRF_K + rank)
            if chunk.id in chunks:
                chunk = replace(chunk, cosine_distance=chunks[chunk.id].cosine_distance)
            chunks[chunk.id] = chunk
    ranked = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return [replace(chunks[chunk_id], rrf_score=scores[chunk_id]) for chunk_id in ranked[:limit]]
