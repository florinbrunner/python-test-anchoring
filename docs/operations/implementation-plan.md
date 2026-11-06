# Implementation and delivery plan

The machine-readable task catalog in `config/tasks.json` is the scope/dependency
contract. GitHub Issues expose it; the ledger owns current state. Every task includes
acceptance evidence, allowed paths, resources, accountable human, priority and gates.
No research implementation is represented as complete at setup.

1. **Milestone vertical path:** T001 data contract; T002 full collection/execution
   isolation; T003 generation adapter; T004 compute preflight; T005 scoring/statistics;
   T006 genuine development pilot; T007 one-page milestone. T009/T010 prepare all
   feedback in parallel. At hour6 choose the feasible evidence ladder, at hour20
   stop waiting on missing infrastructure, at hour26 freeze milestone evidence.
2. **Dataset and protocol:** T008 verifies literature/licenses; T011 curates20 dev;
   T012 curates100 eval plus balanced two-variant panel; T013 freezes protocol with
   all humans. Existing raw tasks are not automatically valid specifications.
3. **Experiments:** T014 primary Llama A/B/C/D; T015 all-feedback panel; T016 Mistral
   replication; T017 hidden mutants/BugsInPy. Preserve prioritized feedback before
   broad optional real-defect expansion. Every reduction is a dated amendment.
4. **Analysis and delivery:** T018 scores/audits; T019 computes primary and secondary
   estimates; T020 report starts as an outline immediately; T021 clean reproduction;
   T022 video and submission. T023 handles teammate enrollment.

Proposed calendar, subject to actual milestone timestamp and pilot throughput:

| Date (ET) | Gate |
|---|---|
|Nov6–8|Milestone path, human enrollment and first evidence; exact deadline owner-confirmed|
|Nov9–12|Development protocol, dataset/review feasibility and manifest freeze|
|Nov13–20|Primary and prioritized feedback experiments; replication as capacity permits|
|Nov21–23|Analysis draft, full report draft, figures and video outline|
|Nov24–28|Reduced Thanksgiving availability; bounded fixes and recording|
|Nov29–Dec1|Independent reproduction, artifact/claim audit and final edit|
|Dec2|Internal final submission target|
|Dec3,23:59 ET|Official report/video/code deadline in source guidelines|

Critical bottlenecks are human domain review, safe test execution, GPU queue delays,
protocol freeze and integration. The two-reviewer commitment for120 tasks requires
240 review passes before additional mutants. Agents prepare packets to reduce review
time; they do not remove this obligation. If scope is infeasible, decide before
held-out generation and state the deviation rather than selecting favorable cases.

Contracts to implement: task/spec/domain/witness provenance; generation-only bundle;
request-ID+attempt manifest; immutable raw response; trusted outer execution result;
scoring reason/denominator; audit annotation; artifact index. Each record links task,
condition, seed, model/revision, protocol/prompt/environment hash, timestamp and source
commit. Write atomic artifacts and reject duplicate/missing cells. Use stable IDs,
not filenames alone, for completion. An interrupted attempt is not a new sample.

Keep the engineering stack small: Python3.11+ stdlib coordination now, pinned research
dependencies per environment later; offline vLLM for generation; pytest in the
verified isolated runner; deterministic analysis and static scientific figures.
Do not build a custom resident agent service, Kubernetes, or a database merely for
23 tasks. Introduce a service only after observed scale or privilege needs justify it.
