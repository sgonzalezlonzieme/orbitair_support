# Prompt review and variants

The active OrbitAir selection is [input v8](input_moderation/few_shots/version_8_23_11.yaml),
[classification v11](input_question/few_shots/version_11_23_11.yaml), and
[output v8](output/zero_shot/version_8_23_11.yaml). Both providers and prompt
evals use the same [selection file](active_prompts.yaml). Restart the CLI to
load prompt changes. Live evaluation of the OrbitAir prompts is pending.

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

## Comparing variants

Keep variants under their stage and technique directories. Compare each
candidate with its active prompt using the same cases and provider/model
settings. Record quality, safety, contract compliance, cost, and latency in
the [changelog](../CHANGELOG.md).
