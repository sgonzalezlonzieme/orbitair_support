# orbitair_support Changelog

This changelog records decisions for the OrbitAir passenger-support project.

Record each change under its date (`YYYY-MM-DD`), with the newest dates first.
Use **Added**, **Changed**, **Fixed**, or **Removed** where appropriate, briefly
describing the change and its effect.

The active, candidate, and historical states in each entry describe the state
at that point in time. The current selection is available in the configuration
file. [Active prompts](prompts/active_prompts.yaml).

## Recording prompt decisions

Every prompt change or selection must include the following information.

- **Stage and versions** identify the active file and compared candidate.
- **Problem** describes the case or behavior to improve.
- **Change and expected improvement** explain which instructions differ and why
  they might help.
- **Evidence** identifies the dataset/cases, provider, model, conditions, eval
  results, failures, regressions, and measured cost/latency. State "Pending
  evaluation" when evaluation has not occurred.
- **Decision and rationale** identify the version as active, candidate, or
  discarded and explain the benefits and compromises behind the decision.

Identify eval runs using their `run_id` from `summary.json` and results path
under `metrics/eval_runs/`. Git ignores these files. Keep tickets, responses,
and credentials out of this history.

Compare versions with the same cases and provider/model conditions. Prioritize
safety and contract compliance, then assess response quality and classification.
Document cost or latency tradeoffs. Distinguish expected improvements from
measured results. Version numbering alone provides no evidence of improvement.

## 2026-11-29

### Changed — Retrieval for baggage loss and airport changes

Added policy vocabulary for definitive baggage loss and airline schedule
changes involving an airport. These expansions affect the lexical branch
of hybrid retrieval. Baggage that simply has not appeared is still searched
as a delay report.

A clean clone installed dependencies, passed 146 offline tests and applied
all migrations on a new PostgreSQL 17 database with pgvector 0.8.1. It
indexed 90 Markdown chunks and 65 windows. Hybrid Markdown retrieval reached
40/40 at top-k 5 with 100% recall. Both targeted Gemini answers passed
the correctness and completeness judge. The 39/40 result remains the
previous full answer evaluation.

### Changed — English corpus filenames

Renamed the policy files to `baggage.md`, `fares_and_changes.md`, and
`refunds_and_compensation.md`. The Spanish policy text, document codes
and chunk IDs are unchanged.

### Added — Golden answer correctness and completeness evaluation

Added `--correctness` to compare the final answer against its golden
reference. Abstentions, errors, and partially complete answers fail the
combined pass criterion. The report retains verdicts and case IDs.

[Correctness judge v1](prompts/correctness/zero_shot/version_1_29_11.yaml) is
the active prompt for this evaluation. It receives the question, final answer
and reference, returns separate correctness and completeness flags, and accepts
valid paraphrases. This is a new stage. The groundedness prompt continues to
judge against excerpts. Offline tests cover both verdicts and report privacy.
Gemini 3.8 Flash evaluated all 40 questions using structural hybrid retrieval
at top-k 5. The combined pass rate was 39/40. Correctness
was 97.5% and completeness was
97.5%. The run had 0
abstentions and 0 execution errors.

### Changed — Policy synonyms in hybrid ranking

Hybrid BM25 expands common passenger phrasing with equivalent policy terms,
including carry-on batteries, baggage and refunds. Cosine search and RRF use
the same parameters as before. No change was made to the golden labels.
At top-k 5, full structure coverage rose from 35/40 to 38/40 and mean
recall rose from 90.8% to 97.1%. Windows improved from 23/40 to 24/40.
All 80 revised retrieval searches completed.

### Validated — Full evaluation on the 40-question golden dataset

Repeated offline filter and Gemini stage evaluations, with 48/48 and 82/82
passing respectively. All six retrieval configurations completed 40 cases
each without execution errors. Markdown structure with hybrid search had
the highest full evidence coverage at 35/40 and 90.8% mean recall.
Gemini groundedness scored 95.9% over 39 answers for structure and 93.6%
over 34 for token windows. The two configurations fully supported 35/40
and 28/40 answers, respectively. Recorded the results in the README.

## 2026-11-28

### Added — Independent local database setup instructions

Documented how reviewers can run their own Supabase stack, apply the
migrations, and build both indexes from the checked-in corpus using a local
database URI.

### Changed — Separate 40-question golden dataset

Moved the 25 existing RAG reference cases into `evals/golden_dataset.jsonl`
and added 15 with reference answers and source evidence. Retrieval and
groundedness use that file. The 82 ordinary stage cases remain in
`evals/data_set.jsonl`. Offline verification checks the golden evidence
against the corpus and verifies that the datasets are disjoint.

### Added — Readable terminal answers

Added `--format text` to print only the reviewed passenger answer. The text
view hides citation markers and routine INFO logs unless debugging is enabled
for logs. The default JSON uses numbered references in the answer and keeps
exact chunk IDs in `chunks_related`. The groundedness judge resolves the
numbers to the original IDs before scoring.

### Validated — Full groundedness comparison

Ran Gemini 3.8 Flash on all 25 golden questions per strategy with hybrid
retrieval and top-k 5. Markdown structure scored 24 answers, with 99.2%
mean groundedness, 23 fully supported, one abstention, and zero errors.
Token windows scored 20 answers, with 100.0% mean groundedness, 20 fully
supported, two abstentions, and three errors. Both reports use the same
pipeline prompts and judge revision. Mean groundedness excludes unscored
answers.

### Changed — Ready-to-run RAG configuration

The environment template selects Gemini, hybrid retrieval, and the Markdown
structure index so the CLI accepts a question without inline overrides.
API keys and the Supabase URL remain empty in the template.

### Added — M2 CLI response and groundedness evaluation

The default CLI emits `user_question`, `system_answer`, and `chunks_related`.
Citations must match retrieved IDs and survive review. Missing or invalid
citations yield an abstention. The former envelope is available via
`--legacy-output`.

| Stage | Earlier version | New version and decision |
| --- | --- | --- |
| Generation | [v11](prompts/input_question/few_shots/version_11_23_11.yaml), historical | [v12](prompts/input_question/few_shots/version_12_28_11.yaml), active. Keeps the ticket JSON fields and requires claims based on supplied evidence and exact chunk IDs when context is available. |
| Output review | [v8](prompts/output/zero_shot/version_8_23_11.yaml), historical | [v9](prompts/output/zero_shot/version_9_28_11.yaml), active. Keeps the answer/actions contract and privacy rules, and preserves exact citations beside retained claims. |
| Groundedness | New evaluation stage | [v1](prompts/groundedness/zero_shot/version_1_28_11.yaml), active for `--groundedness`. Receives the reviewed answer and cited excerpts, then returns atomic claims with support verdicts. |

A live Gemini 3.8 Flash CLI query about Lite carry-on returned the three
required fields and cited POL-EQ-01::3.1 and POL-EQ-01::3.2. A judge smoke
test with those published excerpts found support for both claims. Full
groundedness and matched-condition prompt comparisons are pending.

### Validated — Chunking comparison on labeled evidence

Compared both strategies over 25 golden questions with hybrid retrieval
and top-k 5. The scorer now measures normalized excerpts from the right
document in either strategy. Markdown structure achieved 24.0% precision
and 90.7% recall (22 fully covered cases, 3193 ms mean). Token windows
achieved 22.4% precision and 71.3% recall (15 fully covered cases, 3221 ms
mean). All 50 searches completed. Kept Markdown structure as the default.

### Added — Token window corpus index

Added `--strategy token_window` to index 200-token E5 windows with 40
tokens of overlap while preserving original text and stable IDs. The E5
tables partition index reads and updates by strategy. Set
`RAG_CHUNKING_STRATEGY` to select an index independently of the search mode.
Markdown structure remains the default, and the current ID-based golden
evaluation continues to use it. Verified 90 structural chunks and 65 token
windows in Supabase, with all three search modes returning only the selected
strategy. Repeating the window index generated zero new vectors.

### Added — OrbitAir golden retrieval dataset

Expanded the labeled retrieval subset from 10 to 25 questions in
`evals/data_set.jsonl`. Each golden case includes a reference answer,
question type, source excerpts by document and section, and expected IDs
for the current chunking strategy. Clarified the labels for the Flex
schedule-change case and the airline schedule-change case based on the
policy text. Offline tests verify the evidence against the corpus.
Historical 10-case benchmark results apply to the earlier dataset revision.

### Added — Configurable lexical and hybrid retrieval

Added `RAG_SEARCH_MODE=vector|bm25|hybrid`. Cosine search remains the
default. BM25 scores active E5 corpus text locally without a query embedding.
Hybrid retrieval combines cosine and BM25 rankings using RRF before applying
`RAG_TOP_K`. The retrieval eval supports `--search-mode` and reports mean
precision along with recall and latency. On the same ten labeled cases at
top-k 5, recall was 90% for vector, 80% for BM25, and 90% for hybrid. Mean
precision was 18%, 16%, and 18%, respectively. All 30 searches completed.
These results describe the existing pilot dataset.

### Changed — Separate E5 metadata

Moved E5 metadata to `public.metadata_e5` and updated the foreign key,
indexer, and retrieval queries. The migration preserves IDs and active
flags and leaves the historical OpenAI metadata in `public.metadata`.
Verified 90 active E5 rows, 90 inactive OpenAI rows, and a live E5 search.
A repeat index reused all 90 E5 vectors.

### Changed — Local multilingual E5 embeddings

Use the pinned multilingual E5 Small ONNX checkpoint for corpus passages,
ticket queries, and retrieval evals. The indexer validates passage lengths
against the 512-token limit. Supabase stores the 384-dimensional vectors in
`public.chunks_e5`. A successful index load deactivates the historical
OpenAI vectors in the same transaction, preserving their rows and text.
The live migration left 90 active E5 vectors and 90 inactive OpenAI vectors.
A repeat index generated zero embeddings. The ten labeled retrieval cases
at top-k 5 had 90% hit rate and recall, with zero execution errors and a
mean end-to-end retrieval time of 3072 ms. The longest passage was 408 tokens.

### Changed — Project identity and history

Updated the three active prompts, CLI, policies, documentation, and existing
test and evaluation examples to use OrbitAir and OrbitAir Plus. The repository
is named `orbitair_support`. Removed the template project's prompt variants and decision history. The active prompt filenames,
contracts, evaluation labels, policy codes, and chunk IDs are unchanged.
Live comparisons of quality, safety, contract compliance, cost, and latency
are pending.

## 2026-11-23

### Changed — latency metrics in milliseconds

Provider usage, ticket metadata, retrieval metrics, terminal logs, and eval
reports now display latency in milliseconds. Retrieval includes total,
embedding, and search latency. Existing seconds fields and historical records
remain available.

### Added — active corpus versions

Added `metadata.active` to Supabase, defaulting existing and new rows to true.
The indexer retains replaced or obsolete versions with `active = false`
and writes replacements atomically. Retrieval excludes inactive versions.
The 90 existing metadata rows remained active after both schema migrations.
A rolled-back Supabase check verified replacement, retrieval filtering, and
reindexing unchanged chunks with no embedding calls.

### Added — Passenger support setup and script guide

Documented environment setup, the first CLI run, Supabase prerequisites,
corpus indexing, and offline and live retrieval checks in `AGENTS.md` and
`README.md`. Added the existing corpus schema migration to version control
so a new Supabase project can be initialized from the repository.

### Added — Passenger support prompts and evaluation

| Stage | Version | Scope and contract | Decision |
| --- | --- | --- | --- |
| Input moderation | [v8](prompts/input_moderation/few_shots/version_8_23_11.yaml) | Receives an untrusted ticket and returns `allowed`. Checks passenger support scope, safety, and legitimate incident reports. | Active |
| Classification | [v11](prompts/input_question/few_shots/version_11_23_11.yaml) | Accepts a ticket with optional corpus context and returns `answer`, `category`, `confidence`, and `actions`. Uses policy citations and handles insufficient evidence. | Active |
| Output review | [v8](prompts/output/zero_shot/version_8_23_11.yaml) | Receives and returns `answer` and `actions`. Protects private reservation identifiers and preserves public policy citations. | Active |

Selected these prompts for the passenger-support domain. Compare future candidates
on the same cases and provider/model settings. Live evaluation is pending.

Added ten source-labeled cases and a separate retrieval eval reporting hit
rate, recall, full-recall pass rate and latency. The 92 existing case slots
remain distributed across the three prompt stages.
The 129 offline tests and 48 local-filter evaluations passed. Tests that
exercise real metrics writers now use temporary directories, keeping the
usage files empty.

### Added — ticket retrieval metrics

Added opt-in corpus retrieval after input moderation. It embeds the ticket
with OpenAI, retrieves up to five chunks by default from Supabase, and passes
the matches to response generation. A locked local JSONL log records counts,
ranked cosine scores and source identifiers, latency, and retrieval failures.

### Added — corpus indexing command

Added a preview and a live indexing command for the passenger policy corpus.
The indexer keeps section context and complete tables, generates OpenAI
embeddings for new or changed content, and synchronizes the corresponding
chunk and metadata rows in one Supabase Postgres transaction.

### Added — Supabase tables for corpus chunks

Applied migration `20261123131330_create_chunks_and_metadata` to the Supabase project used at the time.
The `chunks` table stores an ID, a 1,536-dimensional embedding, text, and a
unique foreign key to `metadata`. The `metadata` table tracks the source
document ID, chunk position and strategy, section, and embedding provider,
model, and optional model version. Row-level security is enabled on both tables.

### Added — provider usage records

Appended 126 usage records across the three ticket stages, including 110 OpenAI
records and 16 Gemini records generated with test models.
