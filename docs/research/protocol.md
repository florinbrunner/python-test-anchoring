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

## Prospective human review timing

The November 16, 2026 [amendment](amendments.md#prospective-human-review-timing--november-16-2026)
changes when final material verdicts are required for future runs. The
[exact owner-approved six clauses](../../records/curation/review-timing-amendment/proposal-v1.md)
remain authoritative; its “inactive proposal” header records the original document's
status at approval, rather than its status after reviewed integration.

Reference, defect and witness preparation and generation may precede final verdicts.
Before the first affected output, freeze all 20 development and 100 disjoint
held-out task identities and exact materials, automated reference/witness evidence,
generation bundles, prompts and response policy, model/tokenizer/environment,
schedule/seeds, scoring/eligibility and exposure/amendment records. Close development
tuning and exposure before held-out generation. Missing technical evidence or materials
still block the freeze. Mbpp/429's human oracle-before-use gate remains separate.

Two different actual humans independently review each of the 120 frozen tasks,
including specification/domain, reference, designated defect and witness. Use the
existing material records, linked human evidence and review app; engineering reviews
cannot provide these verdicts. Reviewers receive frozen materials and technical
evidence. Keep their batch's generated suites, scores and outcome summaries in
separate existing run-output custody until every material verdict and dispute in
that batch is resolved. Avoid cross-batch summaries that reveal pending outcomes.
Record accidental exposure; an outcome-exposed reviewer cannot count as a required
blinded reviewer for that task. Blinding is batch-specific, not study-wide.

A critical finding changes eligibility, specification/interface/domain meaning,
reference correctness, defect or witness validity, allowed generation context,
scoring or exposure integrity. It invalidates that entire task material version
across every condition, seed and model. Stop remaining affected calls and retain
all planned/attempted cells, artifacts and an outcome-independent reason. No silent
exclusion, replacement, repair or regeneration is permitted. A new material or run
version needs a prospective freeze, explicit analysis treatment and ordinary compute
authority. Noncritical review annotations stay outside frozen experimental bytes
and cannot change their meaning or scientific interpretation.

Original prospective generations can be released without regeneration once both
humans approve unchanged materials and disputes are resolved. Keep the planned
100-task denominator visible and refuse a final primary estimate with unresolved
reviews, eligibility or expected cells. Report timing and invalidations. BugsInPy
reviews, independent assertion audits, primary A–B and its decision rule, isolation
and individual run/budget authority remain required. All twelve historical zeros
and their original policies remain unchanged.
