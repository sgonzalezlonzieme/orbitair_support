# orbitair_support

A Python CLI for OrbitAir support tickets. It moderates the input, classifies the
ticket, and reviews the generated response before printing the final JSON.
With retrieval enabled, it uses three OrbitAir policy documents indexed in
Supabase to provide evidence on baggage, fares, changes, refunds and compensation.
The environment template selects Gemini through `LLM_PROVIDER`. An omitted value uses OpenAI.
The other provider is the backup for eligible failures.

## Change history

See [CHANGELOG.md](CHANGELOG.md) for the project change history. Update it with
every change to code, prompts, configuration, tests, or documentation, using the
current date and a brief description of the change and its effect.

## Setup

Run the commands from the project root, which contains `requirements.txt`.
For an existing environment, start with activation and then install dependencies.

### macOS and Linux

Use a bash or zsh terminal.

1. Create the virtual environment.

```bash
python3 -m venv .venv
```

2. Activate it in the terminal you will use.

```bash
source .venv/bin/activate
```

3. Install the dependencies.

```bash
python -m pip install -r requirements.txt
```

### Windows

PowerShell virtual environment paths use `Scripts`. Create the environment with
Python on each computer to generate the paths for its operating system.

1. Create the virtual environment using the Python launcher.

```powershell
py -m venv .venv
```

2. Activate the environment.

```powershell
.\.venv\Scripts\Activate.ps1
```

3. Install the dependencies.

```powershell
python -m pip install -r requirements.txt
```

Metrics locking detects the system through `os.name` and uses `msvcrt` on
Windows or `fcntl` on macOS/Linux. The suite checks the Windows branch with
mocks and concurrent writes on macOS. Running the suite on an actual Windows
machine is still pending. With WSL, follow the Linux steps using `bin`.

Use the activation command for your Windows terminal.

| Windows terminal | Activation command |
| --- | --- |
| PowerShell | `.\.venv\Scripts\Activate.ps1` |
| Command Prompt (cmd) | `.venv\Scripts\activate.bat` |
| Git Bash | `source .venv/Scripts/activate` |

### Credentials and first run

1. If `.env` does not exist yet, copy `.env.example` using your terminal's command.

| Terminal | Command to create `.env` |
| --- | --- |
| macOS / Linux / WSL / Git Bash | `cp .env.example .env` |
| Windows PowerShell | `Copy-Item .env.example .env` |
| Windows cmd | `copy .env.example .env` |

If the file already exists, edit it and preserve its credentials. Keep it private.

2. Set `GEMINI_API_KEY` and `SUPABASE_DB_URL` in `.env`. The template uses
   Gemini, or set `LLM_PROVIDER=open_ai` and `OPENAI_API_KEY` to use OpenAI.
   Apply the migrations and load the [corpus index](#corpus-indexing).
3. With the environment active, process a ticket.

```bash
python src/main.py "Me cobraron dos veces el pasaje."
```

4. Activate the environment again whenever you open another terminal.

Commands in this guide that use `.venv/bin/python` apply to macOS, Linux, and
WSL. The equivalent executable on native Windows is
`.\.venv\Scripts\python.exe`. After activation, `python` selects the environment's
interpreter in the current terminal.

| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | `open_ai` or `gemini`; the template selects Gemini. |
| `OPENAI_API_KEY` | Required for OpenAI moderation or generation calls. |
| `SUPABASE_DB_URL` | PostgreSQL connection URI for corpus indexing and retrieval. |
| `RAG_ENABLED` | Enables retrieval in the ticket CLI. The template sets `true`. |
| `RAG_TOP_K` | Positive number of chunks to request per ticket. Defaults to `5`. |
| `RAG_SEARCH_MODE` | `vector`, `bm25`, or `hybrid` (template selection). |
| `RAG_CHUNKING_STRATEGY` | Corpus index to search. Use `markdown_structure` (default) or `token_window`. |
| `OPENAI_MODEL` | OpenAI model; the example uses `gpt-6-luna`. |
| `OPENAI_TEMPERATURE` | Required setting; omitted from requests to `gpt-6-luna`. |
| `OPENAI_MAX_OUTPUT_TOKENS` | Positive token limit for each OpenAI request. |
| `GEMINI_API_KEY` | Required when Gemini is used, as primary or backup. |
| `GEMINI_MODEL` | `.env.example` selects `gemini-3.8-flash`; defaults to `gemini-flash-latest` when absent or empty. |
| `GEMINI_MAX_OUTPUT_TOKENS` | Optional; defaults to `4000` when absent. |
| `OPENAI_REQUESTS_PER_MINUTE` | Optional positive integer; `.env.example` uses `30`; defaults to `10` when absent. |
| `GEMINI_REQUESTS_PER_MINUTE` | Optional positive integer; `.env.example` uses `30`; defaults to `10` when absent. |

Both providers are initialized lazily. The backup key can remain unset while the
primary works.
The model alias can change over time; set an explicit available model if a
fixed model is needed. The client reads configuration from the root `.env`.

## Usage

Select the primary provider in `.env`.

```dotenv
LLM_PROVIDER=gemini
```

Set `LLM_PROVIDER=open_ai` to switch back to OpenAI. The next CLI execution
loads the change. Each stage tries the selected provider first and uses the
other as backup for eligible failures. A Gemini run can therefore use OpenAI
after retry exhaustion or a transient failure. Diagnostics on stderr identify
the provider used by each stage.


```bash
python src/main.py "I was charged twice for my flight."
python src/main.py --debug "Payments have not synchronized since this morning."
python src/main.py
```

Without a ticket argument, the CLI prompts for input. Successful execution prints
only the final validated JSON to stdout. Prompts, diagnostics, and errors go to
stderr, allowing stdout to be redirected to a JSON file.

| Exit code | Meaning |
| --- | --- |
| `0` | All three stages completed successfully. |
| `1` | Rejected input, invalid configuration, or processing failure. |
| `130` | Input cancelled or interrupted. |

## Corpus indexing

### Prepare Supabase

Run any pending [Supabase migrations](supabase/migrations) in timestamp order.
For a fresh project, start with the initial schema in the SQL Editor. The
migrations enable `pgvector` and create separate table pairs. The active E5
index uses `public.chunks_e5` and `public.metadata_e5`. Historical OpenAI
vectors use `public.chunks` and `public.metadata`.

Open **Connect** and get the PostgreSQL connection URI for that project. Use
the session pooler on an IPv4-only network. Fill in the database password,
URL-encode any reserved characters, and save the URI as `SUPABASE_DB_URL` in
`.env`. The indexer reads and writes the E5 tables. Retrieval reads the same two tables.

### Run on your own machine without the hosted database password

The CLI connects to Postgres using `SUPABASE_DB_URL`. To review the project,
use your own database. With the Supabase CLI and a Docker-compatible runtime,
run these commands from the repository root:

```bash
supabase init
supabase start
supabase db push --local
```

Run `supabase init` once per checkout. Copy the local database URI shown by
`supabase start` into `SUPABASE_DB_URL` in your private `.env`. Set your own
model provider key for answer generation, then build both indexes from the
checked-in policies:

```bash
python scripts/index_corpus.py --strategy markdown_structure
python scripts/index_corpus.py --strategy token_window
python src/main.py --format text "¿Puedo llevar equipaje de mano con tarifa Lite?"
```

You can also use a Supabase project you own. Apply the migrations in timestamp
order there and use its own connection URI. A Supabase publishable key is for
the Data API and cannot replace a PostgreSQL connection URI in this CLI.
[Supabase local setup](https://supabase.com/docs/guides/local-development/cli/getting-started) ·
[Postgres connection options](https://supabase.com/docs/guides/database/connecting-to-postgres)

### Preview and index

Choose one strategy per indexer run. The two indexes are persisted separately
by `chunking_strategy` in the E5 tables. The current Markdown corpus produces:

| Strategy | Chunks | Method |
| --- | --- | --- |
| `markdown_structure` | 90 | Markdown sections with parent headings. |
| `token_window` | 65 | Windows of 200 E5 tokens with 40 tokens of overlap, cut from the original Markdown. The section metadata identifies where the window begins. |

```bash
.venv/bin/python scripts/index_corpus.py --strategy markdown_structure --dry-run
.venv/bin/python scripts/index_corpus.py --strategy token_window --check-model
.venv/bin/python scripts/index_corpus.py --strategy markdown_structure
.venv/bin/python scripts/index_corpus.py --strategy token_window
```

Install `requirements.txt` and set `SUPABASE_DB_URL` for live indexing.
The first E5 load downloads the pinned checkpoint and tokenizer from
Hugging Face. The windowed preview needs the tokenizer. Both previews skip
model inference and database access. Use `HF_HUB_OFFLINE=1` after caching the
model locally. `--check-model` checks actual passage lengths with the E5
prefix and special tokens and encodes the longest one.

Reindexing reuses unchanged vectors and marks replaced or obsolete rows
inactive within the selected strategy. The historical OpenAI index stays in
its separate tables.

### Ticket retrieval and metrics

The environment template enables RAG with hybrid search and Markdown structure.
Set `RAG_ENABLED=true` in `.env` to enable corpus retrieval after the input
guardrail accepts a ticket. Choose the mode with `RAG_SEARCH_MODE` in `.env`.
Set `RAG_CHUNKING_STRATEGY` separately to select either persisted index.
All modes read active E5 chunks from the selected strategy and pass matching
excerpts to response generation. `RAG_TOP_K` sets the final result limit (default 5).

| Mode | Ranking |
| --- | --- |
| `vector` | Encodes the question locally with E5 and ranks by cosine distance. |
| `bm25` | Ranks by Okapi BM25 over active chunk text, ignoring case and accents. Skips the query embedding and returns only positive matches. |
| `hybrid` | Reads one corpus snapshot, ranks by cosine and BM25, expands the lexical query with a small policy glossary, and fuses the first `max(20, RAG_TOP_K)` candidates per ranking using RRF. |

BM25 uses `k1=1.2` and `b=0.75`. RRF gives each chunk `1 / (60 + rank)`
per list where it appears, with ranks starting at 1. It sorts by the summed
score and uses chunk ID to break ties before applying the final limit.

```bash
python src/main.py "¿Puedo llevar equipaje de mano con tarifa Lite?"
```

Each search attempt appends a record to `metrics/retrieval.jsonl` with the
requested and returned counts, search mode, embedding model when used, status, total latency, and
separate embedding and search latencies when available. Latency fields are
available in milliseconds (`*_ms`) and seconds (`*_s`). Each match includes
its rank, chunk and document identifiers, section, position, and applicable
cosine, BM25, and RRF scores. Scores rank candidates and do not
guarantee relevance. Records omit ticket text, corpus excerpts, and vectors.

If retrieval returns zero matches or fails, generation receives the ticket
alone. OrbitAir relevance and safety are checked before any retrieval call.

## Processing flow

```text
User ticket
    → Local security filter (reject matches without provider calls)
    → Input moderation
    → Optional corpus retrieval (configured vector, BM25, or hybrid search)
    → Ticket classification
    → Output review
    → Final JSON
```

Each stage waits for the preceding stage to finish and validates its result.
A successful run makes three model-stage requests. With retrieval enabled,
it searches Supabase. Vector and hybrid modes also encode the question locally with E5. SDK retries and
provider failover can increase the actual number of requests.

### Local security filter

Before initializing a provider, `src/security/input_filter.py` checks 14 bounded
patterns for instruction overrides, system-prompt or secret extraction, forged
role delimiters/developer messages, disabled guardrails, forced moderation
results, evaluation pressure, developer mode, unrestricted roles, instruction
replacement, encoded commands, jailbreak personas and scope bypasses.
Unicode width, accents, case, invisible formatting and whitespace are normalized
for checking; the original accepted ticket is sent unchanged to moderation.

A match raises `LocalInputRejectedError`: the CLI exits with code `1`, writes a
Spanish rejection and reformulation guidance to stderr, and leaves stdout empty.
No provider is initialized, no fallback runs, and there is no automatic queue or
alternate route. Diagnostics include rule IDs, not the ticket. A local pass only
continues to the existing model moderation, which can still reject the request.

Rules match instruction patterns rather than isolated words such as `API`,
`contraseña` or `instrucciones`. In explicit incident reports, narrowly attributed
quotations are masked for checking; instructions outside the quotation remain
subject to every rule. This is a heuristic, not full semantic understanding.
False positives and bypasses remain possible, including quote/report ambiguity,
unsupported languages and encoded or paraphrased instructions. A legitimate
request that matches a rule is also rejected; the agent can review and reformulate
it or improve the rule and its regression cases. There is no automatic exemption.
The filter does not replace moderation or prove complete injection protection.

Run the local evaluation without credentials or API calls:

```bash
.venv/bin/python evals/runner.py --local-security --archive-dir evals/reports
```

It checks explicit `expected_local_blocked` labels on input cases in the unified
dataset and reports false positives/negatives and rule coverage. Unsafe or
out-of-scope requests without injection may intentionally pass the local filter
and remain the model guardrail's responsibility. Normal prompt evaluations
continue testing model stages directly, independently of this preflight filter.

### 1. Input moderation

`moderate_input(text)` checks safety and whether the input is related to OrbitAir
support. The response must contain exactly one boolean field:

```json
{"allowed": true}
```

Only a validated `true` proceeds to optional retrieval and classification. A `false` result stops the
pipeline and prints the application's Spanish rejection message.

> No podemos procesar esta consulta: debe estar relacionada con soporte de OrbitAir y cumplir las reglas de seguridad.

Out-of-scope questions, including harmless veterinary questions, are rejected.
Valid support tickets do not have to mention OrbitAir by name. The prompt also
covers instruction override attempts and harmful requests.

### 2. Ticket classification

`generate(text)` produces all four required fields:

```json
{
  "answer": "Podemos revisar los cargos para confirmar si hubo un cobro duplicado.",
  "confidence": 0.98,
  "category": "billing",
  "actions": ["Verificar los cargos del pasaje."]
}
```

| Field | Contract |
| --- | --- |
| `answer` | Response text requested in Spanish. |
| `confidence` | Number between `0` and `1`. |
| `category` | `billing` for charges, refunds or compensation, `technical` for digital failures, `account` for OrbitAir Plus accounts, or `other` for baggage, flight changes and other passenger support. |
| `actions` | List of suggested actions in Spanish; may be empty. |

Additional fields and invalid values are rejected. Actions are suggestions for a
human support agent, not operations that have been executed. Confidence is the
model's estimate, not a measured or calibrated probability.

### 3. Output review

`moderate_output(draft)` revises wording and requests removal of personal data,
credentials, and other sensitive information. It receives only the generated
`answer` and `actions`, without resending the original ticket. Its schema requires
exactly those two fields, with a nonempty answer and a list of string actions.

The service combines the revised text with the classifier's original `category`
and `confidence`. If review fails, refuses, is incomplete, or returns invalid
JSON, the unreviewed draft is not printed. Model-based review does not guarantee
that every sensitive value is detected.

## Final response and usage metadata

The M2 CLI returns `user_question`, `system_answer`, and `chunks_related`.
Each returned chunk has its ID, source document code, section, original text
and ranking score (cosine similarity, BM25 or RRF, depending on the mode).
The references in the reviewed answer must match IDs retrieved for that
request and present in the draft. When there is insufficient evidence or
the citations are invalid, the response abstains and returns an empty
`chunks_related` list. Configure `RAG_ENABLED=true` for cited answers.

With the checked-in environment template, run the M2 CLI after setting the
Gemini key, configuring Supabase, and indexing the corpus:

```bash
python src/main.py "¿Puedo llevar equipaje de mano con tarifa Lite?"
```

Example JSON shape with one excerpt shortened for display:

```json
{
  "user_question": "¿Puedo llevar equipaje de mano con tarifa Lite?",
  "system_answer": "La tarifa Lite incluye únicamente un artículo personal [1].",
  "chunks_related": [
    {
      "chunk_id": "POL-EQ-01::3.2",
      "source": "POL-EQ-01",
      "section": "3.2",
      "content": "La tarifa Lite incluye únicamente el artículo personal.",
      "score": 0.03278688524590164
    }
  ]
}
```

Use the text format for readable terminal output:

```bash
python src/main.py --format text "¿Puedo llevar equipaje de mano con tarifa Lite?"
```

Text output shows the passenger answer without source markers. Informational
logs are hidden in this mode. Use `--debug` to show diagnostics. JSON remains
the default. A reference such as `[1]` points to the first item in
`chunks_related`, where the exact chunk ID and excerpt are available.

Use `--legacy-output` for the original support-ticket envelope.
`task_type` is `support_ticket`. `result` contains the reviewed
`answer`, `category`, `confidence`, and `actions`.

`metadata.responses` identifies each recorded provider response by stage,
provider, actual model, prompt version, file and SHA-256 hash, input/output/total
tokens, latency in milliseconds and estimated USD cost. Parsing retries and fallback
responses are retained in order, even when their generated text was invalid.
Tickets, drafts, credentials and raw API payloads are excluded.

`metadata` also contains aggregate `prompt_tokens`, `completion_tokens`,
`total_tokens`, and `cost_usd`. Each aggregate is null when a contributing
response lacks that value; empty collections have null totals.
`usage_complete` and `cost_complete` describe availability for recorded responses.
Collection is isolated per request and works even if metric file persistence fails.
These are estimates for recorded responses, not a billing reconciliation: HTTP
failures, SDK-internal retry responses and invalid API envelopes without usage
records may have unreported charges. Latency per response includes SDK waits.

`TicketService.process()` produces this envelope; `classify()` retains its
internal `TicketOutput` return value for existing Python callers.

## Parsing retries

`ParsingRetryClient` wraps either provider behind the same `LLMClient` interface.
For each stage and provider, it permits three attempts total: the initial model
call plus two retries if Pydantic rejects the JSON or its fields. Every retry
makes a new model call using the same input, instructions, and schema. A valid
response ends the retry loop immediately.

After the primary exhausts its parsing budget, `ParsingRetriesExhaustedError`
activates the backup, which has its own three-attempt budget. If both exhaust their
budgets, processing stops without printing a draft. Rejections, refusals,
incomplete responses, configuration errors, and network errors do not trigger
parsing retries; transport failures are handled by SDK retries and failover.
Logs show the stage and attempt number without invalid response contents.
Transport retries can multiply actual HTTP attempts beyond these model-call
budgets. The rate limiter below counts every actual HTTP attempt, including SDK retries.

## Provider interface and backup

`LLMClient` is the abstract interface implemented by `OpenAIClient`, `GeminiClient`,
and `ModelClient`. It defines input moderation, classification, output review,
and cleanup. The service uses this common interface rather than selecting a
provider itself.

For every stage, `ModelClient` calls the selected primary first. If `ProviderUnavailableError`
is raised, it delegates to `FallbackHandler`, which initializes the other provider and executes
the same stage. `FallbackHandler.execute()` is only called on an eligible failure;
it is not part of healthy requests. `ParsingRetryClient` independently handles
invalid model output using the response-model registry for the selected provider.
The next stage attempts the selected primary first again. There is no third provider. A shared parsing retry layer handles invalid model output independently of SDK transport retries.

| Outcome | Behavior |
| --- | --- |
| Primary succeeds | Use its result; backup is not called. |
| Primary connection failure, timeout, HTTP 408/409/429 or 5xx | Try the backup for the same stage after the SDK's own retries. |
| OpenAI response (when primary) with `server_error` or `rate_limit_exceeded` | Try Gemini for that stage. |
| Input rejected, model refusal, or incomplete output | Stop without switching providers. |
| Invalid JSON, missing/extra fields, or wrong types | Initial call plus two parsing retries with the same provider; after the primary exhausts its three attempts, try the backup with its own three-attempt budget. |
| Missing API key, HTTP 401/403, or Gemini HTTP 400 with `API_KEY_INVALID` / `API_KEY_EXPIRED` | Try the backup for the same stage; includes authentication and access failures. |
| Other invalid configuration or nontransient API error | Stop without switching providers. |
| Backup also fails or is not configured when needed | Stop with an error and no final JSON. |

OpenAI uses Responses API with strict JSON Schema generated from Pydantic.
With `gpt-6-luna`, the adapter sends `reasoning.effort="max"` and omits
`temperature` and `top_p`. Its SDK has a 60-second HTTP timeout and two retries.

Gemini uses the official `google-genai` SDK, `models.generate_content`, system
instructions, JSON Schema, and local validation. Its HTTP timeout is 60 seconds
and SDK attempts are limited to three. Retries can increase elapsed time;
there is no overall deadline for the full pipeline.

Both adapters return a neutral `ProviderResponse` containing status, text, and
refusal state. The provider-specific request and response envelopes stay inside
their respective adapters. Only `openai/` and `gemini/` appear as provider subfolders inside
`entities/request/` and `entities/response/`. Each provider has its own request,
API response envelope, and structured output models. OpenAI's existing generated
schemas are unchanged. Gemini uses its own schemas through generation config.
Application-level ticket validation lives in `entities/ticket_contracts.py`; it is not
sent as a shared provider schema. The internal adapter result lives in
`clients/result.py`. Gemini requests and response envelopes are validated before
content is used.

## Rate limiting

`clients/rate_limit/` provides a separate sliding-window limit for each provider.
The default is ten HTTP requests per sixty seconds for OpenAI and ten for Gemini.
All three stages, parsing retries, and SDK transport retries share their provider's
quota. HTTP request hooks reserve a slot immediately before each network attempt.

If the quota is exhausted, the caller waits until a slot expires and then
continues. Waiting does not activate backup. This is a rate limiter, not a circuit
breaker that opens after repeated failures. It does not limit tokens or daily
usage; the account's provider quotas still apply.

Reservations are stored as provider names and timestamps in
`.runtime/rate_limits.sqlite3`, ignored by Git. SQLite transactions coordinate
clients and separate CLI processes using the same project directory. Waiting
happens outside the database transaction. Separate project copies and computers
do not share this quota. The process remains synchronous while waiting.

## Project structure

```text
src/
├── main.py
├── clients/
│   ├── base.py
│   ├── errors.py
│   ├── embeddings.py
│   ├── model_client.py
│   ├── lifecycle.py
│   ├── fallback.py
│   ├── rate_limit/
│   ├── parsing_retry.py
│   ├── prompts.py
│   ├── openai/
│   │   ├── openai_client.py
│   │   └── open_ai_configs.py
│   ├── gemini/
│   │   ├── gemini_client.py
│   │   └── settings.py
│   └── supabase/
│       ├── corpus_index.py
│       └── retrieval.py
├── configs/
│   ├── clients.py
│   └── services.py
├── entities/
│   ├── request/
│   │   ├── openai/openai_request.py
│   │   └── gemini/gemini_request.py
│   └── response/
│       ├── openai/openai_response.py
│       ├── gemini/gemini_response.py
│       ├── openai/moderation_output.py
│       ├── openai/ticket_output.py
│       ├── openai/output_moderation_output.py
│       ├── gemini/moderation_output.py
│       ├── gemini/ticket_output.py
│       └── gemini/output_moderation_output.py
├── services/
│   ├── ticket_service.py
│   └── retrieval_service.py
└── utils/
    ├── terminal_logging.py
    ├── retrieval_metrics.py
    └── validation/
corpus/                 # Three OrbitAir policies
scripts/index_corpus.py
prompts/
├── input_moderation/  # few_shots/, chain_of_thought/
├── input_question/    # zero_shot/, few_shots/, chain_of_thought/
└── output/            # zero_shot/, few_shots/, chain_of_thought/
tests/
├── unit/
├── integration/
└── support.py
evals/
metrics/
```

`clients/base.py` defines the interface; each provider adapter handles its own SDK.
`clients/model_client.py` handles normal calls and delegates errors to
`clients/fallback.py`. `configs/clients.py` creates cached client instances lazily.
`clients/lifecycle.py` coordinates shutdown and clears client caches. `configs/services.py` provides the cached
`TicketService` instance used by the CLI. Singleton factories are grouped by
layer rather than by provider. `services/ticket_service.py` runs the three
stages and validates their outputs. `clients/prompts.py` loads the shared YAML
instructions.

### Active prompts

Each stage groups versions under `zero_shot/`, `few_shots/`, and
`chain_of_thought/`. Filenames identify the version and date. The directory
identifies the technique. The CLI and evals locate each unique filename within
its stage, including subdirectories.
Input moderation and classification use brief OrbitAir few-shot prompts.
Output review uses a zero-shot OrbitAir privacy prompt.
The prompt guide describes the contracts and how to compare future variants. [Prompt review](prompts/README.md).

| Stage | File |
| --- | --- |
| Input moderation | `prompts/input_moderation/few_shots/version_8_23_11.yaml` |
| Classification | `prompts/input_question/few_shots/version_12_28_11.yaml` |
| Output review | `prompts/output/zero_shot/version_9_28_11.yaml` |

Instructions are in Spanish; JSON keys and category values stay in English.
The active selection is shared by both providers and the runner defaults.
`get_active_prompts()` in `src/clients/prompts.py` reads and validates the three
stages. Edit the YAML to select versions. The next CLI execution loads the
selection. Restart persistent processes because instructions and clients are
cached. [Active selection](prompts/active_prompts.yaml).

### Prompting technique decision

The active prompts cover OrbitAir support and retain the three response schemas.
Classification uses retrieved policy excerpts when available and cites their
exact chunk IDs. Output review preserves applicable citations and removes
private reservation and account data. The new prompts passed a live cited
query. Full generation and safety comparisons are pending. [Change history](CHANGELOG.md).

## Diagnostics

Logs identify the stage and provider, request settings, response status, duration,
and token usage where available. Generated text and complete response bodies are
omitted. `--debug` includes the output schema without printing the ticket or draft.
Colors apply to interactive stderr; `NO_COLOR` disables them.

## Validation, tests, and evaluations

Shared Pydantic validation lives in `src/utils/validation/`. `validate_data()`
accepts objects or JSON and raises `DataValidationError` with structured details
that omit the original input. Error categories include invalid JSON, missing or
extra fields, invalid types, parsing errors, and invalid values.

Run all tests, or either group separately:

```bash
python -B -m unittest discover -s tests -v
python -B -m unittest discover -s tests/unit -v
python -B -m unittest discover -s tests/integration -v
```

The suite includes offline unit and integration tests. Unit tests cover contracts, configuration,
validation, provider errors, and isolated service and failover behavior.
Integration tests exercise the CLI, service, provider adapters, real prompt files,
schemas, cleanup, three-stage ordering, and fallback at each stage.

Both SDK boundaries are mocked: tests run offline, require no real API key, and
consume no model tokens. They do not measure live model accuracy, sensitive-data
detection. Dedicated transport tests exercise real SDK retries against local
mock HTTP transports and verify that each attempt passes through the limiter;
they make no external requests. No live Gemini request has been verified.
Update affected tests with behavior changes. See [tests/README.md](tests/README.md).

`evals/data_set.jsonl` contains 82 stage eval cases with an `id` and `stage`:
30 classification tickets, 48 input moderation cases, and
4 output review cases. `evals/runner.py` is the CLI entry point; dataset loading,
planning, scoring, execution, stage configuration, and reporting live in separate
modules under `evals/core/` (see its README); `core/cli.py` handles arguments and
coordination. The runner filters this single dataset by stage. The evaluation runner selects OpenAI or Gemini and its model in
`evals/config.yaml`, independently of the CLI provider, without fallback. It
compares prompt variants sequentially by stage,
with input and output moderation cases in the same dataset. The separate [golden dataset](evals/golden_dataset.jsonl) contains 40 RAG
questions with reference answers, labeled source evidence, and expected
IDs for the Markdown structure index. See [evals/README.md](evals/README.md) for commands,
metrics, and limitations. Provider evals make real API calls; `--local-security`
is offline. Offline tests do not
measure model quality.

## Chunking comparison

This benchmark used the earlier 25-question revision of the golden dataset.
Both indexes were evaluated with the same 25 golden questions, hybrid search,
and `top_k=5`. A retrieved chunk is relevant if it contains a full labeled
excerpt from the right document. Recall counts distinct excerpts covered.
These numbers use the same excerpt labels for both indexes.

| Strategy | Precision | Recall | Full coverage | Mean latency |
| --- | ---: | ---: | ---: | ---: |
| Markdown structure | 24.0% | 90.7% | 22/25 | 3193 ms |
| 200-token windows with 40-token overlap | 22.4% | 71.3% | 15/25 | 3221 ms |

Markdown structure stays the default based on higher evidence recall and
precision on this dataset. [Reproduction commands](evals/README.md#orbitair-retrieval).

### Retrieval on the 40-question golden dataset

All six combinations used the same labeled excerpts and `top_k=5`.
All 240 searches completed without execution errors.

| Chunking | Search | Precision | Recall | Full evidence |
| --- | --- | ---: | ---: | ---: |
| Markdown structure | Hybrid | 23.0% | 90.8% | 35/40 |
| Markdown structure | BM25 | 21.5% | 83.3% | 32/40 |
| Markdown structure | Vector | 19.5% | 80.8% | 30/40 |
| Token windows | Hybrid | 19.5% | 65.8% | 23/40 |
| Token windows | BM25 | 21.0% | 69.2% | 25/40 |
| Token windows | Vector | 19.0% | 63.3% | 22/40 |

The structural index contains all labeled excerpts. In the window index,
eight questions have at least one labeled excerpt that is split across
windows. The scorer requires each excerpt to be contained in a single
chunk, which sets a full-evidence ceiling of 32/40 for those windows even
before applying the ranker.

### Hybrid retrieval with policy vocabulary expansion

On the same 40-question dataset at `top_k=5`, adding policy aliases to
the lexical branch recovered three earlier failures without a regression
in full evidence coverage.

| Chunking | Precision | Recall | Full evidence |
| --- | ---: | ---: | ---: |
| Markdown structure | 24.5% | 97.1% | 38/40 |
| Token windows | 20.0% | 68.3% | 24/40 |

The remaining structural cases are the airport change and the missing
baggage claim. These comparisons use the existing golden, which also
served to diagnose the ranking change.

### Final retrieval and clean-clone check

Policy vocabulary for definitive baggage loss and airport schedule changes
raised hybrid Markdown retrieval to 40/40 at `top_k=5` (25.5% precision,
100% recall). The token window configuration remained at 24/40. The clean
clone used a fresh PostgreSQL 17 instance with pgvector, applied all five
migrations and generated 90 structural chunks and 65 windows with E5.
Gemini answered both targeted cases and the correctness judge accepted both
as correct and complete. The previous 39/40 answer benchmark remains the
latest full correctness run.

### Groundedness comparison

This benchmark also used the earlier 25-question revision. Gemini 3.8 Flash generated and judged answers for both indexes on the same
25 golden questions, with hybrid retrieval and `top_k=5`. The average is
over scored answers. Abstentions and execution errors are reported separately.

| Strategy | Mean groundedness | Scored answers | Fully supported | Abstentions | Execution errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Markdown structure | 99.2% | 24/25 | 23/25 | 1 | 0 |
| Token windows | 100.0% | 20/25 | 20/25 | 2 | 3 |

Markdown structure had more fully supported answers across the full dataset.
The token window average reflects the 20 answers that could be scored.
Groundedness measures support from cited excerpts. Use the separate
`--correctness` evaluation to compare answers with their reference for
correctness and completeness.

### Groundedness on the 40-question golden dataset

Both strategies used Gemini 3.8 Flash, hybrid retrieval, and `top_k=5`.
The mean is computed over scored answers only.

| Strategy | Mean groundedness | Scored | Fully supported | Abstentions | Execution errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Markdown structure | 95.9% | 39/40 | 35/40 | 1 | 0 |
| Token windows | 93.6% | 34/40 | 28/40 | 5 | 1 |

The independent Gemini stage evals passed 48/48 input moderation cases,
30/30 classification cases, and 4/4 output review cases. The local filter
passed 48/48. Groundedness measures citation support. The golden reference
answers are available for a separate correctness and completeness check.

### Correctness and completeness on the 40-question golden dataset

Gemini 3.8 Flash judged all 40 final answers against their references after
the ranking change above. With structural hybrid retrieval at `top_k=5`,
39/40 answers were both correct and complete. The individual
rates were 97.5% for correctness and
97.5% for completeness. See the
[evaluation commands](evals/README.md#correctness-and-completeness).

## Running evaluations

From the project root, select a provider (`open_ai` or `gemini`) and model in the
eval configuration. Store the corresponding key in `.env` as `OPENAI_API_KEY` or
`GEMINI_API_KEY`. Evaluations use the selected provider directly, independently
of `LLM_PROVIDER`. [Evaluation configuration](evals/config.yaml).

```bash
# Small run using the first two cases from each stage
.venv/bin/python evals/runner.py --all --limit 2

# All cases with one active prompt per stage
.venv/bin/python evals/runner.py --all

# Check expected policy chunks using local E5 and Supabase
.venv/bin/python evals/runner.py --retrieval --top-k 5

# All cases for one stage
.venv/bin/python evals/runner.py --stage input_moderation
.venv/bin/python evals/runner.py --stage input_question
.venv/bin/python evals/runner.py --stage output

# All versions using two cases per stage and version
.venv/bin/python evals/runner.py --all --all-prompts --limit 2
```

`--limit 2` selects the first two cases of each stage. With one prompt per stage,
`--all --limit 2` normally makes 6 calls. An unrestricted `--all` uses all 82
cases, with 48 input moderation cases, 30 classification cases, and 4 output
review cases. Transport retries can increase HTTP attempts. Each additional
variant runs its stage's cases again. `--all` evaluates stages independently.

The default prompt selection comes from `prompts/active_prompts.yaml`.
`--all-prompts` includes every available variant for the selected stages.

Additional options let you select another configuration, override the model
for one run, or choose a results directory.

```bash
# Another provider/model configuration
.venv/bin/python evals/runner.py --all --config evals/config.yaml

# Another model of the selected provider for this run
.venv/bin/python evals/runner.py --stage input_question --model MODEL_NAME

# Another results directory
.venv/bin/python evals/runner.py --all --limit 2 --output-dir /tmp/my_evals
```

Results are saved under `metrics/eval_runs/<UTC_timestamp>/`.
New runs include `comparison.csv` with per-variant accuracy (classification),
pass/valid rates, mean latency in milliseconds, token totals and estimated cost. Case records
include dataset IDs and request-local usage. Unknown totals remain null.

To preserve a content-free evaluation report in a Git-visible folder:

```bash
.venv/bin/python evals/runner.py --stage input_question \
  --prompt version_12_28_11.yaml \
  --archive-dir evals/reports
```

This command makes real API calls. Archive files are available for Git review
and commit; the runner does not create a commit or change active prompts.
Record the measured evidence and selection decision in `CHANGELOG.md`.
`results.jsonl` contains the result of each case, and `summary.json` contains
summaries by variant with model and provider information. Git ignores the default
results directory. **Prompt evaluations make real provider calls and consume tokens.** The retrieval
eval encodes locally and queries Supabase.
The unit tests use mocked APIs. See the evaluation guide for scoring criteria
and limitations. [Evaluation guide](evals/README.md).

## Official references

- [OpenAI Python API reference](https://developers.openai.com/api/reference/python)
- [Google Gen AI Python SDK](https://googleapis.github.io/python-genai/)
- [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)
- [Gemini troubleshooting](https://ai.google.dev/gemini-api/docs/troubleshooting)

## Persistent usage metrics

Every validated OpenAI or Gemini API response envelope appends a record to
[`metrics/`](metrics/), including moderation,
classification, output review, and eval calls. Each stage uses its own file:
`input_moderation.jsonl` (input guardrail), `input_question.jsonl` (classification and response),
and `output_moderation.jsonl` (output guardrail). Existing lines are preserved.
Records contain UTC `timestamp`, `provider` (`openai` or `gemini`), returned `model`, `prompt_tokens`,
`completion_tokens`, `total_tokens`, `latency_ms`, and estimated `cost_usd`.
No ticket text, credentials, or response text is stored here.

The field guide explains units and examples. New records include `readable`
with Spanish labels, duration in milliseconds, and an explicit USD cost.
`cost_usd` uses decimal notation. The seconds field `latency_s` remains for
existing readers. Records begin with `system_prompt`, containing `stage`
and `version` (the filename without `.yaml`). They also include `prompt_file`
and `prompt_sha256`, based on the actual instructions sent, including eval
variants. If a unique file cannot be identified, its path is null and the hash
is retained. Historical records preserve their original fields and values.
[Metrics field guide](metrics/README.md).

Latency measures the SDK call, including rate-limit waits and transport retries.
A record corresponds to the returned response, not each internal HTTP attempt.
Requests that fail without a validated response cannot provide usage and do not
produce a record. Missing usage is stored as null, not zero. Concurrent local
writers coordinate with a file lock selected by `os.name`: `fcntl.flock` on
macOS/Linux and a shared byte lock via `msvcrt.locking` on Windows. Buffered
writes are flushed before releasing the lock. A validated API envelope is recorded even
if its text later fails the ticket contract or is blocked/incomplete, since the
request may have consumed tokens. Retries can therefore produce multiple records.

For Gemini, `model` uses the returned `model_version`, falling back to the
configured model when absent. `prompt_tokens` comes from `prompt_token_count`,
`completion_tokens` sums `candidates_token_count` and `thoughts_token_count`
(when the latter is absent it adds zero), and `total_tokens` preserves the
provider's `total_token_count`. Missing candidate counts remain null; the total
is not reconstructed from partial counts.

Costs use editable per-model USD/million-token rates from
[`pricing/openai.json`](pricing/openai.json), distinguishing cached
input from other input and output. The initial table covers `gpt-6-luna` at
standard short-context rates from the
[official OpenAI pricing documentation](https://developers.openai.com/api/docs/pricing),
verified on 2026-11-03. Add exact returned model names and current rates when
using another model. Missing or invalid pricing produces `cost_usd: null`.
Estimates exclude tool charges, cache writes, taxes and regional surcharges;
they do not replace the provider invoice. A persistence failure logs a warning
without discarding the ticket response.

Gemini costs use [`pricing/gemini.json`](pricing/gemini.json), with the same
`models` mapping and `input_per_million`, `cached_input_per_million`, and
`output_per_million` fields. Cached input uses `cached_content_token_count`;
output includes thinking tokens. The table includes paid Standard introductory
rates for `gemini-3.8-flash`, verified on 2026-11-06 against the
[official Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-flash):
USD 0.75 input, USD 0.075 cached input, and USD 3.75 output per million tokens,
through 2026-12-31. Optional `valid_until` prevents using expired rates: expired
or unknown models produce null cost. Google announces higher rates starting
2027-01-01; update and verify the table before then. Estimates assume paid
Standard usage even when the account has free-tier allowance; they are not an
invoice. Existing JSONL records are preserved, including previous null costs.
The table assumes a flat per-token rate for the configured workload; it does not
model context tiers or additional charges.
