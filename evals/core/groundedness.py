"""Evaluate final answers against cited excerpts or the golden reference."""

import hashlib
import json
import re
from os import environ
from time import perf_counter

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field

from clients.embeddings import embed_query
from clients.prompts import _load_instructions, get_active_prompts
from evals.core.dataset import load_cases
from evals.core.providers import create_eval_client, get_eval_settings
from evals.core.reports import create_run_directory, write_comparison
from evals.core.stages import ROOT
from services.retrieval_service import RETRIEVAL_MODES, RetrievalService
from services.ticket_service import TicketService

JUDGE_PROMPT = "version_1_28_11.yaml"
CORRECTNESS_PROMPT = "version_1_29_11.yaml"


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    statement: str = Field(min_length=1, pattern=r"\S")
    supported: bool


class GroundednessJudgment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    claims: list[Claim]


def judge_answer(client, instructions, answer):
    payload = answer.model_dump(include={"system_answer", "chunks_related"})
    citations = {str(index): chunk.chunk_id for index, chunk in enumerate(answer.chunks_related, 1)}
    payload["system_answer"] = re.sub(
        r"\[(\d+)\]",
        lambda match: f"[{citations[match[1]]}]" if match[1] in citations else match[0],
        answer.system_answer,
    )
    response = client.generate_structured(
        json.dumps(payload, ensure_ascii=False), instructions=instructions, output_model=GroundednessJudgment,
        schema_name="eval_groundedness",
    )
    if response.status != "completed" or response.refused:
        raise RuntimeError("Groundedness judge did not return a complete verdict.")
    claims = GroundednessJudgment.model_validate_json(response.output_text).claims
    return sum(claim.supported for claim in claims), len(claims)



class CorrectnessJudgment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    correct: bool
    complete: bool


def judge_correctness(client, instructions, answer, expected_answer):
    payload = {
        "question": answer.user_question,
        "answer": answer.system_answer,
        "expected_answer": expected_answer,
    }
    response = client.generate_structured(
        json.dumps(payload, ensure_ascii=False), instructions=instructions,
        output_model=CorrectnessJudgment, schema_name="eval_correctness",
    )
    if response.status != "completed" or response.refused:
        raise RuntimeError("Correctness judge did not return a complete verdict.")
    return CorrectnessJudgment.model_validate_json(response.output_text)


def execute_answer_evaluation(config, *, output_dir, limit, top_k, search_mode, strategy, correctness=False):
    stage = "correctness" if correctness else "groundedness"
    prompt = CORRECTNESS_PROMPT if correctness else JUDGE_PROMPT
    dataset = ROOT / "evals" / "golden_dataset.jsonl"
    cases = [
        case for case in load_cases(dataset, "input_question") if case.get("expected_evidence")
    ][:limit]
    env = {**dotenv_values(ROOT / ".env"), **environ}
    mode = (search_mode or env.get("RAG_SEARCH_MODE") or "vector").strip().lower()
    db_url = env.get("SUPABASE_DB_URL")
    if not db_url or not cases or mode not in RETRIEVAL_MODES:
        raise ValueError("Invalid groundedness dataset or retrieval configuration.")

    instructions = _load_instructions(stage, prompt)
    settings = get_eval_settings(config)
    run_id, run_dir = create_run_directory(output_dir)
    client = create_eval_client(config.provider, settings)
    results = []
    try:
        service = TicketService(RetrievalService(db_url, embed_query, limit=top_k, mode=mode, strategy=strategy), client=client)
        with (run_dir / "results.jsonl").open("w", encoding="utf-8") as sink:
            for case in cases:
                start = perf_counter()
                supported = total_claims = 0
                error = None
                cited = []
                abstained = False
                judgment = None
                try:
                    answer = service.answer_question(case["input"])
                    cited = [chunk.chunk_id for chunk in answer.chunks_related]
                    abstained = not cited
                    if not abstained:
                        if correctness:
                            judgment = judge_correctness(client, instructions, answer, case["expected_answer"])
                        else:
                            supported, total_claims = judge_answer(client, instructions, answer)
                except Exception as exc:
                    error = type(exc).__name__
                duration = perf_counter() - start
                score = supported / total_claims if total_claims else None
                result = {
                    "stage": stage, "case_id": case["id"], "cited_chunk_ids": cited,
                    "abstained": abstained, "error": error, "duration_ms": round(duration * 1000, 3),
                }
                if correctness:
                    correct = judgment.correct if judgment is not None else False
                    complete = judgment.complete if judgment is not None else False
                    result.update(correct=correct, complete=complete, passed=correct and complete,
                                  scored=judgment is not None)
                else:
                    result.update(supported_claims=supported, total_claims=total_claims,
                                  groundedness=score, passed=score == 1.0)
                results.append(result)
                sink.write(json.dumps(result, ensure_ascii=False) + "\n")
                sink.flush()
    finally:
        client.close()

    total = len(results)
    valid = sum(row["error"] is None for row in results)
    passed = sum(row["passed"] for row in results)
    if correctness:
        quality = {
            "correctness_rate": sum(row["correct"] for row in results) / total,
            "completeness_rate": sum(row["complete"] for row in results) / total,
            "scored": sum(row["scored"] for row in results),
        }
    else:
        scores = [row["groundedness"] for row in results if row["groundedness"] is not None]
        quality = {"mean_groundedness": sum(scores) / len(scores) if scores else None, "scored": len(scores)}
    report = {
        "run_id": run_id, "provider": config.provider, "model": config.model,
        "search_mode": mode, "chunking_strategy": strategy, "top_k": top_k,
        "limit": limit, "pipeline_prompts": get_active_prompts(),
        "summaries": [{
            "stage": stage, "prompt": prompt, "total": total,
            "valid": valid, "errors": total - valid, "passed": passed,
            "pass_rate": passed / total, "valid_rate": valid / total,
            "abstained": sum(row["abstained"] for row in results),
            **quality,
            "mean_duration_ms": round(sum(row["duration_ms"] for row in results) / total, 3),
            "prompt_sha256": hashlib.sha256(instructions.encode()).hexdigest(),
            "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
            "metadata": dict(prompt_tokens=None, completion_tokens=None, total_tokens=None, cost_usd=None),
        }],
    }
    (run_dir / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    write_comparison(run_dir, report)
    return report, run_dir
