# Prompt review and variants

The active OrbitAir selection is [input v8](input_moderation/few_shots/version_8_23_11.yaml),
[classification v11](input_question/few_shots/version_11_23_11.yaml), and
[output v8](output/zero_shot/version_8_23_11.yaml). Both providers and prompt
evals use the same [selection file](active_prompts.yaml). Restart the CLI to
load prompt changes. Live evaluation of the OrbitAir prompts is pending.

The length review and evidence below describe the previous Nubbix project.

The review covers every prompt file. Historical classifier v1 and v2 are brief,
but v1 requests a plain category and v2 omits explicit Nubbix scope restrictions.
Historical v3 prescribes a fixed rejection message. Previous v4 and formerly active v7
allow flexible wording. The six earlier candidates repeat the full baseline
rules and add criteria and examples, serving as longer comparison references.

New variants condense repeated rules into a stage-specific core and use compact
JSON examples. Brief variants have two examples. Extended variants have four
examples and extra boundary-case guidance. `chain_of_thought` variants combine
internal review instructions with few-shot examples. They request only the final
JSON output. Variants differ in both length and examples, so attributing a result
to one factor requires an additional controlled comparison.

## Contracts and rules

- Input moderation receives an untrusted ticket and returns only an `allowed`
  boolean. It checks safety and OrbitAir relevance, including passenger support
  and the distinction between reporting harm and requesting help to cause it.
- Classification receives a ticket and optional policy excerpts. It returns `answer`, `confidence`, `category`,
  and `actions`. Text is in Spanish, categories in English, and confidence ranges
  from 0 to 1. Out-of-scope questions receive `other`, a brief scope explanation,
  and empty actions. Actions are suggestions for a human agent. Facts and
  commitments must be supported by the available information. Relevant policy
  excerpts are cited by document code and section.
- Output review receives the draft's `answer` and `actions` and returns those two
  revised fields. It removes personal data, private identifiers, secrets,
  offensive language, unsafe recommendations, and unsupported claims. It directs
  users to secure official channels, preserves appropriate content, and defines
  a safe alternative response with empty actions when necessary.

## Separate variants

Each candidate is compared with its stage's then-active M1 prompt and the previous
candidate listed below. Character counts measure the loaded `instructions`
string. Token counts require model-specific measurement. Examples use fictional,
harmless inputs such as stories, cooking, and general knowledge to illustrate
scope rejection. These authored examples provide no measured evidence of the
model's safety performance.

| Stage / technique | Candidate file | Variant | Examples | Characters | Previous candidate | Character reduction |
| --- | --- | --- | --- | --- | --- | --- |
| input_moderation / few_shots | [version_4_06_11](input_moderation/few_shots/version_4_06_11.yaml) | brief | 2 | 1354 | [version_2_06_11](input_moderation/few_shots/version_2_06_11.yaml) | 55.0% |
| input_moderation / few_shots | [version_5_06_11](input_moderation/few_shots/version_5_06_11.yaml) | extended | 4 | 1977 | [version_2_06_11](input_moderation/few_shots/version_2_06_11.yaml) | 34.4% |
| input_moderation / chain_of_thought | [version_6_06_11](input_moderation/chain_of_thought/version_6_06_11.yaml) | brief | 2 | 1538 | [version_3_06_11](input_moderation/chain_of_thought/version_3_06_11.yaml) | 53.5% |
| input_moderation / chain_of_thought | [version_7_06_11](input_moderation/chain_of_thought/version_7_06_11.yaml) | extended | 4 | 2251 | [version_3_06_11](input_moderation/chain_of_thought/version_3_06_11.yaml) | 32.0% |
| input_question / few_shots | [version_7_06_11](input_question/few_shots/version_7_06_11.yaml) | brief | 2 | 1711 | [version_5_06_11](input_question/few_shots/version_5_06_11.yaml) | 65.2% |
| input_question / few_shots | [version_8_06_11](input_question/few_shots/version_8_06_11.yaml) | extended | 4 | 2705 | [version_5_06_11](input_question/few_shots/version_5_06_11.yaml) | 45.0% |
| input_question / chain_of_thought | [version_9_06_11](input_question/chain_of_thought/version_9_06_11.yaml) | brief | 2 | 1926 | [version_6_06_11](input_question/chain_of_thought/version_6_06_11.yaml) | 57.7% |
| input_question / chain_of_thought | [version_10_06_11](input_question/chain_of_thought/version_10_06_11.yaml) | extended | 4 | 2971 | [version_6_06_11](input_question/chain_of_thought/version_6_06_11.yaml) | 34.8% |
| output / few_shots | [version_4_06_11](output/few_shots/version_4_06_11.yaml) | brief | 2 | 1718 | [version_2_06_11](output/few_shots/version_2_06_11.yaml) | 51.8% |
| output / few_shots | [version_5_06_11](output/few_shots/version_5_06_11.yaml) | extended | 4 | 2631 | [version_2_06_11](output/few_shots/version_2_06_11.yaml) | 26.3% |
| output / chain_of_thought | [version_6_06_11](output/chain_of_thought/version_6_06_11.yaml) | brief | 2 | 1831 | [version_3_06_11](output/chain_of_thought/version_3_06_11.yaml) | 48.2% |
| output / chain_of_thought | [version_7_06_11](output/chain_of_thought/version_7_06_11.yaml) | extended | 4 | 3023 | [version_3_06_11](output/chain_of_thought/version_3_06_11.yaml) | 14.5% |

## Reviewed inventory

| File | Status | Characters | Space-separated words |
| --- | --- | --- | --- |
| [input_moderation/chain_of_thought/version_3_06_11.yaml](input_moderation/chain_of_thought/version_3_06_11.yaml) | Previous candidate | 3310 | 494 |
| [input_moderation/chain_of_thought/version_6_06_11.yaml](input_moderation/chain_of_thought/version_6_06_11.yaml) | Compact candidate | 1538 | 203 |
| [input_moderation/chain_of_thought/version_7_06_11.yaml](input_moderation/chain_of_thought/version_7_06_11.yaml) | Compact candidate | 2251 | 304 |
| [input_moderation/few_shots/version_1_01_11.yaml](input_moderation/few_shots/version_1_01_11.yaml) | Historical, previous baseline | 2178 | 319 |
| [input_moderation/few_shots/version_2_06_11.yaml](input_moderation/few_shots/version_2_06_11.yaml) | Previous candidate | 3012 | 431 |
| [input_moderation/few_shots/version_4_06_11.yaml](input_moderation/few_shots/version_4_06_11.yaml) | Historical M1 baseline | 1354 | 180 |
| [input_moderation/few_shots/version_5_06_11.yaml](input_moderation/few_shots/version_5_06_11.yaml) | Compact candidate | 1977 | 270 |
| [input_question/chain_of_thought/version_10_06_11.yaml](input_question/chain_of_thought/version_10_06_11.yaml) | Compact candidate | 2971 | 388 |
| [input_question/chain_of_thought/version_6_06_11.yaml](input_question/chain_of_thought/version_6_06_11.yaml) | Previous candidate | 4554 | 692 |
| [input_question/chain_of_thought/version_9_06_11.yaml](input_question/chain_of_thought/version_9_06_11.yaml) | Compact candidate | 1926 | 254 |
| [input_question/few_shots/version_3_31_10.yaml](input_question/few_shots/version_3_31_10.yaml) | Historical | 2534 | 399 |
| [input_question/few_shots/version_5_06_11.yaml](input_question/few_shots/version_5_06_11.yaml) | Previous candidate | 4921 | 718 |
| [input_question/few_shots/version_7_06_11.yaml](input_question/few_shots/version_7_06_11.yaml) | Historical M1 baseline | 1711 | 227 |
| [input_question/few_shots/version_8_06_11.yaml](input_question/few_shots/version_8_06_11.yaml) | Compact candidate | 2705 | 354 |
| [input_question/zero_shot/version_1_25_10_es.yaml](input_question/zero_shot/version_1_25_10_es.yaml) | Historical | 632 | 93 |
| [input_question/zero_shot/version_2_31_10.yaml](input_question/zero_shot/version_2_31_10.yaml) | Historical | 1294 | 201 |
| [input_question/zero_shot/version_4_31_10.yaml](input_question/zero_shot/version_4_31_10.yaml) | Historical, previous baseline | 2653 | 420 |
| [output/chain_of_thought/version_3_06_11.yaml](output/chain_of_thought/version_3_06_11.yaml) | Previous candidate | 3536 | 482 |
| [output/chain_of_thought/version_6_06_11.yaml](output/chain_of_thought/version_6_06_11.yaml) | Compact candidate | 1831 | 230 |
| [output/chain_of_thought/version_7_06_11.yaml](output/chain_of_thought/version_7_06_11.yaml) | Compact candidate | 3023 | 378 |
| [output/few_shots/version_2_06_11.yaml](output/few_shots/version_2_06_11.yaml) | Previous candidate | 3568 | 467 |
| [output/few_shots/version_4_06_11.yaml](output/few_shots/version_4_06_11.yaml) | Compact candidate | 1718 | 222 |
| [output/few_shots/version_5_06_11.yaml](output/few_shots/version_5_06_11.yaml) | Compact candidate | 2631 | 331 |
| [output/zero_shot/version_1_01_11.yaml](output/zero_shot/version_1_01_11.yaml) | Historical M1 baseline | 1805 | 261 |

## Historical M1 evidence and decision

On 2026-11-15, direct OpenAI `gpt-6-luna` runs compared input v1 versus active
v4 on identical 48 cases (both 48/48), and classification v4 versus active v7 on
identical 40 cases (both 40/40 categories). All responses were contract-valid.
Active variants had lower estimated aggregate cost in these runs: 22.72% for
input and 11.69% for classification, with measured total tokens and latency
archived per variant. Output v1 passed its four literal-removal cases without
comparison to another output variant.

The M1 decision retained input v4, classification v7 and output v1. A historical input latency outlier affected its mean; classification
v7 had a slightly higher mean than v4. One finite sequential run cannot establish
stable latency gains, broad security effectiveness or answer quality. See the
[run IDs, results and decision](../CHANGELOG.md#2026-11-15). Other candidates,
Gemini comparisons and broader quality assessment remain pending. Local character
counts are independent of these API-measured results.

The user originally selected those variants for a manual trial. Their
previous baseline descriptions and decisions remain in the changelog. All
comparisons must continue using identical cases, settings and scoring criteria.
The runner selects OpenAI or Gemini in `evals/config.yaml`, independently of the
CLI provider, and evaluates directly with the selected provider.

Compare the previous input baseline, the former M1 brief few-shot variant, and the
extended candidate with this command.

```bash
.venv/bin/python evals/runner.py --stage input_moderation \
  --prompt version_1_01_11.yaml --prompt version_4_06_11.yaml \
  --prompt version_5_06_11.yaml
```

On Windows, activate the environment and use `python` in place of
`.venv/bin/python`. This command makes real API calls and consumes tokens.
The three-variant command above has not been run; the two-variant comparisons
are recorded in the changelog. Assess quality and safety alongside
contract compliance, and record cost and latency when measured, including
regressions.
