# Research contract

Primary category: Agent Evaluation & Benchmarks. This is a Python replication and
extension, not a study of our development-agent organization.

The source preregistration governs the metric/design; the user-approved model amendment replaces Qwen. Effective primary design: 100 held-out MBPP+ tasks,
20 disjoint development tasks; primary **meta-llama/Llama-3.1-8B-Instruct under the November 6 amendment**; three
repetitions with seeds 11, 22, 33; A specification-only versus B specification plus
one buggy implementation. Both receive the same written contract/interface/imports.
No comments/docstrings in displayed implementation. Fresh contexts, temperature 0.7,
top-p 0.95, 4096 output tokens, 8192 total context, BF16/no quantization. Freeze
checkpoint/tokenizer revisions, templates, stack, GPU and request schedule.

A suite scores 1 only when it contains permitted tests, passes every test against
the reference, and exposes the designated defect on a valid input. A valid-input
unexpected exception may count. Empty, malformed, forbidden, timed-out, reference-
failing and over-limit suites score 0, retaining the denominator. No repair, trimming,
regeneration for quality, or removal of failures. Ten collected pytest cases includes
parameterization; freeze loop/randomization/skip/xfail handling on development data.
An infrastructure failure is an unresolved attempt, not automatically a model zero;
retry identical stored output under a fixed policy and disclose missingness.

BDR is the mean of 300 binary suite outcomes per primary condition. Headline delta
is 100 × (BDR_A − BDR_B). Resample 100 task clusters 10,000 times with seed 42, keeping all
repetitions and paired conditions together; take 2.5th/97.5th percentiles. Support
requires delta >= 5 pp and lower 95% CI > 0. Otherwise say not supported; crossing zero
does not establish equivalence. Missing expected cells must block the final estimate.

C/D add identical critical instructions to A/B. Interaction (A − B) − (C − D), second-model
results, real defects, hidden-mutant scores, branch coverage, tokens and categories
remain secondary. Mutation score excludes designated bug and equivalent/invalid
mutants; timeout is not a kill; invalid/reference-failing suites score 0; tasks with
no eligible mutants are excluded with reasons. Do not pool these into primary.

A primary comparison alone does not isolate context length, nor demonstrate
anchoring. The [feedback design](feedback-design.md) adds mechanistic controls and
a direct assertion audit. Preregister these before affected outputs are observed.

Freeze boundaries are separate: data selection, generation contracts and evaluator
contracts. A generator bundle uses an allowlist and contains no reference, witnesses,
hidden tests or execution feedback. Model invocations get only that bundle, even if
a development agent has broader repository access. Dataset review and evaluator
review require distinct human approvals where promised.

The evaluated code is untrusted. Full pytest collection and execution must occur
inside a verified disposable environment. AST screening is protocol triage, not a
sandbox. Record trusted outer completion status; a zero process exit alone is not
proof that tests ran. Exact failure attribution rules belong in T002/T005.
