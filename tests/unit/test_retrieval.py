import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from clients.result import ProviderResponse
from entities.chunking import STRUCTURE, TOKEN_WINDOW
from entities.retrieval import RetrievedChunk
from services.retrieval_service import RetrievalService
from services.retrieval_ranking import expand_lexical_query, fuse_rankings, rank_bm25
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
                    search.assert_called_once_with("db", [1.0], limit=5, strategy=STRUCTURE)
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

    def test_bm25_matches_accent_variants_and_skips_embeddings(self):
        policy = RetrievedChunk("DOC::2", "Compensación. Código PIR.", "DOC", "2", 1)
        unrelated = RetrievedChunk("DOC::3", "Equipaje de mano", "DOC", "3", 2)
        embed = Mock()
        service = RetrievalService("db", embed, mode="bm25", strategy=TOKEN_WINDOW)
        with patch("services.retrieval_service.load_active_chunks", return_value=[unrelated, policy]) as load, patch(
            "services.retrieval_service.record_retrieval"
        ) as record:
            matches = service.retrieve("COMPENSACION PIR")
        load.assert_called_once_with("db", strategy=TOKEN_WINDOW)
        embed.assert_not_called()
        self.assertEqual([match.id for match in matches], [policy.id])
        self.assertIsNone(matches[0].cosine_distance)
        self.assertGreater(matches[0].bm25_score, 0)
        self.assertEqual(record.call_args.kwargs["mode"], "bm25")
        self.assertIsNone(record.call_args.kwargs["embedding_latency_s"])
        self.assertEqual(rank_bm25("inexistente", [policy]), [])

    def test_hybrid_lexical_expansion_uses_policy_vocabulary(self):
        self.assertEqual(
            expand_lexical_query("¿Reintegro por mi valija con un cargador portátil?"),
            "¿Reintegro por mi valija con un cargador portátil? power banks equipaje reembolso",
        )
        self.assertEqual(expand_lexical_query("¿Qué incluye Lite?"), "¿Qué incluye Lite?")

    def test_policy_aliases_distinguish_lost_baggage_and_airport_changes(self):
        lost = "Me confirmaron que no podrán localizar mi maleta."
        delayed = "Mi valija todavía no aparece en la cinta."
        airport_change = "Me cambiaron el vuelo de EZE a AEP."
        self.assertTrue(expand_lexical_query(lost).endswith("equipaje perdido"))
        self.assertEqual(expand_lexical_query(delayed), delayed + " equipaje")
        self.assertTrue(expand_lexical_query(airport_change).endswith("cambio de horario involuntario"))

    def test_hybrid_fuses_rank_positions_and_applies_final_limit(self):
        first = RetrievedChunk("DOC::1", "Valija", "DOC", "1", 0, 0.1)
        shared = RetrievedChunk("DOC::2", "PIR", "DOC", "2", 1, 0.2)
        embed = Mock(return_value=[1.0])
        service = RetrievalService("db", embed, mode="hybrid", limit=1, strategy=TOKEN_WINDOW)
        with patch(
            "services.retrieval_service.find_similar_chunks", return_value=[first, shared]
        ) as search, patch("services.retrieval_service.record_retrieval"):
            matches = service.retrieve("PIR")
        search.assert_called_once_with("db", [1.0], limit=None, strategy=TOKEN_WINDOW)
        embed.assert_called_once_with("PIR")
        self.assertEqual([match.id for match in matches], [shared.id])
        self.assertAlmostEqual(matches[0].rrf_score, 1 / 62 + 1 / 61)
        self.assertEqual(matches[0].cosine_distance, 0.2)
        self.assertGreater(matches[0].bm25_score, 0)
        self.assertEqual([match.id for match in fuse_rankings([first], [], limit=1)], [first.id])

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
