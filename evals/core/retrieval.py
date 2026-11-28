"""Measure whether the live corpus search recovers labeled evidence."""

import hashlib
import json
from os import environ
from time import perf_counter

from dotenv import dotenv_values

from clients.embeddings import EMBEDDING_MODEL, EMBEDDING_PROVIDER, EMBEDDING_REVISION, embed_query
from entities.chunking import STRUCTURE
from services.retrieval_service import RETRIEVAL_MODES, search_chunks
from evals.core.dataset import load_cases
from evals.core.reports import create_run_directory, write_comparison
from evals.core.stages import ROOT


def execute_retrieval_evaluation(*, output_dir, limit=None, top_k=5, search_mode=None):
    dataset_path = ROOT / "evals" / "data_set.jsonl"
    cases = [
        case for case in load_cases(dataset_path, "input_question")
        if "expected_chunk_ids" in case
    ][:limit]
    if not cases:
        raise ValueError("No retrieval cases with labeled evidence.")
    config = {**dotenv_values(ROOT / ".env"), **environ}
    mode = (search_mode or config.get("RAG_SEARCH_MODE") or "vector").strip().lower()
    if mode not in RETRIEVAL_MODES:
        raise ValueError("Configure RAG_SEARCH_MODE as vector, bm25, or hybrid.")
    db_url = config.get("SUPABASE_DB_URL")
    if not db_url:
        raise ValueError("Retrieval evaluation requires SUPABASE_DB_URL.")

    run_id, run_dir = create_run_directory(output_dir)
    results = []
    with (run_dir / "results.jsonl").open("w", encoding="utf-8") as sink:
        for case in cases:
            started = perf_counter()
            expected = set(case["expected_chunk_ids"])
            retrieved = []
            error = None
            try:
                vector = embed_query(case["input"]) if mode != "bm25" else None
                retrieved = [item.id for item in search_chunks(db_url, case["input"], vector, mode=mode, limit=top_k)]
            except Exception as exc:
                error = type(exc).__name__
            duration = perf_counter() - started
            overlap = expected.intersection(retrieved)
            result = {
                "stage": "retrieval",
                "search_mode": mode,
                "case_id": case["id"],
                "expected_chunk_ids": sorted(expected),
                "retrieved_chunk_ids": retrieved,
                "hit": bool(overlap),
                "precision": len(overlap) / len(retrieved) if retrieved else 0.0,
                "recall": len(overlap) / len(expected),
                "passed": error is None and overlap == expected,
                "error": error,
                "duration_ms": round(duration * 1000, 3),
                "duration_seconds": round(duration, 4),
            }
            results.append(result)
            sink.write(json.dumps(result, ensure_ascii=False) + "\n")

    total = len(results)
    valid = sum(result["error"] is None for result in results)
    passed = sum(result["passed"] for result in results)
    report = {
        "run_id": run_id,
        "search_mode": mode,
        "chunking_strategy": STRUCTURE,
        "provider": EMBEDDING_PROVIDER,
        "embedding_model_revision": EMBEDDING_REVISION if mode != "bm25" else None,
        "model": EMBEDDING_MODEL if mode != "bm25" else None,
        "limit": limit,
        "top_k": top_k,
        "summaries": [{
            "stage": "retrieval",
            "total": total,
            "valid": valid,
            "errors": total - valid,
            "passed": passed,
            "pass_rate": passed / total,
            "valid_rate": valid / total,
            "hit_rate": sum(result["hit"] for result in results) / total,
            "mean_precision": sum(result["precision"] for result in results) / total,
            "mean_recall": sum(result["recall"] for result in results) / total,
            "mean_duration_ms": round(sum(result["duration_ms"] for result in results) / total, 3),
            "mean_duration_seconds": sum(result["duration_seconds"] for result in results) / total,
            "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
            "metadata": dict(prompt_tokens=None, completion_tokens=None, total_tokens=None, cost_usd=None),
        }],
    }
    (run_dir / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    write_comparison(run_dir, report)
    return report, run_dir
