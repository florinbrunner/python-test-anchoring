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

The original target is **all required deliverables ready November 19** (14 days
before December 3). **As of November 13, November 19 is not on track.** The missed
November 12 pilot/exposure checkpoint activates the recovery rule below. Plan
against **November 26**, the latest internal recovery target, preserving seven
days. Its feasibility remains unconfirmed until actual pilot throughput and human
review capacity support the remaining chain. These targets include report, video,
reproducible code and access—not just experiments.

The following original schedule is retained as the baseline; the November 13
reforecast below supersedes its current delivery forecast.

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

## November 13 reforecast

This is a forecast update under the existing recovery rule, not a change to research
scope, validation, deadlines or compute authority. The remote ledger and the existing
PRs establish the following state on November 13:

| Critical path | Actual evidence / remaining gate |
| --- | --- |
| Compute preparation | T043 is done: the pinned CPU-installed inference environment is retained. T044 is done: the checkpoint path correction is integrated. CPU job 7002048 verified all ten checkpoint file identities. These establish preparation and content integrity; actual GPU/runtime compatibility remains pending. |
| T006 pilot and replay | [PR137](https://github.com/florinbrunner/python-test-anchoring/pull/137) remains in review. The owner reports the six-request continuation queued or running; no new scheduler ID, preflight, generation receipts or accounting has been returned. Actual isolated scoring and independent artifact replay remain unmet. |
| Development and held-out data | T011 / [PR98](https://github.com/florinbrunner/python-test-anchoring/pull/98) remains in review. The required 20-task development set and exposure prefix are not accepted. T012 held-out selection and T017 validation remain dependency-blocked; T013 cannot freeze. Human review throughput and named availability do not yet establish a completion date. |
| Parallel engineering | T040 (Aarnav) and T041 (Christopher) are eligible, unclaimed opening tasks in their existing lanes. T042 is done with engineering/fixture evidence; actual research scoring and reproduction remain T018/T021 obligations. Preparation does not establish full-study or Mistral runtime compatibility. |
| Delivery | T020 / [PR54](https://github.com/florinbrunner/python-test-anchoring/pull/54) remains an outline in review. Actual results, human revision, audit, clean reproduction, access checks and the final video remain ahead. |

The first pilot attempt, job 6996949, waited **1 hour 49 minutes 54 seconds**, then
failed after **2 allocated GPU seconds**, before generation: **0 of 6 requests**
were attempted. This is one queue observation and an infrastructure failure, not
a generation-throughput sample. The reviewed continuation carries those 2 seconds
and reserves 3,540 seconds within the original 3,600-second cap. Its reservation
does not establish actual usage, startup time or successful output. CPU hash timing
and historical T+ID timings are not substitutes for course generation measurements.

First reconcile the continuation's actual submit/start/end times, environment and
GPU preflight, every request receipt and all missing/failed cells. Preserve the
original six-request schedule and all failures. Then score and independently replay
the saved artifacts only inside verified Mac isolation. Use measured startup and
per-request time, repeated startup costs, outstanding reservations, failures/replay
and queue allowance to calculate the remaining serial GPU window. Deduct prior
usage rather than resetting a budget. One Llama A/B pilot cannot establish timing
for every condition or the second model; record those uncertainties explicitly.
The 40-hour target and 60-hour ceiling remain planning bounds until a complete
manifest budget is reviewed. Human review timings must include corrections and
two distinct reviewers where required.

Use the following recovery windows to test feasibility, not as booked capacity or
promised finish dates. Move work earlier when its actual prerequisites permit it.

| Window (ET) | Required exit evidence / decision |
| --- | --- |
| Nov 13–14 | Reconcile the genuine pilot, isolated scoring and replay as output becomes available. Measure representative human review/correction time and availability; refresh the inclusive compute forecast. Progress T040/T041 through their existing owners in parallel. Missing measurements keep November 26 unconfirmed. |
| By Nov 17 | Test whether the full remaining chain fits November 26. Close T011's development selection/exposure boundary before held-out inspection; complete T012/T017 validation and T040/T041 before T013. If those gates cannot finish in time for the measured run and delivery windows, mark November 26 at risk and record the specific capacity gap in the existing owner inbox. |
| Nov 18–21, conditional | Full generation can occupy this window only after all freeze gates and a reviewed inclusive budget are satisfied. Fit serial GPU time plus queue/failure allowance into the actual window; a 60-hour serial workload cannot fit a 48-hour window. Score completed frozen shards only through assigned, authorized isolation without feedback to generation. |
| Nov 22–23, conditional | Reconcile complete denominators, unresolved infrastructure, the required assertion audit and analysis after the necessary artifacts and human reviews exist. Fixtures or partial cells cannot close these gates. |
| Nov 24–25, conditional | Complete human-revised report, clean-clone reproduction, code/artifact and grader access checks using actual research evidence. |
| Nov 26 | Latest internal readiness: record the video after the other deliverables, verify the full package, and retain the designated human submission role. Protect Nov 27–Dec 2; the Dec 3, 23:59 ET external deadline is unchanged. |

Refresh this same forecast when actual pilot timings or human capacity arrive, or
when a prerequisite misses its recovery window. A dated research-scope decision is
required if the unchanged commitments cannot fit; this forecast grants no extra
GPU action, weaker human validation or automatic reduction of the study.

## November 11 recovery sequence (historical baseline)

Florin requested simplification and parallel work on November 11 to recover the
November 19 target without weakening the research. The November 13 reforecast above
now supersedes this sequence's dates and status. Continue to freeze new review-app,
coordination, dashboard and nonblocking polish features; fix observed blockers in
the existing tools.

Three engineering prerequisites can proceed using inert fixtures while humans
review the already exposed development material:

| Task / accountable lane | Concrete gap / completion boundary |
| --- | --- |
| [T040](https://github.com/florinbrunner/python-test-anchoring/issues/128), Aarnav / data | Extend the finite data-domain and witness encodings beyond the first integer-list task. Coordinate the narrow source files with PR98; candidate custody and human verdicts stay in T011. |
| [T041](https://github.com/florinbrunner/python-test-anchoring/issues/129), Christopher / inference | Prepare primary, secondary and Mistral runtime admission around the existing manifest adapters. The current Slurm driver supports only the Llama pilot. No launch or compatibility claim follows from preparation. |
| [T042](https://github.com/florinbrunner/python-test-anchoring/issues/130), Florin / execution and integration | Engineering integration and inert reproduction rehearsal are complete. T018 and T021 still require actual complete research evidence and human checks. |

T013 gains T040/T041 prerequisites; T018 and T021 gain T042. All their existing
dependencies and acceptance requirements remain. T012 still waits for T011, and
T017 still waits for T012: the sequential development selection rule excludes
every inspected or rejected candidate, not just the final 20. Do not inspect
evaluation bodies until that exposure boundary is frozen. No task split changes
the 20/100 population, selection order, human review timing or source material.

Florin's [November 11 provisioning simplification](https://github.com/florinbrunner/python-test-anchoring/pull/127#issuecomment-6789156311)
removed bespoke SSH framing and repeated setup exchanges from the critical path.
T030 was subsequently cancelled with its history retained; T043 replaced its setup
path and is complete. Retain the dedicated course namespace, ordinary Slurm job IDs,
stdout/stderr/accounting, pinned dependencies, resource limits, protection of other
projects and scientific isolation. T044's integrated path correction and the actual
CPU content report do not replace the pending pilot's GPU/runtime verification.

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

| Historical checkpoint (ET) | Evidence required by the November 11 baseline; current forecast above |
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
