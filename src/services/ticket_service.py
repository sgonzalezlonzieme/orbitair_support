import logging
import json
import re
from typing import TYPE_CHECKING

from configs import get_llm_client
from clients.base import LLMClient
from clients.result import ProviderResponse
from entities.retrieval import RetrievedChunk
from entities.ticket_contracts import RagAnswer, RelatedChunk, TicketOutput, TicketResponse
from utils.usage import collect_usage, summarize_usage
from entities.ticket_contracts import OutputModerationOutput
from entities.ticket_contracts import ModerationOutput
from security.input_filter import inspect_input

if TYPE_CHECKING:
    from services.retrieval_service import RetrievalService

logger = logging.getLogger(__name__)
CITATION = re.compile(r"\[([^\[\]\n]+)\]")
RAW_CHUNK_ID = re.compile(r"\b[\w-]+::[\w.:-]+")
NO_EVIDENCE = "No encontré evidencia suficiente en las políticas de OrbitAir para responder esta consulta."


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
    def __init__(
        self, retrieval: "RetrievalService | None" = None, *, client: LLMClient | None = None
    ) -> None:
        self._retrieval = retrieval
        self._client = client

    def process(self, text: str) -> TicketResponse:
        with collect_usage() as records:
            result = self.classify(text)
        return TicketResponse(result=result, metadata=summarize_usage(records))

    def answer_question(self, text: str) -> RagAnswer:
        reviewed, matches, draft_answer = self._classify(text)
        available = {match.id: match for match in matches}
        draft_citations = set(CITATION.findall(draft_answer))
        cited = list(dict.fromkeys(CITATION.findall(reviewed.answer)))
        if not cited or any(chunk_id not in available or chunk_id not in draft_citations for chunk_id in cited):
            return RagAnswer(user_question=text, system_answer=NO_EVIDENCE, chunks_related=[])

        related = []
        for chunk_id in cited:
            match = available[chunk_id]
            score = match.rrf_score if match.rrf_score is not None else match.bm25_score
            if match.rrf_score is None and match.cosine_similarity is not None:
                score = match.cosine_similarity
            related.append(RelatedChunk(
                chunk_id=chunk_id, source=match.document_id, section=match.section,
                content=match.text, score=score if score is not None else 0.0,
            ))
        numbers = {chunk_id: index for index, chunk_id in enumerate(cited, 1)}
        answer = CITATION.sub(lambda citation: f"[{numbers[citation[1]]}]", reviewed.answer)
        if RAW_CHUNK_ID.search(answer):
            return RagAnswer(user_question=text, system_answer=NO_EVIDENCE, chunks_related=[])
        return RagAnswer(user_question=text, system_answer=answer, chunks_related=related)

    def classify(self, text: str) -> TicketOutput:
        reviewed, _, _ = self._classify(text)
        return reviewed

    def _classify(self, text: str) -> tuple[TicketOutput, list[RetrievedChunk], str]:
        if not text.strip():
            raise ValueError("Ticket text must not be empty.")

        decision = inspect_input(text)
        if decision.blocked:
            logger.warning("Input rejected by local filter | Rules=%s", ",".join(decision.rule_ids))
            raise LocalInputRejectedError("Input rejected by local security rules.")

        client = self._client if self._client is not None else get_llm_client()

        moderation = ModerationOutput.model_validate_json(_validated_text(client.moderate_input(text)))

        if not moderation.allowed:
            raise InputRejectedError("Input rejected by safety moderation.")

        generation_input = text
        matches = []
        if self._retrieval is not None:
            matches = self._retrieval.retrieve(text)
            if matches:
                generation_input = json.dumps(
                    {
                        "ticket": text,
                        "corpus_context": [
                            {
                                "chunk_id": match.id,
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

        reviewed = TicketOutput(
            answer=revised.answer, actions=revised.actions,
            category=draft.category, confidence=draft.confidence,
        )
        return reviewed, matches, draft.answer
