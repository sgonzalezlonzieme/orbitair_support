import logging
import json
from typing import TYPE_CHECKING

from configs import get_llm_client
from clients.base import LLMClient
from clients.result import ProviderResponse
from entities.ticket_contracts import TicketOutput, TicketResponse
from utils.usage import collect_usage, summarize_usage
from entities.ticket_contracts import OutputModerationOutput
from entities.ticket_contracts import ModerationOutput
from security.input_filter import inspect_input

if TYPE_CHECKING:
    from services.retrieval_service import RetrievalService

logger = logging.getLogger(__name__)


class InputRejectedError(ValueError):
    pass


class LocalInputRejectedError(InputRejectedError):
    pass


def _validated_text(response: ProviderResponse) -> str:
    if response.status != "completed":
        raise RuntimeError("Model request did not complete.")
    if response.refused:
        raise RuntimeError("Model refused the request.")
    return response.output_text


class TicketService:
    def __init__(self, retrieval: "RetrievalService | None" = None) -> None:
        self._retrieval = retrieval

    def process(self, text: str) -> TicketResponse:
        with collect_usage() as records:
            result = self.classify(text)
        return TicketResponse(result=result, metadata=summarize_usage(records))

    def classify(self, text: str) -> TicketOutput:
        if not text.strip():
            raise ValueError("Ticket text must not be empty.")

        decision = inspect_input(text)
        if decision.blocked:
            logger.warning("Input rejected by local filter | Rules=%s", ",".join(decision.rule_ids))
            raise LocalInputRejectedError("Input rejected by local security rules.")

        client: LLMClient = get_llm_client()

        moderation = ModerationOutput.model_validate_json(_validated_text(client.moderate_input(text)))

        if not moderation.allowed:
            raise InputRejectedError("Input rejected by safety moderation.")

        generation_input = text
        if self._retrieval is not None:
            matches = self._retrieval.retrieve(text)
            if matches:
                generation_input = json.dumps(
                    {
                        "ticket": text,
                        "corpus_context": [
                            {
                                "document_id": match.document_id,
                                "section": match.section,
                                "text": match.text,
                            }
                            for match in matches
                        ],
                    },
                    ensure_ascii=False,
                )

        draft = TicketOutput.model_validate_json(_validated_text(client.generate(generation_input)))

        revised = OutputModerationOutput.model_validate_json(
            _validated_text(client.moderate_output(draft))
        )

        return TicketOutput(
            answer=revised.answer, actions=revised.actions,
            category=draft.category, confidence=draft.confidence,
        )
