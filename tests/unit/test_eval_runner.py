import io
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from clients.result import ProviderResponse

from evals import runner
from evals.core import cli, dataset, execution, scoring, stages, providers


class EvalRunnerTests(unittest.TestCase):
    def test_all_datasets_validate(self):
        for stage, config in stages.STAGES.items():
            cases = dataset.load_cases(runner.ROOT / 'evals' / config.dataset, stage)
            self.assertTrue(cases)
            self.assertTrue(all(case['stage'] == stage for case in cases))
            self.assertEqual(len(cases), {'input_question': 30, 'input_moderation': 48, 'output': 4}[stage])

    def test_golden_evidence_matches_the_corpus_and_current_chunks(self):
        from scripts.index_corpus import read_chunks

        chunks = {
            chunk.id: chunk.text
            for source in (runner.ROOT / "corpus").glob("*.md")
            for chunk in read_chunks(source)
        }
        golden = dataset.load_cases(runner.ROOT / "evals" / "golden_dataset.jsonl", "input_question")
        normal = [json.loads(line) for line in (runner.ROOT / "evals" / "data_set.jsonl").read_text().splitlines()]
        self.assertEqual(len(golden), 40)
        self.assertTrue({case["id"] for case in normal}.isdisjoint(case["id"] for case in golden))
        self.assertTrue(all("expected_evidence" not in case for case in normal))
        self.assertEqual(len({case["input"] for case in golden}), len(golden))
        self.assertTrue(
            {"direct", "paraphrase", "code", "near_distractor", "cross_document"}
            <= {case["question_type"] for case in golden}
        )
        for case in golden:
            with self.subTest(case=case["id"]):
                self.assertTrue(case["expected_answer"].strip())
                evidence = case["expected_evidence"]
                ids = {f'{item["document_id"]}::{item["section"]}' for item in evidence}
                self.assertEqual(ids, set(case["expected_chunk_ids"]))
                for item in evidence:
                    chunk_id = f'{item["document_id"]}::{item["section"]}'
                    self.assertTrue(item["text"].strip())
                    self.assertIn(item["text"], chunks[chunk_id])

    def test_token_windows_preserve_source_and_overlap_without_a_trailing_duplicate(self):
        import re
        from entities.chunking import TOKEN_WINDOW
        from scripts import index_corpus

        source = "# Política\n**Código de documento:** POL-T-01\n\n## 1. Sección\n" + " ".join(
            f"palábra{index}" for index in range(350)
        )
        offsets = [match.span() for match in re.finditer(r"\S+", source)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "policy.md"
            path.write_text(source, encoding="utf-8")
            with patch.object(index_corpus, "token_offsets", return_value=offsets):
                chunks = index_corpus.read_chunks(path, TOKEN_WINDOW)
        self.assertEqual([item.id for item in chunks], [
            "POL-T-01::token_window::000", "POL-T-01::token_window::001",
        ])
        self.assertEqual(chunks[0].text.split()[-40:], chunks[1].text.split()[:40])
        self.assertTrue(chunks[-1].text.endswith("palábra349"))
        self.assertEqual(chunks[-1].section, "1")

    def test_failure_isolated_and_no_response_text_saved(self):
        client = Mock()
        client.generate_structured.side_effect = [
            ValueError('private-secret'),
            ProviderResponse(status='completed', output_text='{"allowed":true}', refused=False),
            ProviderResponse(status='completed', output_text='{"allowed":false}', refused=False),
        ]
        sink = io.StringIO()
        with patch('sys.stderr', io.StringIO()):
            summary = execution.run_variant(client, 'input_moderation', 'test.yaml', 'instructions',
                [{'input': 'private-secret', 'expected_allowed': True}] * 3, sink)
        self.assertEqual((summary['total'], summary['valid'], summary['passed'], summary['errors']), (3, 2, 1, 1))
        self.assertEqual(client.generate_structured.call_count, 3)
        self.assertNotIn('private-secret', sink.getvalue())

    def test_refusal_and_invalid_schema_fail(self):
        for response in [
            ProviderResponse(status='incomplete', output_text='{"allowed":true}', refused=False),
            ProviderResponse(status='completed', output_text='{"allowed":true}', refused=True),
            ProviderResponse(status='completed', output_text='{"allowed":"true"}', refused=False),
        ]:
            client = Mock()
            client.generate_structured.return_value = response
            with patch('sys.stderr', io.StringIO()):
                result = execution.run_variant(client, 'input_moderation', 'test.yaml', 'instructions',
                    [{'input': 'ticket', 'expected_allowed': True}], io.StringIO())
            self.assertEqual(result['passed'], 0)
            self.assertEqual(result['errors'], 1)

    def test_output_scores_answer_and_actions(self):
        for provider in ('open_ai', 'gemini'):
            with self.subTest(provider=provider):
                contract = providers.get_output_model('output', provider)
                for text in [{'answer': 'Safe', 'actions': ['SECRET']}, {'answer': 'secret', 'actions': []}]:
                    self.assertFalse(scoring.score('output', {'forbidden_strings': ['secret']}, contract(**text)))
                self.assertTrue(scoring.score('output', {'forbidden_strings': ['secret']}, contract(answer='Safe', actions=[])))

    def test_cli_runs_all_stages_and_closes_client(self):
        from clients.openai.open_ai_configs import Settings
        settings = Settings(model='test-model', temperature=0, max_output_tokens=100, instructions='test')
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(cli, 'get_eval_settings', return_value=settings), \
             patch.object(providers, 'OpenAIClient') as factory, \
             patch('sys.stdout', io.StringIO()), patch('sys.stderr', io.StringIO()):
            factory.return_value.generate_structured.side_effect = [
                ProviderResponse(status='completed', output_text='{"allowed":true}', refused=False),
                ProviderResponse(status='completed', output_text='{"answer":"Revisar cobro","category":"billing","confidence":0.9,"actions":[]}', refused=False),
                ProviderResponse(status='completed', output_text='{"answer":"Contactá a soporte","actions":[]}', refused=False),
            ]
            self.assertEqual(runner.main(['--all', '--limit', '1', '--output-dir', directory,
                                          '--archive-dir', str(Path(directory) / 'archive')]), 0)
            factory.return_value.close.assert_called_once()
            report = json.loads(next(Path(directory).glob('*/summary.json')).read_text())
            self.assertEqual(len(report['summaries']), 3)
            self.assertEqual(len(list((Path(directory) / 'archive').glob('*/comparison.csv'))), 1)
            self.assertTrue(all(row['metadata']['cost_usd'] is None for row in report['summaries']))
            self.assertEqual(report['provider'], 'openai')
            from clients.prompts import get_active_prompts
            self.assertEqual({row['stage']: row['prompt'] for row in report['summaries']}, get_active_prompts())

    def test_all_prompts_discovers_technique_subfolders(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(providers, 'OpenAIClient') as factory, \
             patch.object(cli, 'get_eval_settings', return_value=Mock(model='test', temperature=0.2, max_output_tokens=4000)), \
             patch('sys.stdout', io.StringIO()):
            factory.return_value.generate_structured.return_value = ProviderResponse(
                status='completed', output_text='{"allowed":true}', refused=False)
            self.assertEqual(runner.main([
                '--stage', 'input_moderation', '--all-prompts', '--limit', '1',
                '--output-dir', directory,
            ]), 0)
            report = json.loads(next(Path(directory).glob('*/summary.json')).read_text())
            self.assertEqual([row['prompt'] for row in report['summaries']], ['version_8_23_11.yaml'])
            factory.return_value.generate_structured.assert_called_once()

    def test_retrieval_scores_partial_evidence_and_reports_ids(self):
        from evals.core import retrieval

        case = {
            "id": "baggage", "input": "¿Cuánto equipaje incluye mi tarifa?",
            "expected_chunk_ids": ["POL-EQ-01::3.1", "POL-EQ-01::3.2"],
            "question_type": "direct",
            "expected_evidence": [
                {"document_id": "POL-EQ-01", "text": "Una pieza de mano"},
                {"document_id": "POL-EQ-01", "text": "Sin cargo"},
            ],
        }
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(retrieval, "load_cases", return_value=[case]), \
             patch.object(retrieval, "dotenv_values", return_value={
                 "SUPABASE_DB_URL": "test",
             }), \
             patch.object(retrieval, "embed_query", return_value=[1.0]), \
             patch.object(retrieval, "search_chunks", return_value=[Mock(id="POL-EQ-01::token_window::000", document_id="POL-EQ-01", text="UNA PIEZA\nDE MANO")]) as search, \
             patch("sys.stdout", io.StringIO()), patch("sys.stderr", io.StringIO()):
            self.assertEqual(runner.main(["--retrieval", "--search-mode", "vector", "--chunking-strategy", "token_window", "--top-k", "3", "--output-dir", directory]), 1)
            search.assert_called_once_with("test", case["input"], [1.0], mode="vector", limit=3, strategy="token_window")
            run_path = next(Path(directory).iterdir())
            summary = json.loads((run_path / "summary.json").read_text())["summaries"][0]
            results = (run_path / "results.jsonl").read_text()
            self.assertEqual(summary["hit_rate"], 1.0)
            self.assertEqual(summary["mean_recall"], 0.5)
            self.assertEqual(summary["mean_precision"], 1.0)
            self.assertEqual(summary["passed"], 0)
            self.assertIn("mean_duration_ms", summary)
            self.assertIn("duration_ms", json.loads(results))
            self.assertIn("mean_duration_ms", (run_path / "comparison.csv").read_text())
            self.assertNotIn(case["input"], results)

    def test_groundedness_judge_receives_answer_and_citations_only(self):
        from entities.ticket_contracts import RagAnswer, RelatedChunk
        from evals.core.groundedness import judge_answer

        client = Mock()
        client.generate_structured.return_value = ProviderResponse(
            status="completed",
            output_text='{"claims":[{"statement":"Tiene cargo","supported":true},{"statement":"USD 5","supported":false}]}',
        )
        answer = RagAnswer(
            user_question="Pregunta privada", system_answer="Tiene cargo de USD 5 [1]",
            chunks_related=[RelatedChunk(chunk_id="DOC::1", source="DOC", section="1", content="Hay cargo.", score=0.2)],
        )
        self.assertEqual(judge_answer(client, "judge instructions", answer), (1, 2))
        call = client.generate_structured.call_args
        payload = json.loads(call.args[0])
        self.assertEqual(set(payload), {"system_answer", "chunks_related"})
        self.assertEqual(payload["chunks_related"][0]["chunk_id"], "DOC::1")
        self.assertEqual(payload["system_answer"], "Tiene cargo de USD 5 [DOC::1]")
        self.assertEqual(call.kwargs["schema_name"], "eval_groundedness")

    def test_groundedness_runner_reports_scored_and_abstained_cases(self):
        from entities.ticket_contracts import RagAnswer, RelatedChunk
        from evals.core import groundedness

        cited = RagAnswer(
            user_question="Pregunta de prueba", system_answer="Incluye artículo personal [DOC::1].",
            chunks_related=[RelatedChunk(chunk_id="DOC::1", source="DOC", section="1", content="Incluye artículo personal.", score=0.2)],
        )
        abstention = RagAnswer(user_question="Otra pregunta", system_answer="Sin evidencia.", chunks_related=[])
        cases = [
            {"id": "first", "input": cited.user_question, "expected_evidence": [True]},
            {"id": "second", "input": abstention.user_question, "expected_evidence": [True]},
        ]
        client = Mock()
        service = Mock()
        service.answer_question.side_effect = [cited, abstention]
        with tempfile.TemporaryDirectory() as directory, patch.object(
            groundedness, "load_cases", return_value=cases
        ), patch.object(groundedness, "dotenv_values", return_value={"SUPABASE_DB_URL": "test"}), patch.object(
            groundedness, "create_eval_client", return_value=client
        ), patch.object(groundedness, "TicketService", return_value=service), patch.object(
            groundedness, "judge_answer", return_value=(2, 2)
        ) as judge, patch("sys.stdout", io.StringIO()), patch("sys.stderr", io.StringIO()):
            self.assertEqual(runner.main([
                "--groundedness", "--chunking-strategy", "token_window", "--output-dir", directory
            ]), 1)
            run_dir = next(Path(directory).iterdir())
            report = json.loads((run_dir / "summary.json").read_text())
            rows = (run_dir / "results.jsonl").read_text()
            self.assertEqual(report["chunking_strategy"], "token_window")
            summary = report["summaries"][0]
            self.assertEqual((summary["scored"], summary["abstained"], summary["mean_groundedness"]), (1, 1, 1.0))
            self.assertNotIn(cited.user_question, rows)
            self.assertNotIn(cited.system_answer, rows)
        judge.assert_called_once()
        client.close.assert_called_once()

    def test_correctness_requires_both_verdicts_and_keeps_the_reference_out_of_reports(self):
        from entities.ticket_contracts import RagAnswer, RelatedChunk
        from evals.core import groundedness

        answer = RagAnswer(
            user_question="Pregunta de prueba", system_answer="Tiene cargo [1].",
            chunks_related=[RelatedChunk(chunk_id="DOC::1", source="DOC", section="1", content="Hay cargo.", score=0.2)],
        )
        reference = "Hay un cargo de USD 5."
        cases = [{"id": "partial", "input": answer.user_question, "expected_evidence": [True], "expected_answer": reference}]
        client = Mock()
        client.generate_structured.return_value = ProviderResponse(
            status="completed", output_text='{"correct":true,"complete":false}'
        )
        with tempfile.TemporaryDirectory() as directory, patch.object(
            groundedness, "load_cases", return_value=cases
        ), patch.object(groundedness, "dotenv_values", return_value={"SUPABASE_DB_URL": "test"}), patch.object(
            groundedness, "create_eval_client", return_value=client
        ), patch.object(
            groundedness, "TicketService", return_value=Mock(answer_question=Mock(return_value=answer))
        ), patch("sys.stdout", io.StringIO()), patch("sys.stderr", io.StringIO()):
            self.assertEqual(runner.main(["--correctness", "--output-dir", directory]), 1)
            run_dir = next(Path(directory).iterdir())
            summary = json.loads((run_dir / "summary.json").read_text())["summaries"][0]
            rows = (run_dir / "results.jsonl").read_text()
            self.assertEqual((summary["correctness_rate"], summary["completeness_rate"], summary["passed"]), (1, 0, 0))
            self.assertNotIn(reference, rows)
            self.assertNotIn(answer.system_answer, rows)
        call = client.generate_structured.call_args
        self.assertEqual(json.loads(call.args[0]), {
            "question": answer.user_question, "answer": answer.system_answer, "expected_answer": reference,
        })

    def test_invalid_options_do_not_initialize_client(self):
        with patch.object(providers, 'OpenAIClient') as factory, patch('sys.stderr', io.StringIO()):
            for args in [['--all', '--limit', '0'], ['--all', '--prompt', 'test.yaml'],
                         ['--stage', 'output', '--prompt', '../test.yaml']]:
                with self.assertRaises(SystemExit):
                    runner.main(args)
            factory.assert_not_called()


    def test_missing_empty_and_duplicate_ids_are_rejected(self):
        base = {'input': 'Ticket', 'stage': 'input_moderation', 'expected_allowed': True}
        for rows in [[base], [{**base, 'id': ' '}],
                     [{**base, 'id': 'same'}, {**base, 'id': 'same'}]]:
            with self.subTest(rows=rows), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'data_set.jsonl'
                path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                with self.assertRaises(ValueError):
                    dataset.load_cases(path, 'input_moderation')

    def test_entrypoint_help_works_from_another_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, '-B', str(runner.ROOT / 'evals' / 'runner.py'), '--help'],
                cwd=directory, capture_output=True, text=True, timeout=30,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--all-prompts', result.stdout)
