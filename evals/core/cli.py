"""Sequential OpenAI or Gemini prompt evaluations. Run from any working directory."""
import argparse
import json
from pathlib import Path
import sys

import yaml

from entities.chunking import CHUNKING_STRATEGIES, STRUCTURE
from evals.core.config import DEFAULT_CONFIG_PATH, load_eval_config
from evals.core.providers import get_eval_settings
from evals.core.execution import execute_run
from evals.core.local_security import execute_local_evaluation
from evals.core.reports import archive_report
from evals.core.planning import build_plans
from evals.core.stages import ROOT, STAGES


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--stage", choices=STAGES)
    selection.add_argument("--local-security", action="store_true", help="Evaluate local injection rules offline; no API calls")
    selection.add_argument("--retrieval", action="store_true", help="Evaluate retrieval against labeled source excerpts")
    selection.add_argument("--groundedness", action="store_true", help="Judge the final RAG answers against their citations")
    selection.add_argument("--correctness", action="store_true", help="Judge correctness and completeness against the golden answers")
    selection.add_argument("--all", action="store_true", help="Run all three stages independently")
    parser.add_argument("--prompt", action="append", help="YAML filename in the selected stage folder; repeat to compare")
    parser.add_argument("--all-prompts", action="store_true", help="Compare every YAML version, including legacy contracts")
    parser.add_argument("--limit", type=int, help="Use the first N cases per stage")
    parser.add_argument("--search-mode", choices=("vector", "bm25", "hybrid"), help="Override RAG_SEARCH_MODE for RAG evals")
    parser.add_argument("--chunking-strategy", choices=CHUNKING_STRATEGIES, help="Select the index (default: markdown_structure)")
    parser.add_argument("--top-k", type=int, help="Results per search for RAG evals (default: 5)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Evaluation provider/model YAML")
    parser.add_argument("--model", help="Override the model in the evaluation config")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "metrics" / "eval_runs")
    parser.add_argument("--archive-dir", type=Path, help="Copy content-free reports to a directory for version control")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    if args.prompt and (args.all or args.all_prompts):
        parser.error("--prompt requires --stage and cannot be combined with --all-prompts")

    answer_eval = args.groundedness or args.correctness
    if args.chunking_strategy and not (args.retrieval or answer_eval):
        parser.error("--chunking-strategy requires a RAG eval")
    if args.search_mode and not (args.retrieval or answer_eval):
        parser.error("--search-mode requires a RAG eval")
    if args.top_k is not None and (not (args.retrieval or answer_eval) or args.top_k < 1):
        parser.error("--top-k requires a RAG eval and a positive integer")
    if args.retrieval and (args.prompt or args.all_prompts or args.model or args.config != DEFAULT_CONFIG_PATH):
        parser.error("--retrieval uses the corpus embedding model and cannot use provider or prompt options")

    if answer_eval and (args.prompt or args.all_prompts):
        parser.error("Answer evaluations use the active pipeline and their dedicated judge prompts")

    if args.local_security and (args.prompt or args.all_prompts or args.model or args.config != DEFAULT_CONFIG_PATH):
        parser.error("--local-security cannot use provider, model or prompt options")

    if args.local_security:
        try:
            report, run_dir = execute_local_evaluation(output_dir=args.output_dir, limit=args.limit)
        except (ValueError, OSError):
            parser.error("Invalid local security dataset or output directory")
    elif args.retrieval:
        from evals.core.retrieval import execute_retrieval_evaluation

        try:
            report, run_dir = execute_retrieval_evaluation(
                output_dir=args.output_dir, limit=args.limit, top_k=args.top_k or 5,
                search_mode=args.search_mode, strategy=args.chunking_strategy or STRUCTURE
            )
        except (ValueError, OSError):
            parser.error("Check RAG_SEARCH_MODE, the retrieval dataset, Supabase connection, and output directory")
    elif answer_eval:
        from evals.core.groundedness import execute_answer_evaluation

        try:
            config = load_eval_config(args.config, model=args.model)
            report, run_dir = execute_answer_evaluation(
                config, output_dir=args.output_dir, limit=args.limit, top_k=args.top_k or 5,
                search_mode=args.search_mode, strategy=args.chunking_strategy or STRUCTURE,
                correctness=args.correctness,
            )
        except (ValueError, OSError, yaml.YAMLError):
            parser.error("Check the answer-evaluation provider, dataset, prompt, Supabase configuration, and output directory")
    else:
        try:
            config = load_eval_config(args.config, model=args.model)
            plans = build_plans(args)
            settings = get_eval_settings(config)
        except (ValueError, OSError, yaml.YAMLError):
            parser.error("Invalid eval configuration, dataset or prompt; check eval files")
        report, run_dir = execute_run(
            plans, settings, output_dir=args.output_dir, limit=args.limit, provider=config.provider,
        )
    if args.archive_dir is not None:
        archived = archive_report(run_dir, args.archive_dir)
        print(f"Archived reports: {archived}", file=sys.stderr)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Results: {run_dir}", file=sys.stderr)
    return int(any(summary["passed"] != summary["total"] for summary in report["summaries"]))

