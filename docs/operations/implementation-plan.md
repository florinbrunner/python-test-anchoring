# Implementation and delivery plan

The machine-readable task catalog in `config/tasks.json` is the scope/dependency
contract. GitHub Issues expose it; the ledger owns current state. Every task includes
acceptance evidence, allowed paths, resources, accountable human, priority and gates.
No research implementation is represented as complete at setup.

1. **Milestone vertical path:** T001 data contract; T002 full collection/execution
   isolation; T003 generation adapter; T004 compute preflight; T005 scoring/statistics;
   T006 genuine development pilot; T007 one-page milestone. T009/T010 prepare all
   feedback in parallel. At hour 6 choose the feasible evidence ladder, at hour 20
   stop waiting on missing infrastructure, at hour 26 freeze milestone evidence.
2. **Dataset and protocol:** T008 verifies literature/licenses; T011 curates 20 dev;
   T012 curates 100 eval plus balanced two-variant panel; T013 freezes the protocol under
   lead approval, retaining required human data validation. Existing raw tasks are not automatically valid specifications.
3. **Experiments:** T014 primary Llama A/B/C/D; T015 all-feedback panel; T016 Mistral
   replication and separate real-defect runs; T017 freezes hidden mutants/BugsInPy
   before T013 and generation. Preserve prioritized feedback before
   broad optional real-defect expansion. Every reduction is a dated amendment.
4. **Analysis and delivery:** T018 scores/audits after all planned model/data runs; T019 computes primary and secondary
   estimates; T020 report starts as an outline immediately; T021 clean reproduction;
   T022 video and submission. T023 handles teammate enrollment.

Target **all required deliverables ready November 19** (14 days before December 3).
November 26 is the latest recovery target, preserving seven days. These targets
include report, video, reproducible code and access—not just experiments. Do not
quietly move unfinished requirements into the buffer.

| Date (ET) | Required progress |
| --- | --- |
| Nov 6–8 | Milestone path and honest preliminary evidence within Florin's stated extension |
| Nov 9–10 | Reviewed development path, data/review feasibility and frozen protocol |
| Nov 11–14 | Primary, all-feedback panel and planned replication; score as artifacts finish |
| Nov 15–16 | Analysis, complete report and clean reproduction; video once other deliverables are finished |
| Nov 17–19 | Resolve blocking findings; verify report, video, code and grader access; submission-ready package |
| Nov 20–26 | Contingency only: recover remaining blockers; November 26 is latest internal readiness |
| Nov 27–Dec 2 | Protected buffer; no speculative expansion; preserve verified artifacts |
| Dec 3, 23:59 ET | Official external deadline |

The lead reviews progress against the critical path each normal integration pass.
If a target slips by a day, narrow implementation, parallelize independent work or
invoke recovery immediately. Changing research commitments needs an explicit dated
amendment; deadline pressure does not justify weaker evidence. Start the report outline now, filling verified results later. Record the video
after the other deliverables are finished, as Florin requested. No extra status meeting or report.

## November 11 recovery sequence

Florin requested simplification and parallel work on November 11 to recover the
November 19 target without weakening the research. November 19 is a conditional
recovery target, not a new likely finish forecast; November 26 remains the latest
internal recovery target. Freeze new review-app, coordination, dashboard and
nonblocking polish features. Fix observed blockers in the existing tools.

Three engineering prerequisites can proceed using inert fixtures while humans
review the already exposed development material:

| Task / accountable lane | Concrete gap / completion boundary |
| --- | --- |
| [T040](https://github.com/florinbrunner/python-test-anchoring/issues/128), Aarnav / data | Extend the finite data-domain and witness encodings beyond the first integer-list task. Coordinate the narrow source files with PR98; candidate custody and human verdicts stay in T011. |
| [T041](https://github.com/florinbrunner/python-test-anchoring/issues/129), Christopher / inference | Prepare primary, secondary and Mistral runtime admission around the existing manifest adapters. The current Slurm driver supports only the Llama pilot. No launch or compatibility claim follows from preparation. |
| [T042](https://github.com/florinbrunner/python-test-anchoring/issues/130), Florin / execution and integration | Connect retained generation/execution records to scoring and rehearse inexpensive reproduction with inert fixtures. T018 and T021 still require actual complete research evidence and human checks. |

T013 gains T040/T041 prerequisites; T018 and T021 gain T042. All their existing
dependencies and acceptance requirements remain. T012 still waits for T011, and
T017 still waits for T012: the sequential development selection rule excludes
every inspected or rejected candidate, not just the final 20. Do not inspect
evaluation bodies until that exposure boundary is frozen. No task split changes
the 20/100 population, selection order, human review timing or source material.

Florin's [November 11 provisioning simplification](https://github.com/florinbrunner/python-test-anchoring/pull/127#issuecomment-6789156311)
moves bespoke SSH framing, repeated live exchanges and setup-recovery machinery off
the critical path. T030's first action is a reviewed, bounded observation of the
original attempt through the existing confined gateway: ordinary independent
`squeue` and `sacct` checks, fixed journal reads, and retained stdout, stderr and
exit codes. Preserve all historical receipts and packages; the unused framed
observer is superseded. Unknown or empty observations do not authorize another
submission, job control or installation.

After explicit disposition of that attempt, use a versioned installation script,
ordinary `sbatch --parsable`, a retained job ID and standard output/accounting files.
Keep the dedicated course namespace, pinned dependencies, resource limits,
installation verification, protection of other projects and scientific isolation.
This workflow change grants no extra installation attempt, compute budget or shared
infrastructure change. Adapt the pilot's old scratch-path bindings to the approved
home namespace and verify the actual environment and checkpoint after reconciliation.

T006 needs one genuine development task and independent replay: six A/B cells,
preferably twelve A-D cells. The optional full two-model development sweep is not
on the recovery critical path; all 20 development tasks remain required. Preserve
1,200 primary calls, 1,200 Mistral calls, 180 additional matched-panel calls and up
to 120 separately frozen BugsInPy calls. Reuse the 72 exact A/B panel cells. Preserve
hidden-mutant eligibility work, both matched controls at both doses, B2 validation,
the fixed 60-suite random audit and all screen-positive suites, each with the
required independent human annotations. Only the later length-dose/excerpt
extension and nonblocking engineering polish are deferred.

Measure representative review times including corrections on November 11. One
fully approved task leaves at least 238 final person-task checks; staged reference
reviews and defect/witness revisions add work. Three-way allocation does not
replace two distinct humans per required check. Human availability and measured
throughput determine feasibility, not an assumed minutes-per-task cap.

The first pilot retains its approved inclusive one-GPU-hour cap. The 40-hour target
and 60-hour maximum are planning bounds until the full manifest budget is approved.
Use actual startup, per-request receipts and Slurm submit/start/end times to forecast
the frozen workload and queue allowance; historical T+ID timings are not current
course measurements. One GPU at a time remains the rule. A 60-hour serial run
cannot fit a 48-hour window even with no queue delay.

| Checkpoint (ET) | Evidence needed to retain November 19 as achievable |
| --- | --- |
| Nov 11 | Same-attempt observation, representative review timings and named human availability; start the three bounded engineering prerequisites as lane capacity permits. |
| Nov 12 | Working compute, genuine pilot and independent replay; development exposure prefix closed so held-out selection can begin. |
| Nov 14 | Complete data/panel/mutant/real-defect validation and protocol freeze; measured inclusive generation forecast fits the remaining window with queue and failure allowance. |
| Nov 16 | Frozen generation completed or within the measured reserve; retained shards scored as available through reviewed, authorized isolated execution. |
| Nov 17 | Complete assertion audit, denominators, analysis and first actual reproduction pass. |
| Nov 18 | Human-revised report, clean-clone reproduction and artifact/grader access verified. |
| Nov 19 | Record the video after the other deliverables, verify the final package and leave submission to the designated human. |

Preparation does not itself authorize rolling research execution. Before frozen
outputs arrive, the lead must assign its bounded execution scope through the queue;
completed shards may then be evaluated while later frozen shards generate, without
feeding results back to generation or changing the schedule. Keep the audit frame,
screen, rubric and blinding fixed; complete-denominator estimates remain blocked
until all expected cells and unresolved infrastructure are accounted for.

If the pilot or exposure prefix misses November 12, the full freeze misses November
14, or measured human/compute capacity cannot meet this chain, reforecast immediately
against November 26. Do not cut promised research, force human approvals, substitute
fixtures or treat silence as permission to hold November 19 on paper.

Critical bottlenecks are human domain review, safe test execution, GPU queue delays,
protocol freeze and integration. The two-reviewer commitment for 120 tasks requires
240 review passes before additional mutants. Agents prepare packets to reduce review
time; they do not remove this obligation. If scope is infeasible, decide before
held-out generation and state the deviation rather than selecting favorable cases.

Contracts to implement: task/spec/domain/witness provenance; generation-only bundle;
request-ID+attempt manifest; immutable raw response; trusted outer execution result;
scoring reason/denominator; audit annotation; artifact index. Each record links task,
condition, seed, model/revision, protocol/prompt/environment hash, timestamp and source
commit. Write atomic artifacts and reject duplicate/missing cells. Use stable IDs,
not filenames alone, for completion. An interrupted attempt is not a new sample.

Keep the engineering stack small: Python 3.11+ stdlib coordination now, pinned research
dependencies per environment later; offline vLLM for generation; pytest in the
verified isolated runner; deterministic analysis and static scientific figures.
Do not build a custom resident agent service, Kubernetes, or a database merely for
23 tasks. Introduce a service only after observed scale or privilege needs justify it.

Engineering PRs use the short [lead review loop](review-and-integration.md): small
fixes in integration, major changes back to authors, two fix rounds then recovery.
The same lead observes session degradation while reviewing actual work; no new
management service, monitoring dashboard or recurring agent chatter is needed.
