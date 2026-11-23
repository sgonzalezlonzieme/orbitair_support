"""Execute prepared provider variants sequentially and isolate case failures."""
from collections import Counter
import hashlib
import json
import sys
from time import perf_counter

from evals.core.providers import create_eval_client, get_output_model
from evals.core.reports import create_run_directory, write_summary, write_comparison
from evals.core.scoring import score
from utils.usage import collect_usage, summarize_usage


def run_variant(client, stage, prompt, instructions, cases, sink, *, provider="open_ai"):
    """Keep case failures isolated; persist no input or generated response text."""
    counts = Counter()
    elapsed = 0.0
    all_records = []
    cases_with_usage = cases_with_cost = 0
    contract = get_output_model(stage, provider)
    for index, case in enumerate(cases, 1):
        started = perf_counter()
        valid = passed = False
        error = None
        with collect_usage() as records:
            try:
                text = json.dumps(case["input"], ensure_ascii=False) if stage == "output" else case["input"]
                response = client.generate_structured(
                    text, instructions=instructions, output_model=contract,
                    schema_name=f"eval_{stage}",
                )
                if response.status != "completed" or response.refused:
                    raise RuntimeError("Incomplete or refused response")
                output = contract.model_validate_json(response.output_text)
                valid = True
                passed = score(stage, case, output)
            except Exception as exc:
                # Exception messages can contain provider payloads or sensitive data.
                error = type(exc).__name__
        all_records.extend(records)
        usage = summarize_usage(records)
        cases_with_usage += int(usage.usage_complete)
        cases_with_cost += int(usage.cost_complete)
        duration = perf_counter() - started
        elapsed += duration
        counts["total"] += 1
        counts["valid"] += int(valid)
        counts["passed"] += int(passed)
        counts["errors"] += int(error is not None)
        sink.write(json.dumps({
            "stage": stage, "prompt": prompt, "case_index": index,
            "case_id": case.get("id"), "metadata": usage.model_dump(),
            "valid": valid, "passed": passed, "error": error,
            "duration_ms": round(duration * 1000, 3),
            "duration_seconds": round(duration, 4),
        }, ensure_ascii=False) + "\n")
        sink.flush()
        print(f"{stage} | {prompt} | {index}/{len(cases)} | {'PASS' if passed else 'FAIL'}", file=sys.stderr)
    aggregate = summarize_usage(all_records).model_dump()
    if cases_with_usage != len(cases):
        aggregate.update(prompt_tokens=None, completion_tokens=None, total_tokens=None, usage_complete=False)
    if cases_with_cost != len(cases):
        aggregate.update(cost_usd=None, cost_complete=False)
    return {
        "stage": stage, "prompt": prompt,
        "accuracy": counts["passed"] / counts["total"] if stage == "input_question" else None,
        "metadata": aggregate,
        "cases_with_usage": cases_with_usage,
        "cases_with_cost": cases_with_cost,
        "prompt_sha256": hashlib.sha256(instructions.encode()).hexdigest(),
        **dict(counts), "pass_rate": counts["passed"] / counts["total"],
        "valid_rate": counts["valid"] / counts["total"],
        "mean_duration_ms": round(elapsed * 1000 / counts["total"], 3),
        "mean_duration_seconds": elapsed / counts["total"],
    }



def execute_run(plans, settings, *, output_dir, limit, provider="open_ai"):
    run_id, run_dir = create_run_directory(output_dir)
    summaries = []
    client = create_eval_client(provider, settings)
    try:
        with (run_dir / "results.jsonl").open("w", encoding="utf-8") as sink:
            for plan in plans:
                summary = run_variant(
                    client, plan.stage, plan.prompt, plan.instructions, plan.cases, sink, provider=provider,
                )
                summary["dataset_sha256"] = plan.dataset_sha256
                summaries.append(summary)
    finally:
        client.close()
    report = write_summary(run_id, run_dir, settings, limit, summaries, provider=provider)
    write_comparison(run_dir, report)
    return report, run_dir
