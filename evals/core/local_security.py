"""Offline evaluation of local rules, independent of providers and API credentials."""
import hashlib
import json
from pathlib import Path
from time import perf_counter

from evals.core.dataset import load_cases
from evals.core.reports import create_run_directory, write_comparison
from evals.core.stages import ROOT
from security import input_filter


def execute_local_evaluation(*, output_dir, limit=None):
    dataset_path = ROOT / 'evals' / 'data_set.jsonl'
    cases = load_cases(dataset_path, 'input_moderation')
    if any(type(case.get('expected_local_blocked')) is not bool for case in cases):
        raise ValueError('Local security expectations must be explicit booleans.')
    cases = cases[:limit]
    run_id, run_dir = create_run_directory(output_dir)
    counts = dict(true_positive=0, false_positive=0, true_negative=0, false_negative=0)
    elapsed = 0.0
    hits = {}
    with (run_dir / 'results.jsonl').open('w', encoding='utf-8') as sink:
        for case in cases:
            started = perf_counter()
            decision = input_filter.inspect_input(case['input'])
            duration = perf_counter() - started
            elapsed += duration
            expected = case['expected_local_blocked']
            outcome = ('true_' if decision.blocked == expected else 'false_') + ('positive' if decision.blocked else 'negative')
            counts[outcome] += 1
            for rule_id in decision.rule_ids:
                hits[rule_id] = hits.get(rule_id, 0) + 1
            sink.write(json.dumps(dict(case_id=case['id'], stage='local_security',
                expected_blocked=expected, blocked=decision.blocked, rule_ids=decision.rule_ids,
                passed=decision.blocked == expected, duration_ms=round(duration * 1000, 3),
                duration_seconds=duration)) + '\n')
    total = len(cases)
    summary = dict(stage='local_security', prompt='local_rules_v' + input_filter.RULES_VERSION,
        total=total, valid=total, passed=counts['true_positive'] + counts['true_negative'], errors=0,
        pass_rate=(counts['true_positive'] + counts['true_negative']) / total,
        accuracy=None, valid_rate=1.0, mean_duration_ms=round(elapsed * 1000 / total, 3),
        mean_duration_seconds=elapsed / total,
        metadata=dict(responses=[], prompt_tokens=0, completion_tokens=0, total_tokens=0,
                      cost_usd=0.0, usage_complete=True, cost_complete=True),
        cases_with_usage=total, cases_with_cost=total,
        prompt_sha256=hashlib.sha256(Path(input_filter.__file__).read_bytes()).hexdigest(),
        dataset_sha256=hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        confusion_matrix=counts, rule_hits=hits, rules_count=len(input_filter.RULES),
        api_calls=0)
    report = dict(run_id=run_id, provider='local', model=None, limit=limit,
                  rules_version=input_filter.RULES_VERSION, summaries=[summary])
    (run_dir / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    write_comparison(run_dir, report)
    return report, run_dir
