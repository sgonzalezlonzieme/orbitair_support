"""Create run directories and persist summary metadata without ticket content."""
from datetime import datetime, timezone
import json


def create_run_directory(output_dir):
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    return run_id, run_dir


def write_summary(run_id, run_dir, settings, limit, summaries, *, provider="open_ai"):
    is_openai = provider == "open_ai"
    is_luna = is_openai and settings.model == "gpt-6-luna"
    report = {
        "run_id": run_id, "provider": "openai" if is_openai else "gemini", "model": settings.model,
        "temperature": settings.temperature if is_openai and not is_luna else None,
        "reasoning_effort": "max" if is_luna else None,
        "max_output_tokens": settings.max_output_tokens, "limit": limit,
        "summaries": summaries,
    }
    (run_dir / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return report


def write_comparison(run_dir, report):
    """Export comparable, content-free metrics without automatically selecting prompts."""
    import csv

    fields = ["stage", "prompt", "provider", "model", "total", "pass_rate", "accuracy",
              "valid_rate", "mean_duration_ms", "mean_duration_seconds", "top_k", "hit_rate", "mean_recall", "prompt_tokens", "completion_tokens",
              "total_tokens", "cost_usd", "cases_with_usage", "cases_with_cost",
              "prompt_sha256", "dataset_sha256", "search_mode", "mean_precision", "chunking_strategy", "mean_groundedness", "abstained",
              "correctness_rate", "completeness_rate"]
    with (run_dir / "comparison.csv").open("w", encoding="utf-8", newline="") as sink:
        writer = csv.DictWriter(sink, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for summary in report["summaries"]:
            row = {field: summary.get(field) for field in fields}
            row.update(provider=report["provider"], model=report["model"], top_k=report.get("top_k"))
            row["search_mode"] = report.get("search_mode")
            row["chunking_strategy"] = report.get("chunking_strategy")
            for field in ("prompt_tokens", "completion_tokens", "total_tokens", "cost_usd"):
                row[field] = summary["metadata"][field]
            writer.writerow(row)


def archive_report(run_dir, archive_dir):
    """Copy safe evaluation artifacts to a user-selected, versionable directory."""
    import shutil

    target = archive_dir / run_dir.name
    target.mkdir(parents=True, exist_ok=False)
    for filename in ("summary.json", "comparison.csv", "results.jsonl"):
        shutil.copyfile(run_dir / filename, target / filename)
    return target
