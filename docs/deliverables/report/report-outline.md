# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

Repository: <https://github.com/florinbrunner/python-test-anchoring>

**Working outline, November 6, 2026. No held-out results or submission claim.**
Florin owns this report; all three members are expected to contribute and verify it.
This is the canonical report source until the final template is prepared. Keep the
repository URL on the first page of the final PDF. The required format is NeurIPS
2026, with 8–10 pages excluding references and appendices; this Markdown outline
has not been formatted or checked against that template.

## Report structure and evidence map

A nine-page working allocation leaves room for the comparisons and error analysis
without turning the report into a description of repository setup. Adjust the
allocation after figures exist, while preserving every required section.

| Section and working space | Argument and evidence to include | Producing tasks |
| --- | --- | --- |
| Abstract and introduction, 1 page | Write the approximately 150-word abstract last. State the Python research question, the measured A baseline, and 2–3 contributions supported by completed work. Distinguish detection performance from evidence of faulty-logic imitation. | T019, T020 |
| Related work, 1 page | Organize by specification versus implementation context, test effectiveness versus coverage, and mutation/real-defect evaluation. Verify the proposal's citations and licenses before describing their findings; explain precisely what this Python study replicates and extends. | T008 |
| Method, 2 pages | Explain selection and two-human validation, allowed generator inputs, A–D prompts, unchanged scoring and primary decision rule, then the separate feedback analyses. Show the generation/evaluator separation and cite the frozen manifests. | T001–T005, T009–T013, T017 |
| Experiments and analysis, 4 pages | Describe data/preprocessing, actual model/runtime settings and compute, primary results, critical-prompting ablation, matched context/dose controls, replication and other secondary endpoints, then audited examples and failure analysis. Use the tables below as evidence requirements. | T014–T019, T021 |
| Conclusion and limitations, 1 page | Answer the research question at the measured strength. Discuss public-task contamination, Python/function-level scope, sample size, unresolved attribution, and limits of the control interventions. State actual deviations and useful future work. | T019, T020 |

References and the required **AI Tools Used** appendix are outside the page count.
The appendix must reconcile the [setup AI record](../../../records/ai-use.md),
[contribution record](../../../records/ai-use/2026-11-06-report-outline.md), other
PR disclosures, and [source map](../../../records/attribution/report-source-map.md).
It must identify tools, their actual assistance, verification and substantial human
revision; agent review cannot supply those human attestations.

## Stable problem and planned method prose

We ask whether showing a buggy implementation helps an LLM generate tests that
identify its defect when the written specification and generation budget are held
fixed. If tests adopt the implementation's mistaken behavior as their expected
answer, they can accept the bug while rejecting a correct implementation. A lower
bug-detection rate alone would not show that this happened, so we separate the
performance comparison from direct inspection of incorrect assertions.

Our primary comparison is specification-only prompting (A) against the same
specification plus one buggy implementation (B). Conditions C and D add the same
critical instructions to A and B. The planned data contain 100 held-out MBPP+ tasks
and 20 disjoint development tasks. Two humans must validate each retained
specification, reference and designated defect, including an in-domain witness.
Selection is independent of model performance. Only the allowed specification,
interface, imports and condition-specific context reach generation; references,
witnesses, hidden tests and execution feedback do not.

The November 6 model amendment selects Llama 3.1-8B-Instruct as primary and
Mistral-7B-Instruct-v0.3 for replication. The planned settings remain three
repetitions with seeds 11, 22 and 33, fresh contexts, temperature 0.7, top-p 0.95,
4096 output tokens within an 8192-token context, and BF16 without quantization.
The final report must replace planning language only after linking exact frozen
checkpoint/tokenizer revisions, templates, runtime versions and request schedules.
It must also report actual hardware, batch/scheduling settings, token use and total
compute, including failed attempts and replay. No training is planned; optimizer,
learning-rate and training-schedule fields should be marked not applicable with
that reason, rather than populated with invented values.

A suite succeeds only if it contains permitted tests, passes every test on the
reference, and exposes the designated defect on a valid input. The protocol permits
at most ten collected cases, including parameterization, and a ten-second suite
limit. Completed empty, malformed, forbidden, over-limit, timed-out or
reference-failing suites retain a zero. Infrastructure errors and unresolved
attribution block the estimate until accounted for. We neither repair generated
suites nor remove their failures. Full collection and execution require verified
isolation; the report must describe the implemented boundary and its evidence,
not just the intended limits.

The primary bug-detection rate is the mean of 300 binary outcomes per condition.
The headline difference is 100 × (BDR_A − BDR_B), in percentage points. We resample
100 task clusters 10,000 times with seed 42, retaining all paired conditions and
repetitions within each task, and use the 2.5th and 97.5th percentiles. Support
requires a difference of at least 5 percentage points and a strictly positive lower
95% confidence bound. Otherwise we report that the hypothesis was not supported;
a confidence interval crossing zero does not establish equivalence. The current
[analysis implementation](../../research/metrics.md) checks these rules with
known-answer fixtures. Those checks establish software behavior, not a research
result.

The [proposed feedback panel](../../research/feedback-design.md) retains all
instructor feedback: relevant buggy context, neutral prose and unrelated buggy
code at both one- and two-implementation doses, plus direct assertion review.
Its planned 12 tasks are selected before outputs, with independently validated
B1 and B2 defects. B1 detection remains the fixed endpoint across conditions;
B2 detection and task means are separate. Increasing from one to two alternatives
changes defect diversity as well as context amount, so it is not a pure length
intervention. Token matching, eligibility, ordering and replacements still require
T009/T012/T013 freeze evidence. Two humans independently audit whether incorrect
expectations contradict the specification, agree with exposed faulty behavior and
trace to its faulty rule. Ambiguous cases and full suite/assertion denominators
remain visible.

## Result tables and figures to produce from retained evidence

These are output specifications, not blank numerical results to fill by hand.
Every table must link its analysis input manifest, source commit and exact script
or command. Keep fixture/development examples outside held-out result tables.

| Output | Required contents and interpretation |
| --- | --- |
| Primary table | A and B success counts and denominators, BDR, paired delta, 95% task-cluster CI and registered decision. Also show per-seed rates and mean/standard deviation across the three repetitions; seed variation does not replace the paired task CI. Missing expected cells block the headline. |
| Critical-instruction ablation | C and D rates, A − B, C − D and their interaction. Preserve task pairing and label it secondary. |
| Context controls and dose figure | B1 detection for A, B1, U1, N1, B2-context, U2 and N2; within-dose contrasts against both controls, dose differences, token-match residuals and exclusions. Keep B2 detection separate; tasks remain the resampling unit. |
| Generalization and secondary table | Mistral replication, separately frozen BugsInPy subset, hidden-mutant scores, reference-pass rate, pass-buggy/fail-reference screen, branch coverage and token use. State all denominators/exclusions; do not pool these into the primary estimate. |
| Assertion/error-analysis examples | Independently adjudicated labels, suite and assertion counts, ambiguous/unauditable cases, invalid outputs and representative counterexamples. Show the specification rule, exposed fault and observed assertion without selecting only favorable anecdotes. |
| Reproduction and compute table | Actual dataset preprocessing, software/model/tokenizer revisions, seeds, hardware, scheduling and inclusive usage. Link the saved-output headline reproduction and the separate generation path. |

## Completion boundary

T020 is not complete at this outline. Use the actual T019 estimates and T021
reproduction evidence, report all dated amendments and exclusions, verify the
related-work sources through T008, and describe only experiments that occurred.
Any planned component omitted from the final study needs an explicit dated scope
amendment; this outline does not authorize dropping secondary work. Before final
submission, the humans must verify the claims and substantially revise AI-assisted
prose, then the lead must render and inspect the NeurIPS 2026 PDF for page count,
legibility and the first-page repository link. Keep final upload ownership and the
submission receipt in the existing T022 workflow, not in a second report checklist.
