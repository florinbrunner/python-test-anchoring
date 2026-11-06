# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

**Milestone draft - November 6, 2026. Fixture evidence only; human revision and submission pending.**

## Progress

We have implemented scoring records and paired analysis ([PR 50](https://github.com/florinbrunner/python-test-anchoring/pull/50)). Completed invalid suites retain a zero, while missing execution evidence or unresolved infrastructure blocks an estimate. The primary comparison remains specification-only prompting (A) versus the same specification plus a buggy implementation (B). It uses task-cluster bootstrap intervals and the registered rule: an A minus B difference of at least 5 percentage points and a strictly positive lower 95% confidence bound. The November 6 amendment replaces Qwen with Llama 3.1-8B-Instruct as primary and Mistral-7B-Instruct-v0.3 for replication.

## Preliminary evidence

At integration, 100 repository tests passed, including 21 scoring and analysis tests. In one hand-authored fixture, two synthetic tasks each have three repetitions: A has 2/6 successes and B has 1/6. The analysis returns +16.67 percentage points, with a 95% task-bootstrap interval of [-33.33, 66.67] using 10,000 resamples and seed 42. This checks a known numerical answer; it is not a model measurement. No genuine model generations, generated-test executions, or held-out results have been produced. The minimum milestone requirement of one running end-to-end evaluation path remains unmet.

## Blockers

The execution draft ([PR 49](https://github.com/florinbrunner/python-test-anchoring/pull/49)) refuses to run code because an isolation backend has not been verified. Its local Docker preflight found an outdated runtime; changing that shared service requires an owner decision. PACE access and cached model files have been inspected, but that does not establish safe execution or an approved run manifest. We also need one development task with two distinct human validations, the generation adapter, and completed compute preflight. Without these, an apparent detection rate would rest on unverified inputs or execution.

## Revised plan

Within the remaining portion of the original 32-hour window, Aarnav leads the first task and defect review, Christopher the generation adapter and PACE preflight, and Florin the isolated executor and scoring integration. If those gates are met, we will use the approved cap of one GPU-hour on one GPU for a genuine development A/B path, preferably A-D with critical instructions. We will retain raw outputs and settings, execute only in verified isolation, and independently replay the saved artifacts. Stop new runs by hour 26; use hours 26-30 to reconcile evidence and substantially revise this prose, then hours 30-32 for the one-page PDF check, one designated uploader and the Canvas receipt. If the path remains blocked, report that limitation directly.

The remaining study keeps 20 development and 100 evaluation tasks disjoint. Before affected runs, freeze the protocol and all feedback analyses: matched neutral and unrelated controls at both one- and two-buggy-implementation doses, plus two-human assertion review tracing incorrect expectations to exposed faulty logic. Detection loss alone is not anchoring. Critical prompting, Mistral replication, hidden mutants and real defects remain separate secondary analyses. Aim for analysis, report, reproduction and video ready November 19; November 26 is the latest recovery target before the December 3 deadline. The team must verify and substantially revise AI-assisted prose before submission; this draft has no uploader assignment or upload receipt.
