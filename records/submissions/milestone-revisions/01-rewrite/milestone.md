# Buggy Implementation Context in Python Test Generation

Team 18: Aarnav Parikshat Sawant, Christopher Blanchard Linder Jr., Florin Dominik Brunner

Milestone check-in - November 6, 2026

## Progress

We are investigating whether a buggy Python implementation leads a model to write tests that repeat the same mistake. Our main comparison gives the model either a specification alone (A) or that specification with the buggy implementation (B). We plan to use Llama 3.1-8B-Instruct, with Mistral-7B-Instruct-v0.3 for replication. We have implemented scoring and paired analysis, and one hand-written task now runs from pytest collection through scoring. This lets us check the evaluation procedure before asking a model to produce tests.

## Preliminary results

The first task checks whether an integer is nonnegative. Its reference uses >= 0, while the bug uses > 0, so zero is the case that distinguishes them. The reference passed all three tests; the bug passed two and failed on zero. The scorer returned 1 for each of two reference/bug pairs. Repeating the run gave the same outcomes and recorded code, image and isolation settings; all four execution containers were removed.

We also checked the analysis against a known numerical answer. Two synthetic tasks with three repetitions each give A = 2/6 and B = 1/6: a difference of +16.67 percentage points, with a 95% task-bootstrap interval of [-33.33, 66.67] from 10,000 resamples using seed 42. Completed invalid suites retain zero; missing execution evidence leaves an estimate unresolved. These fixtures check the procedure. We have no model generations, generated-test executions or held-out results yet.

## Blockers

Ten fixed boundary tests produced the expected observations, including resource limits and denied socket and process creation. However, a plugin made a failing assertion appear to pass. Container isolation does not prevent this kind of false report, so generated-suite execution remains disabled. A restricted pytest format was adopted on November 6, before any generation. We still need to implement and validate its restrictions and report-integrity controls. We will preserve raw suites and count disallowed suites as zero rather than repair them.

## Revised plan

Aarnav leads the first task and defect review, which needs two distinct human validators. Christopher leads the generation adapter and PACE preflight, and Florin the executor and scoring. Once these checks and the run manifest are approved, we can use at most one GPU-hour on one GPU for a development A/B task, preferably also C/D with critical instructions. We will retain outputs and settings and independently replay saved artifacts. Within the original 32-hour milestone window, new runs stop at hour 26 so the final six hours remain for reconciling evidence and finishing the milestone.

For the full study, we will keep 20 development and 100 evaluation tasks disjoint and freeze prompts, settings and analyses before affected runs. The primary criterion remains an A minus B difference of at least 5 percentage points with a strictly positive lower 95% confidence bound. To distinguish faulty content from context volume, we will use matched neutral and unrelated controls at both one- and two-buggy-implementation doses. Two humans will also inspect whether incorrect assertions follow the exposed faulty logic; detection loss alone does not establish anchoring. Critical prompting, Mistral replication, hidden mutants and real defects remain separate secondary analyses. We aim to finish the analysis, report, reproduction and video by November 19, with November 26 as the recovery target before the December 3 deadline.
