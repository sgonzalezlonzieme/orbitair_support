"""Measure whether the live corpus search recovers labeled evidence."""

import hashlib
import json
import unicodedata
from os import environ
from time import perf_counter

from dotenv import dotenv_values

from clients.embeddings import EMBEDDING_MODEL, EMBEDDING_PROVIDER, EMBEDDING_REVISION, embed_query
from entities.chunking import CHUNKING_STRATEGIES, STRUCTURE
from services.retrieval_service import RETRIEVAL_MODES, search_chunks
from evals.core.dataset import load_cases
from evals.core.reports import create_run_directory, write_comparison
from evals.core.stages import ROOT


def _normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def score_evidence(evidence, chunks):
    covered = set()
    relevant = 0
    for chunk in chunks:
        content = _normalize(chunk.text)
        matches = {
            index for index, item in enumerate(evidence)
            if item["document_id"] == chunk.document_id and _normalize(item["text"]) in content
        }
        relevant += bool(matches)
        covered.update(matches)
    return relevant, len(covered), len(evidence)


def execute_retrieval_evaluation(*, output_dir, limit=None, top_k=5, search_mode=None, strategy=STRUCTURE):
    dataset_path = ROOT / "evals" / "golden_dataset.jsonl"
    cases = [
        case for case in load_cases(dataset_path, "input_question")
        if case.get("expected_evidence")
    ][:limit]
    if not cases:
        raise ValueError("No retrieval cases with labeled evidence.")
    config = {**dotenv_values(ROOT / ".env"), **environ}
    mode = (search_mode or config.get("RAG_SEARCH_MODE") or "vector").strip().lower()
    if mode not in RETRIEVAL_MODES:
        raise ValueError("Configure RAG_SEARCH_MODE as vector, bm25, or hybrid.")
    if strategy not in CHUNKING_STRATEGIES:
        raise ValueError("Invalid chunking strategy.")
    db_url = config.get("SUPABASE_DB_URL")
    if not db_url:
        raise ValueError("Retrieval evaluation requires SUPABASE_DB_URL.")

    run_id, run_dir = create_run_directory(output_dir)
    results = []
    with (run_dir / "results.jsonl").open("w", encoding="utf-8") as sink:
        for case in cases:
            started = perf_counter()
            evidence = case["expected_evidence"]
            retrieved = []
            error = None
            try:
                vector = embed_query(case["input"]) if mode != "bm25" else None
                retrieved = search_chunks(
                    db_url, case["input"], vector, mode=mode, limit=top_k, strategy=strategy
                )
            except Exception as exc:
                error = type(exc).__name__
            duration = perf_counter() - started
            relevant, covered, expected = score_evidence(evidence, retrieved)
            result = {
                "stage": "retrieval",
                "search_mode": mode,
                "case_id": case["id"],
                "chunking_strategy": strategy,
                "question_type": case["question_type"],
                "retrieved_chunk_ids": [chunk.id for chunk in retrieved],
                "expected_evidence_count": expected,
                "covered_evidence_count": covered,
                "hit": bool(covered),
                "precision": relevant / len(retrieved) if retrieved else 0.0,
                "recall": covered / expected,
                "passed": error is None and covered == expected,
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
        "chunking_strategy": strategy,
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
