# Proposed all-feedback secondary panel

This is a reviewable design, not an executed or fully frozen experiment. The user
prioritized all instructor feedback on November 6. Keep primary A/B unchanged.

Select 12 held-out tasks, three per defect category, using development-defined
eligibility and deterministic task IDs before outputs. Each has two independently
validated alternative buggy implementations B1/B2 sharing the same public interface.
Use B1 as the original designated defect; B2 has an independently reviewed witness.
Freeze replacements, order assignment, donors and selection before generation.

| Condition | Context |
| --- | --- |
| A | Specification only; reuse exact original cell |
| B1 | One relevant buggy implementation; reuse exact original B cell |
| U1 | Unrelated buggy Python of matched tokenizer length/block structure |
| N1 | Neutral prose of matched tokenizer length/block structure |
| B2-context | Two separately delimited alternative buggy implementations B1 and B2 |
| U2 | Two unrelated buggy listings matching the two-implementation context |
| N2 | Neutral prose blocks matching the two-implementation context |

Use the primary model, standard instructions, and original three seeds. Twelve × 7 × 3
is 252 cells. Reusing 72 exact A/B cells requires 180 extra generations, at most 737,280
output tokens. This is a planning count; pilot prefill, scheduling, replay and model
load costs before authorizing compute. A full length-dose excerpt condition is an
optional later extension; the two-implementation comparison itself is a priority.

Count fully rendered chat tokens under the actual frozen tokenizer; match context
length with a documented deterministic procedure and report residual differences.
All prompts must leave 4096 tokens within 8192; never truncate one condition silently.
If two full implementations cannot fit, apply a frozen pre-output eligibility rule
or approve a documented secondary-only change. Do not shorten the primary budget.
Unrelated donors must not reveal the target algorithm, interface or edge-case answer.
Neutral controls can have semantic effects too; two control types help interpretation.
Use consistent block labels/framing without correctness cues. Counterbalance B1/B2
order. Listings are alternatives, not executable duplicate definitions; tests import
the same neutral target module. Two alternatives avoid a three-version majority cue.

Report B1 detection across all conditions as a fixed endpoint. Report B2 detection
and equal-weight per-task means separately. Within each dose compare relevant buggy
context with both controls. Difference-in-differences against each control estimates
how the dose effect differs beyond matched context volume. One-to-two changes both
amount and defect diversity; do not call it a pure token-length intervention. Tasks,
not variants/assertions, remain the resampling unit. All contrasts are secondary.

For direct assertion evidence, require an in-domain expected value/exception that
contradicts the independently checked specification/reference, agrees with exposed
faulty behavior, exercises its defect and maps to an identifiable faulty rule.
Two humans annotate independently with an ambiguous category and adjudication.
Audit invalid outputs too. Freeze a random audit sample plus candidate screening,
report selection and full suite denominators; show representative counterexamples.
Passing buggy/failing reference is a screen, not proof. Extracting assertions for
annotation never repairs a primary suite or changes its score.
