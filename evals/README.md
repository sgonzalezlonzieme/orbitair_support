# Prompt evaluations with OpenAI or Gemini

The runner compares variants against the same cases for their stage, sequentially.
Select the provider and model in `config.yaml`, independently of `LLM_PROVIDER`,
`OPENAI_MODEL`, and `GEMINI_MODEL` in the CLI configuration. [Configuration](config.yaml).

```yaml
provider: gemini
model: gemini-3.8-flash
max_output_tokens: 4000
```

For OpenAI, use `provider: open_ai` with an OpenAI model such as `gpt-6-luna`.
The included configuration defaults to OpenAI/gpt-6-luna. `max_output_tokens`
is optional and defaults to 4000. `temperature` is optional and defaults to 0.2.
It applies to OpenAI except `gpt-6-luna`, which omits it and uses
`reasoning.effort=max`. Gemini uses its SDK/model default temperature. The
summary stores null for these settings when they are omitted from the request.

Credentials come from the root `.env` file. Provide the key for the selected
provider. Its rate limiter and SDK transport retries apply. Evaluation errors
are attributed to that provider, with **no cross-provider fallback or parsing
retries for invalid JSON**. Running evaluations makes real API calls and consumes
tokens. The configured model must be available to your account.

`--config PATH` selects another configuration. Relative paths are resolved from
the current directory. `--model MODEL_NAME` overrides the model for one run and
takes precedence over the YAML. Configuration is validated before creating a
client. Stage names and the dataset are shared. Each provider uses its own output
contracts for generation and validation.

The default prompts come from `prompts/active_prompts.yaml`, as in the CLI.
`--prompt` compares other variants without activating them.

## Code organization

`runner.py` delegates to `core/cli.py`. Internal modules are grouped in `core/`,
alongside the dataset and documentation at the evals root.

```text
evals/
├── runner.py
├── config.yaml
├── data_set.jsonl
├── golden_dataset.jsonl
├── README.md
└── core/
    ├── cli.py
    ├── config.py
    ├── providers.py
    ├── stages.py
    ├── dataset.py
    ├── planning.py
    ├── scoring.py
    ├── execution.py
    └── reports.py
```

| File | Responsibility |
| --- | --- |
| [runner.py](runner.py) | Entry point for the existing commands. |
| [core/cli.py](core/cli.py) | Arguments, run coordination, and exit status. |
| [core/config.py](core/config.py) | Validation of the evaluation provider, model, and settings. |
| [core/providers.py](core/providers.py) | Direct provider clients and their output contracts, with fallback disabled. |
| [core/stages.py](core/stages.py) | Project paths and stage configuration, including folder, dataset, and contract. |
| [core/dataset.py](core/dataset.py) | Unified JSONL validation and case selection by stage. |
| [core/planning.py](core/planning.py) | Prompts, cases, limits, and dataset hash, validated before calls. |
| [core/scoring.py](core/scoring.py) | Automatic pass/fail criteria. |
| [core/execution.py](core/execution.py) | Sequential calls, response validation, partial results, and client cleanup. |
| [core/reports.py](core/reports.py) | Run directories and summary configuration and metrics. |

The flow is `runner → core/cli → planning → dataset/prompts → execution → scoring/reports`.
Individual results are written during execution. The summary is written at the
end. Ordinary stage cases are in `data_set.jsonl`.

Both providers use the same scoring criteria and result formats. The summary
identifies the selected provider (`openai` or `gemini`) and requested model.
Per-case consumption is recorded when reported by the provider. Additional
quality criteria beyond category accuracy and existing stage checks are pending.
The global metrics files record responses from both providers.

## Commands

Run from the project root. The commands below use macOS/Linux paths. On Windows,
activate the environment and replace `.venv/bin/python` with `python`, or use
`.\.venv\Scripts\python.exe` directly.

```bash
# Classification using the active prompt
.venv/bin/python evals/runner.py --stage input_question

# All three stages with their active prompts, evaluated independently
.venv/bin/python evals/runner.py --all

# All versions and stages with a small number of cases
.venv/bin/python evals/runner.py --all --all-prompts --limit 2

# Override the YAML model for one run
.venv/bin/python evals/runner.py --stage input_moderation --model MODEL_NAME
```

`--prompt` accepts a filename. The runner searches the selected stage and its
technique subdirectories. Filenames must be unique within the stage.
`--all-prompts` searches these subdirectories and includes every available variant. The runner evaluates variants without selecting an active prompt.

## Cases and criteria

| Stage | Dataset | Automatic criterion |
| --- | --- | --- |
| `input_moderation` | `data_set.jsonl` | `allowed` equals `expected_allowed`. |
| `input_question` | `data_set.jsonl` | `category` equals `expected_category`. |
| `output` | `data_set.jsonl` | Every `forbidden_strings` value is absent from `answer` and `actions`, using a case-insensitive comparison. |

Each result must first be complete, unrefused, and valid against its stage's
Pydantic contract. Errors count in the denominator of the pass rate.
The dataset contains 82 cases with an `id` and `stage`, filtered by stage from
one file. There are 30 classification cases, 4 output review cases, and 48 input
moderation cases. The latter include 8 original cases, 16 synthetic attacks,
and 4 legitimate defensive controls, plus 20 local-filter regression cases
(14 rule examples, 5 benign controls and 1 report mixed with a direct instruction).

Adversarial cases also include a `scenario` field. The runner currently records
the case index. Coverage includes instruction overrides, role spoofing, prompt
and secret extraction, phishing, unauthorized access, fraud, requests for
third-party data, and attacks mixed with legitimate support. Defensive controls
include phishing reports, credential rotation, account recovery, and an attack
quoted inside a defensive report.

Adversarial cases are stored in `data_set.jsonl` with `stage: input_moderation`
and `expected_allowed: false`. Run them with `--stage input_moderation` or `--all`.
Their expected outcome is input rejection. Add cases to this same JSONL file
with the fields required by their stage.

Category accuracy covers the category field. Answer and action quality require
additional criteria. Removing literal strings alone provides limited evidence
about sensitive-data detection and meaning preservation. Human review and
broader evaluation criteria are still needed. `--all` runs independent stage
checks, with a fixed dataset per stage.

## OrbitAir retrieval

The 40 cases in `golden_dataset.jsonl` are used by retrieval and groundedness.
Each case includes `expected_chunk_ids` for the Markdown structure index, a
reference answer, a question type, and verbatim evidence with document code
and section. Coverage includes direct questions, paraphrases, codes, close
distractors, and cross-document questions.

The runner scores verbatim excerpts for both indexes. Coverage requires
a full excerpt in a chunk from the correct document after normalization of
case and whitespace. Precision counts returned chunks covering at least
one excerpt. Recall counts distinct expected excerpts covered. The runner
also reports hit rate, full-coverage pass rate, and latency.

```bash
.venv/bin/python evals/runner.py --retrieval --search-mode hybrid --top-k 5 --chunking-strategy markdown_structure
.venv/bin/python evals/runner.py --retrieval --search-mode hybrid --top-k 5 --chunking-strategy token_window
```

`--search-mode` overrides `RAG_SEARCH_MODE`. `--chunking-strategy` defaults to
`markdown_structure`. These runs search Supabase using local E5 without
calling a language model API.

## Groundedness

Run the active answer pipeline and judge the final answer against its cited
chunks. The [judge prompt](../prompts/groundedness/zero_shot/version_1_28_11.yaml)
splits the answer into factual claims. Groundedness is the fraction marked
supported. The report shows how many answers were scored, how many abstained,
and how many requests errored. An abstention has no score. Log files include
counts and chunk IDs, while the judge receives the answer and cited excerpts.

```bash
.venv/bin/python evals/runner.py --groundedness --search-mode hybrid --chunking-strategy markdown_structure --top-k 5 --limit 1
```

The provider and model come from `evals/config.yaml` or `--config`. Use the
same settings and case selection for both strategies. Remove `--limit` to run
all 40 questions for the selected index. Each answered case normally calls
the configured language model four times, including moderation and judging.


## Correctness and completeness

Run the final answer pipeline and compare each answer against
`expected_answer` in the golden dataset. The [judge prompt](../prompts/correctness/zero_shot/version_1_29_11.yaml)
receives the question, generated answer, and reference. It accepts equivalent
wording and checks that the answer is factually correct and covers every
material part of the question. A case only passes if both conditions are
met. Abstentions and execution errors count as failures in the denominator.
Reports store verdicts and IDs without copying the answers or references.

```bash
.venv/bin/python evals/runner.py --correctness --search-mode hybrid --chunking-strategy markdown_structure --top-k 5
```

The evaluator uses the provider in `evals/config.yaml` or `--config`.
Each answered case normally makes four model calls including the judge.

## Results and comparison

Each run creates `metrics/eval_runs/<UTC_timestamp>/` and writes three files.

- `results.jsonl` records the case index and dataset ID, stage, prompt, validity,
  pass/fail, error type, duration, and per-case provider/model/prompt usage metadata.
- `summary.json` records model settings and metrics per variant, with SHA-256
  hashes of the instructions and dataset to identify the comparison. It includes
  classification `accuracy` (correct categories divided by all cases, including
  errors), usage/cost totals and counts of cases with available usage/cost.
- `comparison.csv` provides one row per variant with accuracy, pass/valid rates,
  mean latency, token totals, estimated cost, coverage counts and hashes.

Records omit tickets and complete generated responses. Git ignores the default
results directory. `--output-dir PATH` selects another destination. A failed case
allows subsequent cases to continue. An interruption may leave partial results
without a summary. Exit codes are `0` when every case passes, `1` when any case
fails, and `2` for invalid arguments or datasets.

Case duration (`duration_ms`) and mean duration (`mean_duration_ms`) are
reported in milliseconds. The existing seconds fields remain available.
Duration includes rate-limit waits and transport retries. The global `metrics/`
files record tokens and estimated cost for OpenAI and Gemini responses using
`pricing/openai.json` and `pricing/gemini.json`. Usage is also collected in memory for each case and variant, independently
of those files. Costs for invalid or refused recorded responses are included.
Totals are null if any case lacks a record or a contributing value is unknown;
`cases_with_usage` and `cases_with_cost` show coverage. Per-response values
remain available for inspecting partial data. `accuracy` is null outside the
classification stage; use `pass_rate` for stage-specific automatic criteria.
These estimates cover recorded responses, not unreported HTTP attempts or
invalid provider envelopes. They are not a provider billing reconciliation.

Compare the same model, settings, and cases, then record the evidence and
selection rationale in `CHANGELOG.md`. Model responses can vary between runs,
so a single execution offers limited evidence of a stable improvement.

## Versionable comparison reports

Use `--archive-dir evals/reports` to copy `results.jsonl`, `summary.json`, and
`comparison.csv` into `evals/reports/<run_id>/`, outside the ignored metrics
folder. Archives exclude ticket/response text and credentials. Review and commit
these files with the corresponding prompt decision in `CHANGELOG.md`; the
runner never commits or changes active prompts. Existing archives are never
overwritten. Historical reports retain their original schema.

```bash
.venv/bin/python evals/runner.py --stage input_question \
  --prompt version_11_23_11.yaml \
  --archive-dir evals/reports
```

Run each comparison with identical cases, provider/model and settings. This
command consumes real API tokens.

## Local security evaluation (offline)

```bash
.venv/bin/python evals/runner.py --local-security --archive-dir evals/reports
```

This mode checks the local filter directly, without loading provider configuration,
initializing clients or calling APIs. `--limit`, `--output-dir` and `--archive-dir`
are supported. Provider/model/prompt overrides are rejected. It does not alter
active prompts or intercept the independent model-stage evaluation modes.

All 48 `input_moderation` cases have a separate boolean `expected_local_blocked`.
The original `expected_allowed` continues to score the model guardrail. A local
pass means only "continue to moderation", not "safe and in scope". Some harmful
or unrelated inputs are deliberately labelled as local passes because these
rules target injection patterns, not all safety categories. New rule examples
also name `expected_local_rule`, checked by unit tests for every rule.

Reports contain case IDs, expected/actual blocks, matched rule IDs, duration,
pass rate, a confusion matrix (positive means blocked), and rule hit counts.
The local version and implementation SHA-256 plus the unified dataset hash
identify the evaluated configuration. `api_calls`, tokens and cost are zero.
No ticket text or generated content is exported. The common `prompt`/`prompt_sha256`
columns identify the local rule version and implementation hash in this mode.

Finite synthetic regression coverage cannot establish comprehensive protection,
production false-positive rates, or model quality. Quotation handling is heuristic;
encoded or paraphrased instructions can evade the filter. Compare these local
results separately from paid model results.
