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

The [November 27 amendment](amendments.md#prospective-automated-primary-material-validation--november-27-2026-utc)
separately governs the new, specifically bound held-out Llama A/B run. Its exact
technical qualifications replace blanket material sign-off for that run, with
blinded human decisions for flagged cases. The earlier policy below still applies
to the historical held-out runs and their outcomes.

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

## Primary-first held-out generation

The [November 24 amendment](amendments.md#primary-first-held-out-generation--november-24-2026)
prioritizes the registered 600 Llama A/B requests across the fixed 100 held-out
tasks and three seeds. Preserve the full 1,200-cell frozen schedule and admit
only the reviewed A/B shards for this phase. Keep the two-human material review
and batch quarantine rules above. C/D follows A/B when authorized.

Before the first primary output, the reviewed freeze must permanently exclude
that run's outputs from matched-panel reuse. T013 therefore uses the independently
adopted and qualified primary materials, with the existing pre-output technical
and secondary-method freezes. T015 still requires the actual panel qualification
and exact donor matching. Its separate manifest freezes its own A/B comparator
cells before any panel output. Secondary artifact selectors, including agents,
remain blind to relevant outputs and outcome summaries until their artifacts freeze.

The December 1 evidence cutoff applies the existing release rules. If expected
A/B cells or required material verdicts remain unresolved, report only verified
evidence that can be released and label the held-out findings preliminary.

## Staged primary and secondary freezes

The November 17, 2026 [amendment](amendments.md#staged-primary-and-secondary-freezes--november-17-2026)
changes the timing of hidden-mutant and BugsInPy artifact preparation.
The panel reuse rules in this section describe the original route. Under the
November 24 primary-first amendment, the separate panel freezes its own
comparators before panel generation. The
[exact owner-approved four clauses](../../records/curation/staged-freeze-amendment/proposal-v1.md)
remain authoritative; the original proposal's inactive header is retained as history.
This change supplies no missing materials, human verdicts or run authorization.

Before the first primary output, freeze the complete 20/100 technical materials,
automated reference and witness evidence, development tuning and exposure closure,
allowed contexts, exact model/tokenizer/environment, prompts, response policy,
settings, seeds, schedule, scoring, eligibility and primary A–B decision rule.
Freeze the actual matched-panel tasks, B2 materials, donors, assignments,
counterbalanced order, matching criteria and exact reuse identities before the
earliest original A/B output that the panel will reuse. Later reuse does not move
this freeze boundary past the original output.

Also freeze the methods, scientifically justified target counts and caps,
deterministic selection, mutation operators, eligibility and exclusion rules for
hidden mutants, BugsInPy, second-model work and all promised secondary analyses
before the first primary output. The existing caps alone are insufficient: the
concrete targets and exclusions must be explicit and replayable without outputs.
No smaller count, analysis reduction or deferral is chosen by this amendment.

Primary generation need not wait for the actual hidden-mutant or BugsInPy bytes
once those pre-output freezes hold. People and agents selecting or preparing each
secondary set must remain blind to all relevant suites, model outputs, scores and
outcome summaries until that set's actual artifacts freeze. Use existing records
and procedural custody with dated exposure declarations; indirect summaries also
count as exposure. Accidental exposure blocks the affected set pending explicit
scientific disposition. Never use outcomes to select, repair or replace artifacts,
or to label a retrospective record as a prospective freeze.

Freeze each secondary artifact, applicable model/tokenizer/environment, request
schedule and scoring input before its own affected generation or scoring. Preserve
in-domain nonequivalence witnesses, equivalent/invalid-mutant exclusions, real-defect
human reviews and separate reporting. T016 retains a direct T017 prerequisite for
its BugsInPy work; T018 retains T017 before final analysis. These dependencies do
not require hidden-mutant or BugsInPy bytes before T013's primary freeze.

The approved human-review timing policy, all 120 actual two-human material reviews,
matched controls, independent assertion audits, raw artifacts and planned/attempted
denominators remain required. Mbpp/429's oracle-before-use gate, historical policies
and outputs, source preservation and ordinary budget/launch permissions are unchanged.
No additional GPU, download, license, paid service or shared infrastructure authority
is granted. Existing run admission still requires reviewed, hash-bound freeze
records and affirmative compute evidence; this amendment creates no active freeze.
