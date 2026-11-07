# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

**Milestone draft - November 6, 2026. Fixture evidence only; human revision and single-uploader handoff pending.**

## Progress

We have implemented scoring records and paired analysis ([PR 50](https://github.com/florinbrunner/python-test-anchoring/pull/50)). Completed invalid suites retain a zero, while missing execution evidence or unresolved infrastructure blocks an estimate. Docker has been upgraded, and a fixed trusted sandbox probe passed an independent rerun ([PR 49](https://github.com/florinbrunner/python-test-anchoring/pull/49)); generated-suite execution remains disabled. The primary comparison remains specification-only prompting (A) versus the same specification plus a buggy implementation (B), with an A minus B difference of at least 5 percentage points and a strictly positive lower 95% task-bootstrap confidence bound. The November 6 amendment replaces Qwen with Llama 3.1-8B-Instruct as primary and Mistral-7B-Instruct-v0.3 for replication.

## Preliminary evidence

A fixed, hand-authored toy task now runs through isolated pytest, execution records and the existing scorer. The reference passed 3/3 tests; its designated bug passed 2/3 and failed the zero-input assertion. The scorer returned 1 on each of two reference/bug pairs. All four execution containers were fresh and removed; repeat runs matched outcomes and image, source and isolation-profile identities. This demonstrates a working evaluation-harness path, the milestone's minimum running-path requirement. It is engineering fixture evidence, not a genuine model A/B pilot. Separately, a known-answer numerical fixture with two tasks and three repetitions has A = 2/6 and B = 1/6, yielding +16.67 percentage points and a 95% task-bootstrap interval of [-33.33, 66.67] with 10,000 resamples and seed 42. Neither fixture is a model measurement; no genuine generations, generated-test executions or held-out results exist.

## Blockers

The generated-suite executor still needs its live adversarial checks completed. A genuine development pilot also needs a task with two distinct human validations, the generation adapter, completed compute preflight and an approved run manifest. PACE access and cached model files have been inspected, but those inspections do not clear these gates.

## Revised plan

Within the remaining portion of the original 32-hour window, Aarnav leads the first task and defect review, Christopher the generation adapter and PACE preflight, and Florin the isolated executor and scoring integration. If those gates are met, we will use the approved cap of one GPU-hour on one GPU for a genuine development A/B path, preferably A-D with critical instructions. We will retain raw outputs and settings, execute only in verified isolation, and independently replay the saved artifacts. Stop new runs by hour 26; use hours 26-30 to reconcile evidence and substantially revise this prose, then hours 30-32 for the one-page PDF check, one designated uploader and the Canvas receipt. If the path remains blocked, report that limitation directly.

The remaining study keeps 20 development and 100 evaluation tasks disjoint. Before affected runs, freeze the protocol and all feedback analyses: matched neutral and unrelated controls at both one- and two-buggy-implementation doses, plus two-human assertion review tracing incorrect expectations to exposed faulty logic. Detection loss alone is not anchoring. Critical prompting, Mistral replication, hidden mutants and real defects remain separate secondary analyses. Aim for analysis, report, reproduction and video ready November 19; November 26 is the latest recovery target before the December 3 deadline. The team must verify and substantially revise AI-assisted prose before submission; this draft has no uploader assignment or upload receipt.
