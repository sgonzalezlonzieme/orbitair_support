import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from clients.result import ProviderResponse
from evals.core.execution import run_variant
from evals.core.reports import archive_report, write_comparison
from utils.usage import UsageRecord, collect_usage, summarize_usage


def record(**changes):
    values = dict(stage='input_question', provider='openai', model='test',
                  prompt_version='v1', prompt_file='prompts/test.yaml', prompt_sha256='abc',
                  prompt_tokens=10, completion_tokens=2, total_tokens=12,
                  latency_s=0.5, cost_usd=0.1)
    return UsageRecord(**(values | changes))


class UsageTests(unittest.TestCase):
    def test_totals_preserve_unknowns_and_decimal_costs(self):
        result = summarize_usage([record(), record(provider='gemini', cost_usd=0.2)])
        self.assertEqual(result.total_tokens, 24)
        self.assertEqual(result.cost_usd, 0.3)
        self.assertTrue(result.cost_complete)
        result = summarize_usage([record(), record(total_tokens=None, cost_usd=None)])
        self.assertIsNone(result.total_tokens)
        self.assertIsNone(result.cost_usd)
        self.assertFalse(result.usage_complete)
        self.assertFalse(summarize_usage([]).cost_complete)

    def test_nested_contexts_and_exception_cleanup(self):
        from utils.usage import capture_usage
        def capture():
            row = record().model_dump()
            row['system_prompt'] = {'stage': row.pop('stage'), 'version': row.pop('prompt_version')}
            capture_usage(row)
        with collect_usage() as outer:
            capture()
            with self.assertRaises(ValueError):
                with collect_usage() as inner:
                    capture()
                    raise ValueError('private')
            capture()
        capture()
        self.assertEqual((len(outer), len(inner)), (2, 1))

    def test_collection_survives_metrics_write_failure(self):
        from utils.metrics import _persist_metrics
        row = dict(timestamp='2026-11-15T00:00:00+00:00', provider='openai', model='test',
                   prompt_tokens=10, completion_tokens=2, total_tokens=12, latency_s=0.5, cost_usd=0.1)
        with collect_usage() as records, patch('pathlib.Path.open', side_effect=OSError), \
             patch('utils.metrics.logger'):
            _persist_metrics(row, 'generation')
        self.assertEqual(summarize_usage(records).total_tokens, 12)

    def test_eval_links_usage_to_case_and_counts_failed_response_cost(self):
        from utils.usage import _current
        def generate(*args, **kwargs):
            _current.get().append(record())
            return ProviderResponse(status='completed', output_text='invalid')
        client = Mock()
        client.generate_structured.side_effect = generate
        sink = io.StringIO()
        with patch('sys.stderr', io.StringIO()):
            summary = run_variant(client, 'input_question', 'v1', 'instructions',
                [{'id': 'case_1', 'input': 'private'}], sink)
        self.assertEqual(summary['accuracy'], 0)
        self.assertEqual(summary['metadata']['cost_usd'], 0.1)
        self.assertEqual(summary['cases_with_cost'], 1)
        self.assertEqual(json.loads(sink.getvalue())['case_id'], 'case_1')
        self.assertNotIn('private', sink.getvalue())

    def test_partial_eval_cost_is_not_a_complete_total(self):
        from utils.usage import _current
        def first(*args, **kwargs):
            _current.get().append(record())
            return ProviderResponse(status='completed', output_text='{"allowed":true}')
        client = Mock()
        calls = iter([True, False])
        def generate(*args, **kwargs):
            if next(calls):
                return first()
            raise RuntimeError('private')
        client.generate_structured.side_effect = generate
        with patch('sys.stderr', io.StringIO()):
            summary = run_variant(client, 'input_moderation', 'v1', 'instructions',
                [{'id': str(i), 'input': 'private', 'expected_allowed': True} for i in range(2)], io.StringIO())
        self.assertEqual(summary['cases_with_cost'], 1)
        self.assertIsNone(summary['metadata']['cost_usd'])
        self.assertFalse(summary['metadata']['cost_complete'])

    def test_comparison_and_versionable_archive(self):
        from evals.core.reports import write_summary
        settings = Mock(model='test', temperature=0, max_output_tokens=10)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / 'runs' / 'run_1'
            run.mkdir(parents=True)
            summary = dict(stage='input_question', prompt='v1', total=1, pass_rate=1,
                           accuracy=1, valid_rate=1, mean_duration_seconds=0.5,
                           metadata=summarize_usage([record()]).model_dump(),
                           cases_with_usage=1, cases_with_cost=1)
            report = write_summary('run_1', run, settings, None, [summary])
            (run / 'results.jsonl').write_text('{}\n')
            write_comparison(run, report)
            target = archive_report(run, root / 'archive')
            self.assertEqual((target / 'summary.json').read_bytes(), (run / 'summary.json').read_bytes())
            self.assertIn('accuracy', (target / 'comparison.csv').read_text())
            self.assertNotIn(b'\r', (target / 'comparison.csv').read_bytes())
            with self.assertRaises(FileExistsError):
                archive_report(run, root / 'archive')
