# Project instructions

## Context and purpose

This project is an AI-assisted support ticket tool for OrbitAir passengers and support agents. It helps a human agent classify inquiries, draft responses, and
suggest next steps. It currently runs as a Python command-line application (CLI).
Suggested actions require a human agent to execute them.

Each ticket first passes a local injection-pattern filter before provider
initialization. A local rejection stops without API calls or fallback.
Passing this filter proceeds through three sequential model stages.

1. The input guardrail checks safety and relevance to OrbitAir support.
   Rejection stops processing.
   When RAG is enabled, retrieval runs after acceptance and adds evidence from Supabase.
2. Classification and response generation produce `answer`, `category`,
   `confidence`, and `actions`. Categories are `billing`, `technical`, `account`,
   and `other`. Responses and suggestions are written in Spanish.
3. The output guardrail reviews `answer` and `actions` to improve wording and
   remove sensitive information while preserving the original category and confidence.

Select the primary provider through `LLM_PROVIDER=open_ai|gemini` in `.env`,
with OpenAI as the default. The other provider serves as a per-stage fallback
for failures supported by the implementation. These include credential or access
errors (missing keys, HTTP 401/403, and invalid or expired keys identified by
Gemini), transient errors, and exhausted validation retries. Each new stage
tries the selected primary first. Both providers use the shared project prompts.

Pydantic validates the contracts. By default, print the final M2 JSON with `user_question`, `system_answer`, and
`chunks_related` with validated citations. The original support-ticket
envelope and request-local usage are available through `--legacy-output`.
Use `--format text` for the passenger answer without citation markers. If any
stage fails, never display an unreviewed draft. Diagnostics go to stderr and
must avoid exposing tickets, responses, or credentials.

## Setup and first run

Run commands from the repository root. Use Python 3.10 or later and install
the dependencies in a virtual environment. Copy the environment template
when `.env` is missing.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

On Windows PowerShell use `py -m venv .venv`,
`.\.venv\Scripts\Activate.ps1` and `Copy-Item .env.example .env` when
`.env` is missing. After activation, `python` uses the virtual environment.
See [README setup](README.md#setup) for more platform details.

- Configure the provider key and `SUPABASE_DB_URL` in the root `.env`.
  The template selects Gemini. After loading the corpus index, run
  `python src/main.py "Me cobraron dos veces el pasaje."`.
- The environment template enables hybrid RAG with Markdown structure.
  Indexing and live retrieval use local multilingual
  E5 Small and need `SUPABASE_DB_URL` for the intended PostgreSQL project.
  Keep `.env` and connection credentials out of Git. Reviewers can start
  their own Supabase stack and rebuild the index from the checked-in corpus.
  See [local database setup](README.md#run-on-your-own-machine-without-the-hosted-database-password).

## Corpus indexing and RAG

1. Apply any pending SQL files in [supabase/migrations](supabase/migrations)
   in timestamp order before indexing. The schema uses `pgvector` and links
   `public.chunks_e5.metadata` to `public.metadata_e5.id`. Retrieval only searches
   rows where `metadata_e5.active` is true.
2. Preview `markdown_structure` (90 fragments) or `token_window` (65
   fragments, 200 E5 tokens with 40 overlap) using `--strategy`.
   Both previews skip embedding inference and database access. The windowed
   preview needs the E5 tokenizer.
3. Run the indexer once per strategy. It uses local
   `intfloat/multilingual-e5-small` at 384 dimensions. Reindexing reuses
   unchanged vectors and retires obsolete rows within the selected strategy.
   Historical OpenAI vectors and metadata remain in separate tables.
4. Set `RAG_ENABLED=true` and choose `RAG_SEARCH_MODE=vector|bm25|hybrid`
   and `RAG_CHUNKING_STRATEGY=markdown_structure|token_window` in `.env`.
   The environment template selects hybrid search, Markdown structure, and a top-k of five.
   RRF combines the cosine and BM25 rankings in hybrid mode. Hybrid BM25
   expands common passenger synonyms with terms used by the policies.
   Inspect `metrics/retrieval.jsonl` for mode, ranking scores, source
   references, and latency in milliseconds.

```bash
python scripts/index_corpus.py --dry-run
python scripts/index_corpus.py --check-model
python scripts/index_corpus.py --strategy markdown_structure
python scripts/index_corpus.py --strategy token_window
python src/main.py "¿Puedo llevar equipaje de mano con tarifa Lite?"
python evals/runner.py --local-security
python evals/runner.py --retrieval --top-k 5 --chunking-strategy markdown_structure
python evals/runner.py --retrieval --top-k 5 --chunking-strategy token_window
```

First use downloads E5 weights from Hugging Face. Encoding runs locally.
The live indexer writes to Supabase and the retrieval eval reads from it.
The ticket command makes moderation and generation provider calls. The local security eval
runs offline. See [README corpus indexing](README.md#corpus-indexing).

## Naming convention

- Separate words in project filenames and directories with underscores (`_`).
  Do not use hyphens (`-`). Follow this convention when creating or renaming
  files and update their references.

## Organization and validation

- `src/clients/` contains provider adapters, fallback, retries, and rate limiting.
- `src/services/ticket_service.py` coordinates the three stages.
- `scripts/index_corpus.py` reads `corpus/` and starts indexing.
  `src/clients/supabase/` owns index writes and similarity queries,
  `src/clients/embeddings.py` owns the embedding configuration,
  and `src/services/retrieval_service.py` coordinates query-time retrieval.
- `src/entities/` contains data contracts and request/response models.
- `prompts/` contains versioned instructions. `src/clients/prompts.py` selects
  the active versions.
- `pricing/` contains provider prices. `openai.json` and `gemini.json` support
  cost estimates when verified rates exist for the exact model.
- `metrics/` contains shared per-stage JSONL records for OpenAI and Gemini,
  including provider, model, tokens, latency in milliseconds, and estimated cost (null when
  pricing is unavailable). `src/utils/file_lock.py` selects exclusive locking
  through `os.name`, using `fcntl` on macOS/Linux and `msvcrt` on Windows.
  Preserve concurrent-write protection and lock release on errors.
- Report new latency metrics and readable durations in milliseconds. Keep
  existing seconds fields available for consumers and preserve historical
  records. Eval reports use `duration_ms` and `mean_duration_ms`.
- `tests/` contains unit and integration tests with mocked APIs.
- Keep ordinary stage evals in `evals/data_set.jsonl` and the 40 RAG reference
  cases in `evals/golden_dataset.jsonl`. Both files use `id` and `stage` fields.
- `evals/` contains the evaluation datasets and sequential OpenAI or Gemini runner
  for comparing prompt variants by stage. `runner.py` is the minimal entry point
  and `core/cli.py` coordinates the CLI. `core/stages.py`, `core/dataset.py`,
  `core/planning.py`, `core/scoring.py`, `core/execution.py`, and `core/reports.py`
  separate configuration, loading, planning, scoring, execution, and reporting.
  `config.yaml` selects the eval provider/model independently of the CLI.
  `core/config.py` validates it and `core/providers.py` creates a direct client
  with fallback and parsing retries disabled. See `evals/README.md` for commands,
  criteria, and limitations.
- `README.md` describes setup, usage, and current behavior.

For behavior changes, update affected tests and run
`.venv/bin/python -B -m unittest discover -s tests -v`. Tests with mocked APIs
verify functionality. Model quality and guardrail effectiveness with real
requests require separate evaluation.

## Running evals

- Run `.venv/bin/python evals/runner.py` from the project root. Select the
  provider and model in `evals/config.yaml`, independently of `LLM_PROVIDER`,
  and configure its credential in `.env`. Evals use the selected provider directly.
- Use these reference commands.

```bash
# Two cases per stage with active prompts
.venv/bin/python evals/runner.py --all --limit 2

# All 82 stage cases with active prompts
.venv/bin/python evals/runner.py --all

# Retrieval against 40 golden questions
.venv/bin/python evals/runner.py --retrieval --top-k 5

# Correctness and completeness against the 40 golden references
.venv/bin/python evals/runner.py --correctness --search-mode hybrid --chunking-strategy markdown_structure --top-k 5

# One stage, selected from input_moderation, input_question, or output
.venv/bin/python evals/runner.py --stage input_question

# All versions with two cases per stage and version
.venv/bin/python evals/runner.py --all --all-prompts --limit 2
```

- `--limit` takes the first N cases per stage for each variant. Selection follows
  dataset order. The dataset currently contains 48 input, 30 classification, and
  4 output cases. With one prompt per stage, the limited example normally makes
  6 calls and the full run makes 82. Retries and extra variants increase requests.
- `--all` evaluates independent stages. `--all-prompts` includes every
  available variant for the selected stages.
- `--config PATH`, `--model MODEL_NAME`, and `--output-dir PATH` override the
  configuration, model for that run, and output directory respectively.
  The default prompts come from `prompts/active_prompts.yaml`.
- Read `results.jsonl` and `summary.json` under
  `metrics/eval_runs/<UTC_timestamp>/`, which Git ignores. Evals make real API
  calls and consume tokens. Distinguish their results from offline tests, and
  avoid paid runs as routine validation of documentation changes. See the main
  README and `evals/README.md` for full instructions and scoring criteria.

## Current prompt selection

- Use harmless examples in prompts. Use ordinary support inquiries for acceptance
  and unrelated stories, cooking, or general knowledge for scope rejection.
  Do not include demonstrations of violence, aggression, attacks, theft, or
  secret extraction. Preserve safety rules. This example preference does not
  change those rules or demonstrate their effectiveness. Changes to the eval
  dataset for this reason require a specific user request.
- Organize each stage under `prompts/` into `zero_shot/`, `few_shots/`, and
  `chain_of_thought/`, keeping filenames unique per stage. The directory indicates
  the predominant technique.
  Do not request disclosure of internal reasoning.
- Identify techniques through directories and use version/date filenames without
  technique suffixes.
- The OrbitAir versions in `prompts/active_prompts.yaml` are shared by both
  providers and eval defaults. Input moderation uses brief few-shot v8,
  classification uses brief few-shot v12 and output uses zero-shot v9.
- A live cited query passed. Full prompt comparisons are pending. Character and word
  counts cannot establish token savings, model quality, safety, or latency.
- Before proposing a replacement, compare the same cases for each stage under
  the same provider/model conditions and record the evidence and decision in
  `CHANGELOG.md`, distinguishing goals from demonstrated results.

## Change history and prompt decisions

- Update `CHANGELOG.md` for every project change, including code, prompts,
  configuration, tests, and documentation.
- Update the relevant setup and command sections in `AGENTS.md` and
  `README.md` when an entry point, dependency, environment variable,
  database prerequisite, or onboarding step changes.
- Record changes under the current date in `YYYY-MM-DD` format, newest dates
  first. Use existing categories where appropriate.
- Briefly describe the change and its effect. Do not invent historical changes
  or record file-free reviews as modifications.
- Maintain the inventory of every prompt version in `CHANGELOG.md`, with file
  links, stage, differences, and active or historical status. Update it whenever
  a version is added, edited, deleted, or activated, without waiting for a request.
- Preserve each prompt's function, input, output, rules, difference from the
  preceding version, and status. When replacing a version, retain its description
  and replacement rationale as history. Do not delete that information or replace
  previous evidence with new results.
- For every prompt change or selection, record the stage, compared versions,
  problem, introduced difference, evaluation evidence, and decision (active,
  candidate, or discarded), including its rationale in `CHANGELOG.md`.
- Compare candidates using the same cases and provider/model conditions.
  Document quality, safety, contract compliance, and measured cost/latency.
  Distinguish expected improvements from demonstrated improvements. Explicitly
  state when evals are pending. A higher version number alone cannot establish
  that a prompt is better.
