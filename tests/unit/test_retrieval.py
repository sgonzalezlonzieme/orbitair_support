import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from clients.result import ProviderResponse
from entities.retrieval import RetrievedChunk
from services.retrieval_service import RetrievalService
from services.ticket_service import InputRejectedError, TicketService


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.match = RetrievedChunk("DOC::1", "Texto del corpus", "DOC", "1", 0, 0.25)

    def test_records_counts_rank_distance_similarity_and_timings_without_content(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("utils.metrics.METRICS_DIR", Path(directory)):
                service = RetrievalService("db", Mock(return_value=[1.0]))
                with patch("services.retrieval_service.find_similar_chunks", return_value=[self.match]) as search:
                    self.assertEqual(service.retrieve("Texto privado"), [self.match])
                    search.assert_called_once_with("db", [1.0], limit=5)
            raw = (Path(directory) / "retrieval.jsonl").read_text()
        record = json.loads(raw)
        self.assertEqual((record["requested_count"], record["retrieved_count"]), (5, 1))
        self.assertEqual(record["matches"][0]["rank"], 1)
        self.assertEqual(record["matches"][0]["cosine_distance"], 0.25)
        self.assertEqual(record["matches"][0]["cosine_similarity"], 0.75)
        self.assertIsNotNone(record["search_latency_s"])
        for field in ("latency", "embedding_latency", "search_latency"):
            self.assertEqual(record[f"{field}_ms"], round(record[f"{field}_s"] * 1000))
        self.assertNotIn("Texto privado", raw)
        self.assertNotIn("Texto del corpus", raw)

    def test_embedding_failure_records_attempt_and_skips_database(self):
        service = RetrievalService("db", Mock(side_effect=RuntimeError))
        with patch("services.retrieval_service.find_similar_chunks") as search, patch(
            "services.retrieval_service.record_retrieval"
        ) as record:
            self.assertEqual(service.retrieve("ticket"), [])
        search.assert_not_called()
        self.assertEqual(record.call_args.kwargs["status"], "embedding_error")
        self.assertIsNone(record.call_args.kwargs["search_latency_s"])

    def test_only_accepted_tickets_send_retrieved_context_to_generation(self):
        retrieval = Mock()
        retrieval.retrieve.return_value = [self.match]
        service = TicketService(retrieval=retrieval)
        client = Mock()
        client.moderate_input.return_value = ProviderResponse(status="completed", output_text='{"allowed": false}')
        with patch("services.ticket_service.get_llm_client", return_value=client):
            with self.assertRaises(InputRejectedError):
                service.classify("Me cobraron dos veces el pasaje.")
            retrieval.retrieve.assert_not_called()
            client.moderate_input.return_value = ProviderResponse(status="completed", output_text='{"allowed": true}')
            client.generate.return_value = ProviderResponse(
                status="completed",
                output_text='{"answer":"Borrador","category":"billing","confidence":0.8,"actions":[]}'
            )
            client.moderate_output.return_value = ProviderResponse(
                status="completed",
                output_text='{"answer":"Respuesta revisada","actions":[]}'
            )
            result = service.classify("Me cobraron dos veces el pasaje.")
        payload = json.loads(client.generate.call_args.args[0])
        self.assertEqual(payload["corpus_context"][0]["text"], self.match.text)
        self.assertEqual(result.answer, "Respuesta revisada")
