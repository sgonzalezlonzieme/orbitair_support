from functools import lru_cache
from os import environ
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import dotenv_values

from clients.errors import ProviderConfigurationError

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

    from configs.clients import get_openai_client
    from services.retrieval_service import RetrievalService

    def embed_query(text: str) -> list[float]:
        return get_openai_client().embed_query(text)

    return TicketService(retrieval=RetrievalService(db_url, embed_query, limit=limit))
