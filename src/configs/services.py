from functools import lru_cache
from os import environ
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import dotenv_values

from clients.errors import ProviderConfigurationError
from entities.chunking import CHUNKING_STRATEGIES, STRUCTURE

if TYPE_CHECKING:
    from services import TicketService


@lru_cache(maxsize=1)
def get_ticket_service() -> "TicketService":
    from services import TicketService

    config = {**dotenv_values(Path(__file__).resolve().parents[2] / ".env"), **environ}
    enabled = (config.get("RAG_ENABLED") or "false").strip().lower()
    if enabled == "false":
        return TicketService()
    if enabled != "true":
        raise ProviderConfigurationError("Configure RAG_ENABLED as true or false.")

    db_url = (config.get("SUPABASE_DB_URL") or "").strip()
    if not db_url:
        raise ProviderConfigurationError("Configure SUPABASE_DB_URL to enable retrieval.")
    try:
        limit = int(config.get("RAG_TOP_K") or "5")
    except ValueError:
        raise ProviderConfigurationError("Configure RAG_TOP_K as a positive integer.") from None
    if limit < 1:
        raise ProviderConfigurationError("Configure RAG_TOP_K as a positive integer.")

    from clients.embeddings import embed_query
    from services.retrieval_service import RETRIEVAL_MODES, RetrievalService

    mode = (config.get("RAG_SEARCH_MODE") or "vector").strip().lower()
    if mode not in RETRIEVAL_MODES:
        raise ProviderConfigurationError("Configure RAG_SEARCH_MODE as vector, bm25, or hybrid.")

    strategy = (config.get("RAG_CHUNKING_STRATEGY") or STRUCTURE).strip().lower()
    if strategy not in CHUNKING_STRATEGIES:
        raise ProviderConfigurationError("Configure RAG_CHUNKING_STRATEGY as markdown_structure or token_window.")

    return TicketService(retrieval=RetrievalService(db_url, embed_query, limit=limit, mode=mode, strategy=strategy))
